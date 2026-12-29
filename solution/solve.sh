#!/bin/sh
# Apply the reference patch, or the alternate implementation when the
# first argument is "alt". Patch application is pure standard library
# Python, so this works inside the slim offline container.
set -eu
cd "$(dirname "$0")/.."
if [ "${1:-reference}" = "alt" ]; then
  python3 solution/apply_patch.py solution/alt_impl.patch
else
  python3 solution/apply_patch.py solution/reference.patch
fi
python3 workspace/reproduce.py
