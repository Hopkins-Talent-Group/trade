# Arm: repowise

Code graph / context layer for the agent. Published benchmark says -31.6%
output tokens on Codex (vendor-published, treat as hypothesis).

- Source: https://repowise.dev (docs: https://docs.repowise.dev)
- Target version: 0.63.0

## STATUS: BLOCKED (2026-12-08)

Install fails on this machine (Linux aarch64, Python 3.13/3.12/3.11):

```
tree-sitter-gdscript==6.1.0  # dependency of repowise
src/parser.c: fatal error: tree_sitter/parser.h: No such file or directory
```

Attempts made:

1. `uv pip install repowise` on Python 3.13 - missing Python headers.
2. Same on uv-managed Python 3.12 - gdscript grammar build fails.
3. Python 3.11 - same failure.
4. Supplied `tree_sitter/parser.h` via `CFLAGS=-I...` (current header) -
   ABI mismatch (`TSLanguage has no member named 'version'`).
5. Same with the tree-sitter v0.20.6 header - still fails to build.

No prebuilt aarch64 wheel for `tree-sitter-gdscript` is available. Workarounds
left: build on x86_64, use the hosted Repowise MCP endpoint, or wait for an
upstream wheel. Then: `repowise init --yes --no-prose` in the repo copy,
`repowise agents add --target=codex --yes`.

## Codex hookup (template)

```toml
[mcp_servers.repowise]
command = "<repowise launcher>"
args = ["<mcp args from docs>"]
```

- Runs recorded in `../results.csv` with arm=`repowise` once unblocked.
