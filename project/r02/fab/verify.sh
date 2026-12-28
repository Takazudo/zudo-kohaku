#!/usr/bin/env bash
# Rebuild every manufacturing file with the pinned tools and compare it with the committed copy. Needs Docker and uv.
# --write replaces the committed files, manifest.json and the ZIPs in .circuit-cache/r02-fab instead of comparing.
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
repo=$(cd "$here/../../.." && pwd)
cd "$repo"
mkdir -p .circuit-cache
tmp=$(mktemp -d ./.circuit-cache/fab.XXXXXX)
trap 'rm -rf -- "$tmp"' EXIT
circuit/toolchain/kicad.sh python3 -B "$here/build_fab.py" "$tmp/out"
circuit/toolchain/cad-python.sh -B "$here/drawing.py" "$tmp/out"
python3 -B "$here/lists.py" "$tmp/out"
if [[ "${1:-}" == --write ]]; then
  rm -rf ./project/r02/fab/out
  mv "$tmp/out" project/r02/fab/out
  python3 -B "$here/pack.py"
elif ! diff -rq "$tmp/out" project/r02/fab/out; then
  echo "FAIL the committed files differ from a rebuild; run pnpm cad:fab --write if the design change is intended" >&2
  exit 1
fi
python3 -B "$here/check_fab.py"
