"""Matched local serving workloads; read-only inference, kernel peak memory, no fitting."""

import argparse
import json
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen
from uuid import uuid4

from smoke import ROOT, docker

COUNTERS = """
import json
from pathlib import Path
v2=Path('/sys/fs/cgroup/memory.current')
base=Path('/sys/fs/cgroup/memory')
def number(path): return int(path.read_text()) if path.exists() else None
print(json.dumps({'backend':'cgroup-v2' if v2.exists() else 'cgroup-v1',
'current_bytes':number(v2 if v2.exists() else base/'memory.usage_in_bytes'),
'peak_bytes':number(Path('/sys/fs/cgroup/memory.peak') if v2.exists()
 else base/'memory.max_usage_in_bytes')}))
"""

SAMPLER = """
import json,time
from pathlib import Path
v2=Path('/sys/fs/cgroup/memory.current').exists()
base=Path('/sys/fs/cgroup') if v2 else Path('/sys/fs/cgroup/memory')
peak=0; samples=0
while not Path('/tmp/measure-stop').exists():
    values=dict(line.split() for line in (base/'memory.stat').read_text().splitlines())
    peak=max(peak,int(values['anon' if v2 else 'total_rss'])); samples+=1
    time.sleep(0.01)
Path('/tmp/measure-result.json').write_text(json.dumps({'sampled_anon_peak_bytes':peak,
 'sample_interval_seconds':0.01,'samples':samples}))
"""


def workload(image: str, automatic: bool, case: str, memory: str, repeats: int) -> dict:
    name = "loometric-measure-" + uuid4().hex[:12]
    start = time.perf_counter()
    docker(
        "run",
        "-d",
        "--name",
        name,
        "--memory",
        memory,
        "--cpus",
        "1",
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
        "LOOMETRIC_DEMO_PREDICTIONS_PER_MINUTE=12",
        "-e",
        "LOOMETRIC_DEMO_WRITES_PER_MINUTE=30",
        image,
    )
    try:
        deadline = time.monotonic() + 30
        while True:
            binding = docker("port", name, "8123/tcp")
            if ":" in binding:
                break
            assert time.monotonic() < deadline
            time.sleep(0.1)
        origin = "http://127.0.0.1:" + binding.rsplit(":", 1)[1]

        def http(path: str, body=None):
            encoded = json.dumps(body).encode() if body is not None else None
            with urlopen(
                Request(
                    origin + path,
                    data=encoded,
                    headers={
                        "Host": "demo.example",
                        "Origin": "https://demo.example",
                        "Content-Type": "application/json",
                    },
                ),
                timeout=30,
            ) as response:
                assert response.status in (200, 202)
                return json.load(response)

        while True:
            try:
                http("/healthz")
                break
            except OSError:
                assert time.monotonic() < deadline
                time.sleep(0.1)
        readiness = time.perf_counter() - start
        idle_before = docker(
            "stats", "--no-stream", "--format", "{{.MemUsage}} | {{.CPUPerc}}", name
        )
        docker("exec", "-d", name, "python", "-c", SAMPLER)
        body = json.loads((ROOT / "examples/api/synthetic-prediction-v3.json").read_bytes())
        if case == "fallback":
            body["history"] = {}
        if automatic:
            body.pop("models")
            endpoint = "/api/v1/predictions/automatic"
        else:
            body["models"] = ["rf_physics"] if case == "fallback" else ["history_boost"]
            if case in ("comparison", "mixed"):
                body["models"] = [
                    "random_forest",
                    "histogram_gradient_boosting",
                    "grouped_mean",
                    "rf_physics",
                    "history_boost",
                ]
            endpoint = "/api/v1/predictions/synthetic/v3"

        def prediction():
            started = time.perf_counter()
            report = http(endpoint, body)["data"]
            selected = "rf_physics" if case == "fallback" else "history_boost"
            value = next(r["prediction"] for r in report["results"] if r["model"] == selected)
            expected = 0.8919168184750277 if case == "fallback" else 0.834534223925279
            assert abs(value - expected) <= 1e-12
            return {
                "http_seconds": time.perf_counter() - started,
                "worker_seconds": report["execution"]["whole_child_wall_seconds"],
                "results": len(report["results"]),
                "selected_prediction": value,
            }

        results = []
        job = None
        if case == "mixed":
            instance = json.loads((ROOT / "examples/scheduling/competition.json").read_bytes())
            planning = json.loads((ROOT / "examples/planning/capacity-demo.json").read_bytes())
            job = http("/api/v1/jobs/scheduling", {"instance": instance})["data"]
            with ThreadPoolExecutor(max_workers=2) as pool:
                pending = [
                    pool.submit(prediction),
                    pool.submit(http, "/api/v1/planning/capacity", {"scenario": planning}),
                ]
                results.append(pending[0].result())
                for item in pending[1:]:
                    item.result()
            while job["status"] in ("RUNNING", "QUEUED"):
                time.sleep(0.25)
                job = http(job["polling_url"])["data"]
            assert job["status"] == "SUCCEEDED", job
            assert http(job["result_url"])["data"]["result"]["evaluation"]["verification"][
                "feasible"
            ]
        else:
            for _ in range(repeats):
                results.append(prediction())
        counters = json.loads(docker("exec", name, "python", "-c", COUNTERS))
        docker(
            "exec",
            name,
            "python",
            "-c",
            "from pathlib import Path; Path('/tmp/measure-stop').touch()",
        )
        sampled = json.loads(
            docker(
                "exec",
                name,
                "python",
                "-c",
                "from pathlib import Path; print(Path('/tmp/measure-result.json').read_text())",
            )
        )
        counters.update(sampled)
        assert counters["peak_bytes"] is not None, "A real kernel peak counter is required"
        idle_after = docker(
            "stats", "--no-stream", "--format", "{{.MemUsage}} | {{.CPUPerc}}", name
        )
        state = json.loads(docker("inspect", "--format", "{{json .State}}", name))
        assert not state["OOMKilled"]
        return {
            "case": case,
            "readiness_seconds": readiness,
            "idle_before": idle_before,
            "idle_after": idle_after,
            "memory": counters,
            "requests": results,
            "median_http_seconds": statistics.median(r["http_seconds"] for r in results),
            "max_http_seconds": max(r["http_seconds"] for r in results),
            "native_job_succeeded": job is not None,
        }
    finally:
        docker("stop", "--time", "30", name, check=False)
        docker("rm", name, check=False)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True)
    parser.add_argument("--automatic", action="store_true")
    parser.add_argument("--memory", default="1g")
    parser.add_argument("--repeats", type=int, default=3, choices=range(1, 6))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = {
        "image": args.image,
        "image_id": docker("image", "inspect", "--format", "{{.Id}}", args.image),
        "image_bytes": int(docker("image", "inspect", "--format", "{{.Size}}", args.image)),
        "automatic": args.automatic,
        "cpu_limit": 1,
        "memory_limit": args.memory,
        "repeats": args.repeats,
        "workloads": [],
    }
    for case in ("history", "fallback", "comparison", "mixed"):
        measured = workload(args.image, args.automatic, case, args.memory, args.repeats)
        result["workloads"].append(measured)
        print(json.dumps(measured), flush=True)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
