#!/usr/bin/env python3
"""Summarize results.csv per arm: n, failures, median, IQR, p95.

Usage: analyze.py [results.csv]

p95 uses linear interpolation. With fewer than ~20 runs it is close to the
maximum, so treat it as a smoke number until an arm has more runs.
"""
import csv
import pathlib
import statistics
import sys

HERE = pathlib.Path(__file__).resolve().parent


def percentile(values, p: float):
    """Linear-interpolated percentile, p in [0, 100]."""
    ordered = sorted(values)
    if not ordered:
        return None
    if len(ordered) == 1:
        return ordered[0]
    rank = (len(ordered) - 1) * p / 100
    lower = int(rank)
    upper = min(lower + 1, len(ordered) - 1)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (rank - lower)


def effective_input(row) -> float:
    """Cached input weighted at 10% of list price (see README)."""
    total = int(row["input_tokens"])
    cached = int(row["cached_input_tokens"])
    return (total - cached) + 0.1 * cached


def summarize(rows) -> dict:
    totals = [int(r["total_tokens"]) for r in rows]
    outputs = [int(r["output_tokens"]) for r in rows]
    effective = [effective_input(r) for r in rows]
    return {
        "n": len(rows),
        "failures": sum(1 for r in rows if str(r.get("exit_status") or "0") != "0"),
        "mcp_calls": sum(int(r["mcp_calls"]) for r in rows if r.get("mcp_calls")),
        "shell_commands": sum(
            int(r["shell_commands"]) for r in rows if r.get("shell_commands")
        ),
        "output_median": statistics.median(outputs),
        "output_p95": percentile(outputs, 95),
        "total_median": statistics.median(totals),
        "total_iqr": percentile(totals, 75) - percentile(totals, 25),
        "total_p95": percentile(totals, 95),
        "effective_median": statistics.median(effective),
        "effective_p95": percentile(effective, 95),
    }


def main() -> None:
    path = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "results.csv"
    by_arm: dict[str, list] = {}
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            if not row.get("total_tokens"):
                continue
            by_arm.setdefault(row["arm"], []).append(row)
    summary = {arm: summarize(rows) for arm, rows in by_arm.items()}

    print(
        f"{'arm':<10} {'n':>2} {'fail':>4} {'mcp':>3} {'sh':>3} "
        f"{'out_med':>8} {'out_p95':>8} {'tot_med':>8} {'tot_iqr':>8} "
        f"{'tot_p95':>8} {'eff_med':>8} {'eff_p95':>8}"
    )
    for arm in sorted(summary):
        s = summary[arm]
        print(
            f"{arm:<10} {s['n']:>2} {s['failures']:>4} {s['mcp_calls']:>3} "
            f"{s['shell_commands']:>3} {s['output_median']:>8.0f} "
            f"{s['output_p95']:>8.0f} {s['total_median']:>8.0f} "
            f"{s['total_iqr']:>8.0f} {s['total_p95']:>8.0f} "
            f"{s['effective_median']:>8.0f} {s['effective_p95']:>8.0f}"
        )

    base = summary.get("baseline")
    if base:
        print("\nsavings vs baseline (median, %):")
        for arm in sorted(summary):
            if arm == "baseline":
                continue
            s = summary[arm]
            for metric, label in (
                ("output_median", "output"),
                ("total_median", "total"),
                ("effective_median", "effective input"),
            ):
                delta = (s[metric] - base[metric]) / base[metric] * 100
                print(f"  {arm:<10} {label:<15} {delta:+6.1f}%")

    if any(s["n"] < 20 for s in summary.values()):
        print("\nnote: p95 with n < 20 is close to the maximum - smoke number only.")


if __name__ == "__main__":
    main()
