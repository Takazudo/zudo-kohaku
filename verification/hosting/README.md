# Kohaku hosting

Run the project checks and build first. From the repository root use Node 26.15.0,
Python 3.12 and jq.

```sh
npm ci --prefix verification/hosting --ignore-scripts --no-audit --no-fund
python3 -B verification/hosting/test_guards.py
bash verification/hosting/dry-run.sh
python3 verification/hosting/inspect_site.py --production
```

The last command must fail on the scaffold. It requires the seven exact public
R01 assets, reviewed paths and published component evidence. After integrating
the documentation and evidence, run it again and verify the populated browser
matrix. For the CI browser smoke, serve doc/dist on 127.0.0.1 port 3131 and run
`node verification/hosting/browser.mjs` after installing Chromium with the local
playwright-core CLI. Set CHROMIUM to use a local executable.

## Production handoff

Only the owner bootstraps the assets-only Worker and attaches kohaku.zudolab.dev.
No domain provisioning, force flag or credentials are required for validation.
Keep CLOUDFLARE_DEPLOY_ENABLED unset or false until integrated acceptance.
The owner must independently review the current single-version deployment,
set CLOUDFLARE_DEPLOYMENT_ID to its ID, and provide CLOUDFLARE_ACCOUNT_ID and
CLOUDFLARE_API_TOKEN as production environment secrets. Rotate the expected ID
after each approved rollout. A missing or changed deployment, extra domain,
binding, traffic split, active preview or workers.dev URL blocks publication.
A CLI conflict requires owner review. Never bypass it by forcing replacement.

Only a push to main with the repository gate set to true can publish. Re-run
all jobs together to produce a matching run-attempt artifact. Production uses
the verified tar digest, inspects fresh Build Output, checks main immediately
before the prebuilt upload, and compares HTTPS responses to the artifact.
GitHub ref checks and Cloudflare writes are separate operations. A push during
upload cannot be excluded by the workflow lock. Check both systems before
approving a subsequent release or recovery.
