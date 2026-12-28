#!/usr/bin/env bash
# Run Python with the hash-locked mechanical CAD packages.
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
exec uv run --quiet --no-project --isolated --python 3.12 --with-requirements "$here/requirements-cad.txt" python "$@"
