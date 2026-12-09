# Measured Railway serving simplification

Prepared 2026-12-09 from `8078be2` on `feature/railway-serving-simplification`.
No published model was retrained. No new research milestone, merge or external
deployment occurred.
The previous [deployment verification](railway-verification.md) remains a historical
record; this document describes the new serving package.

## Serving and preserved dependencies

The default UI sends one `/api/v1/predictions/automatic` request. Valid mature
context selects History Boost; missing/stale context selects RF Physics. Input
validation, physical abstention, artifact failures, immutable reference parity,
native resource guards and **NO_ML_PROMOTION** remain. Invalid context and artifact
failure never silently select another model. Language remains Turkish by default
with selectable English and preference-only storage.

The interface shows one live prediction, its selected-model reason, and archived
matched baseline/disruption metrics for five models from the pinned v3 metadata.
The archived table does not execute those models on the entered inputs. A scenario
that changes model with its history context shows the change explicitly and does
not subtract predictions from different models.

Before removing runtime artifacts, the original trusted v2/v3 loaders inspected
the actual fitted objects. History Boost contains a complete 150-tree RF foundation
pipeline and a histogram residual pipeline. Its foundation and standalone RF
Physics have matching preprocessing/tree arrays, but different complete serialized
state fingerprints. The standalone independently pinned v2 fallback is retained.
The embedded foundation, residual pipeline and pandas/numpy/scipy/sklearn/joblib
dependencies are required and remain. No frozen model/class/configuration bytes
were rewritten or retrained.

Production retains eight original files: v1 `manifest.json`/`metadata.json` for
verified support and provenance, and complete v2/v3 bundles. Their byte inventory
falls from **49,297,671 to 25,017,339 bytes**. Only v1's standalone RF/histogram
executables and grouped baseline JSON are excluded from production. All original
files remain in the ignored local artifact store, the models' source/research code
and historical benchmark records remain in the repository, and the `full` Docker
target includes every executable for local research/legacy API use.

Selective v1 access checks the original independently pinned manifest and closed
file map, then hashes metadata and every requested executable before loading the
checked buffers. Metadata-only access cannot unpickle an excluded executable.
Startup checks the exact declared eight-file serving inventory. Missing, extra or
modified required files and unsupported profiles fail closed. See
[ADR 0031](decisions/0031-history-first-serving.md).

## Before/after protocol

The unchanged before image was the verified `8078be2` package, Docker ID
`sha256:0ec56d2df98d8b410eacbbad8e76405744abcd7fb15258377b01cf0047366107`.
The after image ID was
`sha256:1192eb7329ef8a39b7896ec514c772629b56f8e7a5c4058cd5151cf73c176b64`.
Docker-reported size: **181,745,867 → 173,739,658 bytes**, a 4.4% reduction.
Required numerical/optimizer libraries dominate the remaining image size.

The [measurement harness](../deployment/scripts/measure.py) runs each workload in
its own fresh, non-root, read-only container at **1 vCPU / 1 GiB**, with the same
synthetic inputs, dependency versions, numerical thread limit and resource guards.
Each sequential case makes three HTTP requests; the mixed case makes one prediction
alongside a capacity request and an admitted native optimization job. Predictions
must match the retained exact reference values within 1e-12. The benchmark uses
only the existing example inputs; it does not score outcomes or inspect new labels.

Peak charged memory comes from the kernel's cgroup-v1 `memory.max_usage_in_bytes`
counter (v2 supported too), including cache/kernel charges. Anonymous RSS is sampled
from `memory.stat` every 10 ms; the small sampler's overhead is included consistently
on both sides. Sampling can miss shorter peaks; it is reported separately from
the kernel peak. Docker idle samples use Docker's working-set accounting, not
Windows committed-byte counters. Host CPU load and image/page-cache state are
not experimentally controlled. Three samples are operational observations, not
statistical latency guarantees.

| Workload | Before HTTP median (s) | After HTTP median (s) | Before sampled anonymous peak (MiB) | After sampled anonymous peak (MiB) | Before kernel peak (MiB) | After kernel peak (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| History Boost selected, mature history | 2.504 | 2.871 | 231.48 | 205.70 | 240.64 | 281.04 |
| RF Physics selected, missing history | 2.895 | 2.224 | 232.32 | 206.77 | 242.41 | 216.41 |
| Previous all-five comparison → primary plus archived metrics | 3.062 | 2.554 | 246.80 | 206.09 | 255.40 | 214.86 |
| Prediction + capacity + native scheduling job | 4.945 | 4.453 | 248.18 | 204.36 | 291.86 | 245.32 |

The primary-only latency and its cache-inclusive kernel peak increased in this
small sample. **No universal latency or kernel-memory improvement is claimed.**
The fallback/comparison workloads improved, sampled anonymous RSS decreased in
every measured case, and the maximum sampled anonymous RSS fell about 16.7%.
The comparison workflow intentionally executes five top-level models before and
one after; the selected-model cases isolate removal of eager legacy loading more
closely. History Boost still executes its own internal foundation/residual steps.

Startup readiness samples were **1.66–2.01 s before** and **1.56–1.74 s after**.
Before inference, idle memory was about **36.9 MiB before** and **37.0–37.4 MiB
after**. Most post-inference idle samples were **40.8–41.9 MiB before** and
**40.9–42.1 MiB after**; the first after-history case retained **85.65 MiB** under
Docker's cache-sensitive accounting. Idle CPU samples ranged **0.14–0.30% before**
and **0.15–0.32% after**. Idle usage is essentially unchanged; lower idle costs are
not claimed. Each fitted-model worker exits after the request; no model cache,
background training or heartbeat was added.

Reproduction (restore the original trusted bundles; never train for startup):

```powershell
# Build the before image from a separate 8078be2 checkout with its original bundles.
# Preserve it as loometric:serving-before before building this branch.
docker build --target production -t loometric:serving-after .
.\.venv\Scripts\python.exe deployment/scripts/measure.py --image loometric:serving-before --output .tmp/before.json
.\.venv\Scripts\python.exe deployment/scripts/measure.py --image loometric:serving-after --automatic --output .tmp/after.json
```

Outputs are create-only. Keep raw measurements in ignored local paths and retain
all samples, including slower/cache-affected observations. The workload limits use
the same bounded request admission; an initial harness attempt to run three
simultaneous synchronous requests correctly received 429. The final matched mixed
workload stays within the existing two-request admission policy.

## Resource recommendation and checks

Recommend **one replica, one Uvicorn worker, 1 vCPU and 1 GiB RAM** for these
portfolio examples. Both before and after completed the mixed workload under that
cap without OOM. The after peak charged memory was 281 MiB and anonymous RSS about
207 MiB, leaving headroom for these measured cases. The previous 3 GiB suggestion
was based on adding unrelated virtual-address-space ceilings, not measured RSS.
The Railway IaC now specifies 1 GiB; it has been typechecked/evaluated locally only.

Keep the 768 MiB per-inference **address-space** guard, ten-second watchdog, one
numeric thread, bounded planning/job limits and global demo rate budgets. Those
guards are independent of physical container memory. A 512 MiB cap was not tested.
For larger/unmeasured maximum-size instances or sustained concurrent work, start
with 2 GiB and measure again. This is not a bound on every admissible scenario or
a promise about Railway wake latency, costs, account quotas or public traffic.

## Executed verification

| Check | Result |
| --- | --- |
| Final full Windows regression suite | `pytest tests/api tests/runtime tests/experimental_ml -q`: 368 passed, one Linux-only identity check skipped, 309.52 seconds. |
| Final full Linux regression image | `pytest tests/api tests/runtime tests/experimental_ml -q`: 368 passed, one Windows-only suspended-start check skipped, 192.34 seconds. Native cleanup, admission, cancellation, shutdown, memory/time guards and all model contracts remain covered. |
| Production Linux build | Passed nine automatic-serving reference cases; maximum prediction difference 0.0, tolerance 1e-12. Missing/stale history, physical abstention and unsupported context remain covered. |
| Full/research Linux build | Passed all eleven original reference cases across all five models and legacy v1/v2 routes; maximum difference 0.0. |
| Hardened production Docker HTTP smoke, 1 vCPU / 1 GiB | Passed five selected-model full-result parity cases (excluding the intentionally replaced archived metric field), archived comparisons, planning, dispatch, native job/result, global rate limits, Host/Origin and protected-file checks. Readiness 2.404 s; observed idle 41.42 MiB / 0.14% CPU; kernel peak 217,935,872 bytes. |
| Shutdown and artifact negative smoke | SIGTERM during an admitted native job drained cleanly in 0.662 s, exit 0, no OOM. A private tampered v3 metadata mount was rejected before HTTP startup, exit 2. |
| Minimal Railway upload simulation | Built production successfully from a separate context containing only the eight required artifact files. The three omitted v1 executables were absent. No remote upload occurred. |
| Production dependency closure | `python -m pip check`: no broken requirements. Test dependencies are absent; required numeric and native optimizer dependencies remain. |
| Frontend unit tests | 228 passed across twelve files. Legacy response contracts, automatic model selection/provenance, locale behavior and scenario state remain covered. |
| Real browser regressions | Seven prediction/localization tests passed against the owned local API, including primary/fallback/abstention, scenario history edits, archived metrics, accessibility, mobile layout, all ten pages in TR/EN and exact JSON export. |
| Production Docker browser | Passed primary and stale-history fallback with exact reference predictions, one executed top-level model, five archived models, no pairwise live differences, same-origin requests, Turkish default, EN/TR, 390 px mobile layout, no page errors and locale-only storage. No Bearer secret or cookie was supplied to the visitor. |
| Static checks | Ruff lint and format passed (365 Python files). Frontend Biome (77 files), TypeScript and Vite build passed. Existing bundle advisory remains: 623.22 kB JavaScript / 175.88 kB gzip. Relative links in the five affected documents resolve. |
| Railway configuration | SDK 3.12.0 typecheck and local evaluation passed for one service/replica, Dockerfile, health check, sleep, restart/drain and the 1 vCPU / 1 GiB limit. No account plan/apply or mutation ran. |

The initial complete Windows/Linux regression runs each had one stale OpenAPI
path-count assertion (fourteen routes instead of fifteen after the new endpoint).
The test now checks fifteen routes and the automatic endpoint's Bearer security
contract; its focused rerun passed. Final complete reruns are listed in the table.

API work was committed and its remote SHA verified as
`4bd5371ccb88ab2b4da2625bd0d83ecf79f4236b`
(`feat(api): select history-first experimental predictions`). The separate UI
group was committed/pushed and remote-verified as
`cd5536e10643111416ac76fe7a58cb460cc22ec5`
(`feat(web): simplify forecasts and archive model comparisons`). Runtime packaging,
measurements, smoke checks and resource documentation form the final separate
delivery group. All work stays on `feature/railway-serving-simplification`.

Follow the [current deployment runbook](railway-deployment.md). All external
creation, upload and deployment commands remain unexecuted. The earlier requested
local `docs/COMMIT_PLAN.md` deletion is preserved, as are its ignore rule and the
ignored AGENTS instructions. No raw measurement, model binary or secret is staged.
