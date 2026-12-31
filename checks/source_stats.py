"""Measure starting source depth and module reachability.

Counts Python modules under ``workspace/`` and walks the import
graph from the service and script entry points. A module that no
entry point reaches is reported as an orphan. Duplicate files and
the duplicate substantive line rate are measured on the same set.
"""

from __future__ import annotations

import ast
import hashlib
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORKSPACE = ROOT / "workspace"
ENTRIES = ["server.py", "reproduce.py", "run_demo.py",
           "scripts/boot.py", "scripts/healthcheck.py",
           "seed/generate_seed.py"]


def module_name(path: pathlib.Path) -> str:
    """Return the dotted module name for one workspace file."""
    rel = path.relative_to(WORKSPACE).with_suffix("")
    parts = [part for part in rel.parts if part != "__init__"]
    return ".".join(parts)


def imports_of(path: pathlib.Path) -> set[str]:
    """Return broker package modules imported by one file."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                names.add(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
            for alias in node.names:
                names.add(node.module + "." + alias.name)
    return names


def main() -> int:
    """Print source statistics as JSON and write the text summary."""
    files = sorted(
        path for path in WORKSPACE.rglob("*.py")
        if "__pycache__" not in path.parts)
    by_module = {module_name(path): path for path in files}
    reached: set[str] = set()
    queue = [module_name(WORKSPACE / entry) for entry in ENTRIES]
    while queue:
        name = queue.pop()
        if name in reached or name not in by_module:
            continue
        reached.add(name)
        parts = name.split(".")
        for cut in range(1, len(parts)):
            parent = ".".join(parts[:cut])
            if parent in by_module:
                queue.append(parent)
        for imported in imports_of(by_module[name]):
            parts = imported.split(".")
            for cut in range(len(parts), 0, -1):
                candidate = ".".join(parts[:cut])
                if candidate in by_module:
                    queue.append(candidate)
                    break
    orphans = sorted(set(by_module) - reached)
    digests: dict[str, str] = {}
    duplicates: list[str] = []
    line_counts: dict[str, int] = {}
    total_lines = 0
    for path in files:
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        rel = path.relative_to(ROOT).as_posix()
        if digest in digests:
            duplicates.append(rel)
        digests[digest] = rel
        for line in raw.decode("utf-8").splitlines():
            stripped = line.strip()
            if len(stripped) < 8 or set(stripped) <= set("()[]{}:,"):
                continue
            total_lines += 1
            line_counts[stripped] = line_counts.get(stripped, 0) + 1
    repeated = sum(count - 1 for count in line_counts.values() if count > 1)
    stats = {
        "src_files": len(files),
        "src_bytes": sum(path.stat().st_size for path in files),
        "entry_points": len(ENTRIES),
        "orphan_modules": len(orphans),
        "orphans": orphans,
        "duplicate_files": duplicates,
        "duplicate_line_rate": round(repeated / total_lines, 4) if total_lines else 0,
    }
    text = "\n".join(f"{key}={value}" for key, value in stats.items()) + "\n"
    (ROOT / "checks" / "source_stats.txt").write_text(text, encoding="utf-8")
    print(json.dumps(stats, indent=2, sort_keys=True))
    ok = (stats["src_files"] >= 10 and stats["src_bytes"] >= 45000
          and not orphans and not duplicates
          and stats["duplicate_line_rate"] <= 0.20)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
