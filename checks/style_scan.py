"""Code style gate for the broker package modules.

Checks type annotations on public functions, absence of debug output
and leftover markers, and a 100 column line limit. The same rules hold
for the baseline, the reference patch and the alternate patch.
"""

from __future__ import annotations

import ast
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
MODULES = sorted(
    path.relative_to(ROOT).as_posix()
    for path in (ROOT / "workspace" / "broker").glob("*.py"))
MAX_LINE = 100


def scan() -> list[str]:
    """Return style problems found in the patchable modules."""
    problems: list[str] = []
    for rel in MODULES:
        text = (ROOT / rel).read_text(encoding="utf-8")
        for number, line in enumerate(text.splitlines(), start=1):
            if len(line) > MAX_LINE:
                problems.append(f"{rel}:{number} line longer than {MAX_LINE}")
            if "TODO" in line or "FIXME" in line:
                problems.append(f"{rel}:{number} leftover marker")
        tree = ast.parse(text)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                if node.func.id == "print":
                    problems.append(f"{rel}:{node.lineno} debug print in broker module")
            if isinstance(node, ast.FunctionDef) and not node.name.startswith("_"):
                if node.returns is None:
                    problems.append(f"{rel}:{node.lineno} {node.name} lacks return type")
                for arg in node.args.args:
                    if arg.arg not in ("self", "cls") and arg.annotation is None:
                        problems.append(
                            f"{rel}:{node.lineno} {node.name} argument {arg.arg} untyped"
                        )
    return problems


def main() -> int:
    """Print style problems, or a clean summary when there are none."""
    problems = scan()
    for problem in problems:
        print(problem)
    print(f"style_problems={len(problems)} modules={len(MODULES)}")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
