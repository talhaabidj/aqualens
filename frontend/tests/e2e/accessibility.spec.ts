import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

/**
 * WCAG 2.1 AA on the pages people use most (product plan §5.9). Fails on any serious or critical
 * violation; minor and moderate ones are listed in the report but do not fail the build.
 */
// Scan the settled page: with reduced motion nothing fades in, so axe never measures the contrast
// of text that is still half transparent (the app honours the setting, see FadeIn).
test.use({ reducedMotion: "reduce" });

const PAGES = [
  { path: "/", name: "landing" },
  { path: "/monitor", name: "monitor" },
  { path: "/dashboard", name: "dashboard" },
  { path: "/sessions", name: "assessments" },
  { path: "/verified", name: "verified" },
  { path: "/verified/releases/1.1.0", name: "release approval ledger" },
];

for (const { path, name } of PAGES) {
  test(`${name} has no serious or critical accessibility violations`, async ({ page }, info) => {
    await page.goto(path);
    await page.waitForLoadState("networkidle");
    const results = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
      // The map canvas is a third-party WebGL surface with its own keyboard handling.
      .exclude(".maplibregl-canvas")
      .analyze();
    await info.attach(`axe-${name}.json`, {
      body: JSON.stringify(results.violations, null, 2),
      contentType: "application/json",
    });
    const blocking = results.violations
      .filter((v) => v.impact === "serious" || v.impact === "critical")
      .map((v) => `${v.id} (${v.impact}): ${v.nodes.length} element(s) — ${v.help}`);
    expect(blocking, blocking.join("\n")).toEqual([]);
  });
}

/**
 * An assessment page and a water-body page (confidence, drivers, trend cards). Uses an existing
 * assessment, or starts one (CI runs the sample provider and the deterministic narrator).
 */
test("an assessment and its water body have no serious or critical violations", async ({
  page,
  request,
}) => {
  // Against a live provider the water body's first 12-month view reads a year of imagery (one to
  // two minutes when nothing is cached, longer while other tests share the machine); CI's sample
  // provider answers at once. The view is warmed through the API below, so the page scan is quick.
  test.setTimeout(300_000);
  const api = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
  let sessions = await (await request.get(`${api}/api/v1/sessions?limit=20`)).json();
  let done = sessions.find((s: { status: string }) => s.status === "complete");
  if (!done) {
    const ring = [
      [9.2, 45.95],
      [9.3, 45.95],
      [9.3, 46.02],
      [9.2, 46.02],
      [9.2, 45.95],
    ];
    const created = await request.post(`${api}/api/v1/sessions`, {
      data: {
        new_water_body: {
          name: "Accessibility check",
          geometry: { type: "Polygon", coordinates: [ring] },
        },
      },
    });
    expect(created.ok()).toBeTruthy();
    await expect
      .poll(
        async () => {
          sessions = await (await request.get(`${api}/api/v1/sessions?limit=20`)).json();
          done = sessions.find((s: { status: string }) => s.status === "complete");
          return Boolean(done);
        },
        { timeout: 45_000 },
      )
      .toBe(true);
  }
  await request.get(`${api}/api/v1/water-bodies/${done.water_body_id}/trend?months=12`, {
    timeout: 280_000,
  });
  for (const path of [`/sessions/${done.id}`, `/water-bodies/${done.water_body_id}`]) {
    await page.goto(path);
    await page.waitForLoadState("networkidle");
    const results = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
      .exclude(".maplibregl-canvas")
      .analyze();
    const blocking = results.violations
      .filter((v) => v.impact === "serious" || v.impact === "critical")
      .map((v) => `${path} ${v.id} (${v.impact}): ${v.nodes.length} element(s) — ${v.help}`);
    expect(blocking, blocking.join("\n")).toEqual([]);
  }
});
