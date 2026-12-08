#!/usr/bin/env bash
# Run one task in one arm: ./run_arm.sh <arm> <task_id> [run_id]
# arm: baseline | repowise | codegraph | serena | graphify
# Requires: Codex logged in, arm set up per README, repo copy in <arm>/repo.
# Env: MODEL, REASONING_EFFORT, RUN_TIMEOUT (seconds),
#      FORCE=1 to overwrite an existing run id.
set -euo pipefail

ARM=${1:?arm}
TASK_ID=${2:?task id, e.g. T1}
RUN=${3:-1}
HERE=$(cd "$(dirname "$0")" && pwd)
MODEL=${MODEL:-gpt-6.2-astra}
REASONING_EFFORT=${REASONING_EFFORT:-medium}
RUN_TIMEOUT=${RUN_TIMEOUT:-1800}
FORCE=${FORCE:-0}

# Arm directory and the tool version recorded in ../results.csv.
# Update the version here (and in <arm>/README.md) when an arm is upgraded.
case "$ARM" in
  baseline)  ARM_DIR=${BASELINE_DIR:-/tmp/opencode/trade-baseline}; DEFAULT_TOOL_VERSION=none ;;
  repowise)  ARM_DIR=$HERE/repowise;                                DEFAULT_TOOL_VERSION=0.63.0 ;;
  codegraph) ARM_DIR=$HERE/codegraph;                               DEFAULT_TOOL_VERSION=1.6.7 ;;
  serena)    ARM_DIR=$HERE/serena;                                  DEFAULT_TOOL_VERSION=2.1.0-048c9e64 ;;
  graphify)  ARM_DIR=$HERE/graphify;                                DEFAULT_TOOL_VERSION=0.9.128 ;;
  *) echo "unknown arm: $ARM" >&2; exit 2 ;;
esac
TOOL_VERSION=${TOOL_VERSION:-$DEFAULT_TOOL_VERSION}

TASK_FILE=$HERE/tasks/$TASK_ID.md
[ -f "$TASK_FILE" ] || { echo "no such task: $TASK_FILE" >&2; exit 2; }
TASK=$(cat "$TASK_FILE")
[ -n "$TASK" ] || { echo "empty task file: $TASK_FILE" >&2; exit 2; }

OUT=$ARM_DIR/runs/$TASK_ID-r$RUN
if [ -e "$OUT/run.jsonl" ] && [ "$FORCE" != 1 ]; then
  echo "run already recorded: $OUT (set FORCE=1 to overwrite)" >&2
  exit 1
fi
mkdir -p "$OUT"

cd "$ARM_DIR"
RUN_DATE=$(date -u +%F)
WALL_START=$(date +%s)
CODEX_VERSION=$(codex --version 2>/dev/null | awk '{print $2}' || true)

set +e
timeout "$RUN_TIMEOUT" env CODEX_HOME=$ARM_DIR/codex-home codex exec \
  --json --skip-git-repo-check --dangerously-bypass-approvals-and-sandbox \
  -C repo -m "$MODEL" -c model_reasoning_effort="$REASONING_EFFORT" \
  -o "$OUT/last-message.md" "$TASK" > "$OUT/run.jsonl" 2> "$OUT/run.err"
STATUS=$?
set -e
WALL_TIME=$(( $(date +%s) - WALL_START ))

COLLECT=(python3 "$HERE/collect.py" "$ARM" "$TASK_ID" "$RUN" "$OUT/run.jsonl" --write)
if [ "$STATUS" -ne 0 ]; then
  COLLECT+=(--allow-malformed)
fi
RUN_DATE=$RUN_DATE CODEX_VERSION=$CODEX_VERSION TOOL_VERSION=$TOOL_VERSION \
  MODEL=$MODEL EXIT_STATUS=$STATUS WALL_TIME_S=$WALL_TIME \
  "${COLLECT[@]}"
exit "$STATUS"
