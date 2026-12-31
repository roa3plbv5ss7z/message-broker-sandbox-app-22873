"""Shared import setup for the grading tests."""

from __future__ import annotations

import os
import pathlib
import sys

_here = pathlib.Path(__file__).resolve().parent
_candidates = [
    os.environ.get("APP_DIR"),
    "/app/workspace",
    str(_here.parent / "workspace"),
]
WORKSPACE = next(
    pathlib.Path(item) for item in _candidates
    if item and pathlib.Path(item).is_dir()
)
ROOT = WORKSPACE.parent
if str(WORKSPACE) not in sys.path:
    sys.path.insert(0, str(WORKSPACE))
