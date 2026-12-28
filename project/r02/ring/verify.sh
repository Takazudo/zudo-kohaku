#!/usr/bin/env bash
# Offline and native checks of the lighting ring. Needs Docker.
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
repo=$(cd "$here/../../.." && pwd)
mkdir -p "$repo/.circuit-cache"
out=$(mktemp -d "$repo/.circuit-cache/ring.XXXXXX")
trap 'rm -rf -- "$out"' EXIT
python3 -B "$here/check_ring.py"
"$repo/circuit/toolchain/kicad.sh" python3 -B "$here/verify_ring.py" "$out"
