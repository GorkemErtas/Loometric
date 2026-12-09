import { expect, it, vi } from "vitest";
import { ApiClient } from "../src/api/client";
import { parseExact } from "../src/domain/json";
import { emptyHistory, initialInputs, predictionReport } from "../src/domain/predictions";
import { capturedAutomaticResponse, capturedV3Response } from "./prediction-fixtures";

const adapt = (raw: unknown) => predictionReport(parseExact(JSON.stringify(raw)));
const ready = {
  recent_attainment_mean: 0.85,
  recent_attainment_std: 0.1,
  history_count: 7,
  uncensored_history_count: 4,
  history_age_hours: 16,
};

it("decodes exactly one selected model and five archived comparisons in either branch", () => {
  for (const history of [ready, emptyHistory]) {
    const r = adapt(capturedAutomaticResponse(initialInputs, history).data);
    expect(r.results).toHaveLength(1);
    expect(r.historicalComparisons).toHaveLength(5);
    expect(r.serving?.model).toBe(history === ready ? "history_boost" : "rf_physics");
    expect(r.differences).toHaveLength(0);
  }
});

it.each([
  (r: ReturnType<typeof capturedAutomaticResponse>) => {
    r.data.serving.selected_model = "random_forest";
  },
  (r: ReturnType<typeof capturedAutomaticResponse>) => {
    r.data.serving.executed_models.push("grouped_mean");
  },
  (r: ReturnType<typeof capturedAutomaticResponse>) => {
    r.data.serving.reason = "ARTIFACT_ERROR";
  },
  (r: ReturnType<typeof capturedAutomaticResponse>) => {
    r.data.historical_comparisons.fresh_validation = true;
  },
  (r: ReturnType<typeof capturedAutomaticResponse>) => {
    r.data.historical_comparisons.manifest_sha256 = "0".repeat(64);
  },
  (r: ReturnType<typeof capturedAutomaticResponse>) => {
    delete r.data.historical_comparisons.metrics.baseline.random_forest;
  },
])("rejects altered selection or historical provenance", (change) => {
  const raw = capturedAutomaticResponse();
  change(raw);
  expect(() => adapt(raw.data)).toThrow();
});

it("sends a closed automatic request without a model selector and rejects a legacy response", async () => {
  const token = crypto.randomUUID().replaceAll("-", "");
  const transport = vi.fn<typeof fetch>(
    async () => new Response(JSON.stringify(capturedAutomaticResponse())),
  );
  const api = new ApiClient("http://127.0.0.1:8000", token, transport);
  await api.predictAutomatic(initialInputs);
  const [url, options] = transport.mock.calls[0] ?? [];
  expect(url).toBe("http://127.0.0.1:8000/api/v1/predictions/automatic");
  expect(JSON.parse(String(options?.body))).not.toHaveProperty("models");
  transport.mockResolvedValue(new Response(JSON.stringify(capturedV3Response())));
  await expect(api.predictAutomatic(initialInputs)).rejects.toMatchObject({ kind: "contract" });
});
