from pathlib import Path
from collections import deque
import argparse
import json
import sys
import yaml
# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml"]
# ///
"""Validate a tasks.yaml v2 file for the ii-cli primer-agent-generation spec."""




def load_yaml(path: str) -> dict:
    with open(path, "r") as f:
        return yaml.safe_load(f)


def validate(tasks_yaml: str, agents_dir: str, skills_dir: str) -> list[str]:
    violations: list[str] = []

    try:
        data = load_yaml(tasks_yaml)
    except Exception as e:
        return [f"parse error: {e}"]

    tasks = data.get("tasks", [])
    if not isinstance(tasks, list):
        return ["'tasks' is not a list"]

    id_set: set = set()
    for task in tasks:
        tid = task.get("id")
        if tid is None:
            violations.append("task missing 'id'")
            continue
        id_set.add(tid)

    for task in tasks:
        tid = task.get("id")

        # deliverables must be non-empty
        deliverables = task.get("deliverables", [])
        if not deliverables:
            violations.append(f"task {tid}: empty deliverables")

        # depends_on ids must exist
        for dep in task.get("depends_on", []):
            if dep not in id_set:
                violations.append(f"task {tid}: depends_on unknown id {dep}")

        # subagent check
        subagent = task.get("subagent")
        if subagent:
            agent_file = Path(agents_dir) / f"{subagent}.md"
            if not agent_file.exists():
                violations.append(f"task {tid}: unknown subagent {subagent}")
            else:
                # tools subset check
                tools = task.get("tools")
                if tools:
                    try:
                        content = agent_file.read_text()
                        # find frontmatter tools line: "tools: tool1, tool2" or YAML list
                        agent_tools: set[str] = set()
                        
                        frontmatter_lines: list[str] = []
                        lines = content.splitlines()
                        if lines and lines[0].strip() == "---":
                            for line in lines[1:]:
                                if line.strip() == "---":
                                    break
                                frontmatter_lines.append(line)
                        frontmatter_text = "\n".join(frontmatter_lines)
                        try:
                            fm = yaml.safe_load(frontmatter_text) or {}
                            raw = fm.get("tools", [])
                            if isinstance(raw, list):
                                agent_tools = {str(t) for t in raw}
                            elif isinstance(raw, str):
                                agent_tools = {t.strip() for t in raw.split(",")}
                        except Exception:
                            pass  # unreadable frontmatter -> skip subset check

                        if agent_tools:
                            task_tools = set(tools) if isinstance(tools, list) else {t.strip() for t in tools.split(",")}
                            extra = task_tools - agent_tools
                            if extra:
                                violations.append(f"task {tid}: tools {sorted(extra)} not in subagent {subagent}")
                    except Exception:
                        pass  # unreadable agent file -> skip

        # skills check
        skills = task.get("skills")
        if skills:
            skills_path = Path(skills_dir)
            if skills_path.exists():
                for skill in (skills if isinstance(skills, list) else [skills]):
                    if not (skills_path / skill).is_dir():
                        violations.append(f"task {tid}: unknown skill {skill}")
            # if skills-dir absent -> no-op

    # DAG cycle check via Kahn's algorithm
    in_degree: dict = {task.get("id"): 0 for task in tasks if task.get("id") is not None}
    adj: dict = {tid: [] for tid in in_degree}
    for task in tasks:
        tid = task.get("id")
        if tid is None:
            continue
        for dep in task.get("depends_on", []):
            if dep in adj:
                adj[dep].append(tid)
                in_degree[tid] = in_degree.get(tid, 0) + 1

    queue = deque(tid for tid, deg in in_degree.items() if deg == 0)
    consumed = 0
    while queue:
        node = queue.popleft()
        consumed += 1
        for neighbor in adj.get(node, []):
            in_degree[neighbor] -= 1
            if in_degree[neighbor] == 0:
                queue.append(neighbor)

    if consumed < len(in_degree):
        violations.append("DAG cycle detected in depends_on")

    return violations


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate a tasks.yaml v2 file.")
    parser.add_argument("tasks_yaml", help="Path to the tasks.yaml file to validate.")
    parser.add_argument("--agents-dir", default=".claude/agents", help="Directory containing agent .md files.")
    parser.add_argument("--skills-dir", default=".claude/skills", help="Directory containing skill subdirectories.")
    args = parser.parse_args()

    violations = validate(args.tasks_yaml, args.agents_dir, args.skills_dir)
    if violations:
        print(json.dumps({"violations": violations}))
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()
