#!/usr/bin/env bash
# Rebuild the site's 3D previews from the CAD sources. Needs Docker and uv. With --check, only compare.
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
repo=$(cd "$here/../../.." && pwd)
public=$repo/doc/public/r02
mkdir -p "$repo/.circuit-cache"
work=$(mktemp -d "$repo/.circuit-cache/viewer.XXXXXX")
trap 'rm -rf -- "$work"' EXIT
cp -r "$here/../ring/kicad" "$work/kicad"
cd "$work/kicad"
# No --variant: the default population is L12, which holds every part of L6.
"$repo/circuit/toolchain/kicad.sh" kicad-cli pcb export glb --no-dnp --subst-models --include-pads --include-tracks --include-zones \
  --include-silkscreen --include-soldermask -f -o ../raw.glb kohaku-ring.kicad_pcb </dev/null >"$work/kicad.log" || { cat "$work/kicad.log"; exit 1; }
"$repo/circuit/toolchain/cad-python.sh" -B "$here/ring_view.py" "$work/raw.glb" "$work/ring.glb"
"$repo/circuit/toolchain/cad-python.sh" -B "$here/assembly_view.py" "$work"
files=(ring.glb lamp.glb light-path.glb)
if [[ ${1:-} == --check ]]; then
  for file in "${files[@]}"; do cmp "$work/$file" "$public/$file"; done
  echo "The 3D previews match the CAD sources"
else
  mkdir -p "$public"
  for file in "${files[@]}"; do cp "$work/$file" "$public/$file"; done
fi
