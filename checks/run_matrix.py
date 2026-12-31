"""Grade package variants in fresh temporary copies.

Variants are the unmodified baseline, the reference patch, the
alternate implementation, both solve script modes, and four partial
or overbroad controls derived from the reference variant. Each
variant runs the full test suite, the reproduction script, the
pressure benchmark, and the rubric plus blocking engine. With
``--write-logs`` the delivery evidence logs under ``checks/`` are
refreshed from the measured run.
"""

from __future__ import annotations

import importlib.util
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "solution"))

from apply_patch import apply_patch  # noqa: E402

VARIANTS: list[tuple[str, str, bool]] = [
    ("nop", "none", False),
    ("reference", "reference", True),
    ("alt_impl", "alt", True),
    ("solve_reference", "solve", True),
    ("solve_alt", "solve_alt", True),
    ("control_acl_only", "acl_only", False),
    ("control_offsets_only", "offsets_only", False),
    ("control_disable_wildcard", "disable_wildcard", False),
    ("control_reject_all_commits", "reject_all", False),
]


def load_rubric_engine(copy_root: pathlib.Path):
    """Load the rubric engine module from one package copy."""
    spec = importlib.util.spec_from_file_location(
        "rubric_engine_copy", copy_root / "checks" / "rubric_engine.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_command(copy_root: pathlib.Path,
                argv: list[str]) -> subprocess.CompletedProcess:
    """Run one grading command inside a package copy."""
    env = dict(os.environ)
    env.pop("REQUIRE_LIVE_INFRA", None)
    return subprocess.run(argv, cwd=copy_root, capture_output=True,
                          text=True, timeout=300, env=env)


def prepare(copy_root: pathlib.Path, mode: str) -> list[str]:
    """Apply one variant transformation and return changed paths."""
    if mode == "none":
        return []
    if mode in ("solve", "solve_alt"):
        env = dict(os.environ)
        env["ALT"] = "1" if mode == "solve_alt" else "0"
        proc = subprocess.run(
            ["sh", str(copy_root / "solution" / "solve.sh"), str(copy_root)],
            cwd=copy_root, capture_output=True, text=True, timeout=120, env=env)
        if proc.returncode != 0:
            raise RuntimeError(proc.stdout + proc.stderr)
        return ["workspace/broker/acl.py", "workspace/broker/offsets.py"]
    patch_name = "alt_impl.patch" if mode == "alt" else "reference.patch"
    changed = apply_patch(
        copy_root, (copy_root / "solution" / patch_name).read_text(
            encoding="utf-8"))
    if mode == "acl_only":
        shutil.copyfile(ROOT / "workspace/broker/offsets.py",
                        copy_root / "workspace/broker/offsets.py")
    elif mode == "offsets_only":
        shutil.copyfile(ROOT / "workspace/broker/acl.py",
                        copy_root / "workspace/broker/acl.py")
    elif mode == "disable_wildcard":
        target = copy_root / "workspace/broker/acl.py"
        text = target.read_text(encoding="utf-8")
        text = text.replace(
            "    wildcard = pattern_parts[-1] == \"*\"",
            "    wildcard = pattern_parts[-1] == \"*\"\n"
            "    if wildcard:\n        return False")
        target.write_text(text, encoding="utf-8")
    elif mode == "reject_all":
        target = copy_root / "workspace/broker/offsets.py"
        text = target.read_text(encoding="utf-8")
        text = text.replace(
            "        if tenant != record.tenant or not signature_ok:",
            "        if True or tenant != record.tenant or not signature_ok:")
        target.write_text(text, encoding="utf-8")
    return changed


def grade_variant(name: str, mode: str, expect_pass: bool) -> dict[str, object]:
    """Copy the package, apply one variant, and grade the copy."""
    started = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix=f"broker_{name}_") as tmp:
        copy_root = pathlib.Path(tmp) / "package"
        shutil.copytree(
            ROOT, copy_root,
            ignore=shutil.ignore_patterns(".git", "__pycache__",
                                          "changed_files.txt"))
        changed = prepare(copy_root, mode)
        (copy_root / "checks" / "changed_files.txt").write_text(
            "\n".join(changed) + ("\n" if changed else ""), encoding="utf-8")
        tests = run_command(
            copy_root,
            [sys.executable, "-B", "-m", "unittest", "discover",
             "-s", "tests", "-t", "."])
        test_output = tests.stdout + tests.stderr
        ran = re.search(r"Ran (\d+) tests", test_output)
        failures = re.search(r"failures=(\d+)", test_output)
        errors = re.search(r"errors=(\d+)", test_output)
        reproduce = run_command(
            copy_root, [sys.executable, "-B", "workspace/reproduce.py"])
        benchmark = run_command(
            copy_root, [sys.executable, "-B", "checks/benchmark.py"])
        engine = load_rubric_engine(copy_root)
        report = engine.grade(copy_root)
        elapsed = time.perf_counter() - started
        passed = (tests.returncode == 0 and reproduce.returncode == 0
                  and benchmark.returncode == 0 and bool(report["passed"]))
        return {
            "variant": name,
            "mode": mode,
            "changed_files": changed,
            "expect_pass": expect_pass,
            "passed": passed,
            "expectation_met": passed == expect_pass,
            "tests_run": int(ran.group(1)) if ran else 0,
            "test_failures": int(failures.group(1)) if failures else 0,
            "test_errors": int(errors.group(1)) if errors else 0,
            "tests_exit_code": tests.returncode,
            "reproduce_exit_code": reproduce.returncode,
            "benchmark_exit_code": benchmark.returncode,
            "benchmark_output": benchmark.stdout.strip(),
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
        f"variant={result['variant']} mode={result['mode']}",
        "command: python3 -B -m unittest discover -s tests -t .",
        f"tests_run={result['tests_run']} failures={result['test_failures']} "
        f"errors={result['test_errors']} exit_code={result['tests_exit_code']}",
        "command: python3 -B workspace/reproduce.py",
        f"reproduce_exit_code={result['reproduce_exit_code']}",
        "command: python3 -B checks/benchmark.py",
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
    """Grade every variant, print the summary, optionally write logs."""
    results = [grade_variant(name, mode, expect)
               for name, mode, expect in VARIANTS]
    if "--write-logs" in argv:
        checks = ROOT / "checks"
        by_name = {str(result["variant"]): result for result in results}
        (checks / "nop_check.out").write_text(
            log_block(by_name["nop"]), encoding="utf-8")
        (checks / "oracle_check.out").write_text(
            log_block(by_name["reference"]), encoding="utf-8")
        (checks / "alt_check.out").write_text(
            log_block(by_name["alt_impl"]), encoding="utf-8")
        controls = [r for r in results
                    if str(r["variant"]).startswith("control_")]
        (checks / "anti_cheat_controls.out").write_text(
            "\n".join(log_block(result) for result in controls),
            encoding="utf-8")
        (checks / "rubric_report.json").write_text(
            json.dumps(by_name["reference"]["_rubric_report"],
                       indent=2, sort_keys=True) + "\n",
            encoding="utf-8")
        summary_lines = [
            f"{r['variant']} expect_pass={r['expect_pass']} "
            f"passed={r['passed']} rubric={r['rubric_passed']}/"
            f"{r['rubric_total']} seconds={r['elapsed_seconds']}"
            for r in results
        ]
        (checks / "matrix_summary.txt").write_text(
            "\n".join(summary_lines) + "\n", encoding="utf-8")
    summary = [
        {key: value for key, value in result.items()
         if not key.startswith("_")}
        for result in results
    ]
    print(json.dumps({"variants": summary}, indent=2, sort_keys=True))
    return 0 if all(result["expectation_met"] for result in results) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
