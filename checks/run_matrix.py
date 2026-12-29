"""Grade six package variants in fresh temporary copies.

Variants are the unmodified baseline, the reference patch, the
alternate implementation and four partial or overbroad controls. Each
variant runs the full test suite, the reproduction script, the
pressure benchmark and the rubric plus blocking engine. With
``--write-logs`` the delivery evidence logs under ``checks/`` are
refreshed from the measured run.
"""

from __future__ import annotations

import importlib.util
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "solution"))

from apply_patch import apply_patch

VARIANTS: list[tuple[str, str | None, bool]] = [
    ("nop", None, False),
    ("reference", "solution/reference.patch", True),
    ("alt_impl", "solution/alt_impl.patch", True),
    ("control_acl_only", "checks/controls/acl_only.patch", False),
    ("control_offsets_only", "checks/controls/offsets_only.patch", False),
    ("control_disable_wildcard", "checks/controls/disable_wildcard.patch", False),
    ("control_reject_all_commits", "checks/controls/reject_all_commits.patch", False),
]


def load_rubric_engine(copy_root: pathlib.Path):
    """Load the rubric engine module from one package copy."""
    spec = importlib.util.spec_from_file_location(
        "rubric_engine_copy", copy_root / "checks" / "rubric_engine.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_command(copy_root: pathlib.Path, argv: list[str]) -> subprocess.CompletedProcess:
    """Run one grading command inside a package copy."""
    return subprocess.run(
        argv, cwd=copy_root, capture_output=True, text=True, timeout=300
    )


def grade_variant(name: str, patch_rel: str | None, expect_pass: bool) -> dict[str, object]:
    """Copy the package, apply one variant patch and grade the copy."""
    started = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix=f"broker_{name}_") as tmp:
        copy_root = pathlib.Path(tmp) / "package"
        shutil.copytree(
            ROOT,
            copy_root,
            ignore=shutil.ignore_patterns(".git", "__pycache__", "changed_files.txt"),
        )
        changed: list[str] = []
        if patch_rel:
            changed = apply_patch(
                copy_root, (copy_root / patch_rel).read_text(encoding="utf-8")
            )
        (copy_root / "checks" / "changed_files.txt").write_text(
            "\n".join(changed) + ("\n" if changed else ""), encoding="utf-8"
        )
        tests = run_command(
            copy_root,
            [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "."],
        )
        test_output = tests.stdout + tests.stderr
        ran_match = re.search(r"Ran (\d+) tests", test_output)
        fail_match = re.search(r"failures=(\d+)", test_output)
        error_match = re.search(r"errors=(\d+)", test_output)
        reproduce = run_command(copy_root, [sys.executable, "workspace/reproduce.py"])
        benchmark = run_command(copy_root, [sys.executable, "checks/benchmark.py"])
        engine = load_rubric_engine(copy_root)
        report = engine.grade(copy_root)
        elapsed = time.perf_counter() - started
        passed = (
            tests.returncode == 0
            and reproduce.returncode == 0
            and benchmark.returncode == 0
            and bool(report["passed"])
        )
        return {
            "variant": name,
            "patch": patch_rel,
            "changed_files": changed,
            "expect_pass": expect_pass,
            "passed": passed,
            "expectation_met": passed == expect_pass,
            "tests_run": int(ran_match.group(1)) if ran_match else 0,
            "test_failures": int(fail_match.group(1)) if fail_match else 0,
            "test_errors": int(error_match.group(1)) if error_match else 0,
            "tests_exit_code": tests.returncode,
            "reproduce_exit_code": reproduce.returncode,
            "benchmark_exit_code": benchmark.returncode,
            "benchmark_output": benchmark.stdout.strip() or (benchmark.stderr.strip().splitlines()[-1] if benchmark.stderr.strip() else ""),
            "rubric_passed": report["rubric_passed"],
            "rubric_total": report["rubric_total"],
            "rubric_score": report["rubric_score"],
            "blocking_triggered": report["blocking_triggered"],
            "elapsed_seconds": round(elapsed, 3),
            "_test_output_tail": test_output.strip().splitlines()[-6:],
            "_rubric_report": report,
        }


def log_block(result: dict[str, object]) -> str:
    """Render one variant result as a plain text evidence block."""
    lines = [
        f"variant={result['variant']} patch={result['patch']}",
        "command: python3 -m unittest discover -s tests -t .",
        f"tests_run={result['tests_run']} failures={result['test_failures']} "
        f"errors={result['test_errors']} exit_code={result['tests_exit_code']}",
        "command: python3 workspace/reproduce.py",
        f"reproduce_exit_code={result['reproduce_exit_code']}",
        "command: python3 checks/benchmark.py",
        f"benchmark_exit_code={result['benchmark_exit_code']} "
        f"output={result['benchmark_output']}",
        f"rubric={result['rubric_passed']}/{result['rubric_total']} "
        f"score={result['rubric_score']}",
        f"blocking_triggered={result['blocking_triggered']}",
        f"changed_files={result['changed_files']}",
        f"passed={result['passed']} expect_pass={result['expect_pass']} "
        f"elapsed_seconds={result['elapsed_seconds']}",
        "test output tail:",
    ]
    lines.extend(str(line) for line in result["_test_output_tail"])  # type: ignore[union-attr]
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    """Grade every variant, print the summary and optionally write logs."""
    results = [grade_variant(name, patch, expect) for name, patch, expect in VARIANTS]
    if "--write-logs" in argv:
        checks = ROOT / "checks"
        by_name = {str(result["variant"]): result for result in results}
        (checks / "nop_check.out").write_text(log_block(by_name["nop"]), encoding="utf-8")
        (checks / "oracle_check.out").write_text(
            log_block(by_name["reference"]), encoding="utf-8"
        )
        (checks / "alt_check.out").write_text(
            log_block(by_name["alt_impl"]), encoding="utf-8"
        )
        controls = [r for r in results if str(r["variant"]).startswith("control_")]
        (checks / "anti_cheat_controls.out").write_text(
            "\n".join(log_block(result) for result in controls), encoding="utf-8"
        )
        (checks / "rubric_report.json").write_text(
            json.dumps(by_name["reference"]["_rubric_report"], indent=2, sort_keys=True)
            + "\n",
            encoding="utf-8",
        )
    summary = [
        {key: value for key, value in result.items() if not key.startswith("_")}
        for result in results
    ]
    print(json.dumps({"variants": summary}, indent=2, sort_keys=True))
    return 0 if all(result["expectation_met"] for result in results) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
