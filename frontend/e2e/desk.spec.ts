import { expect, test } from "@playwright/test";
import { readFile } from "node:fs/promises";

const REVIEWER_SESSION = "reviewer-preview-session-000000000000000000";
const DESK = "http://127.0.0.1:13051";

async function signInAdmin(page: import("@playwright/test").Page, password: string) {
  await page.goto(DESK + "/login");
  await page.locator("#test-username").fill("admin");
  await page.locator("#test-password").fill(password);
  await page.getByText("Sign in to test workspace").click();
  await expect(page.getByText("Sign out")).toBeVisible();
}

async function workspaceId(page: import("@playwright/test").Page) {
  const session = await (await page.request.get(DESK + "/api/v1/auth/session")).json();
  return session.workspaces[0].workspace_id as string;
}

test("Desk navigation fits at 320px and its desktop label has sufficient contrast", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto("/workspace/overview");
  const label = page.getByText("Workspace", { exact: true });
  await expect(label).toBeVisible();
  const contrast = await label.evaluate(element => {
    function luminance(color: string) {
      const [r, g, b] = color.match(/\d+/g)!.map(channel => {
        const v = Number(channel) / 255;
        return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
      });
      return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    }
    const text = luminance(getComputedStyle(element).color);
    const background = luminance(getComputedStyle(element.parentElement!).backgroundColor);
    return (background + 0.05) / (text + 0.05);
  });
  expect(contrast).toBeGreaterThanOrEqual(4.5);
  await page.setViewportSize({ width: 320, height: 800 });
  const menu = page.getByRole("navigation", { name: "Research desk" });
  await expect(menu).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
  expect(await menu.evaluate(el => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
});

test("research desk connects plan filters, development status and private access", async ({ page }) => {
  await page.goto("/workspace/overview");
  await expect(async () => {
    await page.getByLabel("Filter plans").selectOption("pending");
    await expect(page.locator('main a[href*="?plan="]')).toHaveCount(1, { timeout: 1000 });
  }).toPass();
  await page.getByRole("link", { name: /Spot gold quote review/ }).click();
  await expect(page).toHaveURL(/plan=spot-gold/);
  await page.getByRole("link", { name: "Research desk" }).click();
  await page.getByText("View development status").click();
  await expect(page.getByText("Historical evaluation")).toBeVisible();
  await page.getByRole("navigation").getByText("Private runs").click();
  await expect(page.getByText("Open account")).toBeVisible();
  await expect(page.getByText("Run model")).toHaveCount(0);
});

test("a signed-out review link returns to the filtered queue after sign-in", async ({ page, request }) => {
  const password = process.env.DESK_PREVIEW_PASSWORD;
  test.skip(!password, "Requires the isolated serve_desk.py preview.");
  const login = await request.post(DESK + "/api/v1/auth/test-admin", {
    data: { username: "admin", password },
    headers: { Origin: DESK },
  });
  expect(login.ok()).toBeTruthy();
  const session = await (await request.get(DESK + "/api/v1/auth/session")).json();
  const workspace = session.workspaces[0].workspace_id as string;
  const target = `/workspaces/${workspace}/reviews?status=decided`;

  await page.goto(DESK + target);
  await expect(page).toHaveURL(/\/login\?next=/);
  expect(page.url()).toContain(encodeURIComponent(target));
  await page.locator("#test-username").fill("admin");
  await page.locator("#test-password").fill(password!);
  await page.getByText("Sign in to test workspace").click();
  await expect(page).toHaveURL(new RegExp(`/workspaces/${workspace}/reviews\\?status=decided$`));
  await expect(page.getByRole("heading", { name: "Decided plans" })).toBeVisible();
  await expect(page.getByText("Synthetic silver quote review")).toBeVisible();
  await expect(page.getByText("Synthetic evidence is consistent.")).toBeVisible();
});

test("an eligible reviewer must choose an outcome and can decide once", async ({ page, context }) => {
  const password = process.env.DESK_PREVIEW_PASSWORD;
  test.skip(!password, "Requires the isolated serve_desk.py preview.");
  await context.addCookies([{ name: "trade_web_session", value: REVIEWER_SESSION, url: DESK }]);
  const workspace = await workspaceId(page);
  await page.goto(`${DESK}/workspaces/${workspace}/reviews`);
  const plan = page.locator("li").filter({ hasText: "Synthetic copper quote review" });
  await expect(plan.getByText("Synthetic copper quote review")).toBeVisible();
  await expect(plan.getByLabel("Approve")).not.toBeChecked();
  await expect(plan.getByLabel("Reject", { exact: true })).not.toBeChecked();
  await plan.getByRole("button", { name: "Record decision" }).click();
  await expect(plan.getByRole("alert")).toContainText("Choose Approve or Reject.");
  await plan.getByLabel("Reject", { exact: true }).check();
  await plan.getByLabel("Reason for decision").fill("Synthetic review found a stale close.");
  await plan.getByRole("button", { name: "Record decision" }).click();
  const saved = page.getByRole("region", { name: "Plan detail" });
  await expect(saved).toContainText("Synthetic review found a stale close.");
  await expect(page).toHaveURL(/plan=desk-reviewer-plan/);
  await page.reload();
  await expect(saved).toContainText("Citation desk-evidence");
  await expect(saved).toContainText("Reviewer");
  await expect(saved.locator(".decision-recorded time")).toHaveAttribute("datetime", /^\d{4}-/);
  await expect(plan).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Record decision" })).toHaveCount(1);
  await page.goto(`${DESK}/workspaces/${workspace}/reviews?status=decided`);
  const decided = page.locator("li").filter({ hasText: "Synthetic copper quote review" });
  await expect(decided.getByText("rejected", { exact: true })).toBeVisible();
  await expect(decided.getByText("Synthetic review found a stale close.")).toBeVisible();
  await decided.getByText("View plan and decision").click();
  await expect(saved).toContainText("Synthetic review found a stale close.");
});

test("the submitter sees the read-only decision state", async ({ page }) => {
  const password = process.env.DESK_PREVIEW_PASSWORD;
  test.skip(!password, "Requires the isolated serve_desk.py preview.");
  await signInAdmin(page, password!);
  const workspace = await workspaceId(page);
  await page.goto(`${DESK}/workspaces/${workspace}/reviews`);
  const plan = page.locator("li").filter({ hasText: "Synthetic gold quote review" });
  await expect(plan.getByText(/You do not have reviewer permission/)).toBeVisible();
  await expect(plan.getByRole("button", { name: "Record decision" })).toHaveCount(0);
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
