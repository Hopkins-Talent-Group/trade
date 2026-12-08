# Token-Savings Simulations

Four isolated test arms comparing code-context tools for Codex token spend on
this repository: repowise, CodeGraph, Serena, Graphify.

- Protocol and fairness rules: [PLAN.md](PLAN.md)
- Raw run ledger: [results.csv](results.csv)
- Each arm folder holds its own setup notes, ignores and scratch notes.

## Layout

```
simulations/token-savings/
├── PLAN.md          # experiment protocol, tasks, fairness rules
├── results.csv      # one row per Codex run
├── collect.py       # JSONL run -> results.csv row
├── run_arm.sh       # reproducible single run
├── tasks/           # fixed task prompts (T1...)
├── repowise/        # arm: repowise  (BLOCKED: install fails on aarch64)
├── codegraph/       # arm: CodeGraph
├── serena/          # arm: Serena
└── graphify/        # arm: Graphify
```

Repo copies and tool indexes live inside each arm folder and are gitignored;
only notes and results are committed.

## Pilot results (T1, 1 run per arm)

Config: `codex-cli 0.172.0`, model `gpt-6.2-astra`, reasoning effort `medium`,
task T1 ("trace replay command to fill ledger"), repo copy at `HEAD`.

| Arm | Input | Cached input | Output | Total | Actions | MCP calls | Output vs base | Total vs base |
|---|---|---|---|---|---|---|---|---|
| baseline | 98,071 | 78,080 | 1,439 | 99,510 | 3 | – | 0% | 0% |
| repowise | – | – | – | – | – | – | BLOCKED | – |
| serena | 175,991 | 156,672 | 1,675 | 177,666 | 6 | 1 | +16.4% | +78.5% |
| codegraph | 98,361 | 80,768 | 1,712 | 100,073 | 3 | 0 | +19.0% | +0.6% |
| graphify | 157,361 | 131,200 | 1,630 | 158,991 | 4 | 0 | +13.3% | +59.8% |

Weighting cached input at 10% of list price, effective input cost is:
baseline 27.8k, serena 35.0k (+25.9%), codegraph 25.7k (-7.7%),
graphify 39.3k (+41.3%).

Quality: all four answers traced `main()` -> `runResearch()` ->
`Simulation::enter/manage` correctly and cited real file:line anchors. Spot
checks (e.g. volume-weighted session VWAP) verified against source for Serena
and Graphify. n=1: treat quality as a tie, not a ranking.

## What the pilot shows (and does not)

- No tool reduced output tokens vs baseline in this run; all were at or above it.
- CodeGraph is the only arm roughly neutral in total spend - because the agent
  never called it (0 MCP calls; it solved the task with shell).
- Serena and Graphify add ~60-80% total tokens from tool schemas and
  instructions (mostly cached). Serena at least used its tool (2 calls) and
  produced the most complete answer.
- The deciding factor in this pilot is whether Codex actually reaches for the
  tool, not the graph quality. Codex used each MCP tool 0-2 times without an
  AGENTS.md nudge.
- Single run, single task, medium effort: this is a smoke result, not a
  ranking. Next: install each tool's always-use instructions, run T1-T5 x3.

## Status

- [x] Arm setup: serena, codegraph, graphify wired into Codex MCP
- [ ] repowise arm (blocked: tree-sitter-gdscript build fails on aarch64)
- [x] Pilot runs (T1 x1 per arm)
- [x] Harness hardened: strict JSONL collection, recorded provenance,
      multi-line prompts, idempotent run ids, unit tests
- [ ] Full runs (T1-T5 x3 per arm) with always-on instructions
- [ ] Summary filled, decision recorded
