"""Local Docker acceptance test; no Railway calls, uploads or model fitting."""

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from secrets import token_urlsafe
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from loometric.runtime.verify import assert_parity  # noqa: E402


def docker(*args: str, check: bool = True) -> str:
    result = subprocess.run(["docker", *args], text=True, capture_output=True, check=check)
    return result.stdout.strip()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", default="loometric:railway")
    parser.add_argument("--full", action="store_true", help="Check legacy full research image")
    args = parser.parse_args()
    name = "loometric-smoke-" + uuid4().hex[:12]
    secret = token_urlsafe(32)
    env = {**os.environ, "LOOMETRIC_API_TOKEN": secret}
    started = time.perf_counter()
    subprocess.run(
        [
            "docker",
            "run",
            "-d",
            "--name",
            name,
            "--memory",
            "1g",
            "--cpus",
            "1",
            "--pids-limit",
            "64",
            "--read-only",
            "--tmpfs",
            "/tmp:rw,noexec,nosuid,size=64m",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "-p",
            "127.0.0.1::8123",
            "-e",
            "PORT=8123",
            "-e",
            "LOOMETRIC_PUBLIC_ORIGIN=https://demo.example",
            "-e",
            "LOOMETRIC_API_TOKEN",
            args.image,
        ],
        env=env,
        check=True,
        capture_output=True,
    )
    try:
        port_deadline = time.monotonic() + 15
        while True:
            binding = docker("port", name, "8123/tcp")
            if ":" in binding:
                port = binding.rsplit(":", 1)[1]
                break
            if time.monotonic() > port_deadline:
                raise RuntimeError("Container did not publish its port: " + docker("logs", name))
            time.sleep(0.1)
        base = "http://127.0.0.1:" + port

        def http(path, body=None, headers=None, method=None):
            request_headers = {"Host": "demo.example", "Origin": "https://demo.example"}
            request_headers.update(headers or {})
            if body is not None:
                request_headers["Content-Type"] = "application/json"
            encoded = (
                body.encode()
                if isinstance(body, str)
                else (json.dumps(body).encode() if body is not None else None)
            )
            request = Request(base + path, data=encoded, headers=request_headers, method=method)
            try:
                response = urlopen(request, timeout=25)
            except HTTPError as exc:
                response = exc
            with response:
                raw = response.read()
                assert secret.encode() not in raw
                return response.status, raw, response.headers

        deadline = time.monotonic() + 30
        while True:
            try:
                assert http("/healthz", headers={"Host": "healthcheck.railway.app"})[0] == 200
                break
            except OSError:
                if time.monotonic() > deadline:
                    raise
                time.sleep(0.1)
        readiness = time.perf_counter() - started
        status, page, headers = http("/")
        assert status == 200 and b'lang="tr-TR"' in page and b'content="public"' in page
        assert "frame-ancestors 'none'" in headers["Content-Security-Policy"]
        for asset in __import__("re").findall(rb'(?:src|href)="(/assets/[^" ]+)"', page):
            status, content, _ = http(asset.decode())
            assert status == 200 and secret.encode() not in content
        assert http("/api/v1/capabilities", headers={"Host": "evil.example"})[0] == 403
        assert http("/api/v1/capabilities", headers={"Origin": "https://evil.example"})[0] == 403
        assert http("/api/v1/capabilities", headers={"Sec-Fetch-Site": "cross-site"})[0] == 403
        assert http("/api/v1/capabilities", headers={"Host": "healthcheck.railway.app"})[0] == 403
        for path in (
            "/.env",
            "/data/processed/experimental_ml/v3/history_boost.joblib",
            "/api/unknown",
            "/assets/missing.js",
        ):
            assert http(path)[0] == 404

        fixture = json.loads((ROOT / "src/loometric/runtime/prediction_parity.json").read_bytes())
        max_error = 0
        executions = []
        cases = (
            (
                "sewing",
                "missing-history",
                "stale-history",
                "legacy-v1",
                "legacy-v2",
            )
            if args.full
            else ("sewing", "missing-history", "stale-history", "zero-workers", "unseen-stage")
        )
        for name_of_case in cases:
            case = next(c for c in fixture["cases"] if c["name"] == name_of_case)
            version = case["request"]["schema_version"]
            body = dict(case["request"])
            path = "/api/v1/predictions/synthetic" + (f"/v{version}" if version > 1 else "")
            if not args.full:
                body.pop("models")
                path = "/api/v1/predictions/automatic"
            status, raw, _ = http(path, body)
            assert status == 200, (status, raw)
            data = json.loads(raw)["data"]
            executions.append(data.pop("execution"))
            if args.full:
                max_error = max(max_error, assert_parity(data, case["expected"], name_of_case))
            else:
                selected = data["serving"]["selected_model"]
                assert data["serving"]["executed_models"] == [selected]
                expected = next(r for r in case["expected"]["results"] if r["model"] == selected)
                assert len(data["results"]) == 1 and data["differences"] == []
                assert len(data["historical_comparisons"]["metrics"]["baseline"]) == 5
                for field, value in expected.items():
                    if field != "matched_metrics":
                        max_error = max(
                            max_error, assert_parity(data["results"][0][field], value, field)
                        )

        def wrapped(field: str, file: str) -> str:
            return (
                '{"' + field + '":' + (ROOT / "examples" / file).read_text(encoding="utf-8") + "}"
            )

        assert (
            http("/api/v1/planning/capacity", wrapped("scenario", "planning/capacity-demo.json"))[0]
            == 200
        )
        instance = wrapped("instance", "scheduling/hand-enumerated.json")
        assert http("/api/v1/scheduling/dispatch", instance)[0] == 200
        status, raw, _ = http("/api/v1/jobs/scheduling", instance)
        assert status == 202, raw
        job = json.loads(raw)["data"]
        job_deadline = time.monotonic() + 25
        while job["status"] in ("QUEUED", "RUNNING"):
            assert time.monotonic() < job_deadline
            time.sleep(0.5)
            status, raw, _ = http(job["polling_url"])
            assert status == 200
            job = json.loads(raw)["data"]
        assert job["status"] == "SUCCEEDED", job
        status, raw, _ = http(job["result_url"])
        assert (
            status == 200
            and json.loads(raw)["data"]["result"]["evaluation"]["verification"]["feasible"]
        )

        # A shared global read budget is independent of client-controlled proxy headers.
        for index in range(241):
            status, _, headers = http(
                "/api/v1/capabilities", headers={"X-Forwarded-For": f"1.1.1.{index}"}
            )
            if status == 429:
                assert int(headers["Retry-After"]) > 0
                break
        else:
            raise AssertionError("Global demo read rate limit was not enforced")
        assert http("/healthz")[0] == 200
        # The HTTP process remains free of loaded numeric model libraries after inference exits.
        maps = docker("exec", name, "python", "-c", "print(open('/proc/1/maps').read())")
        assert "libopenblas" not in maps and "sklearn" not in maps
        idle = docker("stats", "--no-stream", "--format", "{{.MemUsage}} | {{.CPUPerc}}", name)
        peak = docker(
            "exec",
            name,
            "python",
            "-c",
            "from pathlib import Path; paths=[Path('/sys/fs/cgroup/memory.peak'), "
            "Path('/sys/fs/cgroup/memory/memory.max_usage_in_bytes')]; "
            "print(next((p.read_text().strip() for p in paths if p.exists()), 'unavailable'))",
        )
        # SIGTERM while the native job is admitted: lifespan cancels/joins its process tree.
        status, raw, _ = http("/api/v1/jobs/scheduling", instance)
        assert status == 202 and json.loads(raw)["data"]["status"] in ("RUNNING", "QUEUED")
        shutdown_started = time.perf_counter()
        docker("stop", "--time", "30", name)
        shutdown_seconds = time.perf_counter() - shutdown_started
        state = json.loads(docker("inspect", "--format", "{{json .State}}", name))
        assert state["ExitCode"] == 0 and not state["OOMKilled"], state
        logs = docker("logs", name)
        assert secret not in logs
        print(
            json.dumps(
                {
                    "smoke": "passed",
                    "readiness_seconds": readiness,
                    "idle_memory_cpu": idle,
                    "cgroup_peak_bytes": int(peak) if peak.isdigit() else None,
                    "shutdown_seconds": shutdown_seconds,
                    "exit_code": state["ExitCode"],
                    "http_parity_cases": len(executions),
                    "max_absolute_error": max_error,
                    "execution": executions,
                    "image_bytes": int(
                        docker("image", "inspect", "--format", "{{.Size}}", args.image)
                    ),
                }
            )
        )
    finally:
        docker("rm", "-f", name, check=False)
    # Run immutable production image with a private, modified metadata mount: fail before serving.
    with tempfile.TemporaryDirectory(prefix="loometric-tamper-") as folder:
        directory = Path(folder)
        assert directory.resolve().parent == Path(tempfile.gettempdir()).resolve()
        source = ROOT / "data/processed/experimental_ml/v3"
        for path in source.iterdir():
            (directory / path.name).write_bytes(path.read_bytes())
        (directory / "metadata.json").write_bytes(b"tampered")
        result = subprocess.run(
            [
                "docker",
                "run",
                "--rm",
                "--network",
                "none",
                "--mount",
                f"type=bind,source={directory},target=/app/data/processed/experimental_ml/v3,readonly",
                "-e",
                "LOOMETRIC_PUBLIC_ORIGIN=https://demo.example",
                args.image,
            ],
            capture_output=True,
            text=True,
        )
        assert result.returncode == 2, (result.returncode, result.stderr)
    print(json.dumps({"tampered_bundle_startup": "rejected", "training_performed": False}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
