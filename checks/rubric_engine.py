"""Executable rubric and blocking criteria engine for this package.

Reads ``rubric.yaml`` and ``blocking_criteria.yaml`` with a small
standard library parser for the subset used here, then executes every
check in the package root. Command checks run through the shell, path
checks require a non empty file, and scope checks compare the changed
file list recorded by the grading harness against the allowed and
denied path sets. The weighted rubric score and any triggered
blocking criteria are printed as one JSON report.
"""

from __future__ import annotations

import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent


def parse_entries(text: str, section: str) -> list[dict[str, object]]:
    """Parse the list of mappings under one top level YAML section."""
    entries: list[dict[str, object]] = []
    current: dict[str, object] | None = None
    in_section = False
    for raw in text.splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        if not raw.startswith(" "):
            in_section = raw.split(":", 1)[0].strip() == section
            continue
        if not in_section:
            continue
        stripped = raw.strip()
        if stripped.startswith("- "):
            current = {}
            entries.append(current)
            stripped = stripped[2:].strip()
            if not stripped:
                continue
        if current is None or ":" not in stripped:
            continue
        key, _, value = stripped.partition(":")
        value = value.strip()
        if value.startswith('"') and value.endswith('"'):
            parsed: object = json.loads(value)
        elif value.startswith("[") and value.endswith("]"):
            inner = value[1:-1].strip()
            parsed = [item.strip() for item in inner.split(",") if item.strip()]
        else:
            try:
                parsed = float(value) if "." in value else int(value)
            except ValueError:
                parsed = value
        current[key.strip()] = parsed
    return entries


def changed_files(root: pathlib.Path) -> list[str] | None:
    """Return the harness recorded changed files, when present."""
    marker = root / "checks" / "changed_files.txt"
    if not marker.is_file():
        return None
    return [line.strip() for line in marker.read_text(encoding="utf-8").splitlines() if line.strip()]


def run_check(root: pathlib.Path, entry: dict[str, object]) -> dict[str, object]:
    """Execute one rubric or blocking entry and report its outcome."""
    result: dict[str, object] = {
        "id": entry.get("id"),
        "category": entry.get("category", "blocking"),
        "weight": entry.get("weight", 1),
    }
    changed = changed_files(root)
    if entry.get("command"):
        proc = subprocess.run(
            str(entry["command"]),
            shell=True,
            cwd=root,
            capture_output=True,
            text=True,
            timeout=180,
        )
        result["passed"] = proc.returncode == 0
        result["exit_code"] = proc.returncode
        result["evidence"] = (proc.stdout + proc.stderr).strip().splitlines()[-3:]
    elif entry.get("path"):
        target = root / str(entry["path"])
        result["passed"] = target.is_file() and target.stat().st_size > 0
        result["evidence"] = [str(entry["path"])]
    elif entry.get("allowed_paths"):
        allowed = set(entry["allowed_paths"])  # type: ignore[arg-type]
        if changed is None:
            result["passed"] = all((root / rel).is_file() for rel in allowed)
        else:
            result["passed"] = bool(changed) and set(changed) <= allowed
        result["evidence"] = changed or sorted(allowed)
    elif entry.get("denied_paths"):
        denied = set(entry["denied_paths"])  # type: ignore[arg-type]
        if changed is None:
            result["passed"] = True
        else:
            result["passed"] = not (set(changed) & denied)
        result["evidence"] = changed or []
    else:
        result["passed"] = False
        result["evidence"] = ["entry has no executable target"]
    return result


def grade(root: pathlib.Path) -> dict[str, object]:
    """Grade one package copy against the rubric and blocking criteria."""
    rubric_text = (root / "rubric.yaml").read_text(encoding="utf-8")
    blocking_text = (root / "blocking_criteria.yaml").read_text(encoding="utf-8")
    checks = [run_check(root, entry) for entry in parse_entries(rubric_text, "checks")]
    blocking = [
        run_check(root, entry) for entry in parse_entries(blocking_text, "criteria")
    ]
    total_weight = sum(float(check["weight"]) for check in checks)
    earned = sum(float(check["weight"]) for check in checks if check["passed"])
    score = round(earned / total_weight, 4) if total_weight else 0.0
    triggered = [str(item["id"]) for item in blocking if not item["passed"]]
    return {
        "rubric_checks": checks,
        "rubric_passed": sum(1 for check in checks if check["passed"]),
        "rubric_total": len(checks),
        "rubric_score": score,
        "blocking_checks": blocking,
        "blocking_triggered": triggered,
        "passed": score >= 0.7 and not triggered,
    }


def main(argv: list[str]) -> int:
    """Grade the package root, or the directory named on the command line."""
    root = pathlib.Path(argv[0]).resolve() if argv else ROOT
    report = grade(root)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
