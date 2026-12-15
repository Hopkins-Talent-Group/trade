"""Start the real API with a collector snapshot in a disposable directory."""

import io
import json
import os
from pathlib import Path
import tempfile
from unittest.mock import patch

import uvicorn

from app import market_data


def main():
    with tempfile.TemporaryDirectory() as temp:
        directory = Path(temp)
        os.environ.update(
            DATABASE_URL=f"sqlite:///{directory / 'research.sqlite'}",
            MARKET_DATA_DIR=str(directory),
            ENVIRONMENT="development",
            ALLOWED_HOSTS='["127.0.0.1"]',
        )
        quote = b'{"symbol":"XAU","currency":"USD","price":2600.25,"updatedAt":"2025-01-02T12:00:00Z"}'
        with patch.object(market_data, "urlopen", return_value=io.BytesIO(quote)):
            result = market_data.collect(["XAUUSD"], directory)
        if result[0]["status"] != "saved":
            raise RuntimeError(f"Failed to publish the synthetic gold observation: {result}")
        from app.db.accounts import metadata, engine
        metadata.create_all(engine)
        if "TRADE_E2E_PUBLIC_JWK" in os.environ:
            from app.api.v1.endpoints.account import google_keys, settings

            keys = {"keys": [json.loads(os.environ["TRADE_E2E_PUBLIC_JWK"])]}
            with (patch.object(settings, "GOOGLE_CLIENT_ID", "test-web-client"),
                  patch.object(google_keys, "fetch_data", return_value=keys)):
                uvicorn.run("app.main:app", host="127.0.0.1", port=18000)
        else:
            uvicorn.run("app.main:app", host="127.0.0.1", port=18000)


if __name__ == "__main__":
    main()
