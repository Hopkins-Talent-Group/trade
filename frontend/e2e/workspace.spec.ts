import { expect, test } from "@playwright/test";

test("Next.js forwards the API health response and preserves authentication", async ({ request }) => {
  const health = await request.get("/api/v1/health");
  expect(health.status()).toBe(200);
  expect(await health.json()).toMatchObject({
    status: "ok", research_only: true, autonomous_execution: false,
  });
  expect((await request.get("/api/v1/positions")).status()).toBe(401);
});

test("the research page renders the published observation and remembers a review", async ({ page }) => {
  await page.goto("/research");
  const observations = page.getByRole("complementary", { name: "Saved market observations" });
  await expect(observations.getByText("$2,600.25 / troy oz", { exact: true })).toBeVisible();
  await expect(observations.locator("time").first()).toHaveAttribute("datetime", "2025-01-02T12:00:00.000Z");
  await page.getByRole("button", { name: "Mark as reviewed" }).click();
  await page.reload();
  await expect(page.getByRole("button", { name: "Reviewed", exact: true })).toHaveAttribute("aria-pressed", "true");
  await observations.getByRole("link", { name: "Collection data" }).click();
  await expect(page).toHaveURL(/\/api\/market\/collection$/);
  const collection = await page.request.get("/api/market/collection");
  expect(collection.status()).toBe(200);
  expect((await collection.json()).series).toContainEqual(expect.objectContaining({
    symbol: "XAUUSD",
    observation: expect.objectContaining({ value: "2600.25" }),
  }));
});
