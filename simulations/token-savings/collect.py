#!/usr/bin/env python3
"""Collect one Codex JSONL run into a results.csv row.

Usage: collect.py <arm> <task_id> <run> <jsonl> [--write]
"""
import csv
import datetime
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent


def main() -> None:
    arm, task, run, path = sys.argv[1:5]
    write = "--write" in sys.argv
    usage = {
        "input_tokens": 0,
        "cached_input_tokens": 0,
        "output_tokens": 0,
        "reasoning_output_tokens": 0,
    }
    turns = 0
    item_types: dict[str, int] = {}
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                continue
            kind = ev.get("type")
            if kind == "turn.completed":
                turns += 1
                for key in usage:
                    usage[key] += ev.get("usage", {}).get(key, 0) or 0
            elif kind == "item.completed":
                item = ev.get("item", {}).get("type", "?")
                item_types[item] = item_types.get(item, 0) + 1
    non_actions = item_types.get("agent_message", 0) + item_types.get("reasoning", 0)
    tool_calls = sum(item_types.values()) - non_actions
    total = usage["input_tokens"] + usage["output_tokens"]
    row = [
        datetime.date.today().isoformat(),
        arm,
        "",
        "",
        "gpt-6.2-astra",
        task,
        run,
        usage["input_tokens"],
        usage["cached_input_tokens"],
        usage["output_tokens"],
        usage["reasoning_output_tokens"],
        total,
        tool_calls,
        turns,
        "",
        "",
        "items=" + json.dumps(item_types, sort_keys=True),
    ]
    with open(HERE / "results.csv", "a", newline="") if write else sys.stdout as out:
        csv.writer(out).writerow(row)


if __name__ == "__main__":
    main()
