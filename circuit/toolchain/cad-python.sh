#!/usr/bin/env bash
# Run Python with the hash-locked mechanical CAD packages, from a venv cached per lock file.
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
lock=$here/requirements-cad.txt
cache=$(cd "$here/../.." && pwd)/.circuit-cache/cad-venv
venv=$cache/$(sha256sum "$lock" | cut -c1-16)
mkdir -p "$cache"
(
  flock 9
  if [[ ! -e "$venv/.ready" ]] || ! "$venv/bin/python" -c '' 2>/dev/null; then
    uv venv --quiet --clear --python 3.12 "$venv" >&2
    # `uv run --with-requirements` ignores the hashes, so install explicitly.
    uv pip install --quiet --python "$venv" --require-hashes --only-binary :all: -r "$lock" >&2
    touch "$venv/.ready"
  fi
) 9>"$cache/.lock"
unset PYTHONPATH PYTHONHOME
exec "$venv/bin/python" "$@"
