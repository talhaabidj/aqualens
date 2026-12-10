import { expect, type Page, test } from "@playwright/test";

/**
 * The assessment flow with the keyboard alone (WCAG 2.1.1 Keyboard, 2.4.7 Focus Visible): every
 * control is reached by Tab, never clicked or focused directly, and each shows where focus is.
 * The pin is set from coordinates, the keyboard route the map offers next to clicking.
 */

type Target = { id?: string; tag?: string; text?: string; href?: string };

/** Press Tab until the focused element matches, failing after `max` presses. The match is plain
 * data: the page's Content-Security-Policy rightly forbids building code from strings. */
async function tabTo(page: Page, target: Target, what: string, max = 80) {
  // Focus may already be there (after Enter on a step button it stays on the button). Pressing Tab past
  // the last control leaves the page, and headless Chromium does not cycle back in as a browser
  // window does, so the current element is checked first.
  for (let i = 0; i <= max; i++) {
    if (i > 0) await page.keyboard.press("Tab");
    const hit = await page.evaluate((t: Target) => {
      const el = document.activeElement;
      // activeElement keeps the last element while Tab has left the page for the browser's own
      // controls; only an element that has focus counts.
      if (!el || !el.matches(":focus")) return false;
      return (
        (!t.id || el.id === t.id) &&
        (!t.tag || el.tagName === t.tag) &&
        (!t.text || (el.textContent ?? "").includes(t.text)) &&
        (!t.href || (el.getAttribute("href") ?? "").includes(t.href))
      );
    }, target);
    if (hit) return;
  }
  throw new Error(`${what} is not reachable with Tab`);
}

/** The focused control is visibly marked: it matches :focus-visible, and its outline or focus ring
 * differs from how it looks once Tab has moved on. Focus only ever moves by keyboard (a scripted
 * blur would change how the browser decides focus visibility); transitions are off meanwhile. */
async function expectVisibleFocus(page: Page, what: string) {
  const el = await page.evaluateHandle(() => document.activeElement as HTMLElement);
  const look = () =>
    el.evaluate((node) => {
      const s = getComputedStyle(node);
      return [s.outlineStyle, s.outlineWidth, s.outlineColor, s.boxShadow].join(" | ");
    });
  const transition = await el.evaluate((node) => {
    const before = node.style.transition;
    node.style.transition = "none";
    return before;
  });
  const visible = await el.evaluate((node) => node.matches(":focus-visible"));
  const focused = await look();
  await page.keyboard.press("Tab");
  const unfocused = await look();
  await page.keyboard.press("Shift+Tab");
  const back = await el.evaluate((node) => node === document.activeElement);
  await el.evaluate((node, t) => {
    node.style.transition = t;
  }, transition);
  expect(visible, `${what} is not :focus-visible`).toBe(true);
  expect(focused, `${what} looks the same with and without focus`).not.toBe(unfocused);
  expect(back, `Shift+Tab does not return to ${what}`).toBe(true);
}

test("an assessment can be set up, launched and read with the keyboard alone", async ({ page }) => {
  test.setTimeout(120_000);
  await page.goto("/monitor");
  await page.waitForLoadState("networkidle").catch(() => undefined);

  // Coordinates are an alternative to the map, behind "Enter coordinates instead".
  await tabTo(
    page,
    { tag: "SUMMARY", text: "Enter coordinates instead" },
    "the coordinates toggle",
  );
  await expectVisibleFocus(page, "the coordinates toggle");
  await page.keyboard.press("Enter");
  await tabTo(page, { id: "coords" }, "the coordinates field");
  await expectVisibleFocus(page, "the coordinates field");
  await page.keyboard.type("45.987, 9.252");
  await page.keyboard.press("Enter");
  await expect(page.getByText("Taken from the map")).toBeVisible({ timeout: 30_000 });

  // Step 1 offers both ways on: "Check this lake" starts at once, "Choose dates" goes through the
  // steps. Both are reached by Tab; the test takes the longer way, which reaches every control.
  await tabTo(page, { tag: "BUTTON", text: "Choose dates" }, "Choose dates");
  await expectVisibleFocus(page, "Choose dates");
  await tabTo(page, { tag: "BUTTON", text: "Check this lake" }, "Check this lake", 1);
  await expectVisibleFocus(page, "Check this lake");
  await page.keyboard.press("Shift+Tab");
  await page.keyboard.press("Enter");
  await tabTo(page, { tag: "BUTTON", text: "Continue" }, "Continue (to Check)");
  await expectVisibleFocus(page, "Continue (to Check)");
  await page.keyboard.press("Enter");

  await tabTo(page, { tag: "BUTTON", text: "Start assessment" }, "Start assessment");
  await expectVisibleFocus(page, "Start assessment");
  await page.keyboard.press("Enter");

  await page.waitForURL(/\/sessions\/[0-9a-f-]{36}$/, { timeout: 30_000 });
  // CI runs the sample provider, so the assessment finishes in seconds.
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible({ timeout: 60_000 });
  // The result, then the PDF (offered once the report exists), both reached with Tab.
  await expect(page.getByRole("region", { name: "Assessment result" })).toBeVisible({
    timeout: 60_000,
  });
  await tabTo(page, { tag: "A", href: "/report" }, "the report download", 120);
  await expectVisibleFocus(page, "the report download");
});
