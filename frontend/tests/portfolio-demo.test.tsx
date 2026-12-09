import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "../src/App";
import { ApiClient, isPortfolioDemo } from "../src/api/client";
import { languageStorageKey } from "../src/i18n/locale";

afterEach(() => {
  document.querySelector('meta[name="loometric-demo"]')?.remove();
  localStorage.removeItem(languageStorageKey);
  vi.unstubAllGlobals();
});

function enableDemo() {
  const meta = document.createElement("meta");
  meta.name = "loometric-demo";
  meta.content = "public";
  document.head.append(meta);
}

it("requires a server-rendered public flag and same-origin for credential-free access", () => {
  expect(isPortfolioDemo()).toBe(false);
  expect(() => new ApiClient(window.location.origin, "")).toThrow();
  enableDemo();
  expect(isPortfolioDemo()).toBe(true);
  expect(() => new ApiClient(window.location.origin, "")).not.toThrow();
  expect(() => new ApiClient("http://127.0.0.1:8124", "")).toThrow();
});

it("sends no credential, cookie or stored session in portfolio mode and handles rate limits", async () => {
  enableDemo();
  const transport = vi.fn<typeof fetch>(
    async () =>
      new Response(
        JSON.stringify({
          request_id: "00000000-0000-4000-8000-000000000001",
          error: { code: "DEMO_RATE_LIMITED" },
        }),
        { status: 429, headers: { "Retry-After": "10" } },
      ),
  );
  const client = new ApiClient(window.location.origin, "", transport);
  await expect(client.capabilities()).rejects.toMatchObject({ kind: "busy", retryAfterMs: 10000 });
  expect(transport.mock.calls[0]?.[1]).toMatchObject({ credentials: "omit", redirect: "error" });
  expect(transport.mock.calls[0]?.[1]?.headers).not.toHaveProperty("Authorization");
  client.disconnect();
  await expect(client.health()).rejects.toMatchObject({ kind: "cancelled" });
});

it("offers the Turkish portfolio connection and keeps English selectable without a token form", async () => {
  enableDemo();
  localStorage.removeItem(languageStorageKey);
  const transport = vi.fn<typeof fetch>(async () => new Response("{}", { status: 503 }));
  vi.stubGlobal("fetch", transport);
  render(<App />);
  fireEvent.click(screen.getByRole("button", { name: "Portföy demosuna bağlan" }));
  await waitFor(() => expect(transport).toHaveBeenCalled());
  expect(screen.queryByLabelText("Bearer token")).not.toBeInTheDocument();
  expect(transport.mock.calls[0]?.[1]?.headers).not.toHaveProperty("Authorization");
  fireEvent.click(screen.getByRole("button", { name: "English" }));
  expect(screen.getByRole("button", { name: "Connect to portfolio demo" })).toBeVisible();
});
