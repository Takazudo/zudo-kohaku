#!/usr/bin/env bash
# Prove that the pinned KiCad and CadQuery work on this machine. Needs Docker and uv.
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
cache=$(cd "$here/../.." && pwd)/.circuit-cache
mkdir -p "$cache"
cd "$here"
out=$(mktemp -d "$cache/tool-smoke.XXXXXX")
trap 'rm -rf -- "$out"' EXIT
"$here/kicad.sh" python3 -B "$here/smoke/make_fixture.py" "$out"
"$here/kicad.sh" python3 -B "$here/smoke/kicad_smoke.py" "$out"
"$here/cad-python.sh" -B "$here/smoke/cad_smoke.py" "$out"
echo "Toolchain smoke passed. This proves the tools, not a Kohaku design."
