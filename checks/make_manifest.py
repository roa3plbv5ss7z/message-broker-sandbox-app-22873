"""Regenerate the single checksum manifest for this package.

Hashes every delivered file except the manifest itself and the local
version control directory, then writes ``checks/checksums.sha256`` in
the standard two space format that ``sha256sum -c`` verifies.
"""

from __future__ import annotations

import hashlib
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "checks" / "checksums.sha256"


def main() -> int:
    """Write the manifest and report how many files it lists."""
    entries: list[str] = []
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(ROOT).as_posix()
        if rel == "checks/checksums.sha256":
            continue
        if any(part in (".git", "__pycache__") for part in path.parts):
            continue
        if path.suffix == ".pyc" or rel == "checks/changed_files.txt":
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        entries.append(f"{digest}  {rel}")
    MANIFEST.write_text("\n".join(entries) + "\n", encoding="utf-8")
    print(f"manifest_entries={len(entries)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
