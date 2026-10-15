import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

/**
 * WCAG 2.1 AA on the pages people use most (product plan §5.9). Fails on any serious or critical
 * violation; minor and moderate ones are listed in the report but do not fail the build.
 */
const PAGES = [
  { path: "/", name: "landing" },
  { path: "/monitor", name: "monitor" },
  { path: "/dashboard", name: "dashboard" },
  { path: "/sessions", name: "assessments" },
  { path: "/verified", name: "verified" },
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
