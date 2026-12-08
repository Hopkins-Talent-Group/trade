#!/usr/bin/env bash
# Run one task in one arm: ./run_arm.sh <arm> <task_id> [run_id]
# arm: baseline | repowise | codegraph | serena | graphify
# Requires: Codex logged in, arm set up per README, repo copy in <arm>/repo.
set -euo pipefail
ARM=${1:?arm}
TASK_ID=${2:?task id, e.g. T1}
RUN=${3:-1}
HERE=$(cd "$(dirname "$0")" && pwd)
if [ "$ARM" = baseline ]; then
  ARM_DIR=/tmp/opencode/trade-baseline
else
  ARM_DIR=$HERE/$ARM
fi
TASK=$(sed -n '1p' "$HERE/tasks/$TASK_ID.md")
OUT=$ARM_DIR/runs/$TASK_ID-r$RUN
mkdir -p "$OUT"
cd "$ARM_DIR"
CODEX_HOME=$ARM_DIR/codex-home codex exec \
  --json --skip-git-repo-check --dangerously-bypass-approvals-and-sandbox \
  -C repo -m gpt-6.2-astra -c model_reasoning_effort=medium \
  -o "$OUT/last-message.md" "$TASK" > "$OUT/run.jsonl" 2> "$OUT/run.err"
python3 "$HERE/collect.py" "$ARM" "$TASK_ID" "$RUN" "$OUT/run.jsonl" --write
