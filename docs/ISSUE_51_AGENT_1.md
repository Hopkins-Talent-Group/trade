# Issue 51 Agent 1 development handoff

12 December 2026. Local author checks passed on Windows. Independent review and hosted CI remain open.
The development checkout combines the changes for testing. Use the individual branches for review.
Main at the time of assembly was `dbadc24a0553dc1c8851c63d885ce0bd3b7841ee`. No integration decision is implied.

## P0 workflow revision, 14 December 2026

Branch `agent1/51-p0-workflow` starts from the published review candidate
`771aa07` and includes the desk UI from `d3090db` (cherry-picked as `d4f60d1`).
It addresses the remaining P0 findings recorded in issue 53.

- Review links survive sign-in. The return path allows only a workspace id,
  `status` of `pending`, `decided` or `all`, and a bounded cursor. The review
  queue keeps the filter and cursor, shows pagination, and distinguishes an
  unauthorized, denied, missing or unavailable workspace instead of showing an
  empty queue.
- The backend returns `review_eligibility` per plan. Only a reviewer who did not
  submit the plan sees the decision form. Owners and submitters see a read-only
  explanation. The form starts with no outcome, requires an explicit choice and
  reason, refreshes after a decision, and refreshes on a 403 or 409 conflict.
- Desk navigation wraps at 320px, the 11px section label moved from `#788680`
  to `#5b6b63` (at least 4.5:1 on the sidebar), and worker-run evidence links use
  names that begin with their visible text.

Local checks on this branch: 165 backend tests passed with 1 skipped and 4190
subtests; `test_workspace_plans.py` includes 52 passed and 1 skipped. Frontend lint,
`tsc --noEmit` and `next build` passed. Six Desk Playwright tests passed with the
isolated preview, including the 320px and contrast checks, deep-link return,
reviewer decision, submitter read-only state and private replay.

Reproduce the Desk suite with the pinned synthetic worker inputs:

```powershell
$env:TRADE_WORKER_FIXTURE_DIR = (Resolve-Path build/agent1-week2-ui/build/worker-fixture).Path
$env:TRADE_WORKER_REPLAY_ROOT = (Resolve-Path build/issue-43-portable-review).Path
$env:DESK_PREVIEW_PASSWORD = "a temporary local password"
Set-Location frontend
npm.cmd run build
npx.cmd playwright test --config playwright.desk.config.ts
```

The preview configuration starts `serve_desk.py` on 18051 and the built
frontend on 13051, then removes its temporary database. The `tsc` check also
covers the generated route types; the earlier `RouteContext` report was from a
stale `.next` type directory.

| Scope | Local branch | Starting revision | Tested revision | Parent |
| --- | --- | --- | --- | --- |
| Order and API | `agent1/51-costs` | `bfa769d47b6577e90f4188a573a62ec4e016ea28` | `5391118884aa5d52e7d5bea7f269a416994560aa` | `c086df00b6bd8ba06cab8b36a0845453429f7b3c` |
| Quote reader | `agent1/51-quote-precision` | `3ba97898c2665ef540529a76900ed0b65a6a64ca` | `4f1f5f4380ede38097fbdd9bedcc20a9a5202449` | `3ba97898c2665ef540529a76900ed0b65a6a64ca` |
| Selector | `agent1/51-selector` | `92a2afc632dd6ae9c4c3508f85d4d15afb334cab` | `f2625513d8a77e4033a37f33a7e6ec8608420f1b` | `92a2afc632dd6ae9c4c3508f85d4d15afb334cab` |
| Manifest | `agent1/51-folds` | `8db7db2dd1ccf10bc05bc524b5aee8ec555d8da9` | `539e683045eeb678f72d36da25630e467fed84d9` | `8db7db2dd1ccf10bc05bc524b5aee8ec555d8da9` |
| Pilot | `agent1/51-pilot` | `048c9e6488043d4ee3251e312d0f5d2d48495c08` | `f96c1a3222294462ad76a6e4a35cc3330b6f9a92` | `048c9e6488043d4ee3251e312d0f5d2d48495c08` |
| Specialists | `agent1/51-specialists` | `1caf637b57776f5ad4a958d74d7f156ed0b5f58d` | `bf1318d7bc4c399d31bbe88322398ec0501102de` | `1caf637b57776f5ad4a958d74d7f156ed0b5f58d` |
| Options | `agent1/51-options` | `f217b8fcdedd8f948deca14f357d42eb8a6082e3` | `3a01a3ce2495f304270d0fa24b13e6c9fef45a18` | `f217b8fcdedd8f948deca14f357d42eb8a6082e3` |
| Private worker | `agent1/51-private-worker` | `13c1b5baff55684955867139906368993502fb6c` | `a6b556bdc68388546c67a851a02fcc22c93e0338` | `13c1b5baff55684955867139906368993502fb6c` |
| Combined exercise | `agent1/51-integration` | `13c1b5baff55684955867139906368993502fb6c` | `944ec73cc37f16aca43c3956d40ff3ac3e2beecc` | `3b191c0e39e4c6f419de9c390125925f53da0fd7` |

## Proposed compatibility changes pending acceptance

Before enabling these changes, inventory callers of `POST /api/v1/ai/signal`.
The identifier restriction applies to every request, including HOLD and empty
series. Map genuine PSE instruments through the caller's instrument registry.
Keep FX, metal and crypto observations in their own pipelines. Never relabel
them as synthetic to bypass validation. Reserve `SYN` and `EXAMPLE` for fixtures.
Clients should handle 422 without retrying unchanged input, omit timestamps
when unavailable and allow null plan times. Existing records need no rewrite.

Inventory saved replay decisions separately. Retain legacy exports and both
databases for audit. Mark exports missing `prefix_sha256` as unverifiable by
this reader. Never fill the field from the current archive or receipt. Capture
a new decision at the next live boundary and save its JSON in separately
controlled storage as described in [the registry](DATA_SOURCE_REGISTRY.md).
A new decision cannot restore the earlier cutoff. Replacing all three artifacts
remains outside this integrity check.

### Signal API changes after the original handoff

The illustrative PHP schedule accepts PSE identifiers such as `INSTR-PSE-MER-001`
and synthetic `EXAMPLE` or `SYN` inputs. The identifier convention does not certify
exchange listing or tradability. Other identifiers return 422.

Requests accept up to 10,000 finite positive observations, each at most 1 trillion.
These limits bound request processing and keep illustrative cent amounts within
the range of exact JSON integers for common clients. Only the final price must
round to a positive cent. If supplied, timestamps must match the series length,
include offsets and increase strictly. The plan uses the last observation time
or null when omitted. The API records request processing time in `generated_at`.

New plans include integer `estimated_costs.amounts_cents` for exact reconciliation.
Sum the five component integers and compare with their `total`. Existing decimal
display fields remain available. Legacy records may lack the integer breakdown.

## Results and review requests

- Agent 3 can reproduce the order grid with `python backend/tests/check_order_grid.py`.
  400,000 proposals from 0.01 through 1000.00 passed integer-cent checks for five components
  and their sum. Run the independent oracle on the same revision. Implementation c3bcd1c
  incorporates #36 into #45. The #38 tests are separate in c086df0.
- Agent 2 should independently verify SQLite persistence, legacy tags and downstream clients.
  Decimal half-up applies at the cent quote and component boundaries. A 1.145 quote becomes
  1.15, yielding 20.09 on buys and 20.78 on sells. Invalid 0 and 0.001 quotes returned 422
  without rows. A valid unsupported family returned HOLD. The schedule version stays unchanged.
- Agent 2 should repeat the #41 integrity matrix and #40 input checks. Both reject nonzero
  sub-microsecond digits. The 100 ns, equality, 1 microsecond and rollover controls passed.
  #39 on #37 rejects duplicate and overlapping test windows and accepts adjacency.
  The baseline reader, timing protocol and portable evidence stay pinned. No benchmark was run.
- Agent 2 and the Windows test owner should review #24 diagnostic aliases and the UTC helper.
  The combined exercise includes #46 separately at 3b191c0. #31 packaging and deployment
  were outside this local exercise. Production authentication remains unverified.
- Seven #48 and two #49 links resolve against the opposite published commit. Section 17 links
  to both reviews. The incremental #49 diff from #47 contains eight research files.
  Seven access tests, four option tests and one simulated workspace check passed.
  The pilot matched 195 synthetic views and paused GAME06. No participant evidence was collected.
- Agent 2 should test [private runs](PRIVATE_PAIR_WORKER.md) with separate seats and workspaces.
  Four cases passed with real pinned synthetic replay, divergent input rejection, session-backed
  isolation, grant downgrade, revocation, retry limits and crash recovery. The local model is
  least squares on three aligned pairs. The #50 browser fixture is unchanged. No hosted model,
  billing sync, private browser integration, scheduler or production acceptance is claimed.

## Reproduction

Use Python 3.12 with backend dependencies, backend on PYTHONPATH, the two #50 fixture
variables and FUTURES_BOT pointing to the built Release mnq-robot.exe.
Run the following from the repository root.

```powershell
python -m pytest -q backend/tests tests/test_market_data.py tests/test_walk_forward_inputs.py
python -m pytest -q tests/test_futures_research.py
python backend/tests/check_order_grid.py
python -m unittest discover -s docs/research/ai-quant-specialists
python -m unittest discover -s docs/research/black-scholes-merton
python docs/research/ai-quant-specialists/verify_pilot.py
python docs/research/black-scholes-merton/verify_reference.py
python docs/research/black-scholes-merton/verify_workspace.py
$env:GIT_CEILING_DIRECTORIES = "$env:LOCALAPPDATA\Temp"
ctest --test-dir build/pilot-msvc -C Release --output-on-failure
```

Python passed 148 plus 11 tests. MSVC 19.44 Release passed 57/57 CTest checks,
including the futures CLI. The initial build lacked OpenSSL. Reconfigure with
OpenSSL headers and import libraries and put its bin directory on PATH.
The local OpenSSL 3.5.9 package SHA-256 was
`21eb85790bfa29ef178a40951afb72ce9b67e08a6ed836ebe5571e68fbbbd512`.
The Git ceiling keeps an unrelated home repository outside the temporary test directory.

Keep historical evaluation and replay optimization on hold. No provider admission,
approval, merge, deployment or broker access was performed. To roll back locally,
switch to the starting revision. Preserve any test database separately.
