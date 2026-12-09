import captured from "../fixtures/experimental-prediction.response.json?raw";
import capturedV2 from "../fixtures/experimental-prediction-v2.response.json?raw";
import capturedV3 from "../fixtures/experimental-prediction-v3.response.json?raw";
import {
  emptyHistory,
  legacyModelNames,
  type MatureHistory,
  type ModelName,
  type PredictionInputs,
} from "../src/domain/predictions";

// Captured from the real Windows-guarded API, not bundled into application code.
export function capturedResponse(
  inputs?: PredictionInputs,
  selected: readonly ModelName[] = legacyModelNames.filter((name) => name !== "rf_physics"),
) {
  const raw = JSON.parse(captured);
  if (inputs) raw.data.inputs = inputs;
  raw.data.results = raw.data.results.filter((r: { model: ModelName }) =>
    selected.includes(r.model),
  );
  raw.data.differences = raw.data.differences.filter(
    (d: { left: ModelName; right: ModelName }) =>
      selected.includes(d.left) && selected.includes(d.right),
  );
  return raw;
}

// Captured from the guarded v2 endpoint with all four actual estimators.
export function capturedV2Response(
  inputs?: PredictionInputs,
  selected: readonly ModelName[] = legacyModelNames,
) {
  const raw = JSON.parse(capturedV2);
  if (inputs) raw.data.inputs = inputs;
  raw.data.results = selected.map((name) =>
    raw.data.results.find((r: { model: ModelName }) => r.model === name),
  );
  raw.data.differences = raw.data.differences.filter(
    (d: { left: ModelName; right: ModelName }) =>
      selected.includes(d.left) && selected.includes(d.right),
  );
  if (!selected.includes("rf_physics")) raw.data.provenance.research_candidate = null;
  return raw;
}

// Real five-model local inference with explicitly hypothetical mature context.
export function capturedV3Response() {
  return JSON.parse(capturedV3);
}

// Reuses the actual retained estimator outputs/metrics, projecting the new one-result contract.
export function capturedAutomaticResponse(
  inputs?: PredictionInputs,
  history: MatureHistory = emptyHistory,
) {
  const raw = capturedV3Response();
  const all = raw.data.results;
  const ready =
    history.uncensored_history_count >= 2 &&
    history.history_age_hours !== null &&
    history.history_age_hours <= 72;
  const model = ready ? "history_boost" : "rf_physics";
  raw.data.historical_comparisons = {
    experiment_id: "EXP-010",
    fresh_validation: false,
    manifest_sha256: raw.data.provenance.history_candidate.manifest_sha256,
    training_rows: 5700,
    metrics: Object.fromEntries(
      ["baseline", "disruption"].map((condition) => [
        condition,
        Object.fromEntries(
          all.map((r: { model: string; matched_metrics: Record<string, unknown> }) => [
            r.model,
            r.matched_metrics[condition],
          ]),
        ),
      ]),
    ),
  };
  raw.data.results = all.filter((r: { model: string }) => r.model === model);
  raw.data.differences = [];
  raw.data.history = history;
  if (inputs) raw.data.inputs = inputs;
  raw.data.provenance.history_candidate = ready ? raw.data.provenance.history_candidate : null;
  raw.data.provenance.research_candidate = ready ? null : raw.data.provenance.research_candidate;
  raw.data.serving = {
    policy: "history-first-rf-fallback-v1",
    selected_model: model,
    reason: ready ? "MATURE_HISTORY_AVAILABLE" : "MATURE_HISTORY_UNAVAILABLE",
    executed_models: [model],
  };
  return raw;
}
