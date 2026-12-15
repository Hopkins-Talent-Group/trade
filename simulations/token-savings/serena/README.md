# Arm: Serena

Semantic code toolkit (LSP-backed) exposed over MCP. Published benchmark says
-14.8% output tokens on Codex, at more tool calls than the graph tools.

- Source: https://github.com/oraios/serena
- Version: **2.1.0-048c9e64** (installed via uv into `venv/`, Python 3.12)
- Project config: `serena/repo/.serena/project.yml`, language server `python`

## Setup (done)

```sh
uv venv --python 3.12 venv
uv pip install --python venv/bin/python serena-agent
venv/bin/serena project create repo --ls python
```

## Codex hookup (done)

`codex-home/config.toml`:

```toml
[mcp_servers.serena]
command = "<arm>/serena/venv/bin/serena"
args = ["start-mcp-server", "--context", "codex", "--project", "<arm>/serena/repo"]
```

Verified exposed tools: `mcp__serena__activate_project`,
`mcp__serena__initial_instructions`, `mcp__serena__serena_repl`
(REPL agent interface, 3 tools).

## Arm notes

- The context is `codex`, but Serena's global config chose the `REPL` agent
  interface; the full toolkit is reachable through `serena_repl`.
- Runs recorded in `../results.csv` with arm=`serena`.
