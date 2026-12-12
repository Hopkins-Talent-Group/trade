import { expect, test } from "@playwright/test";
import { readFile } from "node:fs/promises";

test("research desk connects plan filters, development status and private access", async ({ page }) => {
  await page.goto("/workspace/overview");
  await page.getByLabel("Filter plans").selectOption("pending");
  await expect(page.locator('main a[href*="?plan="]')).toHaveCount(1);
  await page.getByRole("link", { name: /Spot gold quote review/ }).click();
  await expect(page).toHaveURL(/plan=spot-gold/);
  await page.getByRole("link", { name: "Research desk" }).click();
  await page.getByText("View development status").click();
  await expect(page.getByText("Historical evaluation")).toBeVisible();
  await page.getByRole("navigation").getByText("Private runs").click();
  await expect(page.getByText("Open account")).toBeVisible();
  await expect(page.getByText("Run model")).toHaveCount(0);
});

test("local desk fits a verified pair, restores the job and rejects divergent evidence", async ({ page }) => {
  const password = process.env.DESK_PREVIEW_PASSWORD;
  test.skip(!password, "Requires the isolated serve_desk.py preview.");
  await page.goto("http://127.0.0.1:13051/login");
  await page.locator("#test-username").fill("admin");
  await page.locator("#test-password").fill(password!);
  await page.getByText("Sign in to test workspace").click();
  await page.locator('a[href*="?workspace="]').click();
  await page.getByText("Run model").click();
  await expect(page.getByText(/Slope 35.7143/)).toBeVisible({ timeout: 15000 });
  await page.reload();
  await expect(page.getByText(/Slope 35.7143/)).toBeVisible();
  const download = page.waitForEvent("download");
  await page.getByText("Download evidence").click();
  const evidence = JSON.parse(await readFile(await (await download).path(), "utf8"));
  expect(evidence.BTCUSD).toHaveLength(3);
  await page.getByLabel("Replay input").selectOption("synthetic-replay-failure");
  await page.getByText("Run model").click();
  await expect(page.getByText("REPLAY VERIFICATION FAILED")).toBeVisible({ timeout: 15000 });
  await expect(page.getByText(/Slope 35.7143/)).toHaveCount(0);
});
