#!/bin/sh
# Apply the reference patch, or the alternate implementation when
# ALT=1 or the first argument is alt. An optional target directory
# argument names the package root inside the solve container.
set -eu
target=""
mode="reference"
for arg in "$@"; do
  case "$arg" in
    alt) mode="alt" ;;
    reference) mode="reference" ;;
    *) target="$arg" ;;
  esac
done
if [ "${ALT:-0}" = "1" ]; then
  mode="alt"
fi
script_dir=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
if [ -z "$target" ]; then
  target=$(dirname "$script_dir")
fi
if [ "$mode" = "alt" ]; then
  patch_file="$script_dir/alt_impl.patch"
else
  patch_file="$script_dir/reference.patch"
fi
python3 -B "$script_dir/apply_patch.py" --root "$target" "$patch_file"
