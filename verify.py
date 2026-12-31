"""Top level offline verification for the broker patching package.

Grades the baseline, both solutions and four controls in temporary
copies, then checks seed integrity, SPDX hygiene, code style, the
source depth, compliance scan and the checksum manifest. Prints one JSON summary and
exits zero only when every expectation holds. Nothing in the package
is rewritten, so the delivered logs and manifest stay valid.
"""

from __future__ import annotations

import hashlib
import json
import pathlib
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent

REQUIRED_FILES = [
    "instruction.md",
    "task.yaml",
    "rubric.yaml",
    "blocking_criteria.yaml",
    "Dockerfile",
    "docker-compose.yml",
    "LICENSE",
    "NOTICE_AND_PROVENANCE.md",
    "workspace/broker/acl.py",
    "workspace/broker/offsets.py",
    "workspace/broker/broker.py",
    "workspace/reproduce.py",
    "workspace/seed/topics.json",
    "workspace/seed/messages.jsonl",
    "solution/solve.sh",
    "solution/reference.patch",
    "solution/alt_impl.patch",
    "tests/test_acl.py",
    "tests/test_offsets.py",
    "tests/test_regression.py",
    "checks/verify.sh",
    "checks/nop_check.out",
    "checks/oracle_check.out",
    "checks/alt_check.out",
    "checks/anti_cheat_controls.out",
    "checks/rubric_report.json",
    "checks/spdx_inventory.json",
    "checks/source_stats.txt",
    "checks/compliance_scan.txt",
    "tests/test_live_integration.py",
    "requirements.lock",
    "checks/checksums.sha256",
]


def run(argv: list[str]) -> subprocess.CompletedProcess:
    """Run one verification subprocess from the package root."""
    return subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, timeout=600)


def seed_regeneration_matches() -> bool:
    """Regenerate the seed in a temp dir and compare bytes."""
    with tempfile.TemporaryDirectory(prefix="broker_seed_") as tmp:
        seed_dir = pathlib.Path(tmp)
        source = ROOT / "workspace" / "seed" / "generate_seed.py"
        (seed_dir / "generate_seed.py").write_bytes(source.read_bytes())
        proc = subprocess.run(
            [sys.executable, str(seed_dir / "generate_seed.py")],
            capture_output=True,
            text=True,
            timeout=60,
        )
        if proc.returncode != 0:
            return False
        for name in ("topics.json", "messages.jsonl"):
            regenerated = (seed_dir / name).read_bytes()
            delivered = (ROOT / "workspace" / "seed" / name).read_bytes()
            if regenerated != delivered:
                return False
    return True


def manifest_matches() -> tuple[bool, int]:
    """Verify every checksum manifest entry against the delivered files."""
    manifest = ROOT / "checks" / "checksums.sha256"
    if not manifest.is_file():
        return False, 0
    entries = 0
    for line in manifest.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        digest, _, rel = line.partition("  ")
        target = ROOT / rel.strip()
        if not target.is_file():
            return False, entries
        if hashlib.sha256(target.read_bytes()).hexdigest() != digest.strip():
            return False, entries
        entries += 1
    return entries > 0, entries


def main(argv: list[str]) -> int:
    """Run the offline verification suite and print the JSON summary."""
    if argv and argv[0] != "offline":
        print(json.dumps({"ok": False, "error": "usage: verify.py offline"}))
        return 2
    missing = [rel for rel in REQUIRED_FILES if not (ROOT / rel).is_file()]
    matrix = run([sys.executable, "-B", "checks/run_matrix.py"])
    try:
        variants = json.loads(matrix.stdout)["variants"]
    except (ValueError, KeyError):
        variants = []
    spdx = run([sys.executable, "-B", "checks/spdx_scan.py"])
    source = run([sys.executable, "-B", "checks/source_stats.py"])
    compliance = run([sys.executable, "-B", "checks/compliance_scan.py",
                      "--out-dir", "/tmp"])
    style = run([sys.executable, "-B", "checks/style_scan.py"])
    manifest_ok, manifest_entries = manifest_matches()
    summary = {
        "ok": False,
        "missing_files": missing,
        "matrix_exit_code": matrix.returncode,
        "variants": [
            {
                "variant": item["variant"],
                "passed": item["passed"],
                "tests_run": item["tests_run"],
                "test_failures": item["test_failures"],
                "test_errors": item["test_errors"],
                "rubric": f"{item['rubric_passed']}/{item['rubric_total']}",
                "rubric_score": item["rubric_score"],
                "blocking_triggered": item["blocking_triggered"],
                "elapsed_seconds": item["elapsed_seconds"],
            }
            for item in variants
        ],
        "spdx_exit_code": spdx.returncode,
        "style_exit_code": style.returncode,
        "source_exit_code": source.returncode,
        "compliance_exit_code": compliance.returncode,
        "seed_regeneration_matches": seed_regeneration_matches(),
        "manifest_ok": manifest_ok,
        "manifest_entries": manifest_entries,
    }
    summary["ok"] = (
        not missing
        and matrix.returncode == 0
        and spdx.returncode == 0
        and style.returncode == 0
        and source.returncode == 0
        and compliance.returncode == 0
        and bool(summary["seed_regeneration_matches"])
        and manifest_ok
    )
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
