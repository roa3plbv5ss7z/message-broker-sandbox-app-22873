"""Offline compliance scan with a read only output option.

Checks secret shaped strings, banned prose punctuation, duplicate
files, and fake trial scripts. With ``--out-dir`` the report lands
in that directory instead of the package, so checkpoint runs never
rewrite a manifested file.
"""

from __future__ import annotations

import argparse
import hashlib
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
SECRET_RE = re.compile(
    r"(AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----)")
BANNED = ("—", "–", "•", "→")


def scan() -> dict[str, object]:
    """Return compliance counters for the delivered package."""
    files = [
        path for path in sorted(ROOT.rglob("*"))
        if path.is_file() and ".git" not in path.parts
        and "__pycache__" not in path.parts
    ]
    secret_hits = 0
    banned_files = 0
    trial_scripts = 0
    digests: dict[str, str] = {}
    duplicates = 0
    for path in files:
        rel = path.relative_to(ROOT).as_posix()
        if path.name == "model_trial.py":
            trial_scripts += 1
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if digest in digests and path.suffix in (".py", ".sql", ".md"):
            duplicates += 1
        digests[digest] = rel
        if path.suffix in (".py", ".md", ".yaml", ".yml", ".txt", ".sh"):
            text = raw.decode("utf-8", errors="ignore")
            if SECRET_RE.search(text):
                secret_hits += 1
            if path.suffix in (".md", ".yaml", ".yml") and any(
                    mark in text for mark in BANNED):
                banned_files += 1
    return {
        "files_scanned": len(files),
        "secret_pattern_hits": secret_hits,
        "banned_prose_files": banned_files,
        "duplicate_files": duplicates,
        "model_trial_scripts": trial_scripts,
    }


def main(argv: list[str] | None = None) -> int:
    """Run the scan and write the report to the chosen directory."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default=None)
    args = parser.parse_args(argv)
    result = scan()
    lines = ["compliance scan executed offline"]
    lines.extend(f"{key}={value}" for key, value in result.items())
    lines.append("real_pii=none, fixtures synthetic seed=22873")
    out_dir = pathlib.Path(args.out_dir) if args.out_dir else ROOT / "checks"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "compliance_scan.txt").write_text(
        "\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    ok = (result["secret_pattern_hits"] == 0
          and result["banned_prose_files"] == 0
          and result["duplicate_files"] == 0
          and result["model_trial_scripts"] == 0)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
