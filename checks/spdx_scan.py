"""SPDX inventory and dependency hygiene gate.

Every import in the package must come from the Python standard
library, the pinned Redis driver, or the package itself. Dependency files, if any ever appear, must
not name a copyleft license. With ``--write`` the machine readable
inventory at ``checks/spdx_inventory.json`` is regenerated.
"""

from __future__ import annotations

import ast
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
LOCAL_MODULES = {"apply_patch", "broker", "tests", "checks", "solution",
                 "workspace", "helpers"}
PINNED_PACKAGES = {"redis"}
COPYLEFT_MARKERS = ("GPL", "AGPL", "LGPL", "MPL", "SSPL")
DEPENDENCY_FILES = ("requirements.lock", "requirements.txt", "pyproject.toml")


def collect_imports() -> set[str]:
    """Return top level module names imported anywhere in the package."""
    names: set[str] = set()
    for path in sorted(ROOT.rglob("*.py")):
        if any(part in (".git", "__pycache__") for part in path.parts):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    names.add(alias.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                names.add(node.module.split(".")[0])
    return names


def scan() -> tuple[dict[str, object], list[str]]:
    """Build the SPDX inventory and list hygiene problems."""
    imports = collect_imports()
    stdlib = set(sys.stdlib_module_names)
    problems: list[str] = []
    for name in sorted(imports):
        if name not in stdlib and name not in LOCAL_MODULES and name not in PINNED_PACKAGES:
            problems.append(f"non standard library import: {name}")
    for rel in DEPENDENCY_FILES:
        candidate = ROOT / rel
        if candidate.is_file():
            text = candidate.read_text(encoding="utf-8", errors="ignore").upper()
            for marker in COPYLEFT_MARKERS:
                if marker in text:
                    problems.append(f"copyleft marker {marker} in {rel}")
    inventory: dict[str, object] = {
        "components": [
            {
                "name": "python base image",
                "version": "3.12.7-slim-bookworm",
                "spdx": "PSF-2.0",
            },
            {
                "name": "python standard library",
                "version": "3.12.7",
                "spdx": "PSF-2.0",
            },
            {
                "name": "redis driver",
                "version": "5.2.1",
                "spdx": "MIT",
            },
            {
                "name": "redis image",
                "version": "7.2.4-alpine",
                "spdx": "BSD-3-Clause",
            },
            {
                "name": "message-broker-sandbox-app",
                "version": "3.0.0",
                "spdx": "MIT",
            },
        ],
        "third_party_packages": ["redis==5.2.1"],
        "copyleft_dependencies": [],
        "package_imports": sorted(imports),
        "problems": problems,
    }
    return inventory, problems


def main(argv: list[str]) -> int:
    """Print the inventory summary, optionally writing the JSON file."""
    inventory, problems = scan()
    if "--write" in argv:
        target = ROOT / "checks" / "spdx_inventory.json"
        target.write_text(json.dumps(inventory, indent=2) + "\n", encoding="utf-8")
    print(
        "spdx_components={} third_party={} copyleft={} problems={}".format(
            len(inventory["components"]),  # type: ignore[arg-type]
            len(inventory["third_party_packages"]),  # type: ignore[arg-type]
            len(inventory["copyleft_dependencies"]),  # type: ignore[arg-type]
            len(problems),
        )
    )
    for problem in problems:
        print(problem)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
