import { expect, test } from "@playwright/test";
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import path from "node:path";

const route = "/workspace/worker-runs";
const directory = process.env.TRADE_WORKER_FIXTURE_DIR;
const enabled = directory && process.env.TRADE_WORKER_REPLAY_ROOT;

test("worker jobs require local opt-in, same-origin submission and an allowed fixture", async ({ request, baseURL }) => {
  const jobs = route + "/jobs";
  expect((await request.get(jobs + "?id=unknown")).status()).toBe(404);
  const denied = await request.post(jobs + "?fixture=synthetic-pair-success", {
    headers: { Origin: "https://example.invalid" },
  });
  expect(denied.status()).toBe(enabled ? 403 : 404);
  const unknown = await request.post(jobs + "?fixture=unknown", { headers: { Origin: baseURL! } });
  expect(unknown.status()).toBe(enabled ? 400 : 404);
});

test("a lost status response clears the previous result and permits a fresh replay", async ({ page }) => {
  test.skip(!enabled, "Requires the pinned #43 bundle and #41 checkout.");
  await page.goto(route);
  const card = page.getByRole("article", { name: "Pair preparation" });
  const replay = card.getByRole("button", { name: "Run verified replay" });
  await expect(card.getByText("Human review required")).toBeVisible();
  await page.route("**/worker-runs/jobs?id=*", request => request.fulfill({ status: 404 }), { times: 1 });
  await replay.click();
  await expect(card.getByText("STATUS_UNAVAILABLE")).toBeVisible();
  await expect(card.locator("dd").last()).toHaveText("0");
  await expect(card.getByRole("link")).toHaveCount(0);
  await expect(card.getByText("Human review required")).toHaveCount(0);
  await replay.click();
  await expect(card.getByText("Human review required")).toBeVisible();
  await expect(card.getByText("Recorded preview")).toHaveCount(0);
});

test("replay reaches review or rejects with zero pairs and preserves exact evidence", async ({ page }) => {
  test.skip(!enabled, "Requires the pinned #43 bundle and #41 checkout.");
  const checksums = JSON.parse(await readFile(path.join(directory!, "SHA256SUMS.json"), "utf8"));
  await page.goto("/workspace");
  await page.getByRole("link", { name: "AI worker runs" }).click();
  await expect(page.getByText("Recorded preview")).toHaveCount(2);

  for (const scenario of ["verified", "divergent"]) {
    const success = scenario === "verified";
    const status = success ? "completed" : "failed";
    const button = page.getByRole("button", { name: "Run " + scenario + " replay" });
    const card = page.getByRole("article").filter({ has: button });
    const submitted = page.waitForResponse(res => res.url().includes("/jobs?fixture="));
    await button.click();
    const response = await submitted;
    expect(response.status()).toBe(202);
    const job = await response.json();
    expect(job).toMatchObject({ status: "queued", candidatePairs: [] });
    expect(job.jobId).toBeTruthy();
    await expect(card.getByText("Recorded preview")).toHaveCount(0);
    await expect(card.getByRole("status")).toHaveText(success ? "Completed" : "Failed");
    const result = await page.request.get(route + "/jobs?id=" + job.jobId);
    expect(result.headers()["cache-control"]).toContain("no-store");
    const outcome = await result.json();
    expect(outcome.status).toBe(status);
    expect(outcome.elapsedMs).toBeGreaterThan(0);
    await expect(card.getByText(outcome.elapsedMs + " ms")).toBeVisible();
    await expect(card.locator("dd").last()).toHaveText(success ? "1" : "0");
    if (success) {
      await expect(card.getByText("BTCUSD / ETHUSD")).toBeVisible();
      await expect(card.getByText("3 aligned observations")).toBeVisible();
      await expect(card.getByText("Human review required")).toBeVisible();
      await expect(card.getByRole("heading", { level: 3 })).toBeVisible();
    } else {
      await expect(card.getByText("REPLAY_VERIFICATION_FAILED")).toBeVisible();
      await expect(card.getByRole("listitem")).toHaveCount(0);
      expect(outcome.candidatePairs).toEqual([]);
      expect(outcome.research).toBeUndefined();
    }
    const link = card.getByRole("link", { name: "View evidence for " + status + " run" });
    await expect(link).toHaveAttribute("href", outcome.evidenceLink);
    await link.click();
    const evidence = page.getByRole("region", { name: success ? "Completed run evidence" : "Failed run evidence" });
    await expect(evidence.getByText(job.id)).toBeVisible();
    const links = evidence.getByRole("link");
    await expect(links).toHaveCount(3);
    for (const download of await links.all()) {
      const file = page.waitForEvent("download");
      await download.click();
      const asset = await file;
      const filename = asset.suggestedFilename();
      const folder = filename === "decision.json" ? "" : scenario + "/";
      const digest = createHash("sha256").update(await readFile(await asset.path())).digest("hex");
      expect(digest).toBe(checksums["frontend-archive/" + folder + filename]);
    }
  }
  await page.setViewportSize({ width: 375, height: 812 });
  await page.reload();
  await expect(page.getByText("Recorded preview")).toHaveCount(0);
  await expect(page.getByText("Human review required")).toBeVisible();
  await expect(page.getByText("REPLAY_VERIFICATION_FAILED")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});
