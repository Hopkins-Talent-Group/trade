"""Evaluate a Directive 002 signal and replay one simulated USGOLD bracket offline."""

import argparse
from datetime import datetime, timedelta
from decimal import Decimal, DecimalException, ROUND_HALF_UP
import json
from pathlib import Path
import sys

from jsonschema import Draft7Validator, FormatChecker
from jsonschema.exceptions import ValidationError


SCHEMA = Path(__file__).resolve().parents[2] / "schemas/usgold-entry.schema.json"
FORMATS = FormatChecker(formats=["uuid", "date-time"])
SIGNAL = Draft7Validator(json.loads(SCHEMA.read_text()), format_checker=FORMATS)
TICK = Decimal("0.001")


def number(value, name, *, positive=False):
    if isinstance(value, bool) or not isinstance(value, (Decimal, int)):
        raise ValueError(f"{name} must be a JSON number")
    result = Decimal(value)
    if not result.is_finite() or result < 0 or (positive and not result):
        raise ValueError(f"invalid {name}")
    return result


def stamp(value):
    if not isinstance(value, str) or not value.endswith("Z") or not FORMATS.conforms(value, "date-time"):
        raise ValueError(f"expected a UTC timestamp ending in Z, got {value!r}")
    return datetime.fromisoformat(value[:-1] + "+00:00")


def ounces(value, name):
    quantity = number(value, name)
    if quantity != quantity.to_integral_value():
        raise ValueError(f"{name} must be whole ounces")
    return int(quantity)


def read_quote(row, now, max_age):
    if row["contract"] != "USGOLD" or not isinstance(row["source"], str) or not row["source"].strip():
        raise ValueError("quote requires the USGOLD contract and a source")
    source_time, received = stamp(row["observed_at"]), stamp(row["received_at"])
    if not source_time <= received <= now or Decimal(str((now - source_time).total_seconds())) > max_age:
        raise ValueError("stale or out-of-order quote timestamps")
    bid = number(row["bid"], "bid", positive=True)
    ask = number(row["ask"], "ask", positive=True)
    if bid > ask or bid % TICK or ask % TICK:
        raise ValueError("crossed or off-tick quote")
    return bid, ask, source_time, received


def evaluate(signal, scenario):
    SIGNAL.validate(signal)
    now = stamp(scenario["decision_at"])
    issued, expiry = stamp(signal["timestamp"]), stamp(signal["expires_at"])
    if not issued <= now < expiry or expiry - issued > timedelta(hours=4):
        raise ValueError("signal is outside its validity window")
    entry, stop, target = (number(signal[k], k, positive=True) for k in ("entry_price", "stop_loss", "take_profit"))
    if not stop < entry < target or any(p % TICK for p in (entry, stop, target)):
        raise ValueError("invalid long bracket geometry or tick increment")
    ratio = (target - entry) / (entry - stop)
    if ratio < 3 or ratio.quantize(Decimal(".01"), rounding=ROUND_HALF_UP) != signal["risk_reward"]:
        raise ValueError("incorrect reward/risk or reward/risk below three")
    policy = scenario["policy"]
    age = number(policy["max_quote_age_seconds"], "max_quote_age_seconds", positive=True)
    _, ask, _, _ = read_quote(scenario["quote"], now, age)
    stop_entry = signal["action"] == "BUY_STOP"
    if (stop_entry and entry <= ask) or (not stop_entry and entry >= ask):
        raise ValueError("entry is already marketable or triggered")

    account = scenario["account"]
    if account["currency"] != "USD":
        raise ValueError("USGOLD simulation requires a USD account")
    equity = number(account["equity_usd"], "equity_usd", positive=True)
    cash = number(account["buying_power_usd"], "buying_power_usd")
    remaining = number(account["remaining_risk_usd"], "remaining_risk_usd")
    broker_max = ounces(account["max_order_oz"], "max_order_oz")
    pct = min(2, signal["max_risk_pct"], number(policy["risk_pct"], "risk_pct", positive=True))
    budget = min(equity * pct / 100, remaining)
    fixed = number(policy["round_trip_fixed_usd"], "round_trip_fixed_usd")
    variable = number(policy["round_trip_usd_per_oz"], "round_trip_usd_per_oz")
    stop_slip = number(policy["stop_slippage_usd_per_oz"], "stop_slippage_usd_per_oz")
    if stop_slip % TICK:
        raise ValueError("stop slippage must use the contract tick increment")
    worst_entry = entry + (stop_slip if stop_entry else 0)
    risk_per_oz = worst_entry - stop + stop_slip + variable
    quantity = min(broker_max, int((budget - fixed) // risk_per_oz),
                   int((cash - fixed) // (worst_entry + variable)))
    if quantity < 1:
        raise ValueError("risk, buying power or order limit cannot accommodate one ounce")
    return {"signal_id": signal["signal_id"], "quantity_oz": quantity,
            "risk_budget_usd": budget, "estimated_loss_usd": fixed + quantity * risk_per_oz}


def replay(signal, scenario):
    plan = evaluate(signal, scenario)
    pending = plan["quantity_oz"]
    holding = 0
    fills = []
    entry_total = exit_total = Decimal(0)
    exit_reason = None
    stop_entry = signal["action"] == "BUY_STOP"
    entry_triggered = False
    expiry = stamp(signal["expires_at"])
    previous = stamp(scenario["decision_at"])
    last_observed = stamp(scenario["quote"]["observed_at"])
    last_received = stamp(scenario["quote"]["received_at"])
    policy = scenario["policy"]
    slippage = policy["stop_slippage_usd_per_oz"]
    available_cash = scenario["account"]["buying_power_usd"] - policy["round_trip_fixed_usd"]

    for event in scenario.get("events", []):
        now = stamp(event["at"])
        if now <= previous:
            raise ValueError("replay events must be strictly chronological")
        previous = now
        if now >= expiry:
            pending = 0

        kind = event["type"]
        if kind in ("halt", "flatten"):
            pending = 0
            if kind == "flatten" and holding:
                exit_reason = "flatten"
            continue
        if kind != "quote":
            raise ValueError(f"unknown replay event {kind!r}")
        bid, ask, observed, received = read_quote(event, now, policy["max_quote_age_seconds"])
        if observed <= last_observed or received < last_received or event["source"] != scenario["quote"]["source"]:
            raise ValueError("replay needs a new quote from the selected source")
        last_observed, last_received = observed, received
        ask_size = ounces(event["ask_size_oz"], "ask_size_oz")
        bid_size = ounces(event["bid_size_oz"], "bid_size_oz")

        if stop_entry and ask >= signal["entry_price"]:
            entry_triggered = True
        if pending and (entry_triggered or (not stop_entry and ask <= signal["entry_price"])):
            price = ask + (slippage if stop_entry else 0)
            cost_per_oz = price + policy["round_trip_usd_per_oz"]
            affordable = int(available_cash // cost_per_oz)
            offered = min(pending, ask_size)
            size = min(offered, affordable)
            # A gap through a stop can exhaust buying power before the full entry fills.
            pending = 0 if size < offered else pending - size
            if size:
                fills.append({"at": event["at"], "leg": "entry", "oz": size, "price_usd": price})
                holding += size
                entry_total += size * price
                available_cash -= size * cost_per_oz

        if holding:
            if bid <= signal["stop_loss"] and exit_reason != "flatten":
                exit_reason = "stop"
            leg = exit_reason or ("target" if bid >= signal["take_profit"] else None)
            if leg:
                pending = 0
                size = min(holding, bid_size)
                if size:
                    price = max(TICK, bid - slippage) if leg == "stop" else bid
                    fills.append({"at": event["at"], "leg": leg, "oz": size, "price_usd": price})
                    holding -= size
                    exit_total += size * price

    result = {"mode": "offline", "plan": plan, "fills": fills, "pending_entry_oz": pending,
              "open_oz": holding, "protected_oz": holding, "net_pnl_usd": None}
    if fills and not holding:
        bought = sum(fill["oz"] for fill in fills if fill["leg"] == "entry")
        costs = policy["round_trip_fixed_usd"] + bought * policy["round_trip_usd_per_oz"]
        result["net_pnl_usd"] = exit_total - entry_total - costs
        result["excess_loss_usd"] = max(Decimal(0), -result["net_pnl_usd"] - plan["risk_budget_usd"])
    return result


def read_json(path):
    def reject_constant(value):
        raise ValueError(f"invalid JSON number {value}")
    return json.loads(path.read_text(), parse_float=Decimal, parse_constant=reject_constant)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("signal", type=Path)
    parser.add_argument("scenario", type=Path, help="offline decision context and optional replay events")
    args = parser.parse_args()
    try:
        result = replay(read_json(args.signal), read_json(args.scenario))
    except (OSError, ValueError, TypeError, KeyError, DecimalException, ValidationError) as exc:
        detail = exc.message if isinstance(exc, ValidationError) else str(exc)
        print(json.dumps({"mode": "offline", "decision": "rejected", "reason": detail}), file=sys.stderr)
        return 1
    print(json.dumps(result, default=str, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
