"""Async AI tasks: research memo generation, signal generation, summarization."""

from datetime import date
import json
import subprocess

from app.core.config import settings
from app.worker import celery_app


@celery_app.task(bind=True, name="ai.generate_research_memo")
def generate_research_memo_task(self, instrument_id: str, research_question: str):
    """Background task: generate an AI research memo."""
    # TODO: integrate LangChain LLM call
    return {
        "task_id": self.request.id,
        "instrument_id": instrument_id,
        "status": "completed",
        "memo": "Placeholder research memo",
    }


@celery_app.task(bind=True, name="ai.generate_signal")
def generate_signal_task(self, instrument_id: str, strategy_family: str):
    """Background task: generate an AI-assisted signal."""
    # TODO: integrate C++ engine bridge + LLM
    return {
        "task_id": self.request.id,
        "instrument_id": instrument_id,
        "strategy_family": strategy_family,
        "status": "completed",
        "signal": "HOLD",
    }


@celery_app.task(bind=True, name="ai.run_backtest")
def run_backtest_task(self, strategy_id: str, start_date: str, end_date: str):
    """Replay the configured futures archive over inclusive UTC dates."""
    if strategy_id != "futures-vwap":
        raise ValueError("Supported backtest strategy: futures-vwap")
    if not settings.CPP_ENGINE_ENABLED:
        raise RuntimeError("Enable CPP_ENGINE_ENABLED on the research worker to run futures replay")
    start, end = date.fromisoformat(start_date), date.fromisoformat(end_date)
    if start > end:
        raise ValueError("start_date must be on or before end_date")
    archive = settings.MARKET_DATA_DIR / "futures-bars.jsonl"
    result = subprocess.run(
        [settings.CPP_ENGINE_PATH, "replay", "--input", str(archive), "--summary-only",
         "--from-date", start.isoformat(), "--through-date", end.isoformat()],
        capture_output=True, text=True, timeout=600,
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "futures replay failed")
    return {
        "task_id": self.request.id,
        "strategy_id": strategy_id,
        "status": "completed",
        "report": json.loads(result.stdout)["report"],
    }
