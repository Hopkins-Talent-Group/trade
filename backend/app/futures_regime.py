"""Attach point-in-time DeepSeek regime assessments to a stream of completed futures bars."""

import argparse
from collections import deque
from datetime import datetime, timedelta, timezone
import json
import math
import os
import sys
from urllib.error import URLError
from urllib.request import Request, urlopen


FIELDS = {
    "regime": ("trending", "ranging", "volatile"),
    "bias": ("long", "short", "neutral"),
    "risk_level": ("low", "high"),
}
PROMPT = (
    "Classify the supplied completed futures bars for research. Return one JSON object, "
    'for example {"regime":"ranging","bias":"neutral","risk_level":"high"}. '
    "Only use these categories: " + json.dumps(FIELDS) + ". Use high risk when evidence is insufficient."
)


def classify(key, model, symbol, bars):
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": PROMPT},
            {"role": "user", "content": json.dumps({"symbol": symbol, "bars": list(bars)}, allow_nan=False)},
        ],
        "response_format": {"type": "json_object"},
    }
    req = Request("https://api.deepseek.com/chat/completions", data=json.dumps(body).encode(),
                  headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    with urlopen(req, timeout=12) as response:
        result = json.load(response)
    choice = result["choices"][0]
    output = json.loads(choice["message"]["content"])
    if choice.get("finish_reason") != "stop" or not isinstance(output, dict) or set(output) != set(FIELDS):
        raise ValueError("incomplete classification")
    if any(output[field] not in allowed for field, allowed in FIELDS.items()):
        raise ValueError("invalid regime category")
    return output


def stamp(value):
    return value.strftime("%Y-%m-%dT%H:%M:%SZ")


def enrich(frames, write, classify_bars, now):
    history = {}
    prior = {}
    last_close = None
    for frame in frames:
        closed = datetime.strptime(frame["closed_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        if last_close is not None and closed <= last_close:
            raise ValueError("expected chronological minutes")
        last_close = closed
        observed = now()
        if closed > observed:
            raise ValueError("bar has not closed")
        for bar in frame["bars"]:
            symbol, contract = bar["symbol"], bar["contract"]
            if symbol not in ("MNQ", "MGC") or not isinstance(contract, str) or not contract:
                raise ValueError("invalid futures contract")
            prices = {field: bar[field] for field in ("open", "high", "low", "close", "volume")}
            if any(type(v) not in (float, int) or not math.isfinite(v) or v < 0 for v in prices.values()):
                raise ValueError("invalid OHLCV")
            series = history.setdefault((symbol, contract), deque(maxlen=20))
            if series and series[-1]["closed_at"] != stamp(closed - timedelta(minutes=1)):
                series.clear()
                prior.pop((symbol, contract), None)
            series.append({"closed_at": frame["closed_at"], **prices})
            bar["assessment"] = prior.get((symbol, contract))
        # Publish the closed bar first. Its classification becomes available to later decisions.
        write(frame)
        if observed - closed >= timedelta(minutes=1):
            continue
        for bar in frame["bars"]:
            identity = bar["symbol"], bar["contract"]
            try:
                output = classify_bars(identity[0], history[identity])
                # Round availability up, so a subsecond response cannot appear known at an earlier close.
                received = now()
                available = received.replace(microsecond=0) + timedelta(seconds=bool(received.microsecond))
                prior[identity] = {**output, "available_at": stamp(available),
                                   "valid_until": stamp(closed + timedelta(minutes=3))}
                if available > closed + timedelta(minutes=3):
                    prior.pop(identity)
            except (URLError, OSError, ValueError, TypeError, IndexError, KeyError):
                prior.pop(identity, None)
                print(f"{identity[0]}: regime assessment unavailable", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True, help="DeepSeek model enabled for this account")
    args = parser.parse_args()
    key = os.environ.get("AI_API_KEY")
    if not key:
        parser.error("set AI_API_KEY for the selected DeepSeek account")

    def classify_bars(symbol, bars):
        return {**classify(key, args.model, symbol, bars), "model": args.model}

    frames = (json.loads(line) for line in sys.stdin if line.strip())
    try:
        enrich(frames, lambda frame: print(json.dumps(frame), flush=True), classify_bars,
               lambda: datetime.now(timezone.utc))
    except (ValueError, KeyError, TypeError) as exc:
        parser.exit(2, f"invalid input: {exc}\n")


if __name__ == "__main__":
    main()
