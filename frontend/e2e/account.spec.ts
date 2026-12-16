import { sign } from "node:crypto";
import { test, expect } from "@playwright/test";

test("a Google user creates one workspace, signs out, and returns to it", async ({ page }) => {
  await page.exposeFunction("signedGoogleFixture", (clientId: string, nonce: string) => {
    const now = Math.floor(Date.now() / 1000);
    const encode = (data: object) => Buffer.from(JSON.stringify(data)).toString("base64url");
    const head = encode({ alg: "RS256", kid: "local-fixture" });
    const body = encode({ iss: "https://accounts.google.com", aud: clientId, sub: "fixture-user",
      email: "analyst@example.test", email_verified: true, nonce, iat: now, exp: now + 120 });
    const signature = sign("RSA-SHA256", Buffer.from(head + "." + body), process.env.TRADE_E2E_SIGNING_KEY!);
    return [head, body, signature.toString("base64url")].join(".");
  });
  await page.route("https://accounts.google.com/gsi/client", route => route.fulfill({
    contentType: "application/javascript",
    body: `let config;
      window.google = {accounts: {id: {
        initialize(options) { config = options; },
        renderButton(element) {
          const button = document.createElement('button');
          button.textContent = 'Use test Google account';
          button.onclick = async () => config.callback({credential: await window.signedGoogleFixture(config.client_id,config.nonce)});
          element.append(button);
        }
      }}};`,
  }));
  const nav = page.getByRole("navigation", { name: "Workspace" });
  await page.goto("/");
  await expect(nav.getByRole("link", { name: "Sign in" })).toBeVisible();
  await expect(page.getByRole("link", { name: /Transaction plans|Portfolio|Account/i })).toHaveCount(0);
  await page.goto("/dashboard");
  await expect(page).toHaveURL(/\/login\?next=%2Fdashboard/);
  const google = page.getByRole("button", { name: "Use test Google account" });
  await google.click();
  await page.getByLabel("Your name").fill("Sam");
  await expect(nav.getByRole("link", { name: "Portfolio" })).toHaveCount(0);
  await page.getByLabel("Workspace name").fill("Magnolia Research");
  await page.getByRole("button", { name: "Create workspace" }).click();
  await expect(page).toHaveURL(/\/dashboard$/);
  await expect(page.getByRole("heading", { name: "Verify the portfolio snapshot" })).toBeVisible();
  await expect(nav.getByRole("link", { name: "Sign in" })).toHaveCount(0);
  await expect(nav.getByRole("link", { name: "Transaction plans" })).toBeVisible();
  const otherTab = await page.context().newPage();
  await otherTab.goto("/approvals");
  await expect(otherTab.getByRole("heading", { name: "Check the cost of a 100-share order" })).toBeVisible();
  await nav.getByRole("link", { name: "Account" }).click();
  await expect(page.getByText("Magnolia Research", { exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { name: "Welcome, Sam" })).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(google).toBeVisible();
  await expect(otherTab).toHaveURL(/\/login\?next=%2Fapprovals/);
  await otherTab.close();
  expect((await page.request.get("/api/v1/auth/session")).status()).toBe(401);
  await google.click();
  await expect(page.getByText("Magnolia Research", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Workspace name")).toHaveCount(0);
});

test("private deep links require a session and public responses omit private briefs", async ({ request }) => {
  const home = await request.get("/");
  expect(await home.text()).not.toContain("Verify the portfolio snapshot");
  for (const path of ["/account", "/dashboard", "/approvals"]) {
    const response = await request.get(path, { maxRedirects: 0 });
    expect(response.status()).toBe(307);
    expect(response.headers().location).toMatch(/^\/login(?:\?|$)/);
    expect(await response.text()).not.toContain("Verify the portfolio snapshot");
  }
  expect((await request.get("/research")).status()).toBe(200);
  expect((await request.get("/workspace")).status()).toBe(200);
});

test("the local admin logs in without Google and returns to the same owned workspace", async ({ page }) => {
  await page.goto("/approvals");
  const form = page.getByRole("form", { name: "Local test account" });
  const login = form.getByRole("button", { name: "Sign in to test workspace" });
  await form.getByLabel("Username").fill("admin");
  await form.getByLabel("Password").fill("wrong");
  await login.click();
  await expect(page.getByText("Incorrect username or password.")).toBeVisible();
  await form.getByLabel("Password").fill("admin");
  await login.click();
  await expect(page).toHaveURL(/\/approvals$/);
  await page.getByRole("link", { name: "Account", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Welcome, Test Admin" })).toBeVisible();
  const session = await (await page.request.get("/api/v1/auth/session")).json();
  expect(session.workspaces).toEqual([{ workspace_id: expect.any(String), name: "Admin test workspace", role: "owner" }]);
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(login).toBeVisible();
  expect((await page.request.get("/api/v1/auth/session")).status()).toBe(401);
  await form.getByLabel("Username").fill("admin");
  await form.getByLabel("Password").fill("admin");
  await login.click();
  await expect(page.getByText("Admin test workspace", { exact: true })).toBeVisible();
  expect((await (await page.request.get("/api/v1/auth/session")).json()).workspaces).toEqual(session.workspaces);
});
