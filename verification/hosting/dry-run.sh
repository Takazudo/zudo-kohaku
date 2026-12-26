#!/usr/bin/env bash
set -euo pipefail
# Use a fresh directory so cf cannot pick up workspace dotenv files or stale output.
stage=$(mktemp -d)
cp cloudflare.config.ts "$stage/"
python3 verification/hosting/inspect_site.py "$@"
(
  cd "$stage"
  env -i PATH="$PATH" HOME="$stage" CI=true CLOUDFLARE_SEND_METRICS=false \
    "$OLDPWD/verification/hosting/node_modules/.bin/cf" deploy "$OLDPWD/doc/dist" --dry-run --no-provision
)
python3 verification/hosting/inspect_site.py "$@" --output "$stage/.cloudflare/output"
if [[ -n ${GITHUB_OUTPUT:-} ]]; then echo "stage=$stage" >> "$GITHUB_OUTPUT"; fi
