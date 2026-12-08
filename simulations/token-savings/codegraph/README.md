# Arm: CodeGraph

Code graph MCP for agent context. Published benchmark says -24.4% output
tokens on Codex and it is reportedly ~20x cheaper to build than repowise.

- Source: https://github.com/colbymchenry/codegraph
- Version: **1.6.7** (npm `@colbymchenry/codegraph`, binary at
  `/home/citrixlabph/node_modules/.bin/codegraph`)

## Setup (done)

```sh
codegraph init simulations/token-savings/codegraph/repo
```

Index of this repo: 121 files, 1,546 nodes, 3,071 edges in 41.5 s
(`.codegraph/codegraph.db` in the repo copy).

## Codex hookup (done)

`codex-home/config.toml`:

```toml
[mcp_servers.codegraph]
command = "/home/citrixlabph/node_modules/.bin/codegraph"
args = ["serve", "--mcp", "--path", "<arm>/codegraph/repo", "--no-telemetry"]
```

Verified exposed tool: `mcp__codegraph__codegraph_explore`.

## Arm notes

- T1 pilot: MCP tool available but not called; agent answered via shell
  commands (codegraph install also writes AGENTS.md instructions - we did not
  install those, only the MCP server).
- Runs recorded in `../results.csv` with arm=`codegraph`.
