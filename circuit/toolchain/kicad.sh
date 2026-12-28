#!/usr/bin/env bash
# Run a command inside the pinned official KiCad image, offline, with the repository mounted.
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
repo=$(cd "$here/../.." && pwd)
image=${KICAD_IMAGE:-$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["kicad"]["image"])' "$here/toolchain.json")}
work=$(pwd)
if [[ "$work" != "$repo" && "$work" != "$repo"/* ]]; then
  echo "kicad.sh: run this from inside $repo; nothing else is mounted" >&2
  exit 2
fi
# The image has no library tables for a fresh HOME; without them ERC/DRC warn about every standard part.
setup='d=$HOME/.config/kicad/$(kicad-cli version | cut -d. -f1).0; mkdir -p "$d"; cp /usr/share/kicad/template/*-lib-table "$d"/; exec "$@"'
exec docker run --rm --init --interactive --network none --user "$(id -u):$(id -g)" \
  -e HOME=/tmp -v "$repo:$repo" -w "$work" "$image" bash -c "$setup" kicad "$@"
