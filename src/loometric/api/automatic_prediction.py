"""History-first experimental serving; fallback is only for unavailable mature context."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from loometric.api.prediction_schemas import SyntheticInputs
from loometric.api.prediction_schemas_v2 import SyntheticPredictionRequestV2
from loometric.api.prediction_schemas_v3 import MatureHistory, SyntheticPredictionRequestV3


class AutomaticPredictionRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    schema_version: Literal[3]
    synthetic: Literal[True]
    prediction_context: Literal["HYPOTHETICAL_PRE_SHIFT"]
    inputs: SyntheticInputs
    history: MatureHistory = Field(default_factory=MatureHistory)

    @model_validator(mode="before")
    @classmethod
    def declarations(cls, value):
        if isinstance(value, dict) and (
            type(value.get("schema_version")) is not int or value.get("synthetic") is not True
        ):
            raise ValueError("Explicit version and synthetic declaration required")
        return value


def selected_model(history: MatureHistory) -> str:
    ready = (
        history.uncensored_history_count >= 2
        and history.recent_attainment_mean is not None
        and history.history_age_hours is not None
        and history.history_age_hours <= 72
    )
    return "history_boost" if ready else "rf_physics"


def predict_automatic(request: AutomaticPredictionRequest, receipt: str) -> dict:
    from loometric.experimental_ml.artifacts import load_trusted
    from loometric.experimental_ml_v2.serving import load_experimental_model
    from loometric.final_candidate.artifacts import trusted_policy, verified_bundle
    from loometric.final_candidate.inference import predict_v3

    name = selected_model(request.history)
    contract = SyntheticPredictionRequestV3.model_construct(
        schema_version=3,
        synthetic=True,
        prediction_context=request.prediction_context,
        inputs=request.inputs,
        history=request.history,
        models=[name],
    )
    metadata, models = load_trusted(receipt, models=())
    research = None
    if name == "rf_physics":
        legacy = SyntheticPredictionRequestV2.model_construct(
            schema_version=2,
            synthetic=True,
            prediction_context=request.prediction_context,
            inputs=request.inputs,
            models=[name],
        )
        research = load_experimental_model(legacy)[1]
    # An integrity/configuration error is never a reason to fall back to another estimator.
    response = predict_v3(contract, metadata, models, receipt, research)
    history_metadata, _ = verified_bundle()
    comparisons = history_metadata["comparisons"]
    response["historical_comparisons"] = {
        "experiment_id": "EXP-010",
        "manifest_sha256": trusted_policy()["manifest_sha256"],
        "fresh_validation": False,
        "training_rows": history_metadata["training"]["fit_rows"],
        "metrics": comparisons,
    }
    response["results"][0]["matched_metrics"] = {
        condition: comparisons[condition][name] for condition in ("baseline", "disruption")
    }
    response["serving"] = {
        "policy": "history-first-rf-fallback-v1",
        "selected_model": name,
        "reason": "MATURE_HISTORY_AVAILABLE"
        if name == "history_boost"
        else "MATURE_HISTORY_UNAVAILABLE",
        "executed_models": [name],
    }
    return response
