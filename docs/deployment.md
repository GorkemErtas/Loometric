# Portfolio demo and deployment preparation

The verified application stays local by default. No external service has been
published. Keep one API worker: scenarios/jobs/sessions are memory-only, so a
restart clears them and multiple workers would not share their registries.
Models remain experimental, synthetic and NO_ML_PROMOTION.

For the final single-service Linux container, use the
[Railway deployment runbook](railway-deployment.md). It supersedes this guide's
historical Windows-only portability limitation for the specifically verified
Linux runtime. The local API and optional Caddy setup below remain supported.

## Local production-build demo

Use the locked Python environment and artifact instructions in README. Never
train automatically during API startup or inference. Model bundles are ignored
and must be prepared independently with trusted receipts.

```powershell
# Terminal 1, repository root; token is generated per session and never saved in Git.
$env:LOOMETRIC_PUBLIC_ORIGIN = ""
$env:LOOMETRIC_API_PORT = "8000"
.\.venv\Scripts\python.exe -m loometric.final_candidate verify
$env:LOOMETRIC_API_TOKEN = & .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
$env:LOOMETRIC_API_TOKEN # Copy this session value into Configure API.
.\.venv\Scripts\python.exe -m loometric.api

# Terminal 2
cd frontend
npm ci --ignore-scripts
npm run build
npm run preview
```

Open http://127.0.0.1:5173, configure http://127.0.0.1:8000 and enter the session
token. Export a synthetic scenario to retain it across restarts. Do not export
credentials; the browser keeps them in memory and clears them with its session.

The existing verified Windows workspace already has its dependencies and all
three model bundles. A fresh checkout needs the README dependency setup and
trusted bundle restoration first; model binaries are intentionally absent from Git.
`verify` is read-only. Do not run `develop`, `evaluate`, `reproduce` or `publish`
to start the local demo.

For the primary-model example, open **AI Predictions**, expand **Optional mature
history**, leave the thirteen planned inputs at their defaults and enter
the following explicitly hypothetical historical summaries:

| History input | Example value |
| --- | ---: |
| Mature history count | 7 |
| Uncensored history count | 4 |
| Recent uncensored attainment mean | 0.85 |
| Recent uncensored attainment standard deviation | 0.10 |
| Latest mature report age (hours) | 16 |

Check **I am testing hypothetical synthetic pre-shift conditions**, then select
**Predict**. The verified example returns one History Boost output and archived
matched metrics for all five models. History Boost returns `0.834534223925279` with
`REVIEW_REQUIRED` because the manually entered history is not source-verified.
These are hypothetical predictions, not observed factory outcomes. Leaving
history missing or setting its age above 72 hours selects RF Physics instead.
Invalid/unsupported physical conditions still abstain; corrupt artifacts fail
closed rather than triggering a model switch. Legacy explicit model requests are
available through the full local API/research image.
**NO_ML_PROMOTION** remains visible throughout.

The earlier five-model review exercised the previous interface through `npm run preview` serving the
compiled production assets and an owned loopback API. All five outputs matched
the retained API fixture; the inference worker used 5.197823s and 226,971,648 peak
committed bytes under its unchanged 10s /768 MiB limits. Both owned listeners
were closed and the test session discarded afterward.

## Optional HTTPS gateway configuration

The provided [Caddyfile](../deployment/Caddyfile) prepares an explicit same-host
HTTPS gateway: static files come only from `frontend/dist`; `/api/*` proxies to
127.0.0.1:8000. The API remains bound to loopback, checks Bearer credentials and
ignores forwarded peer headers. Public origin trust is opt-in and exact; it does
not allow arbitrary remote API origins or relax resource limits.

After choosing a real hostname and separately authorizing its deployment, set
the same canonical HTTPS origin in the API and gateway terminals:

```powershell
$env:LOOMETRIC_PUBLIC_ORIGIN = "https://your-demo.example"
$env:LOOMETRIC_FRONTEND_DIST = (Resolve-Path frontend/dist).Path.Replace('\', '/')
# Keep the existing API token in the API terminal; restart that one worker with
# LOOMETRIC_PUBLIC_ORIGIN set there too.
caddy validate --config deployment/Caddyfile --adapter caddyfile
caddy run --config deployment/Caddyfile --adapter caddyfile
```

Use the current HTTPS site origin in Configure API. The frontend accepts that
exact origin; HTTP loopback development remains supported. Wrong Host, remote
direct peer, unapproved Origin and malformed configuration remain rejected.
No wildcard CORS, proxy-header trust, embedded token or automatic training is added.

The template follows Caddy's official
[SPA/API pattern](https://caddyserver.com/docs/caddyfile/patterns#single-page-apps-spas)
and [reverse-proxy documentation](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy).
Serving a domain requires its own DNS, reachable gateway and TLS configuration;
none was provisioned by this task. Never serve the repository root, data folders,
local journals or model binaries as static files.

## Runtime and operating limits

Existing frozen artifacts retain their exact Windows source environment. The
Railway container adds a reviewed Linux x86-64/Debian 12/glibc 2.36 compatibility
envelope with the same Python/library versions and original pinned model bytes.
The production build verifies automatic primary/fallback parity; the `full` and
`regression` targets additionally verify all five models. Other
environments still fail closed; no refitting or rewritten metadata is used.
See [ADR 0030](decisions/0030-single-service-railway-demo.md) for the trust boundary.

Prediction requests retain the existing 768 MiB / 10 second isolated worker,
single numeric thread, one inference slot, 8 KiB input and 128 KiB output limits.
Scheduling/job resource controls are unchanged. Keep the locked dependency files,
verify artifact receipts before startup and expose only the gateway, never the
backend directly. Protect the shared demonstration token outside the repository;
this is a single-user portfolio deployment, not a multi-tenant production service.
