"""Read-only, bounded all-five-model parity gate; never fits or republishes models."""

import argparse
import copy
import json
import math
import platform
from importlib.resources import files
from pathlib import Path

from loometric.api.prediction_service import PredictionService
from loometric.runtime.compatibility import policy, verify_inventory

ROOT = Path(__file__).resolve().parents[3]


def capture_cases() -> list[dict]:
    base = json.loads((ROOT / "examples/api/synthetic-prediction-v3.json").read_bytes())
    cases = [{"name": "sewing", "request": base}]
    for name, changes in (
        ("cutting", {"stage": "cutting"}),
        ("finishing", {"stage": "finishing", "shift_kind": "evening", "weekday": 6}),
        ("no-machine", {"planned_machine_available": False}),
        ("zero-workers", {"planned_workers": 0}),
        ("fractional-standard", {"standard_worker_minutes_per_piece": 4.25}),
        ("unseen-stage", {"stage": "unknown"}),
    ):
        body = copy.deepcopy(base)
        body["inputs"].update(changes)
        cases.append({"name": name, "request": body})
    for name, history in (
        ("missing-history", {}),
        (
            "stale-history",
            {
                **base["history"],
                "history_age_hours": 73,
            },
        ),
    ):
        body = copy.deepcopy(base)
        body["history"] = history
        cases.append({"name": name, "request": body})
    for version in (1, 2):
        body = copy.deepcopy(base)
        body["schema_version"] = version
        body["models"] = base["models"][: 3 if version == 1 else 4]
        del body["history"]
        cases.append({"name": f"legacy-v{version}", "request": body})
    return cases


def inference(body: dict) -> tuple[dict, dict]:
    report = PredictionService()._execute(json.dumps(body), body["schema_version"])
    execution = report.pop("execution")
    return report, execution


def assert_parity(actual: object, expected: object, path: str = "report") -> float:
    """Compare the full inference contract; only floating outputs use absolute tolerance."""
    if isinstance(expected, float):
        if type(actual) not in (int, float) or not math.isfinite(actual):
            raise ValueError(f"PARITY_FAILED: {path}")
        error = abs(actual - expected)
        if error > 1e-12:
            raise ValueError(f"PARITY_FAILED: {path}")
        return error
    if type(actual) is not type(expected):
        raise ValueError(f"PARITY_FAILED: {path}")
    if isinstance(expected, dict):
        if actual.keys() != expected.keys():
            raise ValueError(f"PARITY_FAILED: {path}")
        return max(
            (assert_parity(actual[k], v, f"{path}.{k}") for k, v in expected.items()), default=0
        )
    if isinstance(expected, list):
        if len(actual) != len(expected):
            raise ValueError(f"PARITY_FAILED: {path}")
        return max(
            (assert_parity(a, b, path) for a, b in zip(actual, expected, strict=True)), default=0
        )
    if actual != expected:
        raise ValueError(f"PARITY_FAILED: {path}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture-windows", action="store_true")
    parser.add_argument("--automatic", action="store_true")
    args = parser.parse_args()
    verify_inventory(ROOT)
    fixture_path = files("loometric.runtime").joinpath("prediction_parity.json")
    if args.capture_windows:
        from loometric.synthetic_training.artifacts import environment

        if platform.system() != "Windows" or environment() != policy()["source_environment"]:
            raise ValueError("ORIGINAL_VERIFIED_WINDOWS_ENVIRONMENT_REQUIRED")
        cases = capture_cases()
        for case in cases:
            case["expected"], _ = inference(case["request"])
        fixture = {"schema_version": 1, "source_environment": environment(), "cases": cases}
        with Path(str(fixture_path)).open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(fixture, stream, sort_keys=True, separators=(",", ":"), allow_nan=False)
            stream.write("\n")
        print(json.dumps({"captured_windows_cases": len(cases), "training_performed": False}))
        return 0
    fixture = json.loads(fixture_path.read_bytes())
    if fixture["source_environment"] != policy()["source_environment"]:
        raise ValueError("PINNED_SOURCE_ENVIRONMENT_REQUIRED")
    max_error = 0.0
    checked = 0
    for case in fixture["cases"]:
        if args.automatic:
            if case["request"]["schema_version"] != 3:
                continue
            body = {k: v for k, v in case["request"].items() if k != "models"}
            actual = PredictionService()._execute(json.dumps(body), "automatic")
            history = body["history"]
            name = (
                "history_boost"
                if (
                    history.get("uncensored_history_count", 0) >= 2
                    and history.get("history_age_hours", 8760) <= 72
                )
                else "rf_physics"
            )
            assert actual["serving"]["executed_models"] == [name]
            assert actual["differences"] == []
            expected = next(r for r in case["expected"]["results"] if r["model"] == name)
            selected = actual["results"][0]
            # The automatic path also carries the full archived comparison table.
            for field, value in expected.items():
                if field != "matched_metrics":
                    max_error = max(max_error, assert_parity(selected[field], value, field))
            assert actual["promotion_decision"] == "NO_ML_PROMOTION"
            print(json.dumps({"case": case["name"], "passed": True, "selected": name}))
            checked += 1
            continue
        actual, execution = inference(case["request"])
        max_error = max(max_error, assert_parity(actual, case["expected"], case["name"]))
        print(json.dumps({"case": case["name"], "passed": True, "execution": execution}))
        checked += 1
    print(
        json.dumps(
            {
                "parity_cases": checked,
                "max_absolute_error": max_error,
                "tolerance": 1e-12,
                "training_performed": False,
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
