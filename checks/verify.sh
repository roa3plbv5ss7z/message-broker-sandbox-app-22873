#!/bin/sh
# Offline verification entrypoint. Grades the baseline, both solutions
# and the four controls in temporary copies, then checks seed, SPDX,
# style and checksum integrity. Pure standard library Python only.
set -eu
cd "$(dirname "$0")/.."
python3 verify.py "${1:-offline}"
