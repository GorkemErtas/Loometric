"""Automatic serving preserves frozen predictions and never loads unselected legacy models."""

import json

import pytest
from pydantic import ValidationError
from test_history_v3 import (
    READY,
    body,
)
from test_history_v3 import (
    history_bundle as history_bundle,
)
from test_history_v3 import (
    private_history_model as private_history_model,
)

from loometric.api.automatic_prediction import (
    AutomaticPredictionRequest,
    predict_automatic,
    selected_model,
)
from loometric.api.codec import decode_body
from loometric.api.settings import default_limits
from loometric.experimental_ml import artifacts
from loometric.experimental_ml.artifacts import ArtifactError
from loometric.experimental_ml_v2 import serving


def request(history=None):
    raw = body(history=READY if history is None else history)
    raw.pop("models")
    return AutomaticPredictionRequest.model_validate(decode_body(json.dumps(raw), default_limits()))


@pytest.mark.parametrize(
    "history,expected",
    [
        (READY, "history_boost"),
        ({**READY, "history_age_hours": 72}, "history_boost"),
        ({**READY, "history_age_hours": 72.5}, "rf_physics"),
        ({}, "rf_physics"),
        ({"history_count": 1, "uncensored_history_count": 1, "history_age_hours": 2}, "rf_physics"),
    ],
)
def test_selection_depends_only_on_valid_mature_context(history, expected):
    assert selected_model(request(history).history) == expected


def test_client_cannot_select_models_or_claim_real_data():
    raw = body()
    with pytest.raises(ValidationError):
        AutomaticPredictionRequest.model_validate(raw)
    raw.pop("models")
    for change in ({"synthetic": False}, {"schema_version": True}, {"history": {"actual": 1}}):
        with pytest.raises(ValidationError):
            AutomaticPredictionRequest.model_validate({**raw, **change})


def test_metadata_only_loading_needs_no_legacy_executable_and_preserves_digest(private_bundle):
    directory, receipt = private_bundle
    for name in ("random_forest.joblib", "histogram_gradient_boosting.joblib", "grouped_mean.json"):
        (directory / name).unlink()
    metadata, loaded = artifacts.load_trusted(receipt, directory=directory, models=())
    assert loaded == {} and metadata["promotion_decision"] == "NO_ML_PROMOTION"
    with pytest.raises(ArtifactError):
        artifacts.load_trusted(receipt, directory=directory)
    path = directory / "metadata.json"
    path.write_bytes(path.read_bytes() + b"tamper")
    with pytest.raises(ArtifactError):
        artifacts.load_trusted(receipt, directory=directory, models=())


def test_selected_legacy_model_only_deserializes_its_verified_bytes(private_bundle, monkeypatch):
    import joblib

    directory, receipt = private_bundle
    (directory / "histogram_gradient_boosting.joblib").unlink()
    (directory / "grouped_mean.json").unlink()
    original = joblib.load
    calls = []

    def observed(buffer):
        calls.append(buffer.getvalue())
        return original(buffer)

    monkeypatch.setattr(joblib, "load", observed)
    _, models = artifacts.load_trusted(receipt, directory=directory, models=("random_forest",))
    assert list(models) == ["random_forest"] and len(calls) == 1
    assert calls[0] == (directory / "random_forest.joblib").read_bytes()
    with pytest.raises(ArtifactError):
        artifacts.load_trusted(receipt, directory=directory, models=("unknown",))


@pytest.mark.parametrize("history,name", [(READY, "history_boost"), ({}, "rf_physics")])
def test_only_selected_path_executes_and_historical_metrics_need_no_predictions(
    history, name, history_bundle, publication_fixture, private_v2_bundle, monkeypatch
):
    original = artifacts.load_trusted
    selected = []

    def load(receipt, *, models=None):
        selected.append(models)
        return original(receipt, directory=publication_fixture["directory"], models=models)

    monkeypatch.setattr(artifacts, "load_trusted", load)
    original_fallback = serving.load_experimental_model
    fallback_calls = []

    def fallback(contract):
        fallback_calls.append(True)
        return original_fallback(contract)

    monkeypatch.setattr(serving, "load_experimental_model", fallback)
    result = predict_automatic(request(history), publication_fixture["receipt"])
    assert selected == [()]
    assert len(fallback_calls) == (name == "rf_physics")
    assert [r["model"] for r in result["results"]] == [name]
    assert result["serving"]["executed_models"] == [name]
    assert len(result["historical_comparisons"]["metrics"]["baseline"]) == 5
    assert result["promotion_decision"] == "NO_ML_PROMOTION"
    assert not result["capacity_application_authorized"]


def test_artifact_failure_does_not_trigger_fallback(
    history_bundle, publication_fixture, monkeypatch
):
    _, metadata, _ = artifacts.verified_bundle(
        publication_fixture["directory"], publication_fixture["receipt"], models=()
    )
    monkeypatch.setattr(artifacts, "load_trusted", lambda *a, **k: (metadata, {}))
    monkeypatch.setattr(
        serving, "load_experimental_model", lambda *a: pytest.fail("Fallback bypass")
    )
    (history_bundle[0] / "metadata.json").write_bytes(b"tampered")
    with pytest.raises(ArtifactError):
        predict_automatic(request(), publication_fixture["receipt"])
