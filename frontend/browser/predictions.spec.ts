import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

const origin = process.env.LOOMETRIC_BROWSER_ORIGIN;
const token = process.env.LOOMETRIC_BROWSER_TOKEN;
if (!origin || !token) throw new Error("Use the owned browser harness.");

async function connect(page: Page) {
  await page.goto("/#/predictions");
  await page.getByRole("button", { name: "Configure API" }).click();
  await page.getByLabel("API origin").fill(origin ?? "");
  await page.getByLabel("Bearer token").fill(token ?? "");
  await page.getByRole("button", { name: "Connect & load capacity" }).click();
  await expect(page.getByText("Local API response loaded", { exact: true })).toBeVisible();
  await page.getByLabel("I am testing hypothetical synthetic pre-shift conditions.").check();
}

async function predict(page: Page) {
  expect(
    await page
      .locator(".prediction-form input:invalid, .prediction-form select:invalid")
      .evaluateAll((nodes) =>
        nodes.map((node) => ({
          label: node.getAttribute("id"),
          reason: (node as HTMLInputElement).validationMessage,
        })),
      ),
  ).toEqual([]);
  const pending = page.waitForResponse((r) => r.url().endsWith("/api/v1/predictions/automatic"));
  await page.getByRole("button", { name: "Predict", exact: true }).click();
  const response = await pending;
  expect(response.status()).toBe(200);
  return (await response.json()).data;
}

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("loometric.language", "en-US"));
});

test("automatic primary/fallback, archived evidence and physical abstention", async ({ page }) => {
  test.setTimeout(90000);
  const bodies: Record<string, unknown>[] = [];
  page.on("request", (r) => {
    if (r.url().endsWith("/predictions/automatic")) bodies.push(r.postDataJSON());
  });
  await connect(page);
  await expect(page.getByLabel("Model", { exact: true })).toHaveCount(0);
  const fallback = await predict(page);
  expect(fallback.serving.executed_models).toEqual(["rf_physics"]);
  expect(fallback.results[0].prediction).toBe(0.8919168184750277);
  await expect(
    page.getByRole("region", { name: "Matched held-out model metrics" }).getByRole("row"),
  ).toHaveCount(11);
  await expect(page.getByText(/Archived benchmark metrics, not predictions/)).toBeVisible();
  await expect(page.getByRole("article")).toHaveCount(1);
  await page.getByRole("button", { name: "Use as scenario baseline" }).click();
  await page.locator("summary").filter({ hasText: "Optional mature history" }).click();
  for (const [label, value] of [
    ["Mature history count", "7"],
    ["Uncensored history count", "4"],
    ["Recent uncensored attainment mean", "0.85"],
    ["Recent uncensored attainment standard deviation", "0.1"],
    ["Latest mature report age (hours)", "16"],
  ] as const)
    await page.getByLabel(label, { exact: true }).fill(value);
  const primary = await predict(page);
  expect(primary.serving.executed_models).toEqual(["history_boost"]);
  expect(primary.results[0].prediction).toBe(0.834534223925279);
  expect(primary.differences).toHaveLength(0);
  await expect(page.getByText(/The selected model changed with historical context/)).toBeVisible();
  await expect(page.getByRole("article", { name: "History Boost result" })).toContainText(
    "0.83453",
  );
  await page.getByLabel("Latest mature report age (hours)", { exact: true }).fill("73");
  expect((await predict(page)).serving.executed_models).toEqual(["rf_physics"]);
  await page.getByLabel("Planned workers", { exact: true }).fill("0");
  expect((await predict(page)).results[0].prediction).toBeNull();
  expect(bodies.every((body) => !("models" in body))).toBe(true);
  expect(await page.evaluate(() => localStorage.length + sessionStorage.length)).toBe(1);
  expect(await page.content()).not.toContain(token);
});

test("automatic result remains accessible on desktop and mobile", async ({ page }) => {
  await connect(page);
  await predict(page);
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(
      true,
    );
    const result = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21aa"])
      .analyze();
    expect(result.violations.map((r) => r.id)).toEqual([]);
  }
});
