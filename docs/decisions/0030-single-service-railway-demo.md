# ADR 0030: One container for the Railway portfolio demo

Status: accepted for deployment preparation, 2026-12-09. No external deployment.

## Context and options

The final demo needs the Turkish React production build, FastAPI, the existing
optimizer and all five frozen experimental estimators on Linux. Separate frontend
and API services would introduce another process, cross-origin credentials and
another deployment boundary. ADR 0028's operator-supplied Caddy template remains
available for local use, but its Windows-bound model receipts prevented a verified
Linux deployment.

## Decision

Build React in a pinned Node stage and install the locked numeric/API runtime in
a separate pinned Python 3.13.14 Debian 12 stage. Ship only runtime dependencies,
source/configuration, the compiled frontend and the three existing model bundles.
The final process runs without root, serves the frontend and API on Railway's
`PORT`, and retains one Uvicorn worker and one volatile job registry. Python
bytecode is prepared at build time to reduce repeated isolated-worker imports;
dependency self-tests, Node and development tooling stay outside the runtime.

An explicit `python -m loometric.runtime` entrypoint enables a public synthetic
portfolio gateway. The original `python -m loometric.api` loopback/Bearer mode is
unchanged. The gateway validates an exact configured HTTPS Host/Origin, rejects
cross-site browser requests, strips client authorization/cookies/proxy headers,
and supplies a server-owned Bearer credential directly to the in-process API.
There is no second backend listener. No API secret is emitted in HTML, bundles,
browser requests or browser storage. A public HTML metadata flag enables the
same-origin demo connection button; it is a UI capability hint, not authentication.

Global constant-memory token buckets bound reads (120/minute), writes (12/minute),
predictions (6/minute, also consuming the write budget), and static requests
(240/minute). Bursts are capped at those values and refill continuously. Client IP
and forwarded headers cannot create new buckets or bypass the global budget.
Operators can lower the API budgets; ceilings remain bounded. Existing request,
response, concurrency, model-trust and native-process limits still apply. All
visitors share the public demo, including synthetic job identifiers/results; this
is not private or multi-tenant access. No sensitive production data belongs here.

Do not mutate artifacts or pretend Linux has the original Windows platform.
Accept the original exact environment as before, plus one reviewed Linux envelope
for the three independently pinned source manifest hashes: identical Python and
numeric package versions, Linux x86-64, Debian 12 and glibc 2.36. Kernel release is
host-specific and is excluded from this envelope; source Windows metadata remains
exact. All original manifest/file hashes, closed schemas, executable type checks,
feature/code/configuration identities and NO_ML_PROMOTION restrictions remain.
An unknown receipt, package/runtime change or modified model fails closed.

The build executes 11 bounded inference parity cases against create-only Windows
references. It compares the full response contract (excluding resource timings),
including abstentions, provenance and historical evidence; floating values have
an absolute tolerance of 1e-12. This is compatibility testing, not model evaluation
or new research. Startup only hashes the closed artifact inventory; no model is
loaded, fitted, tuned or trained. Each inference request still revalidates and
loads verified bytes in a disposable hard-limited worker.

Use current Railway IaC in `.railway/railway.ts`: one service/replica, Dockerfile,
`/healthz`, 60-second readiness timeout, 30-second draining period, bounded restart
policy and optional sleeping. The healthcheck hostname is accepted only for that
probe path. TLS terminates at Railway; the app never trusts forwarded peer headers.
SIGTERM reaches Python directly; Uvicorn drains requests and the existing lifespan
cancels/joins native job children. No telemetry or network heartbeat keeps the
service awake.

Linux sends SIGKILL to a process group asynchronously. Reaping only its outer
worker can report cancellation before the optimizer grandchild has stopped.
After group termination, inspect that dedicated group's `/proc` states until no
member can run; reap adopted descendants when the server is container PID 1.
Retain Popen ownership of the group leader's exit status. This preserves the
existing rule that capacity is released only after native work is dead.

## Consequences and validation

Frozen ignored bundles must be restored locally and uploaded with the explicit
allowlist; a GitHub-only build deliberately fails when models are absent. Keep
one worker and one replica. Restarts/sleep discard volatile jobs and all shared
server state. A public global budget can be exhausted by one visitor; distributed
abuse protection and private sessions are outside this portfolio scope.

Linux compatibility is limited to the tested image/runtime envelope, not arbitrary
Linux releases, CPU architectures or dependency upgrades. Per-inference limits
remain 768 MiB address space, ten seconds and one numeric thread. Provision memory
for simultaneous API/optimization/inference workers, rather than treating the
per-child limit as the whole service budget.

See [exact deployment steps](../railway-deployment.md) and the linked verification
record for executed checks, measurements, failures and platform limitations.

## Correction 2026-12-10: public document navigation

The original fetch-site guard also rejected a normal link from the portfolio to
the demo. A browser sends `Sec-Fetch-Site: same-site` for the sibling subdomain,
`Sec-Fetch-Mode: navigate` and `Sec-Fetch-Dest: document`, with no Origin header.
Direct address-bar navigation worked because its fetch-site value was `none`.

Allow that public HTML entry point only for GET/HEAD `/` requests with a single
`navigate` mode and `document` destination. Both same-site and cross-site links
may open it. Exact Host and any supplied Origin still must match. The exception
requires single-valued fetch metadata; duplicates cannot opt a request into it.
This exception cannot authorize API paths,
subresources, iframe navigation, POST or DELETE. API fetch-site/Origin checks,
server-owned credentials, no CORS allowance, CSP, rate budgets and model trust
remain unchanged. Gateway regression tests and real-browser link navigation from
separate local origins cover document success alongside API rejection.
