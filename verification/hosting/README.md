# Kohaku hosting

Run the project checks and build first. From the repository root use Node 26.15.0,
Python 3.12 and jq.

```sh
npm ci --prefix verification/hosting --ignore-scripts --no-audit --no-fund
python3 -B verification/hosting/test_guards.py
bash verification/hosting/dry-run.sh
python3 verification/hosting/inspect_site.py --production
```

`models.sha256` pins the exact path and bytes of each published 3D model. No other
`.glb` file can ship. Update it only together with a reviewed rebuild of the models.

The last command must fail on the scaffold. It requires the seven exact public
R01 assets, reviewed paths and published component evidence. After integrating
the documentation and evidence, run it again and verify the populated browser
matrix. For the CI browser smoke, serve doc/dist on 127.0.0.1 port 3131 and run
`node verification/hosting/browser.mjs` after installing Chromium with the local
playwright-core CLI. Set CHROMIUM to use a local executable.

## K5 owner handoff

Keep `CLOUDFLARE_DEPLOY_ENABLED` unset or false during bootstrap. The workflow
intentionally rejects a missing deployment. Validation needs no provider access.

1. After integrated acceptance, obtain separate approval for initial Worker
   creation and for attaching the production hostname. Verify the actual account,
   active `zudolab.dev` zone and ownership. Confirm `zudo-kohaku` is unused and
   `kohaku.zudolab.dev` has no conflicting DNS records, routes or custom domains.
   Stop on any conflict, incomplete visibility or uncertain write outcome.
   Reconcile live state before considering a retry.
2. Use a create-only operation for the initial assets-only Worker with the
   approved main SHA and verified artifact. If creation cannot be guaranteed
   without replacing an existing Worker, stop. Never force a deployment.
   Keep workers.dev and previews disabled. Attach only the approved hostname.
3. Read back the deployment and verify its ID against the approved rollout
   receipt. Record the deployment ID and version ID separately. Require the
   expected single version at 100% traffic, zero bindings, workers.dev and its
   previews disabled, and exactly one production custom domain for this Worker
   with `enabled: true` and `previews_enabled: false`. Verify the public routes,
   downloads, slash redirect and HTTP 404 responses against the approved build
   with `python3 -B verification/hosting/smoke.py`.
4. Pin the verified **deployment ID** from `deployments[0].id` in
   `CLOUDFLARE_DEPLOYMENT_ID`. Never substitute `versions[0].version_id` or
   automatically trust the latest ID. Configure `CLOUDFLARE_ACCOUNT_ID` and
   `CLOUDFLARE_API_TOKEN` as production environment secrets. Enable the repository
   gate only with approval. After each rollout repeat step 3 before rotating
   the pin. On mismatch or failed smoke checks keep the gate disabled and
   investigate before changing the pin.

Only a push to main with the repository gate set to true can publish. Re-run
all jobs together to produce a matching run-attempt artifact. Production uses
the verified tar digest and inspects fresh Build Output. The job lock serializes
workflow deployments. The target checks, main ref read and upload are separate
operations. An external Worker change or main push can race the upload. Verify
both systems again before approving the rollout or any recovery.

## Public response checks

The smoke check compares every built file with its public response, including
the rendered 404 page on missing and excluded routes. It checks the status and
media type before accepting the body. HTML may contain one additional Insights
module immediately before the closing body tag. Only the shape of its site
token is checked. The module URL, integrity digest, attributes, configuration
and surrounding bytes must match exactly. A provider revision requires a new
review of the public markup and an updated synthetic fixture. Do not store the
live token or response bodies. The verifier never downloads the beacon script.

## Diagnose the four production reads

After review and integration, the owner can select **Kohaku read-only preflight**
in Actions and dispatch it on protected `main`. Keep deployment disabled during
investigation. The diagnostic ignores the deployment gate and accepts no inputs.
It uses the existing main-only production environment. It checks the current
main SHA before the credentialed step, performs four fixed GETs without following
redirects and evaluates the existing `remote.jq` policy. It cannot publish or
rotate the pin. Use `python3 -B verification/hosting/test_guards.py -v` for
offline tests with synthetic responses.

Each label reports its HTTP status and whether the API returned a successful
envelope. `000` means no HTTP status was received. A failed read does not stop
the other three reads. Any failed read fails the job. Four successful reads
still require a passing target policy, including the pinned deployment ID.
Investigate any mismatch privately. Do not print response bodies or credentials.

| Label | Fixed read under the account Workers API | Individual Workers Editor listed |
| --- | --- | --- |
| settings | [scripts/zudo-kohaku/settings](https://developers.cloudflare.com/api/workers/legacy/scripts/script-and-version-settings/methods/get/) | Yes |
| subdomain | [scripts/zudo-kohaku/subdomain](https://developers.cloudflare.com/api/workers/legacy/scripts/subdomain/methods/get/) | Yes |
| domains | [domains?service=zudo-kohaku](https://developers.cloudflare.com/api/workers/domains/methods/list/) | No |
| deployments | [scripts/zudo-kohaku/deployments](https://developers.cloudflare.com/api/workers/deployments/methods/list/) | Yes |

Wait for endpoint evidence before changing access. If only domains returns 403,
review whether a separately approved metadata-only read is acceptable. The
service filter limits results but does not narrow account-level authorization.
Keep writes scoped to this Worker. [Get Worker](https://developers.cloudflare.com/api/workers/methods/get/)
accepts the individual role and reports associated hostnames, but the documented
domain references omit production routing and preview flags. They cannot replace
the current domain policy. A [single domain lookup](https://developers.cloudflare.com/api/workers/domains/methods/get/)
also cannot establish that no other domain is attached.

### Rotation between releases

Before the next main push, the owner verifies the successful production run,
the deployed SHA and artifact, and a matching active deployment receipt with
one expected version at 100% traffic. Repeat the exposure and smoke checks
above. Use the existing GitHub owner session to update only the expected
deployment ID. Confirm the new pin with the read-only preflight. Stop on any
uncertainty. This manual step prevents unattended consecutive releases.
