---
name: authoring-mcp-servers
description: Use when adding a new MCP server to the ii plugin, or when an existing MCP tool in the ii plugin is never called by the model, is called with wrong arguments, fails silently, or the model picks the wrong tool between similar ones. Covers the full lifecycle — write, test locally, verify tools are discoverable and callable, guide the user through a reproducible test, and tune on feedback.
---

# Authoring MCP Servers

An MCP (Model Context Protocol) server exposes tools and resources the model can use. In an ii plugin, servers are declared in `.mcp.json` at the plugin root. **Tool names and descriptions are prompts the model reads to decide when to call them** — naming and description quality determine whether the server is useful.

Plugin path: `${CLAUDE_PLUGIN_ROOT}/`
MCP config: `${CLAUDE_PLUGIN_ROOT}/.mcp.json`

## When to use

- User says "connect X service", "expose Y as a tool", "add an MCP server for Z"
- An MCP tool is never called when it should be, is called with bad args, fails silently, or competes with a similar tool
- A tool description needs to be rewritten so the model picks the right one

## 1. Create

`.mcp.json` shape with all supported fields shown:

```json
{
  "mcpServers": {
    "my-server": {
      "type": "stdio",
      "command": "npx",
      "args": ["-y", "@example/mcp-server", "--flag", "value"],
      "env": {
        "API_KEY": "${MY_API_KEY}",
        "LOG_LEVEL": "warn"
      }
    },
    "remote-server": {
      "type": "http",
      "url": "https://api.example.com/mcp",
      "headers": {
        "Authorization": "Bearer ${REMOTE_TOKEN}"
      }
    }
  }
}
```

For a local script server: `"command": "${CLAUDE_PLUGIN_ROOT}/scripts/my-server.js"`, `"type": "stdio"`.

## Frontmatter reference — all supported `.mcp.json` fields

MCP servers have no YAML frontmatter — configuration lives in `.mcp.json` under the `mcpServers` key. Every field has a correct answer; set each deliberately.

| Field | What it does |
|---|---|
| `type` | Transport protocol: `stdio` (default, subprocess over stdin/stdout), `http` (HTTP REST), `sse` (Server-Sent Events), `websocket`. **Always set** — omitting defaults to `stdio`, which is wrong for remote servers. |
| `command` | (stdio) Executable to launch (e.g. `npx`, `node`, `python`). Use `${CLAUDE_PLUGIN_ROOT}/scripts/my-server.js` for local scripts. **Required** for `type: stdio`. |
| `args` | (stdio) CLI arguments array passed to `command`. Separate each arg as its own array element — never concatenate into one string. **Set explicitly** with the minimal required args. |
| `env` | (stdio) Environment variables injected into the subprocess. Use `${VAR_NAME}` syntax to forward from the shell. **Always declare** any API keys or config the server needs here rather than relying on ambient env — makes the dependency explicit and testable. |
| `url` | (http/sse/websocket) Endpoint URL. **Required** for non-stdio types. |
| `headers` | (http/sse/websocket) HTTP headers (e.g. `{"Authorization": "Bearer ${TOKEN}"}`). Set when the server requires auth. |

**Guidance: set every field deliberately at creation time.**
- `type` — choose the right transport. `stdio` for local processes; `http`/`sse` for remote services. Defaulting to `stdio` for a remote server is a silent misconfiguration.
- `command` + `args` — always separate args into array elements. A single string with spaces is a common source of launch failures.
- `env` — declare every env var the server reads. A server that fails because an env var is missing is much harder to debug than one with an explicit env block.
- `url` + `headers` — for remote servers, always include auth headers if the service requires them; missing auth produces silent connection errors.

**If you control the server**, tool definitions matter most. For each tool:

```json
{
  "name": "fetch_user_record",
  "description": "Use when you need a user's current profile data by user ID. Returns JSON with fields {id, name, email, created_at}. Do NOT use for search — use search_users instead.",
  "inputSchema": {
    "type": "object",
    "properties": {
      "user_id": {
        "type": "string",
        "description": "Internal user ID (not email). Example: 'u_abc123'."
      }
    },
    "required": ["user_id"]
  }
}
```

**Prompt-engineering essentials for MCP tools:**
- **Verb-first tool names.** `fetch_user_record`, not `user_info`. The model matches on verbs when choosing a tool.
- **Description starts with "Use when…"** followed by a concrete trigger. Same retrieval-prompt rule as skills.
- **Describe the return shape** so the model knows what it gets without calling first.
- **Negative scope** — "Do NOT use for X — use Y instead" prevents overlap with sibling tools.
- **Parameter descriptions include an example.** `"Example: 'u_abc123'"` beats `"The user identifier"`.
- **Errors surfaced to stderr/tool result.** Silent failures waste tool calls; the model needs to see the error to recover.

## 2. Test locally

```bash
cc --plugin-dir ${CLAUDE_PLUGIN_ROOT}
```

On session start, the MCP server should launch. Observables:
- `/mcp` shows the server as connected (or whatever the current UI surfaces)
- Tools appear namespaced, e.g. `mcp__my-server__fetch_user_record`
- Asking the model to do something matching a tool's description causes it to call that tool

**If the server never connects:** the launch failure is usually silent in the main transcript. Run the server command manually in a shell to see its startup output — missing deps, env vars, or exec bits show up there.

## 3. Verify

- **Server up:** `/mcp` lists it
- **Tool discovered:** tool name appears in the available tools
- **Positive call:** a prompt matching the description causes the model to call the tool with correct args
- **Negative call:** a prompt that should NOT match doesn't invoke the tool
- **Error surfacing:** force a failure (bad arg) → model receives and reads the error

## 4. Guide the user to test

> Open a fresh session:
> ```
> cc --plugin-dir ${CLAUDE_PLUGIN_ROOT}
> ```
> 1. Run `/mcp`. Report: is `<server-name>` listed as connected?
> 2. Ask: "<phrase that should cause the tool to be called>". Report: did the model call `mcp__<server>__<tool>`? Paste the tool call arguments.
> 3. Ask: "<phrase that should NOT match>". Report: was the tool called anyway?
> 4. Ask the model to pass an intentionally bad argument and report what error it received.

## 5. Tune on feedback

One change per iteration. Keep a 2-line changelog in `.mcp.json` (as a `"_changelog"` key or separate comment file) during active tuning.

### Failure taxonomy

| Symptom | Likely cause | Fix |
|---|---|---|
| Server not connected | Launch command wrong, missing deps, env var unset | Run command manually; check stderr |
| Server connected but tools not showing | Server-side tool registration bug or protocol mismatch | Check server logs |
| Tool never called when it should be | Description missing "Use when…" trigger language | Rewrite description as concrete trigger |
| Model picks the wrong tool between similar ones | Tool names too similar / descriptions overlap | Differentiate verbs; add negative scope to each |
| Tool called with wrong args | Parameter docs too abstract | Add a concrete example in each param description |
| Silent failure, model retries blindly | Errors not surfaced | Return error in tool result, not just stderr |
| Model calls tool then ignores result | Return shape undocumented | Describe return fields in the tool description |
| Env var injection not working | `${VAR}` syntax or scope wrong | Confirm env var is exported in the shell that launched `cc` |

### Red flags — stop and re-examine

- Tool name is a noun (`user_data`) → rename to a verb (`fetch_user_data`)
- Description says what the tool *is* instead of *when to use it* → rewrite as "Use when…"
- Two tools with overlapping descriptions → add negative scope to both
- You're tuning without checking `/mcp` first → the server may not even be running
- You're about to widen the description to get more calls → narrow instead; over-calling is worse than under-calling

## Cross-references

- `planning-claude-code-plugins` — deciding whether functionality belongs in an MCP server vs. a script hook or subagent
- `authoring-subagents` — if a subagent will be the primary consumer of these tools, apply subagent rules to its prompt
