"""Container entry point for the broker HTTP service."""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from broker.http_api import serve

if __name__ == "__main__":
    serve()
