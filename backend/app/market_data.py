"""Collect public USD observations. Run from the repository root with python3 -m backend.app.market_data."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import time
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


FEEDS = {
    "XAUUSD": ("Gold API", "USD per troy ounce", "spot", "https://api.gold-api.com/price/XAU"),
    "EURUSD": ("ECB via Frankfurter", "USD per EUR", "daily reference", "https://api.frankfurter.dev/v2/providers/ecb/rate/EUR/USD"),
    "BTCUSD": ("Binance.US", "USD per BTC", "last trade", "https://api.binance.us/api/v3/trades?symbol=BTCUSD&limit=1"),
    "ETHUSD": ("Binance.US", "USD per ETH", "last trade", "https://api.binance.us/api/v3/trades?symbol=ETHUSD&limit=1"),
}
DEFAULT_DIR = Path(__file__).resolve().parents[2] / "data" / "market"


def utc(value):
    if value.tzinfo is None or value > datetime.now(timezone.utc) + timedelta(minutes=5):
        raise ValueError("Expected a dated observation with a valid timezone")
    return value.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def normalize(symbol, payload):
    """Keep the ECB observation date separate from intraday UTC timestamps."""
    if symbol == "XAUUSD":
        if payload["symbol"] != "XAU" or payload["currency"] != "USD":
            raise ValueError("Unexpected metal or quote currency")
        observed = utc(datetime.fromisoformat(payload["updatedAt"].replace("Z", "+00:00")))
        value = payload["price"]
        source_id = observed
    elif symbol == "EURUSD":
        if payload["base"] != "EUR" or payload["quote"] != "USD":
            raise ValueError("Unexpected reference-rate pair")
        day = date.fromisoformat(payload["date"])
        if day > datetime.now(timezone.utc).date():
            raise ValueError("Future reference date")
        observed = source_id = day.isoformat()
        value = payload["rate"]
    else:
        trade = payload[0]
        if type(trade["time"]) is not int or trade["time"] <= 0 or type(trade["id"]) is not int:
            raise ValueError("Invalid trade identity or time")
        observed = utc(datetime.fromtimestamp(trade["time"] / 1000, timezone.utc))
        source_id = str(trade["id"])
        value = trade["price"]
    price = Decimal(str(value))
    if not price.is_finite() or price <= 0:
        raise ValueError("Expected a positive finite price")
    return observed, source_id, format(price.normalize(), "f")


def retrieve(symbol):
    url = FEEDS[symbol][3]
    raw = None
    observation = None
    error = None
    try:
        request = Request(url, headers={"Accept": "application/json", "User-Agent": "TradeAnalysis/0.1"})
        with urlopen(request, timeout=10) as response:
            raw = response.read(262145)
        if len(raw) > 262144:
            raise ValueError("Oversized provider response")
        payload = json.loads(raw, parse_float=Decimal)
        if payload not in (None, [], {}):
            observation = normalize(symbol, payload)
    except (URLError, OSError, ValueError, TypeError, KeyError, IndexError, InvalidOperation, OverflowError, AttributeError) as exc:
        error = str(exc) or type(exc).__name__
    return symbol, utc(datetime.now(timezone.utc)), raw, observation, error


def connect(directory):
    directory.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(directory / "observations.sqlite", timeout=30)
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE IF NOT EXISTS retrievals (
            id INTEGER PRIMARY KEY, symbol TEXT NOT NULL, provider TEXT NOT NULL, url TEXT NOT NULL,
            retrieved_at TEXT NOT NULL, status TEXT NOT NULL, error TEXT, payload BLOB
        );
        CREATE INDEX IF NOT EXISTS retrieval_time ON retrievals(symbol, retrieved_at DESC, id DESC);
        CREATE TABLE IF NOT EXISTS observations (
            id INTEGER PRIMARY KEY, retrieval_id INTEGER NOT NULL REFERENCES retrievals(id),
            symbol TEXT NOT NULL, provider TEXT NOT NULL, observed_at TEXT NOT NULL,
            source_id TEXT NOT NULL, value TEXT NOT NULL,
            UNIQUE(symbol, provider, observed_at, source_id, value)
        );
        CREATE INDEX IF NOT EXISTS observation_time ON observations(symbol, observed_at DESC, id DESC);
        CREATE TABLE IF NOT EXISTS last_seen (
            observation_id INTEGER PRIMARY KEY REFERENCES observations(id),
            retrieval_id INTEGER NOT NULL REFERENCES retrievals(id),
            retrieved_at TEXT NOT NULL
        );
    """)
    return db


def history(db, symbol, limit):
    return [dict(row) for row in db.execute("""
        SELECT o.observed_at AS observedAt, o.value, o.provider,
               COALESCE(s.retrieved_at, r.retrieved_at) AS retrievedAt, r.url
        FROM observations o JOIN retrievals r ON r.id = o.retrieval_id
        LEFT JOIN last_seen s ON s.observation_id = o.id
        WHERE o.symbol = ? ORDER BY o.observed_at DESC, retrievedAt DESC, COALESCE(s.retrieval_id, r.id) DESC LIMIT ?
    """, (symbol, limit))]


def read_snapshot(directory):
    """Read the representation published for the public collection endpoint."""
    snapshot = json.loads((directory / "latest.json").read_bytes())
    if (not isinstance(snapshot, dict) or snapshot.get("currency") != "USD"
            or not isinstance(snapshot.get("series"), list)):
        raise ValueError("Expected a USD market snapshot with a series list")
    return snapshot


def publish_latest(db, directory):
    # Serialize publishers. A slow collector cannot overwrite a newer committed observation.
    with db:
        db.execute("BEGIN IMMEDIATE")
        rows = []
        for symbol, (provider, unit, kind, url) in FEEDS.items():
            last = db.execute("""
                SELECT retrieved_at AS retrievedAt, status FROM retrievals WHERE symbol = ?
                ORDER BY retrieved_at DESC, id DESC LIMIT 1
            """, (symbol,)).fetchone()
            values = history(db, symbol, 1)
            rows.append(dict(symbol=symbol, provider=provider, unit=unit, kind=kind, url=url,
                             lastAttempt=dict(last) if last else None, observation=next(iter(values), None)))
        output = tempfile.NamedTemporaryFile(mode="w", dir=directory, delete=False)
        temp_path = Path(output.name)
        try:
            with output:
                json.dump({"currency": "USD", "series": rows}, output, allow_nan=False)
                output.flush()
                os.fsync(output.fileno())
            os.replace(temp_path, directory / "latest.json")
        finally:
            temp_path.unlink(missing_ok=True)


def collect(symbols=tuple(FEEDS), directory=None):
    symbols = tuple(dict.fromkeys(symbols))
    if not symbols or any(symbol not in FEEDS for symbol in symbols):
        raise ValueError("Choose a supported symbol: " + ", ".join(FEEDS))
    directory = Path(directory or os.getenv("MARKET_DATA_DIR") or DEFAULT_DIR)
    with ThreadPoolExecutor(max_workers=len(symbols)) as pool:
        batch = list(pool.map(retrieve, symbols))
    report = []
    with closing(connect(directory)) as db:
        with db:
            for symbol, retrieved_at, raw, observation, error in batch:
                provider, _, _, url = FEEDS[symbol]
                status = "error" if error is not None else "empty"
                run_id = db.execute("""
                    INSERT INTO retrievals(symbol, provider, url, retrieved_at, status, error, payload)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (symbol, provider, url, retrieved_at, status, error, raw)).lastrowid
                if observation:
                    cursor = db.execute("""
                        INSERT INTO observations(retrieval_id, symbol, provider, observed_at, source_id, value)
                        VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(symbol, provider, observed_at, source_id, value) DO NOTHING
                    """, (run_id, symbol, provider, *observation))
                    status = "saved" if cursor.rowcount else "unchanged"
                    db.execute("""
                        INSERT INTO last_seen(observation_id, retrieval_id, retrieved_at)
                        SELECT id, ?, ? FROM observations WHERE symbol=? AND provider=? AND observed_at=? AND source_id=? AND value=?
                        ON CONFLICT(observation_id) DO UPDATE SET
                        retrieval_id=excluded.retrieval_id, retrieved_at=excluded.retrieved_at
                        WHERE (excluded.retrieved_at, excluded.retrieval_id) > (last_seen.retrieved_at, last_seen.retrieval_id)
                    """, (run_id, retrieved_at, symbol, provider, *observation))
                    db.execute("UPDATE retrievals SET status=? WHERE id=?", (status, run_id))
                report.append(dict(symbol=symbol, retrievalId=run_id, status=status, error=error))
        publish_latest(db, directory)
    return report


def boundary_millis(text):
    moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if len(text) == 10:
        moment = moment.replace(tzinfo=timezone.utc)
    if moment.tzinfo is None:
        raise ValueError("Include a UTC offset for intraday boundaries")
    return int(moment.timestamp() * 1000)


def ingest_bars(instrument_id, interval, start, end, directory=None):
    """Save closed Binance.US candles fully contained in [start, end)."""
    if instrument_id not in ("BTCUSD", "ETHUSD"):
        raise ValueError("Free exchange OHLCV is available for BTCUSD and ETHUSD; collect XAUUSD as spot")
    if interval not in ("1m", "5m", "15m", "30m", "1h", "1d", "1w", "1mo"):
        raise ValueError("Unsupported candle interval")
    since, until = boundary_millis(start), boundary_millis(end)
    if since >= until:
        raise ValueError("Start must precede end")
    until = min(until, int(datetime.now(timezone.utc).timestamp() * 1000))
    directory = Path(directory or os.getenv("MARKET_DATA_DIR") or DEFAULT_DIR)
    retrieved = saved = 0
    with closing(connect(directory)) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS bars(
            symbol TEXT, interval TEXT, open_ms INTEGER, close_ms INTEGER, open TEXT, high TEXT,
            low TEXT, close TEXT, volume TEXT, retrieved_at TEXT, url TEXT, raw TEXT,
            PRIMARY KEY(symbol, interval, open_ms, raw)
        )""")
        while since < until:
            params = urlencode(dict(symbol=instrument_id, interval="1M" if interval == "1mo" else interval,
                                    startTime=since, endTime=until - 1, limit=1000))
            url = "https://api.binance.us/api/v3/klines?" + params
            with urlopen(url, timeout=15) as response:
                page = json.load(response)
            if not isinstance(page, list):
                raise ValueError("Expected a candle list")
            received = utc(datetime.now(timezone.utc))
            previous = since - 1
            with db:
                for row in page:
                    opened, closed = row[0], row[6]
                    if not (type(opened) is int and type(closed) is int and previous < opened <= closed and opened < until):
                        raise ValueError("Invalid or unordered Binance.US candle")
                    previous = opened
                    if closed >= until:
                        continue
                    o, h, low, c, volume = map(Decimal, row[1:6])
                    if not (0 < low <= min(o, c) <= max(o, c) <= h and volume >= 0 and all(
                        v.is_finite() for v in (o, h, low, c, volume)
                    )):
                        raise ValueError("Invalid OHLCV values")
                    cursor = db.execute("""
                        INSERT INTO bars VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(symbol, interval, open_ms, raw) DO NOTHING
                    """, (instrument_id, interval, opened, closed, *row[1:6], received, url,
                          json.dumps(row, separators=(",", ":"))))
                    retrieved += 1
                    saved += cursor.rowcount
            if len(page) < 1000:
                break
            since = previous + 1
    return dict(instrument_id=instrument_id, interval=interval, status="completed" if retrieved else "empty",
                retrieved=retrieved, inserted=saved)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=Path(os.getenv("MARKET_DATA_DIR") or DEFAULT_DIR))
    commands = parser.add_subparsers(dest="command", required=True)
    fetch = commands.add_parser("collect", help="Fetch and persist one observation per selected series")
    fetch.add_argument("symbols", nargs="*", metavar="SYMBOL")
    fetch.add_argument("--every", type=int, metavar="SECONDS", help="Repeat in the foreground until interrupted")
    read = commands.add_parser("history", help="Read previously saved observations, newest first")
    read.add_argument("symbol", choices=FEEDS)
    read.add_argument("--limit", type=int, default=20)
    bars = commands.add_parser("bars", help="Backfill closed Binance.US OHLCV candles between UTC boundaries")
    bars.add_argument("symbol", choices=("BTCUSD", "ETHUSD"))
    bars.add_argument("interval")
    bars.add_argument("start")
    bars.add_argument("end")
    args = parser.parse_args()
    if args.command == "bars":
        print(json.dumps(ingest_bars(args.symbol, args.interval, args.start, args.end, args.directory), indent=2))
        return 0
    if args.command == "collect":
        symbols = args.symbols or FEEDS
        if any(symbol not in FEEDS for symbol in symbols):
            parser.error("Supported symbols: " + ", ".join(FEEDS))
        if args.every is not None and args.every < 30:
            parser.error("--every must be at least 30 seconds")
        try:
            while True:
                result = collect(symbols, args.directory)
                print(json.dumps(result, indent=2), flush=True)
                if args.every is None:
                    return int(any(row["status"] in ("empty", "error") for row in result))
                time.sleep(args.every)
        except KeyboardInterrupt:
            return 130
    if not 1 <= args.limit <= 10000:
        parser.error("--limit must be between 1 and 10000")
    with closing(connect(args.directory)) as db:
        print(json.dumps(history(db, args.symbol, args.limit), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
