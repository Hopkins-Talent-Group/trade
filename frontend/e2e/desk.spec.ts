import { expect, test } from "@playwright/test";
import { execFileSync } from "node:child_process";
import type { Page, APIRequestContext } from "@playwright/test";
import { readFile } from "node:fs/promises";

const REVIEWER_SESSION = "reviewer-preview-session-000000000000000000";
const DESK = `http://127.0.0.1:${Number(process.env.DESK_FRONTEND_PORT ?? 13051)}`;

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
  await page.goto(DESK + "/login");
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

// Only the isolated serve_desk fixture owns this database.
function fixtureSQL(query: string, ...args: string[]) {
  return execFileSync("python", ["-c", `
import os, sqlite3, sys
from pathlib import Path
db = Path(os.environ["DESK_TEST_DIR"]) / "desk.sqlite"
with sqlite3.connect(db.as_uri() + "?mode=rw", uri=True) as conn:
    print(conn.execute(sys.argv[1], sys.argv[2:]).fetchall())
`, query, ...args], { encoding: "utf8" }).trim();
}

async function openReviewer(page: Page, prefix = "") {
  await page.context().addCookies([{
    name: "trade_web_session", value: (prefix + REVIEWER_SESSION).slice(0, 43), url: DESK,
  }]);
  const workspace = await workspaceId(page);
  const queue = `${DESK}/workspaces/${workspace}/reviews`;
  await page.goto(queue);
  return { queue, plans: `${DESK}/api/v1/workspaces/${workspace}/plans` };
}

async function submitFixture(request: APIRequestContext, summary: string) {
  const headers = { Origin: DESK };
  const login = await request.post(DESK + "/api/v1/auth/test-admin", {
    headers, data: { username: "admin", password: process.env.DESK_PREVIEW_PASSWORD },
  });
  expect(login.ok()).toBeTruthy();
  const account = await (await request.get(DESK + "/api/v1/auth/session")).json();
  const workspace = account.workspaces[0].workspace_id;
  const response = await request.post(`${DESK}/api/v1/workspaces/${workspace}/plans`, {
    headers, data: { summary, evidence_edition_ids: ["desk-evidence"] },
  });
  expect(response.ok()).toBeTruthy();
  return (await response.json()).plan_id as string;
}

async function prepare(page: Page, id: string, reason: string) {
  const form = page.getByRole("form", { name: "Decision for " + id, exact: true });
  await form.getByLabel("Approve").check();
  await form.getByLabel("Reason for decision").fill(reason);
  return form.getByRole("button", { name: "Record decision" });
}

test.describe("Desk review recovery", () => {
  test.skip(!process.env.DESK_TEST_DIR, "Requires isolated Desk fixtures.");

  test("two reviewers see the single winner, including the 409 responder", async ({ page, browser, request }) => {
    const id = await submitFixture(request, "Concurrent review");
    const other = await browser.newPage();
    const { plans } = await openReviewer(page);
    await openReviewer(other, "second-");
    const [a, b] = await Promise.all([prepare(page, id, "First view"), prepare(other, id, "Second view")]);
    const endpoint = plans + "/" + id + "/decisions";
    const [first, second] = await Promise.all([
      page.waitForResponse(endpoint), other.waitForResponse(endpoint), a.click(), b.click(),
    ]);
    expect([first.status(), second.status()].sort()).toEqual([200, 409]);
    const winner = (await (await page.request.get(plans + "/" + id)).json()).decision;
    expect(["First view", "Second view"]).toContain(winner.reason);
    for (const current of [page, other]) {
      await expect(current.getByRole("region", { name: "Plan detail" })).toContainText(winner.reason);
      await expect(current.getByRole("form", { name: "Decision for " + id })).toHaveCount(0);
    }
    expect(fixtureSQL("SELECT count(*) FROM plan_decisions WHERE plan_id=?", id)).toBe("[(1,)]");
    await other.close();
  });

  test("a lost write response can be read on reload without resubmission", async ({ page, request }) => {
    const id = await submitFixture(request, "Lost response");
    const { plans } = await openReviewer(page);
    const submit = await prepare(page, id, "Read once");
    await page.route(plans + "/" + id + "/decisions", async route => {
      expect((await route.fetch()).ok()).toBeTruthy();
      await route.abort();
    });
    await page.route(plans + "/" + id, route => route.abort());
    await submit.click();
    await expect(page.getByRole("main").getByRole("alert")).toContainText("Cannot confirm");
    await expect(submit).toBeDisabled();
    await page.reload();
    await expect(page.getByRole("region", { name: "Plan detail" })).toContainText("Read once");
  });

  test("validation, unresolved conflict and outage preserve intent without auto-retry", async ({ page }) => {
    const { plans } = await openReviewer(page);
    const submit = await prepare(page, "desk-plan", "Preserve this");
    const keys: string[] = [];
    const statuses = [422, 409, 503, 503];
    await page.route(plans + "/desk-plan/decisions", async route => {
      keys.push(route.request().headers()["idempotency-key"]);
      await route.fulfill({ status: statuses.shift(), json: { detail: [{ loc: ["body", "reason"] }] } });
    });
    for (const message of ["Check reason", "Conflict", "No decision found"]) {
      await submit.click();
      await expect(page.getByRole("main").getByRole("alert")).toContainText(message);
      await expect(page.locator("#decision-reason-desk-plan")).toHaveValue("Preserve this");
    }
    expect(keys).toHaveLength(3);
    expect(keys[0]).toBeTruthy();
    expect(new Set(keys).size).toBe(1);
    await page.locator("#decision-reason-desk-plan").fill("Edited intent");
    await submit.click();
    await expect.poll(() => keys.length).toBe(4);
    expect(keys[3]).not.toBe(keys[0]);
  });

  test("revocation clears evidence, denies both endpoints and survives Back", async ({ page }) => {
    const { plans } = await openReviewer(page, "revocable-");
    const submit = await prepare(page, "desk-plan", "Never saved");
    const url = plans + "/desk-plan";
    const before = await page.request.get(url);
    expect(before.status()).toBe(200);
    fixtureSQL("UPDATE workspace_members SET status='revoked' WHERE user_id IN (SELECT user_id FROM users WHERE google_subject='revocable')");
    const [post] = await Promise.all([page.waitForResponse(url + "/decisions"), submit.click()]);
    await expect(page.getByRole("main").getByRole("alert")).toContainText("unavailable");
    const after = await page.request.get(url);
    for (const response of [before, after, post]) {
      expect(response.headers()["cache-control"]).toMatch(/private.*no-store/);
    }
    expect([post.status(), after.status()]).toEqual([404, 404]);
    await expect(page.getByText("Synthetic gold bar")).toHaveCount(0);
    await page.goto(DESK + "/account");
    await page.goBack();
    await expect(page.getByText("Synthetic gold bar")).toHaveCount(0);
    await page.reload();
    await expect(page.getByText("Synthetic gold bar")).toHaveCount(0);
    expect(fixtureSQL("SELECT count(*) FROM plan_decisions WHERE plan_id='desk-plan'")).toBe("[(0,)]");
  });

  test("role denial and session expiry clear all evidence and preserve a safe login path", async ({ page }) => {
    const { plans } = await openReviewer(page);
    const submit = await prepare(page, "desk-plan", "Forbidden");
    await page.route(plans + "/desk-plan/decisions", route => route.fulfill({ status: 403 }), { times: 1 });
    await submit.click();
    await expect(page.getByRole("main").getByRole("alert")).toContainText("Permission");
    await expect(page.getByText("Synthetic gold bar")).toHaveCount(0);
    await page.getByRole("button", { name: "Recheck access" }).click();
    const again = await prepare(page, "desk-plan", "Expired");
    await page.context().clearCookies();
    await again.click();
    await expect(page).toHaveURL(/login\?next=.*plan%3Ddesk-plan/);
    await expect(page.getByText("Synthetic gold bar")).toHaveCount(0);
  });
});

test.describe("Review navigation", () => {
  test.skip(!process.env.DESK_TEST_DIR, "Requires isolated Desk fixtures.");

  test("setup restores workspace, decision filter, cursor and detail", async ({ page, context }) => {
    await context.addCookies([{
      name: "trade_web_session", value: ("setup-" + REVIEWER_SESSION).slice(0, 43), url: DESK,
    }]);
    const workspace = await workspaceId(page);
    const target = DESK + "/workspaces/" + workspace + "/reviews?status=decided&cursor=desk-plan&plan=desk-decided";
    await page.goto(target);
    await page.getByLabel("Your name").fill("New reviewer");
    await page.getByLabel("Workspace name").fill("New research");
    await page.getByRole("button", { name: "Create workspace" }).click();
    await expect(page).toHaveURL(target);
    await page.reload();
    await expect(page.getByRole("region", { name: "Plan detail" })).toContainText("silver quote");
  });

  test("rejects external and encoded external return destinations", async ({ page }) => {
    for (const next of ["//example.invalid", "https://example.invalid", "%2F%2Fexample.invalid"]) {
      await page.goto(DESK + "/login?next=" + encodeURIComponent(next));
      await page.locator("#test-username").fill("admin");
      await page.locator("#test-password").fill(process.env.DESK_PREVIEW_PASSWORD!);
      await page.getByText("Sign in to test workspace").click();
      await expect(page).toHaveURL(DESK + "/account");
      await page.context().clearCookies();
    }
  });

  test("a delayed decision response cannot replace a different workspace", async ({ page }) => {
    const { plans } = await openReviewer(page);
    const submit = await prepare(page, "desk-plan", "Delayed");
    let release!: () => void;
    const waiting = new Promise<void>(resolve => { release = resolve; });
    await page.route(plans + "/desk-plan/decisions", async route => {
      await waiting;
      await route.fulfill({ status: 409 });
    });
    await Promise.all([page.waitForRequest(plans + "/desk-plan/decisions"), submit.click()]);
    await page.goto(DESK + "/workspaces/inaccessible/reviews");
    release();
    await expect(page).toHaveURL(/inaccessible\/reviews$/);
    await expect(page.getByText("Synthetic gold bar")).toHaveCount(0);
  });

  test("21 tied submissions occur once and a stale bookmarked cursor returns to page one", async ({ page }) => {
    await page.setViewportSize({ width: 320, height: 720 });
    const { queue } = await openReviewer(page);
    fixtureSQL(`WITH RECURSIVE n(i) AS (VALUES(1) UNION ALL SELECT i+1 FROM n WHERE i<21)
      INSERT INTO transaction_plans(plan_id, workspace_id, submitted_by, submitted_at, status, summary, payload)
      SELECT printf('tie-%02d', i), workspace_id, submitted_by, '2030-01-01 12:00:00.000000',
        'submitted', 'Fixture '||i, payload FROM transaction_plans, n WHERE plan_id='desk-plan'`);
    await page.reload();
    const ids = () => page.locator("li.queue-row").evaluateAll(rows => rows.map(row => row.id));
    const first = await ids();
    expect(first).toHaveLength(20);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
    await page.getByRole("link", { name: "Next page" }).click();
    await expect(page).toHaveURL(/cursor=tie-02/);
    await page.reload();
    const all = [...first, ...await ids()];
    expect(new Set(all).size).toBe(all.length);
    expect(all.filter(id => id.startsWith("tie-"))).toHaveLength(21);
    await page.goto(queue + "?cursor=desk-plan");
    await expect(page).toHaveURL(queue);
    await expect(page.locator("li.queue-row")).toHaveCount(20);
    await expect(page.getByText("No plans awaiting review.")).toHaveCount(0);
    await page.getByRole("link", { name: "Decided", exact: true }).click();
    await expect(page).toHaveURL(queue + "?status=decided");
    await page.reload();
    await expect(page.getByRole("heading", { name: "Decided plans" })).toBeVisible();
  });
});

test.describe("Authoring and invitation handoff", () => {
  test.skip(!process.env.DESK_TEST_DIR, "Requires isolated Desk fixtures.");

  test("owner invites and submits once, reviewer decides, both reopen the same edition", async ({ page, browser }) => {
    await signInAdmin(page, process.env.DESK_PREVIEW_PASSWORD!);
    const workspace = await workspaceId(page);
    const plans = DESK + "/api/v1/workspaces/" + workspace + "/plans";
    await page.goto(DESK + "/account");
    await page.getByText("Invite a reviewer", { exact: true }).click();
    await page.getByLabel("Reviewer email").fill("invited@example.test");
    await page.getByRole("button", { name: "Create invitation" }).click();
    const code = await page.getByLabel("Private invitation code").inputValue();
    const reviewer = await browser.newPage({ viewport: { width: 320, height: 720 } });
    await reviewer.context().addCookies([{
      name: "trade_web_session", value: ("invited-" + REVIEWER_SESSION).slice(0, 43), url: DESK,
    }]);
    await reviewer.goto(DESK + "/account");
    await reviewer.getByText("Accept invitation", { exact: true }).click();
    await reviewer.getByLabel("Invitation code").fill(code);
    await reviewer.getByRole("button", { name: "Join workspace" }).click();
    await expect(reviewer).toHaveURL(DESK + "/workspaces/" + workspace + "/reviews");

    await page.getByText("Submit a plan", { exact: true }).click();
    await page.getByLabel("Plan summary").fill("Handoff fixture");
    await page.getByLabel("Evidence source").fill("Synthetic closing bar");
    await page.getByLabel("Observed at (UTC)").fill("2026-01-12T09:45");
    await page.getByLabel("Observation", { exact: true }).fill("Reference close 41");
    const keys: string[] = [];
    await page.route(plans, async route => {
      keys.push(route.request().headers()["idempotency-key"]);
      if (keys.length === 1) {
        expect((await route.fetch()).status()).toBe(201);
        await route.abort();
      } else {
        await route.continue();
      }
    });
    await page.getByRole("button", { name: "Save evidence and submit" }).click();
    await expect(page.getByText(/Submission unconfirmed/)).toBeVisible();
    await page.getByRole("button", { name: "Retry submission" }).click();
    const detail = page.getByRole("region", { name: "Plan detail" });
    await expect(detail).toContainText("Awaiting review");
    const id = new URL(page.url()).searchParams.get("plan")!;
    expect(keys[0]).toBeTruthy();
    expect(keys).toEqual([keys[0], keys[0]]);
    expect(fixtureSQL("SELECT count(*) FROM transaction_plans WHERE summary='Handoff fixture'")).toBe("[(1,)]");
    expect(fixtureSQL("SELECT count(*) FROM audit_events WHERE target=? AND action='plan.submitted'", id)).toBe("[(1,)]");
    const edition = (await (await page.request.get(plans + "/" + id)).json()).evidence_edition_ids[0];
    await reviewer.goto(page.url());
    await expect(reviewer.getByRole("region", { name: "Plan detail" })).toContainText("Reference close 41");
    expect(await reviewer.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
    const submit = await prepare(reviewer, id, "Evidence checked independently");
    await submit.click();
    await expect(reviewer.getByRole("region", { name: "Plan detail" })).toContainText("approved");
    const saved = (await (await page.request.get(plans + "/" + id)).json());
    expect(saved.decision.reviewer_id).not.toBe(saved.submitted_by);
    expect(fixtureSQL("SELECT count(*) FROM workspace_invitations WHERE workspace_id=? AND invited_email='invited@example.test' AND consumed_at IS NOT NULL", workspace)).toBe("[(1,)]");
    expect(fixtureSQL("SELECT count(*) FROM evidence_editions WHERE workspace_id=? AND source='Synthetic closing bar'", workspace)).toBe("[(1,)]");
    expect(fixtureSQL("SELECT count(*) FROM audit_events WHERE target=? AND action='plan.approved'", id)).toBe("[(1,)]");
    for (const client of [page, reviewer]) {
      await client.goto(DESK + "/workspaces/" + workspace + "/reviews?status=decided");
      await client.locator("li.queue-row").filter({ hasText: "Handoff fixture" })
        .getByText("View plan and decision").click();
      await expect(client).toHaveURL(new RegExp("plan=" + id));
      await client.reload();
      const record = client.getByRole("region", { name: "Plan detail" });
      const reopened = await (await client.request.get(plans + "/" + id)).json();
      expect(reopened.decision).toEqual(saved.decision);
      expect(reopened.evidence_editions).toEqual(saved.evidence_editions);
      await expect(record.locator(".decision-recorded time")).toHaveAttribute("datetime", saved.decision.decided_at);
      await expect(record).toContainText("Citation " + edition);
      await expect(record).toContainText("2026-01-12T09:45");
      await expect(record).toContainText("Evidence checked independently");
    }
    await reviewer.close();
  });

  test("an expired invitation stays neutral and grants no access", async ({ page, request }) => {
    const login = await request.post(DESK + "/api/v1/auth/test-admin", {
      headers: { Origin: DESK }, data: { username: "admin", password: process.env.DESK_PREVIEW_PASSWORD },
    });
    const workspace = (await login.json()).workspaces[0].workspace_id;
    const invite = await request.post(DESK + "/api/v1/workspaces/" + workspace + "/invitations", {
      headers: { Origin: DESK }, data: { invited_email: "expired@example.test", role: "reviewer" },
    });
    const data = await invite.json();
    fixtureSQL("UPDATE workspace_invitations SET expires=0 WHERE invitation_id=?", data.invitation_id);
    await page.context().addCookies([{
      name: "trade_web_session", value: ("expired-" + REVIEWER_SESSION).slice(0, 43), url: DESK,
    }]);
    await page.goto(DESK + "/account");
    await page.getByText("Accept invitation", { exact: true }).click();
    await page.getByLabel("Invitation code").fill(workspace + "." + data.token);
    await page.getByRole("button", { name: "Join workspace" }).click();
    await expect(page.getByText(/Invitation unavailable/)).toBeVisible();
    expect((await page.request.get(DESK + "/api/v1/workspaces/" + workspace + "/plans")).status()).toBe(404);
  });
});
