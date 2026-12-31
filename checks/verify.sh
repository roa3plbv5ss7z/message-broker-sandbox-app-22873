#!/bin/sh
# Offline verification entrypoint. Grades the baseline, both solutions
# and the four controls in temporary copies, then checks seed, SPDX,
# style, source depth, compliance, and checksum integrity.
set -eu
export PYTHONDONTWRITEBYTECODE=1
cd "$(dirname "$0")/.."
python3 -B verify.py "${1:-offline}"
