"""Async data tasks: market data ingestion, macro observation refresh."""

from app.market_data import collect, ingest_bars
from app.worker import celery_app


@celery_app.task(bind=True, name="data.ingest_market_bars")
def ingest_market_bars_task(self, instrument_id: str, interval: str, start: str, end: str):
    """Background task: ingest OHLCV bars from a data provider."""
    return {"task_id": self.request.id, **ingest_bars(instrument_id, interval, start, end)}


@celery_app.task(name="data.collect_market_observations")
def collect_market_observations_task():
    """Collect XAU/USD, the daily EUR/USD reference rate and spot crypto trades."""
    results = collect()
    failures = [row["symbol"] for row in results if row["status"] == "error"]
    if failures:
        raise RuntimeError("Recorded provider failures for " + ", ".join(failures))
    return results


@celery_app.task(bind=True, name="data.refresh_macro")
def refresh_macro_task(self, series_id: str):
    """Background task: refresh macro observations from a data source."""
    if series_id != "EURUSD":
        raise ValueError("Supported reference-rate series: EURUSD")
    result = collect([series_id])[0]
    if result["status"] == "error":
        raise RuntimeError(result["error"])
    return {"task_id": self.request.id, "series_id": series_id, **result}
