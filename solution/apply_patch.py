"""Apply a unified diff using only the Python standard library.

The slim offline container carries no external diff tooling, so the
reference and alternate patches are applied by this small applier. It
verifies every context and removal line before writing, and refuses to
touch any path outside the package root.
"""

from __future__ import annotations

import pathlib
import re
import sys

HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def _target_path(root: pathlib.Path, header: str) -> pathlib.Path:
    """Resolve one diff header path inside the package root."""
    raw = header[4:].strip().split("\t")[0]
    if raw.startswith("b/"):
        raw = raw[2:]
    target = (root / raw).resolve()
    if root.resolve() not in target.parents:
        raise ValueError(f"patch path escapes package root: {raw}")
    return target


def apply_patch(root: pathlib.Path, patch_text: str) -> list[str]:
    """Apply ``patch_text`` under ``root`` and return changed relative paths."""
    lines = patch_text.splitlines(keepends=True)
    changed: list[str] = []
    index = 0
    while index < len(lines):
        if not lines[index].startswith("--- "):
            index += 1
            continue
        if index + 1 >= len(lines) or not lines[index + 1].startswith("+++ "):
            raise ValueError("malformed patch header")
        target = _target_path(root, lines[index + 1])
        original = target.read_text(encoding="utf-8").splitlines(keepends=True)
        result: list[str] = []
        cursor = 0
        index += 2
        while index < len(lines) and lines[index].startswith("@@ "):
            match = HUNK_RE.match(lines[index])
            if match is None:
                raise ValueError(f"malformed hunk header: {lines[index]!r}")
            start = int(match.group(1)) - 1
            old_remaining = int(match.group(2) or 1)
            new_remaining = int(match.group(4) or 1)
            if start < cursor:
                raise ValueError("overlapping hunks")
            result.extend(original[cursor:start])
            cursor = start
            index += 1
            while old_remaining > 0 or new_remaining > 0:
                if index >= len(lines):
                    raise ValueError("truncated hunk")
                line = lines[index]
                marker, body = line[0], line[1:]
                if marker == "\\":
                    index += 1
                    continue
                if marker in (" ", "-"):
                    if cursor >= len(original) or original[cursor] != body:
                        raise ValueError(
                            f"context mismatch in {target} near line {cursor + 1}"
                        )
                    cursor += 1
                    old_remaining -= 1
                if marker in (" ", "+"):
                    result.append(body)
                    new_remaining -= 1
                if marker not in (" ", "+", "-"):
                    raise ValueError(f"malformed hunk line: {line!r}")
                index += 1
        result.extend(original[cursor:])
        target.write_text("".join(result), encoding="utf-8")
        changed.append(target.relative_to(root.resolve()).as_posix())
    if not changed:
        raise ValueError("patch contained no file changes")
    return changed


def main(argv: list[str]) -> int:
    """Apply the patch file named on the command line."""
    root = pathlib.Path(__file__).resolve().parent.parent
    args = list(argv[1:])
    if args[:1] == ["--root"]:
        if len(args) != 3:
            print("usage: apply_patch.py [--root DIR] <patch-file>")
            return 2
        root = pathlib.Path(args[1]).resolve()
        args = args[2:]
    if len(args) != 1:
        print("usage: apply_patch.py [--root DIR] <patch-file>")
        return 2
    patch_file = pathlib.Path(args[0])
    if not patch_file.is_absolute():
        patch_file = root / patch_file
    changed = apply_patch(root, patch_file.read_text(encoding="utf-8"))
    for rel in changed:
        print(f"patched {rel}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
