import { expect, test } from "@playwright/test";

/**
 * The installable app: a manifest, and a service worker (production builds) that keeps what this
 * device has seen. What it serves with the servers down was verified by stopping the web and API
 * servers for real (Playwright's setOffline does not reliably cut a service worker's own network
 * in Chromium, so this test checks what the worker saved instead).
 */
test("the app is installable and keeps the pages and data this device opened", async ({ page }) => {
  const manifest = await (await page.request.get("/manifest.webmanifest")).json();
  expect(manifest.start_url).toBe("/dashboard");
  expect(manifest.icons.map((i: { purpose: string }) => i.purpose)).toContain("maskable");
  expect((await page.request.get("/offline.html")).ok()).toBeTruthy();

  await page.goto("/dashboard");
  const controlled = () =>
    page.waitForFunction(() => navigator.serviceWorker.controller !== null, null, {
      timeout: 30_000,
    });
  await controlled().catch(async () => {
    await page.reload(); // the first visit installs the worker; it controls the next navigation
    await controlled();
  });
  await page.reload();
  await page.waitForLoadState("networkidle");

  const saved = await page.evaluate(async () => {
    const urls: string[] = [];
    for (const name of await caches.keys()) {
      for (const request of await (await caches.open(name)).keys()) urls.push(request.url);
    }
    return urls;
  });
  expect(saved.some((u) => u.endsWith("/offline.html"))).toBeTruthy();
  expect(saved.some((u) => u.endsWith("/dashboard"))).toBeTruthy();
  expect(saved.some((u) => u.includes("/api/v1/"))).toBeTruthy(); // the dashboard's data
  expect(saved.some((u) => u.includes("/api/v1/mcp") || u.endsWith("/report"))).toBeFalsy();
});
