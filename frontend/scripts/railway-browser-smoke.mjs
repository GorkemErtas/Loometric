import { spawnSync } from "node:child_process";
import { randomUUID } from "node:crypto";
import { createServer, request } from "node:http";
import { resolve } from "node:path";
import { chromium, expect } from "@playwright/test";

// Local Docker only. This loopback proxy simulates Railway's TLS termination/Host
// on an HTTP loopback browser origin; it is test infrastructure, never shipped.
const name = `loometric-browser-${randomUUID().slice(0, 12)}`;
const image = process.argv[2] ?? "loometric:railway";
function docker(...args) {
  const result = spawnSync("docker", args, { encoding: "utf8", windowsHide: true });
  if (result.status !== 0) throw new Error(result.stderr || "Local Docker command failed");
  return result.stdout.trim();
}
let browser;
let proxy;
let navigationSource;
try {
  docker(
    "run",
    "-d",
    "--name",
    name,
    "--memory",
    "1g",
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
    image,
  );
  let port;
  for (let attempt = 0; ; attempt++) {
    const binding = docker("port", name, "8123/tcp");
    if (binding.includes(":")) {
      port = Number(binding.split(":").at(-1));
      break;
    }
    if (attempt > 100) throw new Error("Container port publication deadline exceeded");
    await new Promise((done) => setTimeout(done, 100));
  }
  for (let attempt = 0; ; attempt++) {
    try {
      const status = await new Promise((done, reject) => {
        const probe = request(
          {
            hostname: "127.0.0.1",
            port,
            path: "/healthz",
            headers: { Host: "healthcheck.railway.app" },
          },
          (response) => {
            response.resume();
            done(response.statusCode);
          },
        );
        probe.on("error", reject);
        probe.end();
      });
      if (status === 200) break;
    } catch {
      /* Await this owned container. */
    }
    if (attempt > 100) throw new Error("Container startup deadline exceeded");
    await new Promise((done) => setTimeout(done, 100));
  }
  let origin = "";
  proxy = createServer((incoming, outgoing) => {
    const headers = { ...incoming.headers, host: "demo.example" };
    if (headers.origin === origin) headers.origin = "https://demo.example";
    const upstream = request(
      { hostname: "127.0.0.1", port, path: incoming.url, method: incoming.method, headers },
      (response) => {
        outgoing.writeHead(response.statusCode ?? 502, response.headers);
        response.pipe(outgoing);
      },
    );
    upstream.on("error", () => outgoing.destroy());
    incoming.pipe(upstream);
  });
  await new Promise((done) => proxy.listen(0, "127.0.0.1", done));
  origin = `http://127.0.0.1:${proxy.address().port}`;
  navigationSource = createServer((_incoming, outgoing) => {
    outgoing.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
    outgoing.end(
      `<a href="${origin}/#/predictions">Open demo</a>` +
        `<a href="${origin}/api/v1/capabilities">Open API</a>`,
    );
  });
  await new Promise((done) => navigationSource.listen(0, "127.0.0.1", done));
  browser = await chromium.launch({
    channel: process.platform === "win32" ? "msedge" : "chromium",
  });
  const page = await browser.newPage({ viewport: { width: 1440, height: 1050 } });
  const errors = [];
  const requests = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("request", (req) => {
    if (req.url().includes("/api/")) {
      requests.push(req.url());
      expect(req.headers().authorization).toBeUndefined();
      expect(req.headers().cookie).toBeUndefined();
      expect(new URL(req.url()).origin).toBe(origin);
    }
  });
  expect((await page.goto(`${origin}/#/predictions`)).status()).toBe(200);
  await expect(page.locator("html")).toHaveAttribute("lang", "tr-TR");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Yapay zekâ tahminleri");
  const navigation = [];
  for (const [hostname, site] of [
    ["127.0.0.1", "same-site"],
    ["localhost", "cross-site"],
  ]) {
    const source = `http://${hostname}:${navigationSource.address().port}`;
    await page.goto(source);
    const denied = page.waitForResponse((response) =>
      response.url().endsWith("/api/v1/capabilities"),
    );
    await page.getByRole("link", { name: "Open API", exact: true }).click();
    const deniedResponse = await denied;
    expect(deniedResponse.status()).toBe(403);
    expect((await deniedResponse.json()).error.code).toBe("ORIGIN_REJECTED");
    await page.goto(source);
    const opened = page.waitForResponse(
      (response) =>
        response.request().isNavigationRequest() && new URL(response.url()).origin === origin,
    );
    await page.getByRole("link", { name: "Open demo", exact: true }).click();
    const openedResponse = await opened;
    expect(openedResponse.status()).toBe(200);
    const navigationHeaders = await openedResponse.request().allHeaders();
    expect(navigationHeaders["sec-fetch-site"]).toBe(site);
    expect(navigationHeaders["sec-fetch-mode"]).toBe("navigate");
    expect(navigationHeaders["sec-fetch-dest"]).toBe("document");
    expect(navigationHeaders.origin).toBeUndefined();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Yapay zekâ tahminleri");
    navigation.push({ site, document: 200, api: 403 });
  }
  const capacity = page.waitForResponse((r) => r.url().endsWith("/api/v1/planning/capacity"));
  await page.getByRole("button", { name: "Portföy demosuna bağlan" }).click();
  expect((await capacity).status()).toBe(200);
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await page.getByRole("button", { name: "English" }).click();
  await expect(page.getByText("Local API response loaded", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Model", { exact: true })).toHaveCount(0);
  await page.locator("summary").filter({ hasText: "Optional mature history" }).click();
  for (const [label, value] of [
    ["Mature history count", "7"],
    ["Uncensored history count", "4"],
    ["Recent uncensored attainment mean", "0.85"],
    ["Recent uncensored attainment standard deviation", "0.1"],
    ["Latest mature report age (hours)", "16"],
  ])
    await page.getByLabel(label, { exact: true }).fill(value);
  await page.getByLabel("I am testing hypothetical synthetic pre-shift conditions.").check();
  const prediction = page.waitForResponse((r) => r.url().endsWith("/api/v1/predictions/automatic"));
  await page.getByRole("button", { name: "Predict", exact: true }).click();
  const response = await prediction;
  expect(response.status()).toBe(200);
  const result = (await response.json()).data;
  expect(result.results.map((r) => r.prediction)).toEqual([0.834534223925279]);
  expect(result.differences).toHaveLength(0);
  expect(result.serving.executed_models).toEqual(["history_boost"]);
  expect(Object.keys(result.historical_comparisons.metrics.baseline)).toHaveLength(5);
  await expect(
    page.getByRole("region", { name: "Matched held-out model metrics" }).getByRole("row"),
  ).toHaveCount(11);
  expect(result.promotion_decision).toBe("NO_ML_PROMOTION");
  await expect(page.getByRole("article", { name: "History Boost result" })).toContainText(
    "0.83453",
  );
  await page.getByLabel("Latest mature report age (hours)", { exact: true }).fill("73");
  const fallbackResponse = page.waitForResponse((r) =>
    r.url().endsWith("/api/v1/predictions/automatic"),
  );
  await page.getByRole("button", { name: "Predict", exact: true }).click();
  const fallback = await (await fallbackResponse).json();
  expect(fallback.data.serving.executed_models).toEqual(["rf_physics"]);
  expect(fallback.data.results[0].prediction).toBe(0.8919168184750277);
  await expect(page.getByRole("article", { name: "RF Physics result" })).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("button", { name: "Türkçe" }).click();
  await expect(page.locator("html")).toHaveAttribute("lang", "tr-TR");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await expect(page.getByRole("button", { name: "Portföy demosuna bağlan" })).toBeVisible();
  await page.screenshot({ path: resolve("..", ".tmp", "railway-mobile.png"), fullPage: true });
  expect(await page.evaluate(() => Object.keys(localStorage))).toEqual(["loometric.language"]);
  expect(await page.evaluate(() => sessionStorage.length)).toBe(0);
  expect(errors).toEqual([]);
  console.log(
    JSON.stringify({
      browser: "passed",
      navigation,
      executedModels: 1,
      historicalModels: 5,
      differences: 0,
      turkishDefault: true,
      localeSwitch: true,
      mobile: true,
      sameOriginRequests: requests.length,
      frontendSecrets: false,
    }),
  );
} finally {
  await browser?.close();
  await new Promise((done) => (navigationSource ? navigationSource.close(done) : done()));
  await new Promise((done) => (proxy ? proxy.close(done) : done()));
  docker("rm", "-f", name);
}
