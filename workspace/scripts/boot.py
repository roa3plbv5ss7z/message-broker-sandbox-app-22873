"""Supervisor that restarts the broker when mounted source changes.

The Compose api service bind mounts the workspace read only. When a
patch lands in that mount, the watcher restarts the child process so
the running service picks up the new code without an image rebuild.
"""

from __future__ import annotations

import os
import signal
import pathlib
import subprocess
import sys
import time

WORKSPACE = pathlib.Path(__file__).resolve().parent.parent


def source_stamp() -> float:
    """Return the newest modification time across broker sources."""
    newest = 0.0
    for path in WORKSPACE.rglob("*.py"):
        try:
            newest = max(newest, path.stat().st_mtime)
        except OSError:
            continue
    return newest


def main() -> int:
    """Run the server child, restarting it when sources change."""
    stamp = source_stamp()
    stopping = {"flag": False}

    def _stop(signum: int, frame: object) -> None:
        stopping["flag"] = True

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    child = subprocess.Popen([sys.executable, "-B", str(WORKSPACE / "server.py")],
                             env=dict(os.environ))
    print("boot supervisor watching workspace sources", flush=True)
    try:
        while True:
            if stopping["flag"]:
                child.terminate()
                return 0
            if child.poll() is not None:
                return int(child.returncode or 0)
            current = source_stamp()
            if current != stamp:
                stamp = current
                child.terminate()
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    child.kill()
                child = subprocess.Popen(
                    [sys.executable, "-B", str(WORKSPACE / "server.py")],
                    env=dict(os.environ))
                print("boot supervisor restarted broker after source change",
                      flush=True)
            time.sleep(0.5)
    except KeyboardInterrupt:
        child.terminate()
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
