# Token-Savings Simulation Plan

Goal: measure, on our own repository, how much token spend each code-context tool
actually saves when driving Codex, and whether answer quality holds up.

Tools under test (one arm each):

| Arm | Tool | Kind |
|---|---|---|
| `baseline` | none (bare Codex) | reference |
| `codegraph` | CodeGraph | code graph |
| `serena` | Serena | semantic code toolkit (MCP) |
| `graphify` | Graphify | corpus graph |

Published head-to-head numbers (Codex, Django tasks) to try to reproduce:
CodeGraph -24.4%, Serena -14.8%, Graphify -8.9% output tokens.
Treat those as the hypothesis, not the result.

## Pilot configuration (2026-12-08)

- `codex-cli 0.172.0`, model `gpt-6.2-astra`, reasoning effort `medium`
- One run of T1 per arm (baseline, serena, codegraph, graphify)
- Per-arm `CODEX_HOME` with only `auth.json` + `config.toml` (MCP server entry)

## Fairness rules

1. Same model and Codex version for every arm; record both.
2. Pin each tool to an exact version; record it in the arm README.
3. Each arm gets a fresh copy of the repo and a fresh index:
   `cp -a <repo> simulations/token-savings/<arm>/repo` (gitignored), or a
   `git worktree add` outside the repo. Never share one tree between arms.
4. Same task prompt, verbatim, pasted from the task list below.
5. 3 runs per task per arm, report the median. Record failed runs with their
   exit status and report the failure rate; only exclude failures from the
   median when that is stated explicitly.
6. No mid-run hints from a human. If the agent fails, that is a result.
7. Warm-up run per arm is discarded (index build must not count as savings).

## Metrics

Capture per run from Codex session output (`codex exec --json ...`, usage fields):

- input tokens, cached input tokens, output tokens, reasoning tokens
- tool calls, turns
- wall time
- correctness 1-5 (human or held-out judge), and files read

Savings % = (baseline median - arm median) / baseline median, per token type.
Report output tokens separately from total tokens; they move differently.
Report median, IQR and p95 per arm (`analyze.py`). With fewer than ~20 runs
p95 is close to the maximum, so treat it as a smoke number until then.

## Task list (fixed prompts, this repo)

- T1: "Where is the replay command implemented and how does it compute
  simulated fills? Trace the full path from CLI entry to fill ledger."
- T2: "Trace how auth diagnostic logging is configured at app startup and
  where each log line is emitted."
- T3: "Which schemas validate USGOLD entry signals, and where are they consumed
  in the backend simulator?"
- T4: "Find every place portfolio risk checks run before a simulated fill is
  recorded."
- T5: "Starting from the frontend integration test, list every backend endpoint
  it hits and where each is implemented."

## Procedure

1. Fill in each arm README (version, install, Codex hookup).
2. Run baseline for T1-T5, 3x each; record in `results.csv`.
3. Repeat for each tool arm.
4. Compute medians, IQR, p95 and savings % (`analyze.py`); fill the summary in
   `README.md`.
5. Keep the arm if quality >= baseline - 1 point and median savings > 0.

## Isolation boundary

`run_arm.sh` runs Codex with `--dangerously-bypass-approvals-and-sandbox`
(no approvals, no sandbox) under a timeout (`RUN_TIMEOUT`, default 1800 s).
Each run happens in a disposable, gitignored copy of the repo with a
per-arm `CODEX_HOME` containing only `auth.json` and `config.toml`.
Network access is required for the model API and the MCP server.
Do not run arms on a machine holding credentials you would not expose to a
fully autonomous agent; use a container or VM when in doubt.

## Out of scope

- Vendor marketing benchmarks (we only trust our own runs on this repo).
- Multi-agent or subagent fan-out; single Codex session only.
