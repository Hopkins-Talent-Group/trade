# Arm: Graphify

Corpus graph for agent context. Vendor claims up to 75x/80% reductions on large
corpora; the Codex head-to-head measured -8.9% output tokens (lowest of the
four). This arm checks which claim survives on our repo.

- Source: https://github.com/Graphify-Labs/graphify
- Version: **0.9.128** (PyPI `graphifyy[mcp]`, installed via uv into `venv/`)

## Setup (done)

```sh
uv pip install --python venv/bin/python "graphifyy[mcp]"
venv/bin/graphify extract repo --code-only
```

Graph of this repo: 1,520 nodes, 2,829 edges, 82 communities
(`repo/graphify-out/graph.json`), code-only so no LLM calls.

## Codex hookup (done)

`codex-home/config.toml`:

```toml
[mcp_servers.graphify]
command = "<arm>/graphify/venv/bin/graphify-mcp"
args = ["--graph", "<arm>/graphify/repo/graphify-out/graph.json"]
```

Verified exposed tools (13): `query_graph`, `affected`, `shortest_path`,
`get_node`, `get_neighbors`, `get_community`, `god_nodes`, `get_section`,
`graph_stats`, `import_cycles`, `list_prs`, `get_pr_impact`, `triage_prs`.

## Arm notes

- Runs recorded in `../results.csv` with arm=`graphify`.
