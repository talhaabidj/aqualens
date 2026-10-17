import { expect, test } from "@playwright/test";

/**
 * The Content-Security-Policy is sent and nothing on the main pages breaks it: every map tile,
 * glyph, imagery and API request the pages make is on the allowed list in next.config.ts.
 */
const PAGES = ["/", "/dashboard", "/monitor", "/sessions", "/verified", "/verified/releases/1.1.0"];

test("pages send the security headers", async ({ request }) => {
  const response = await request.get("/");
  const headers = response.headers();
  expect(headers["content-security-policy"]).toContain("default-src 'self'");
  expect(headers["content-security-policy"]).toContain("object-src 'none'");
  expect(headers["x-content-type-options"]).toBe("nosniff");
  expect(headers["cross-origin-opener-policy"]).toBe("same-origin");
});

for (const path of PAGES) {
  test(`${path} breaks no Content-Security-Policy rule`, async ({ page }) => {
    const violations: string[] = [];
    page.on("console", (message) => {
      if (message.type() === "error" && /Content Security Policy/i.test(message.text())) {
        violations.push(message.text());
      }
    });
    await page.addInitScript(() => {
      document.addEventListener("securitypolicyviolation", (event) => {
        console.error(
          `Content Security Policy: ${event.violatedDirective} ${event.blockedURI} at ${event.sourceFile}:${event.lineNumber}:${event.columnNumber}`,
        );
      });
    });
    await page.goto(path, { waitUntil: "load" });
    // Map pages keep fetching tiles and may never go idle; violations are recorded while it settles.
    await page.waitForLoadState("networkidle", { timeout: 15_000 }).catch(() => undefined);
    expect(violations).toEqual([]);
  });
}
