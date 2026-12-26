#!/usr/bin/env bash
set -euo pipefail
[[ $GITHUB_REPOSITORY == Takazudo/zudo-kohaku && $GITHUB_EVENT_NAME == push && $GITHUB_REF == refs/heads/main ]]
[[ $CLOUDFLARE_ACCOUNT_ID =~ ^[0-9a-f]{32}$ && -n $CLOUDFLARE_API_TOKEN && -n $EXPECTED_DEPLOYMENT ]]
[[ $(git rev-parse HEAD) == "$GITHUB_SHA" ]]
python3 verification/hosting/inspect_site.py --production --output "$STAGE/.cloudflare/output"

# Never create or take over a Worker. Bootstrap and domain attachment belong to the owner.
request() {
  curl --fail --silent --show-error --max-time 20 --header @- \
    "https://api.cloudflare.com/client/v4/accounts/$CLOUDFLARE_ACCOUNT_ID/workers/$1" \
    <<< "Authorization: Bearer $CLOUDFLARE_API_TOKEN"
}
{
  request scripts/zudo-kohaku/settings
  request scripts/zudo-kohaku/subdomain
  request 'domains?service=zudo-kohaku'
  request scripts/zudo-kohaku/deployments
} | jq -s '{settings:.[0], subdomain:.[1], domains:.[2], deployments:.[3]}' |
  jq -e --arg expected "$EXPECTED_DEPLOYMENT" -f verification/hosting/remote.jq

cd "$STAGE"
[[ $(gh api "repos/$GITHUB_REPOSITORY/git/ref/heads/main" --jq .object.sha) == "$GITHUB_SHA" ]]
unset GH_TOKEN
"$OLDPWD/verification/hosting/node_modules/.bin/cf" deploy --prebuilt --no-provision --message "$GITHUB_SHA"
