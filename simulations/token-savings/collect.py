#!/usr/bin/env python3
"""Collect one Codex JSONL run into a results.csv row.

Usage: collect.py <arm> <task_id> <run> <jsonl> [--write] [--allow-malformed]

Provenance is read from the environment so run_arm.sh can fill it in:
RUN_DATE, CODEX_VERSION, TOOL_VERSION, MODEL, EXIT_STATUS, WALL_TIME_S.
"""
import argparse
import csv
import datetime
import json
import os
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
CSV_PATH = HERE / "results.csv"
FIELDS = [
    "date",
    "arm",
    "tool_version",
    "codex_version",
    "model",
    "task_id",
    "run",
    "input_tokens",
    "cached_input_tokens",
    "output_tokens",
    "reasoning_tokens",
    "total_tokens",
    "tool_calls",
    "mcp_calls",
    "shell_commands",
    "turns",
    "wall_time_s",
    "exit_status",
    "correctness_1_5",
    "notes",
]
USAGE_KEYS = (
    "input_tokens",
    "cached_input_tokens",
    "output_tokens",
    "reasoning_output_tokens",
)


def warn(message: str) -> None:
    print(f"warning: {message}", file=sys.stderr)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Collect one Codex JSONL run into a results.csv row."
    )
    parser.add_argument("arm")
    parser.add_argument("task_id")
    parser.add_argument("run", type=int)
    parser.add_argument("jsonl", type=pathlib.Path)
    parser.add_argument(
        "--write",
        action="store_true",
        help="write the row into results.csv (replacing an existing row for the same arm/task/run)",
    )
    parser.add_argument(
        "--allow-malformed",
        action="store_true",
        help="keep going on malformed JSONL lines or a run without turns (for failed runs)",
    )
    return parser.parse_args()


def read_run(path: pathlib.Path, allow_malformed: bool):
    usage = dict.fromkeys(USAGE_KEYS, 0)
    turns = 0
    item_types: dict[str, int] = {}
    malformed = 0
    with open(path) as f:
        for lineno, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                ev = json.loads(line)
            except json.JSONDecodeError as exc:
                malformed += 1
                warn(f"{path}:{lineno}: malformed JSON ({exc})")
                continue
            kind = ev.get("type")
            if kind == "turn.completed":
                turns += 1
                turn_usage = ev.get("usage") or {}
                missing = [key for key in USAGE_KEYS if key not in turn_usage]
                if missing:
                    warn(
                        f"{path}:{lineno}: turn.completed missing usage keys "
                        f"{missing}; counted as 0"
                    )
                for key in USAGE_KEYS:
                    usage[key] += turn_usage.get(key, 0) or 0
            elif kind == "item.completed":
                item = ev.get("item", {}).get("type", "?")
                item_types[item] = item_types.get(item, 0) + 1
    if malformed and not allow_malformed:
        raise SystemExit(
            f"error: {malformed} malformed line(s) in {path}; "
            "fix the run or pass --allow-malformed"
        )
    if turns == 0:
        message = f"no turn.completed events in {path}"
        if not allow_malformed:
            raise SystemExit(f"error: {message}")
        warn(message)
    return usage, turns, item_types, malformed


def build_row(args: argparse.Namespace, usage, turns, item_types, malformed) -> dict:
    non_actions = item_types.get("agent_message", 0) + item_types.get("reasoning", 0)
    notes = "items=" + json.dumps(item_types, sort_keys=True)
    if malformed:
        notes += f" malformed_lines={malformed}"
    return {
        "date": os.environ.get("RUN_DATE") or datetime.date.today().isoformat(),
        "arm": args.arm,
        "tool_version": os.environ.get("TOOL_VERSION", ""),
        "codex_version": os.environ.get("CODEX_VERSION", ""),
        "model": os.environ.get("MODEL", ""),
        "task_id": args.task_id,
        "run": args.run,
        "input_tokens": usage["input_tokens"],
        "cached_input_tokens": usage["cached_input_tokens"],
        "output_tokens": usage["output_tokens"],
        "reasoning_tokens": usage["reasoning_output_tokens"],
        "total_tokens": usage["input_tokens"] + usage["output_tokens"],
        "tool_calls": sum(item_types.values()) - non_actions,
        "mcp_calls": item_types.get("mcp_tool_call", 0),
        "shell_commands": item_types.get("command_execution", 0),
        "turns": turns,
        "wall_time_s": os.environ.get("WALL_TIME_S", ""),
        "exit_status": os.environ.get("EXIT_STATUS", ""),
        "correctness_1_5": "",
        "notes": notes,
    }


def _key(arm, task_id, run) -> tuple:
    return (str(arm), str(task_id), str(run))


def write_row(row: dict) -> None:
    rows: list[dict] = []
    if CSV_PATH.exists():
        with open(CSV_PATH, newline="") as f:
            rows = list(csv.DictReader(f))
    key = _key(row["arm"], row["task_id"], row["run"])
    for i, existing in enumerate(rows):
        if _key(existing.get("arm"), existing.get("task_id"), existing.get("run")) == key:
            rows[i] = row
            break
    else:
        rows.append(row)
    with open(CSV_PATH, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    args = parse_args()
    if not args.jsonl.exists():
        raise SystemExit(f"error: no such file: {args.jsonl}")
    usage, turns, item_types, malformed = read_run(args.jsonl, args.allow_malformed)
    row = build_row(args, usage, turns, item_types, malformed)
    if args.write:
        write_row(row)
    else:
        csv.DictWriter(sys.stdout, fieldnames=FIELDS).writerow(row)


if __name__ == "__main__":
    main()
