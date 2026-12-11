import { expect, test } from "@playwright/test";

test("a plan moves from analyst submission to a reasoned decision in one demo tab", async ({ page, context }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Open review queue" }).click();
  await expect(page.getByRole("heading", { name: "Spot gold quote review" })).toBeVisible();

  const filters = page.getByRole("navigation", { name: "Filter plans" });
  await filters.getByRole("link", { name: /Drafts/ }).click();
  await expect(page.getByRole("heading", { name: "Nasdaq futures replay" })).toBeVisible();
  await page.getByLabel("Analyst note").fill("Please verify the closing level against the replay bar.");
  await page.getByRole("button", { name: "Submit for review" }).click();
  await expect(page).toHaveURL(/status=pending&plan=nasdaq-replay/);
  const record = page.getByRole("button", { name: "Record decision" });
  await expect(record).toBeDisabled();
  await page.getByLabel("Reject", { exact: true }).check();
  await page.getByLabel("Reason for decision").fill("We need a second bar before extending this scenario.");
  await record.click();
  await expect(page).toHaveURL(/status=decided&plan=nasdaq-replay/);
  await page.reload();

  const history = page.getByRole("region", { name: "Plan history" });
  await expect(history.getByText("Please verify the closing level against the replay bar.")).toBeVisible();
  await expect(history.getByText("Rejected", { exact: true })).toBeVisible();
  await expect(history.getByText("We need a second bar before extending this scenario.")).toBeVisible();
  await expect(history.locator("time")).toHaveCount(2);
  await expect(record).toHaveCount(0);

  const otherTab = await context.newPage();
  await otherTab.goto("/workspace?status=draft");
  await expect(otherTab.getByLabel("Analyst note")).toBeVisible();
  await otherTab.close();
  await page.getByRole("button", { name: "Reset demo" }).click();
  await expect(filters.getByRole("link", { name: "Drafts 1" })).toBeVisible();
});

test("the team workspace is reachable on a phone and shows dated evidence", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto("/");
  await page.getByRole("link", { name: "Review demo", exact: true }).click();
  await page.getByRole("link", { name: /MGC Micro Gold bar check/ }).click();
  const detail = page.getByRole("article", { name: "Micro Gold bar check" });
  await expect(detail.getByRole("link", { name: "Futures replay bars" })).toBeVisible();
  await expect(detail.locator('time[datetime="2025-12-02T15:01:00Z"]')).toBeVisible();
  await expect(detail.getByText("Approved", { exact: true }).first()).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});
