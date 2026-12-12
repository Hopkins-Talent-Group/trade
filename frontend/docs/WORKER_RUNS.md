# Local worker replay for Week 2

The [Agent 1 handoff](https://github.com/vitrixLab/trade/issues/42#workstreams-and-ownership) uses the reviewed #43 synthetic inputs and the #41 read-only replay CLI. The two cards start with recorded examples. The replay buttons run the reader again with the captured decision and feature close. No model inference or order submission occurs.

## Reproduce the handoff

Use Node 22, Python 3.12 on PATH and the backend test dependencies for Playwright. In the shared repository, the UI checkout is `build/agent1-week2-ui`, the clean replay checkout is `build/issue-43-portable-review`, and the extracted bundle is in the UI checkout's `build/worker-fixture`. For a fresh setup, extract the [published ZIP](https://raw.githubusercontent.com/vitrixLab/trade/de5ae72a5ed1b4fcb07bf62d62471d201bb54d9c/evidence/issue-43/issue-43-agent1-evidence.zip) there after checking SHA-256 `db0963338e3b970ee606b741258f6bb4676977961550439f346aaa06e5a62f4f`. Use a separate replay checkout at `3ba97898c2665ef540529a76900ed0b65a6a64ca`.

From the shared repository root in PowerShell, verify the package and run the UI. The integration suite starts its own temporary API and frontend on ports 18000 and 13000.

```powershell
Set-Location build/issue-43-portable-review
$env:PYTHONPATH = '.'
$env:PYTHONDONTWRITEBYTECODE = '1'
python ../agent1-week2-ui/build/worker-fixture/verify.py
Set-Location ../agent1-week2-ui/frontend
$env:TRADE_WORKER_FIXTURE_DIR = (Resolve-Path ../build/worker-fixture).Path
$env:TRADE_WORKER_REPLAY_ROOT = (Resolve-Path ../../issue-43-portable-review).Path
$env:BACKEND_ORIGIN = 'http://127.0.0.1:18000'
$env:PYTHONPATH = (Resolve-Path ../../pr-review-deps).Path
npm.cmd ci
npm.cmd run lint
npm.cmd run build
npm.cmd run test:integration
npm.cmd run start -- --hostname 127.0.0.1 --port 13042
```

Open [AI worker runs](http://127.0.0.1:13042/workspace/worker-runs). Run each replay. The verified input should produce a research question and a BTCUSD / ETHUSD pair with three aligned UTC observations for human review. The divergent input should show `REPLAY_VERIFICATION_FAILED` and zero candidates. Check both elapsed times, follow both evidence links and compare all six downloads with the package manifest. With only the fixture directory configured, the page provides the recorded preview. With neither variable set, the workspace omits the link and the routes return 404.

## Run and evidence contract

- The local browser submits a same-origin `POST /workspace/worker-runs/jobs?fixture=synthetic-pair-success` or `?fixture=synthetic-replay-failure`. The response is 202 with a unique `jobId`, fixture `id`, status, elapsed milliseconds, decision cutoff, evidence link and candidate list. Submissions for the same pending fixture share the job. One process serializes jobs and reads one archive leg at a time.
- Poll `GET /workspace/worker-runs/jobs?id=<jobId>`. A queued job runs and then completes or fails. Elapsed time includes queueing, input checks and Python startup. A successful match requires all three timestamps on each leg to agree in order. A prefix mismatch rejects the replay. Other worker errors use `WORKER_UNAVAILABLE`. Pending and failed jobs have zero candidates. A lost status response clears the displayed candidate and offers a retry.
- The local server holds up to 32 runs in memory and evicts the oldest finished run when full. A tab remembers its last job per fixture. Unknown, evicted and pre-restart IDs return 404. Unknown fixture IDs return 400 and foreign submission origins return 403.
- The evidence link selects the fixture by ID. The view shows decision time, feature close, reader revision and the archive, receipt and decision snapshot. Each replay stages checksum-verified bytes in a temporary directory. Downloads verify the same pinned manifest. The recorded bundle and new runs share those inputs. Separate evidence for timing qualification lives in [#43](https://github.com/vitrixLab/trade/issues/43#issuecomment-7624616791).

## Dependencies for model-backed runs

The [Celery application](../../backend/app/worker.py) needs a broker, result backend and a running worker. The [memo and signal task stubs](../../backend/app/tasks/ai_tasks.py) need an approved provider, server-side credentials, versioned model, prompts and output schema, plus validation of cited inputs. Integration needs workspace-authorized submission, status and evidence endpoints, durable run IDs with retry handling, a pinned entitled dataset and decision receipts, and recorded model provenance. Require successful replay before pair preparation and route each proposal to [human plan review](../../docs/database/request-flows.md). Agent 2 owns independent UI and historical input review.

## Research desk and private runs

Open [the local overview](http://127.0.0.1:13051/workspace/overview) to inspect
the demo queue, the dated issue 51 development snapshot and the synthetic replay.
The private path uses the [SQL worker](../../docs/PRIVATE_PAIR_WORKER.md).
The original public replay uses its own in-memory jobs.

To reproduce the local desk, configure the fixture and pinned replay root as above.
Install backend requirements and frontend dependencies. From the repository root
in PowerShell, set these variables in both terminals before starting the servers.

```powershell
$env:PYTHONPATH = (Resolve-Path backend).Path
$env:BACKEND_ORIGIN = 'http://127.0.0.1:18051'
```

In the first terminal, set LOCAL_TEST_ADMIN_PASSWORD to a temporary local password.
Run `python frontend/e2e/serve_desk.py`. This starts a loopback API and queue
poller. It creates a new temporary database with one authorized test workspace.
Stopping the API removes that database.

In the second terminal, run the following.

```powershell
Set-Location frontend
npm.cmd run build
npm.cmd run start -- --hostname 127.0.0.1 --port 13051
```

Sign in as `admin` using the temporary password. Under Research sandbox, open
Private runs, select Verified archive and run the model. Refresh to check job
recovery and download the evidence. Select Divergent archive to check rejection.
The private browser test in `e2e/desk.spec.ts` requires the running desk and
DESK_PREVIEW_PASSWORD set to the temporary password. Keep test credentials local.
