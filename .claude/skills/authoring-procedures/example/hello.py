"""
Minimal reference procedure for the authoring-procedures skill.

Inputs:  One positional CLI argument: a name to greet.
Outputs: stdout — plain text greeting, e.g. "Hello, World!"
         stderr — usage message if no argument is supplied.
Exit codes:
  0  Success — greeting printed.
  2  Usage error — no argument provided.

Self-test:
  $ uv run hello.py World    # → "Hello, World!", exit 0
  $ uv run hello.py          # → usage message on stderr, exit 2
"""

# PEP 723 inline metadata — uv reads this block and installs deps automatically on `uv run`.
# No requirements.txt or shared venv needed. Add dependencies here, not elsewhere.
# /// script
# requires-python = ">=3.11"
# dependencies = ["rich"]
# ///

import sys
from rich.console import Console

console = Console()

def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: hello.py <name>", file=sys.stderr)
        sys.exit(2)

    name = sys.argv[1]
    console.print(f"Hello, [bold green]{name}[/bold green]!")

if __name__ == "__main__":
    main()
