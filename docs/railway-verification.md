# Railway preparation verification

Executed 2026-12-09 on Windows 11/Docker Desktop's Linux amd64 engine. Base:
`626ed0394588022be848655d07b97dc813a5ecde`; branch `feature/railway-deployment`.
No external deployment, registry upload, main merge or model training occurred.
The requested ignored local `docs/COMMIT_PLAN.md` was deleted; its ignore rule
and the untracked/ignored AGENTS instructions remain intact.

## Executed checks

| Check | Executed result |
| --- | --- |
| Windows: `pytest tests/runtime tests/api tests/experimental_ml -q` | 355 passed, 1 Linux-only identity check skipped, 336.59 seconds. |
| Windows after process cleanup change: native job/guard/operation tests plus runtime tests | 41 passed, 1 Linux-only identity check skipped, 27.23 seconds. Windows resource enforcement remains unchanged. |
| Final Linux regression image: same API/runtime/experimental-model suite | 355 passed, 1 Windows-only suspended-start check skipped, 182.32 seconds. Actual Linux identity, native cancellation, shutdown and memory fallback checks passed. |
| Frontend: `npm test` | 220 passed across 11 files, 22.45 seconds on final application source. |
| Frontend Biome, TypeScript and Vite production build | Passed. Existing >500 kB chunk advisory remains (619.92 kB JS; 175.10 kB gzip). |
| Repository Ruff lint / format | Passed; 359 Python files checked for formatting in the final run. |
| Railway IaC SDK 3.12.0 | Typecheck passed; offline evaluation rendered exactly one Dockerfile service/replica, `/healthz`, sleep, restart, 30-second drain and 1 vCPU/3 GiB cap. No Railway mutation/plan/apply was run. |
| Final production Docker build | Passed. Exact pinned base images and numerical dependency closure. Full 11-case read-only inference parity gate passed. |
| `python -m pip check` inside final production image | No broken requirements found. The non-root pip cache warning affects this diagnostic only; no pip runs at startup. |
| Hardened Docker HTTP smoke | Passed: five full-response parity cases, all five models, v1/v2 compatibility, missing/stale-history abstention, capacity, dispatch, native optimization job/result, Host/Origin rejection, protected-file 404s, global 429/Retry-After, and clean SIGTERM during an admitted native job. |
| Artifact integrity negative smoke | A private modified v3 metadata mount was rejected at startup (exit 2) without starting HTTP. Model files in the workspace were unchanged. |
| Final real-browser Docker smoke | Passed on Edge/Chromium: Turkish default, runtime portfolio connection without Bearer/cookies, same-origin API requests, five actual outputs and ten differences, EN/TR switching and 390 px mobile layout. Only locale persisted. No page errors. |

The final smoke container ran with 1 vCPU/3 GiB, non-root UID/GID 10001, read-only
root filesystem, 64 MiB `/tmp`, dropped capabilities, no-new-privileges and loopback
port publication. Railway's hosted filesystem/capability configuration was not
tested; these local hardening flags demonstrate that serving does not need writes
or root. Temporary containers/listeners were removed after each owned test.

## Artifact and prediction parity

All eleven source bundle files total **49,297,671 bytes**. SHA-256 inventory,
original Windows environment, and the reviewed Linux runtime envelope are
versioned in `src/loometric/runtime/linux_compatibility.json`. Original trust
receipts, metadata and model binaries were not rewritten. Each executable is
still deserialized only after validating its pinned checked byte buffer.

`prediction_parity.json` contains eleven reference responses captured from the
existing trusted Windows models, using native memory/time guards and no fitting.
Cases cover ordinary sewing/cutting, finishing with unsupported context,
unavailable machinery, zero workers, fractional standard time, unknown stage,
missing/stale history, and legacy API v1/v2 requests. These are compatibility
probes, not new evaluation datasets or factory performance measurements.

The final Linux build compares the entire response except execution measurements:
**11/11 passed; maximum absolute floating difference 0.0**, tolerance 1e-12.
Every other field, including support/abstention codes, evidence/provenance and
NO_ML_PROMOTION, matches exactly. Final HTTP smoke additionally compared five
responses with difference 0.0. The browser's ordinary five-model outputs were:

| Model | Actual prediction |
| --- | ---: |
| Random Forest | 0.9036296370677777 |
| Histogram Gradient Boosting | 0.8945601867754494 |
| Grouped Mean | 0.7628348220475517 |
| RF Physics | 0.8919168184750277 |
| History Boost | 0.834534223925279 |

These use the existing hypothetical sewing inputs and history in
`examples/api/synthetic-prediction-v3.json`. They retain experimental review
requirements and do not authorize capacity application or operational promotion.

## Measured resources and lifecycle

Final local image identity reported by Docker:
`sha256:0ec56d2df98d8b410eacbbad8e76405744abcd7fb15258377b01cf0047366107`.
Docker reports **181,745,867 bytes** for this image (about 182 MB). This is the
Docker-reported image size, not a claim about Railway's disk accounting or build
cache requirements. The image contains no Node server or regression dependencies.

The final smoke measured **2.488 seconds** from container launch to readiness,
**41.31 MiB / 0.14% CPU** in one idle sample, and **0.803 seconds** to clean stop
during an admitted job (exit 0; not OOM-killed). Its five inference workers took
**2.54–4.00 seconds**, below the unchanged ten-second deadline. Standalone build
parity workers were approximately 2–3 seconds after bytecode preparation, versus
approximately 5–6 seconds before it. These are local observations under shared
host load, not latency guarantees or a controlled performance benchmark.

The HTTP parent's memory maps did not retain numeric/model shared libraries after
inference. Linux `peak_committed_bytes` remains explicitly null: Windows Job
Object aggregate commit has no equivalent in this adapter. The local cgroup
`memory.peak` file was unavailable, so no aggregate peak-RSS value is claimed.
The 3 GiB service recommendation is conservative headroom for simultaneous
existing bounded workers, not a measured minimum. See the runbook for limits.

## Failures found and resolved

An uncompiled intermediate build exceeded the existing ten-second inference
watchdog under simultaneous host test load. The build correctly failed closed.
Build-time Python bytecode reduced repeated worker import cost; no watchdog,
memory cap, trust receipt or scientific guard was relaxed.

Initial Linux regressions showed that test subprocesses replacing PYTHONPATH
could not find dependencies installed only under a custom target directory.
Dependencies now live in standard site-packages, so clean child environments
retain them. A dedicated writable journal directory exists only in the regression
image. A Windows-only aggregate-memory assertion now checks Linux's explicit null
counter while retaining all resource/feasibility checks.

Those regressions also exposed a real Linux cancellation race: waiting only for
the outer Popen could release capacity before its killed optimizer descendant
stopped. Cleanup now waits for the entire dedicated process group to stop and
reaps adopted descendants when the application is PID 1. Real cancellation and
shutdown tests verify native work is dead before terminal publication.

Test harness corrections handled Docker Desktop's asynchronous published-port
availability and used Node's HTTP client for an explicit healthcheck Host header.
The final browser/smoke results above use those corrected harnesses.

## Remaining boundaries

Only the pinned Linux amd64/Debian 12/glibc 2.36/Python 3.13.14 envelope is verified.
All visitors share public synthetic jobs and global budgets; no confidential data,
durability, account separation, distributed abuse protection or production ML is
provided. The Vite chunk-size advisory remains. Railway account capacity, resource
quotas, billing, public TLS/network behavior and sleeping/wake latency require the
separately authorized deployment. Follow the [runbook](railway-deployment.md);
the feature branch is intended for review without merging or deploying.
