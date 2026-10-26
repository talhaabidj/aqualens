import { expect, test } from "@playwright/test";

test.describe("Landing page", () => {
  test("renders the hero, navigation, and CTAs", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1 })).toContainText(/every lake/i);

    await expect(page.getByRole("link", { name: /check a lake/i }).first()).toBeVisible();
    await expect(page.getByRole("link", { name: /methodology/i }).first()).toBeVisible();

    await page
      .getByRole("link", { name: /check a lake/i })
      .first()
      .click();
    await expect(page).toHaveURL(/monitor/);
  });
});
