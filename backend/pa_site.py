"""Initialize and serve the single-worker PythonAnywhere deployment."""

import argparse
import json
import os
from pathlib import Path
import re
import secrets
import tempfile


def initialize(directory: Path, domain: str) -> None:
    domain = domain.lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*(?:\.eu)?\.pythonanywhere\.com", domain):
        raise SystemExit("Use the US or EU PythonAnywhere hostname assigned to your account.")
    (directory / "market").mkdir(exist_ok=True)
    config = directory / ".env"
    if not config.exists():
        with tempfile.NamedTemporaryFile(mode="w", dir=directory) as pending:
            pending.write(
                f"SECRET_KEY={secrets.token_hex(32)}\n"
                f"ALLOWED_HOSTS={json.dumps([domain])}\n"
                "CORS_ORIGINS=[]\n"
                f"DATABASE_URL={json.dumps('sqlite:///' + str(directory / 'research.sqlite'))}\n"
                f"MARKET_DATA_DIR={json.dumps(str(directory / 'market'))}\n"
            )
            pending.flush()
            try:
                os.link(pending.name, config)  # Preserve the key on repeated or concurrent setup.
            except FileExistsError:
                pass

    from app.core.config import settings
    from app.db.research import engine, research_records

    if domain not in settings.ALLOWED_HOSTS:
        raise SystemExit(f"Check ALLOWED_HOSTS in {config} before changing the site's hostname.")
    research_records.create(engine, checkfirst=True)
    print(f"API storage initialized in {directory} for {domain}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init").add_argument("domain")
    commands.add_parser("serve")
    args = parser.parse_args()

    os.umask(0o077)
    directory = Path.home() / "trade-data"
    if args.command == "init":
        directory.mkdir(mode=0o700, exist_ok=True)
    elif not (directory / ".env").is_file():
        parser.error("Run init with your PythonAnywhere hostname before starting the API.")
    os.chdir(directory)  # The shared Settings class reads .env from the working directory.
    os.environ["ENVIRONMENT"] = "production"
    os.environ["DEBUG"] = "false"
    if args.command == "init":
        initialize(directory, args.domain)
        return

    socket = os.environ.get("DOMAIN_SOCKET")
    if not socket:
        parser.error("PythonAnywhere supplies DOMAIN_SOCKET to the web worker.")
    import uvicorn

    uvicorn.run("app.main:app", uds=socket, workers=1)


if __name__ == "__main__":
    main()
