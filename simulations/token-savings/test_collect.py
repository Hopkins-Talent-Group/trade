#!/usr/bin/env python3
"""Tests for collect.py.

Run from the repo root:
  python3 -m unittest discover -s simulations/token-savings -p 'test_*.py'
"""
import csv
import io
import json
import os
import pathlib
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

import collect


class CollectTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = pathlib.Path(tmp.name)
        self.jsonl = self.dir / "run.jsonl"
        self.csv_path = self.dir / "results.csv"
        original = collect.CSV_PATH
        collect.CSV_PATH = self.csv_path
        self.addCleanup(setattr, collect, "CSV_PATH", original)

    def write_jsonl(self, events, raw=()):
        lines = [json.dumps(ev) for ev in events] + list(raw)
        self.jsonl.write_text("\n".join(lines) + "\n")

    def run_main(self, *extra, env=None):
        argv = sys.argv
        environ = os.environ.copy()
        sys.argv = ["collect.py", "arm", "T1", "1", str(self.jsonl), *extra]
        os.environ.update(env or {})
        try:
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                collect.main()
        finally:
            sys.argv = argv
            os.environ.clear()
            os.environ.update(environ)

    def rows(self):
        with open(self.csv_path, newline="") as f:
            return list(csv.DictReader(f))

    def test_aggregates_usage_and_splits_tool_calls(self):
        self.write_jsonl(
            [
                {
                    "type": "turn.completed",
                    "usage": {
                        "input_tokens": 10,
                        "cached_input_tokens": 4,
                        "output_tokens": 2,
                        "reasoning_output_tokens": 1,
                    },
                },
                {"type": "item.completed", "item": {"type": "agent_message"}},
                {"type": "item.completed", "item": {"type": "command_execution"}},
                {"type": "item.completed", "item": {"type": "mcp_tool_call"}},
            ]
        )
        self.run_main(
            "--write",
            env={
                "RUN_DATE": "2026-12-08",
                "MODEL": "m",
                "CODEX_VERSION": "0.1.0",
                "TOOL_VERSION": "9.9",
                "EXIT_STATUS": "0",
                "WALL_TIME_S": "12",
            },
        )
        [row] = self.rows()
        self.assertEqual(row["input_tokens"], "10")
        self.assertEqual(row["total_tokens"], "12")
        self.assertEqual(row["tool_calls"], "2")
        self.assertEqual(row["mcp_calls"], "1")
        self.assertEqual(row["shell_commands"], "1")
        self.assertEqual(row["model"], "m")
        self.assertEqual(row["codex_version"], "0.1.0")
        self.assertEqual(row["wall_time_s"], "12")

    def test_malformed_line_is_fatal_unless_allowed(self):
        self.write_jsonl(
            [{"type": "turn.completed", "usage": {"input_tokens": 1, "output_tokens": 1}}],
            raw=["this is not json"],
        )
        with self.assertRaises(SystemExit):
            self.run_main()
        self.run_main("--allow-malformed")
        self.assertFalse(self.csv_path.exists())  # no --write: nothing recorded
        self.run_main("--allow-malformed", "--write")
        [row] = self.rows()
        self.assertIn("malformed_lines=1", row["notes"])

    def test_rewriting_same_run_replaces_row(self):
        self.write_jsonl(
            [{"type": "turn.completed", "usage": {"input_tokens": 1, "output_tokens": 1}}]
        )
        self.run_main("--write")
        self.write_jsonl(
            [{"type": "turn.completed", "usage": {"input_tokens": 5, "output_tokens": 5}}]
        )
        self.run_main("--write")
        [row] = self.rows()
        self.assertEqual(row["input_tokens"], "5")


if __name__ == "__main__":
    unittest.main()
