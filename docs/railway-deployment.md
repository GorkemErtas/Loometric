# Railway deployment runbook

Updated 2026-12-09 for serving simplification from `main` at `8078be2`. This branch prepares deployment;
no Railway project, service, domain, upload or deployment was created. Local
loopback/Bearer operation remains available. Turkish is still the default language.

## Build and verify locally

Install Docker Desktop with its Linux engine (or Linux Docker). Use **linux/amd64**.
Restore the existing trusted bundles into `data/processed/experimental_ml/v1`, `v2`
and `v3` for full local research/regressions. Production needs only the eight files
listed below. Binaries remain ignored and must never be committed. These are the same
Windows-published files, not Linux refits. Their exact inventory and SHA-256 values
are pinned in [linux_compatibility.json](../src/loometric/runtime/linux_compatibility.json).

| Bundle | Required files | Trusted manifest SHA-256 |
| --- | --- | --- |
| v1 (verified provenance/support metadata) | manifest.json, metadata.json | `bc5e255d8d58fc49e8b37bb44d58647c47402d4cf5f46a525ff9a1b513d28a34` |
| v2 (RF Physics) | manifest.json, metadata.json, rf_physics.joblib | `55b09223c57e6c52261a71bc777edddc6116b88b8ffae3f7b0f9cc9075cc51f0` |
| v3 (History Boost) | manifest.json, metadata.json, history_boost.joblib | `75dee7b7cd535c3fa9ea2ea5995d2949b88c117de27c16706fc860c6068374cd` |

The production model/metadata set is **25,017,339 bytes** (25.0 MB). The original
full set (49,297,671 bytes) remains unchanged locally. The `full` Docker target adds
v1's `random_forest.joblib`, `histogram_gradient_boosting.joblib` and
`grouped_mean.json` for all-model API/research use. No repository model, research
code or historical benchmark record is deleted. Raw data, research
outputs, training datasets and experiment recreation are not needed. Do not run
training/reproduction/publication commands to start the service. Do not download
unreviewed joblib files or change trust receipts to make a build succeed.

From the repository root, using the existing Python environment for the smoke script:

```powershell
docker build --platform linux/amd64 --target production -t loometric:railway .
.\.venv\Scripts\python.exe deployment/scripts/smoke.py
docker build --platform linux/amd64 --target regression -t loometric:railway-tests .
docker run --rm --network none --memory 2g --cpus 2 loometric:railway-tests
cd frontend
node scripts/railway-browser-smoke.mjs
```

The production build fails on missing/modified bundles or parity failure. It runs
9 automatic-serving cases against retained Windows references, using the existing
ten-second/768 MiB worker controls. Inference parity tolerance is 1e-12; metadata,
statuses, provenance, abstentions and other non-float fields must match exactly.
The `full`/`regression` targets additionally run the original eleven-case all-model
parity gate. The local smoke test owns and removes its temporary containers, checks
selected-model HTTP parity, archived metrics, planning, scheduling/jobs, rate limits, SIGTERM during an admitted job,
secret handling and tampered-artifact startup rejection. It exposes only loopback
ports and simulates the configured HTTPS Host with headers. The browser harness
uses a loopback test proxy to simulate Railway TLS termination, never a public URL.

For a manual local container check:

```powershell
docker run --rm -p 127.0.0.1:8000:8000 -e LOOMETRIC_PUBLIC_ORIGIN=https://demo.example loometric:railway
# In another terminal:
curl.exe -H "Host: demo.example" http://127.0.0.1:8000/healthz
```

The container requires its configured Host. Use the browser harness for an HTTP
loopback UI demo or the existing local API/Vite workflow in [deployment.md](deployment.md).

## Railway settings and variables

The isolated [.railway/railway.ts](../.railway/railway.ts) describes one service:
Dockerfile builder, one replica, `/healthz`, 60-second health timeout, on-failure
restart (three retries), 30-second draining, a 1 vCPU/1 GiB container limit and
sleeping enabled. No start-command
override is needed: Docker's exec-form CMD runs `python -m loometric.runtime`.
The app binds `0.0.0.0:$PORT`, defaults to 8000, and accepts ports 1024–65535.
Railway normally injects `PORT`; do not put it in a frontend build variable.

| Variable | Value / behavior |
| --- | --- |
| `LOOMETRIC_PUBLIC_ORIGIN` | **Required.** Exact lowercase canonical HTTPS origin, no trailing slash/path; e.g. `https://your-domain.up.railway.app`. Set before first start. Preserved by IaC. |
| `PORT` | Railway supplied. Listen/healthcheck target; local default `8000`. |
| `LOOMETRIC_API_TOKEN` | Optional server-only 32–128 character base64url credential. If omitted, the gateway generates an ephemeral random token. Never set a `VITE_*` secret or give this value to visitors. |
| `LOOMETRIC_DEMO_READS_PER_MINUTE` | Default `120`; allowed `1..240`. Global API read bucket. |
| `LOOMETRIC_DEMO_WRITES_PER_MINUTE` | Default `12`; allowed `1..30`. Global POST/DELETE bucket. |
| `LOOMETRIC_DEMO_PREDICTIONS_PER_MINUTE` | Default `6`; allowed `1..12`. Additional global prediction bucket. |
| Numeric thread variables, `MALLOC_ARENA_MAX` | Image defaults: one numeric thread, two malloc arenas. Retain these defaults. |
| `LOOMETRIC_MODEL_PROFILE` | Image default `serving`: exact eight-file inventory. The optional `full` image uses `full`. Changing this value cannot make missing/unverified artifacts available. |

Rates are token buckets with bounded initial bursts, continuous refill and HTTP
429 `Retry-After`. Limits apply to everyone, including callers supplying a token.
Forwarded IP/Host headers never create trust or fresh budgets. Existing operation
admission/resource controls remain effective. Health probes bypass rate limits.
Static requests have a fixed global 240/minute bucket; hashed assets cache for a
year, while index/API responses do not cache. Responses use gzip where supported.

Railway probes `/healthz` with `Host: healthcheck.railway.app`; that host can access
only this path. Readiness confirms startup artifact inventory verification and
application lifespan startup. [Railway healthchecks](https://docs.railway.com/deployments/healthchecks)
run at deployment activation, rather than providing ongoing availability monitoring.

## Exact future deployment sequence — requires separate authorization

These steps create external resources and are **not executed by this task**.

1. Review this branch and the [current verification and measurements](railway-serving-simplification.md). Restore
   the three bundles, run the commands above, and keep the tested source/bundle set.
2. Install Railway CLI **5.42.1 or newer**, authenticate, and create/select a project
   named `Loometric` with one empty service named `loometric`. Keep GitHub automatic
   source deployments disconnected: Git intentionally contains no model binaries.
3. Generate a Railway domain for that service (target `PORT`, normally 8000), or
   configure an owned custom domain. Set its exact `https://...` value as the service
   variable `LOOMETRIC_PUBLIC_ORIGIN`. This bootstrap is necessary because IaC
   preserves the chosen origin instead of hard-coding a domain.
4. In the repository root, link the CLI to that project/environment/service. Install
   and check only the isolated configuration tooling, then review the plan:

   ```powershell
   railway login
   railway link
   npm --prefix .railway ci --ignore-scripts
   npm --prefix .railway run check
   railway config plan
   ```

   The plan must describe only this one service and its settings. No database,
   volume, external production connection, extra replica or source integration is
   needed. Railway's current [IaC workflow](https://docs.railway.com/infrastructure-as-code)
   replaces deprecated `railway.json`/`railway.toml` for new services.
5. After approval of that concrete plan, apply settings, verify the 1 vCPU/1 GiB
   limits in the service's Scale settings, and upload **from this verified local checkout**:

   ```powershell
   railway config apply
   railway up --service loometric --no-gitignore
   ```

   `.railwayignore` uploads only v1's verified manifest/metadata and the complete
   v2/v3 bundles. `.dockerignore` additionally permits v1 executables for the
   optional local `full`/`regression` targets. Both are explicit allowlists. The
   `--no-gitignore` flag is required to include the existing ignored v1/v2/v3
   bundles. The allowlist excludes secrets, `.git`, local journals, raw data,
   research outputs, virtual environments and node_modules. Never remove that
   allowlist. See [Railway CLI file handling](https://docs.railway.com/cli/up#file-handling).
6. Wait for the image's selected-model parity gate and `/healthz` to pass. Inspect logs for
   startup errors; open the HTTPS domain and select **Portföy demosuna bağlan**.
   No password/token form is needed. Verify primary/fallback inference, archived five-model comparisons, a planning
   calculation, a bounded optimization job, TR/EN switching and a mobile page.
   Model names, synthetic provenance and NO_ML_PROMOTION must remain visible.
7. Retain the successful image/deployment identifier and exact source commit for
   rollback. Redeploy the last verified image if activation fails. Do not refit
   models, upgrade numerical dependencies or relax trust/timeout controls as a fix.

## Resources, lifecycle and limitations

Use **one replica and one Uvicorn worker**, with **1 vCPU and 1 GiB RAM** for the
measured portfolio workloads. These limits passed sequential primary/fallback
predictions and concurrent inference, capacity calculation and an optimization
job. Measured anonymous RSS peaked near 207 MiB; kernel charged-memory peaks
included file cache and reached 281 MiB. See the full
[before/after protocol and results](railway-serving-simplification.md). A 512 MiB
cap was not validated. Consider 2 GiB and repeat workload measurements for larger
unmeasured scenarios or sustained concurrency; no maximum-size workload guarantee
is implied. Existing
independent limits permit two 256 MiB synchronous workers, a 768 MiB job worker
with nested solver work, and one 768 MiB inference worker. Those are per-process
virtual-address-space ceilings on Linux, not an aggregate container RSS limit.
Keep the container/service memory cap as a separate overall guard. There is no
database or persistent volume requirement. Allow roughly 1 GiB of build/runtime
disk headroom plus Docker layer/cache overhead; consult measured image size in
the [before/after record](railway-serving-simplification.md).

At idle the HTTP parent retains no fitted estimators; workers exit after each
request. No external heartbeat, training loop, model warmup or telemetry runs.
Bytecode, gzip, immutable static caching, a small build context and separate build
stages reduce cold-work and network cost. Railway sleeping can reduce idle usage
but introduces a cold start and discards volatile jobs; platform wake latency is
not covered by local container timings. See [Serverless](https://docs.railway.com/deployments/serverless).

SIGTERM reaches the Python process directly. Uvicorn allows 20 seconds for HTTP
draining; lifespan cleanup cancels and joins queued/active native jobs. Railway's
30-second drain budget leaves cleanup margin. Do not replace CMD with a shell
that swallows signals. See [deployment teardown](https://docs.railway.com/deployments/deployment-teardown).
Linux cleanup also waits for every member of the native job's process group to
stop before releasing capacity, and reaps adopted descendants in container PID 1.
The image requires the standard Linux `/proc` process filesystem for that check.

All visitors share this **public synthetic demo** and its global budgets. Job
identifiers/results are not private tenant data. Never enter real factory,
personal or confidential information. Drafts/results remain volatile; export
synthetic scenarios before reload/sleep/restart. This does not provide durable
storage, accounts, distributed rate limiting, DDoS protection or production ML
authorization. The portfolio gateway is not an authentication system for private
applications.

Linux support is restricted to the pinned Python 3.13.14/Debian 12/glibc 2.36/amd64
runtime and exact numerical dependency versions. Artifacts retain their original
Windows metadata and identities. New base/architecture/dependency combinations
require review and new parity evidence; they fail closed today. Existing Vite
bundle-size advice remains. No Railway-account quotas, regional capacity, TLS,
public network, sleep/wake, billing or external deployment behavior has been
verified; those checks belong to the separately authorized deployment.
