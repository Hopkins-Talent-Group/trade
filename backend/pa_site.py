"""Initialize and serve the single-worker PythonAnywhere deployment."""

import argparse
import json
import os
from pathlib import Path
import re
import secrets
import sys
import tempfile
from uuid import uuid4

from sqlalchemy import CheckConstraint
from sqlalchemy.schema import CreateTable


def refresh_market(directory: Path) -> bool:
    from app.market_data import collect

    report = collect(directory=directory)
    print(json.dumps(report, indent=2))
    return all(row["status"] in ("saved", "unchanged") for row in report)


# ---------------------------------------------------------------- migrations

def _table_exists(conn, table: str) -> bool:
    return conn.exec_driver_sql(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
    ).one_or_none() is not None


def _table_columns(conn, table: str) -> set[str]:
    return {
        row[1] for row in conn.exec_driver_sql(f'PRAGMA table_info("{table}")').all()
    }


def _column_order(conn, table: str) -> tuple[str, ...]:
    return tuple(
        row[1] for row in conn.exec_driver_sql(f'PRAGMA table_info("{table}")').all()
    )


def _foreign_key_count(conn, table: str) -> int:
    rows = conn.exec_driver_sql(f'PRAGMA foreign_key_list("{table}")').all()
    return len({row[0] for row in rows})


def _needs_rebuild(conn, table) -> bool:
    """True when an existing table lacks columns or constraints the metadata declares."""
    if not _table_exists(conn, table.name):
        return False
    if _column_order(conn, table.name) != tuple(c.name for c in table.columns):
        return True
    if _foreign_key_count(conn, table.name) != len(table.foreign_key_constraints):
        return True
    ddl = conn.exec_driver_sql(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (table.name,)
    ).scalar() or ""
    return any(
        constraint.name and constraint.name not in ddl
        for constraint in table.constraints
        if isinstance(constraint, CheckConstraint)
    )


def _rebuild_table(conn, table) -> None:
    """Recreate a table with the metadata schema (FKs, checks) and copy its rows."""
    backup = f"_legacy_{table.name}"
    conn.exec_driver_sql(f'DROP TABLE IF EXISTS "{backup}"')
    conn.exec_driver_sql(f'ALTER TABLE "{table.name}" RENAME TO "{backup}"')
    conn.execute(CreateTable(table))
    shared = [c.name for c in table.columns if c.name in _table_columns(conn, backup)]
    columns = ", ".join(f'"{name}"' for name in shared)
    conn.exec_driver_sql(
        f'INSERT INTO "{table.name}" ({columns}) SELECT {columns} FROM "{backup}"'
    )
    conn.exec_driver_sql(f'DROP TABLE "{backup}"')
    for index in table.indexes:
        index.create(conn, checkfirst=True)


def _ensure_unique_index(conn, name: str, table: str, columns: str) -> None:
    """Composite FKs need a unique parent index; older schemas omitted some."""
    conn.exec_driver_sql(
        f'CREATE UNIQUE INDEX IF NOT EXISTS "{name}" ON "{table}" ({columns})'
    )


def _dedupe(conn, table: str, columns: str) -> None:
    conn.exec_driver_sql(
        f'DELETE FROM "{table}" WHERE rowid NOT IN '
        f'(SELECT MIN(rowid) FROM "{table}" GROUP BY {columns})'
    )


def _quarantine_invalid_decisions(conn) -> None:
    """Move decisions that can no longer satisfy the constraints to a side table.

    A reviewer who left the workspace must not erase the decision and its
    reason: the record is preserved in ``plan_decisions_quarantine`` instead.
    """
    invalid = (
        "reviewer_id = submitted_by"
        " OR NOT EXISTS (SELECT 1 FROM workspace_members m"
        "   WHERE m.workspace_id = plan_decisions.workspace_id"
        "     AND m.user_id = plan_decisions.reviewer_id)"
        " OR NOT EXISTS (SELECT 1 FROM transaction_plans t"
        "   WHERE t.workspace_id = plan_decisions.workspace_id"
        "     AND t.plan_id = plan_decisions.plan_id)"
    )
    if not conn.exec_driver_sql(
        f"SELECT COUNT(*) FROM plan_decisions WHERE {invalid}"
    ).scalar():
        return
    conn.exec_driver_sql(
        "CREATE TABLE IF NOT EXISTS plan_decisions_quarantine ("
        " workspace_id TEXT, plan_id TEXT, submitted_by TEXT, reviewer_id TEXT,"
        " outcome TEXT, reason TEXT, decided_at TEXT, quarantined_at TEXT)"
    )
    conn.exec_driver_sql(
        "INSERT INTO plan_decisions_quarantine"
        " (workspace_id, plan_id, submitted_by, reviewer_id, outcome, reason,"
        "  decided_at, quarantined_at)"
        " SELECT workspace_id, plan_id, submitted_by, reviewer_id, outcome, reason,"
        "  decided_at, CURRENT_TIMESTAMP"
        f" FROM plan_decisions WHERE {invalid}"
    )
    # Keep each key reserved, even if the same reviewer later records an
    # identical decision under a new key for this plan.
    conn.exec_driver_sql(
        "UPDATE idempotency_keys SET target_plan_id = result_ref, result_ref = NULL"
        " WHERE operation = 'decide_plan' AND (workspace_id, actor_id, result_ref) IN ("
        f" SELECT workspace_id, reviewer_id, plan_id FROM plan_decisions WHERE {invalid})"
    )
    conn.exec_driver_sql(f"DELETE FROM plan_decisions WHERE {invalid}")


def _legacy_citations(conn) -> list[tuple]:
    """Read plan citations from the pre-``plan_evidence`` column, if present."""
    if "evidence_edition_ids" not in _table_columns(conn, "transaction_plans"):
        return []
    return conn.exec_driver_sql(
        "SELECT workspace_id, plan_id, submitted_by, submitted_at,"
        " evidence_edition_ids, payload FROM transaction_plans"
    ).all()


def _parse_edition_ids(raw, payload=None) -> list[str]:
    """Return the exact citation IDs.

    The joined column loses IDs that contain a comma, so the JSON array in the
    stored payload is authoritative. Comma splitting is only a fallback for
    records without a usable payload.
    """
    if payload:
        try:
            data = json.loads(payload)
        except (TypeError, ValueError):
            data = None
        if isinstance(data, dict) and isinstance(data.get("evidence_edition_ids"), list):
            return [
                str(item) for item in data["evidence_edition_ids"] if str(item).strip()
            ]
    if raw:
        try:
            parsed = json.loads(raw)
        except (TypeError, ValueError):
            parsed = None
        if isinstance(parsed, list):
            return [str(item) for item in parsed if str(item).strip()]
        return [part.strip() for part in str(raw).split(",") if part.strip()]
    return []


def _restore_citations(conn, citations: list[tuple]) -> None:
    """Copy legacy citations into plan_evidence, keeping unresolved IDs visible.

    ``evidence_editions.edition_id`` is a global primary key while citations are
    workspace-scoped, so a placeholder gets a generated internal key and keeps
    the original citation ID in ``legacy_edition_id``.
    """
    for workspace_id, plan_id, submitted_by, submitted_at, raw, payload in citations:
        for cited_id in _parse_edition_ids(raw, payload):
            row = conn.exec_driver_sql(
                "SELECT edition_id FROM evidence_editions"
                " WHERE workspace_id = ? AND (edition_id = ? OR legacy_edition_id = ?)"
                " ORDER BY CASE WHEN edition_id = ? THEN 0 ELSE 1 END LIMIT 1",
                (workspace_id, cited_id, cited_id, cited_id),
            ).one_or_none()
            if row is None:
                # The observation was never stored; keep the ID with an explicit
                # unavailable record instead of silently dropping the citation.
                edition_id = str(uuid4())
                conn.exec_driver_sql(
                    "INSERT INTO evidence_editions"
                    " (edition_id, workspace_id, created_by, created_at, source,"
                    "  observed_at, measures, href, legacy_edition_id)"
                    " VALUES (?, ?, ?, ?, ?, NULL, '[]', NULL, ?)",
                    (
                        edition_id,
                        workspace_id,
                        submitted_by,
                        submitted_at,
                        "Cited observation unavailable (legacy record)",
                        cited_id,
                    ),
                )
            else:
                edition_id = row[0]
            linked = conn.exec_driver_sql(
                "SELECT 1 FROM plan_evidence"
                " WHERE workspace_id = ? AND plan_id = ? AND edition_id = ?",
                (workspace_id, plan_id, edition_id),
            ).one_or_none()
            if linked is None:
                conn.exec_driver_sql(
                    "INSERT INTO plan_evidence (workspace_id, plan_id, edition_id)"
                    " VALUES (?, ?, ?)",
                    (workspace_id, plan_id, edition_id),
                )


def _migrate(conn, tables: dict) -> None:
    # ---- columns added after the first private schema
    if "summary" not in _table_columns(conn, "transaction_plans"):
        conn.exec_driver_sql(
            "ALTER TABLE transaction_plans ADD COLUMN summary TEXT NOT NULL DEFAULT ''"
        )
    conn.exec_driver_sql(
        "UPDATE transaction_plans SET summary = json_extract(payload, '$.summary')"
        " WHERE (summary IS NULL OR summary = '') AND json_valid(payload)"
        " AND json_type(payload, '$.summary') = 'text'"
    )
    if "target_plan_id" not in _table_columns(conn, "idempotency_keys"):
        conn.exec_driver_sql(
            "ALTER TABLE idempotency_keys ADD COLUMN target_plan_id VARCHAR(36)"
        )
    evidence_columns = _table_columns(conn, "evidence_editions")
    if "source" not in evidence_columns:
        conn.exec_driver_sql(
            "ALTER TABLE evidence_editions ADD COLUMN source TEXT NOT NULL DEFAULT ''"
        )
    if "observed_at" not in evidence_columns:
        # Unknown for historical rows: leave NULL rather than inventing a time.
        conn.exec_driver_sql("ALTER TABLE evidence_editions ADD COLUMN observed_at DATETIME")
    if "measures" not in evidence_columns:
        conn.exec_driver_sql(
            "ALTER TABLE evidence_editions ADD COLUMN measures TEXT NOT NULL DEFAULT '[]'"
        )
    if "href" not in evidence_columns:
        conn.exec_driver_sql("ALTER TABLE evidence_editions ADD COLUMN href TEXT")
    if "legacy_edition_id" not in evidence_columns:
        # Original workspace-scoped citation ID when the row is a placeholder.
        conn.exec_driver_sql(
            "ALTER TABLE evidence_editions ADD COLUMN legacy_edition_id VARCHAR(36)"
        )

    # Citations stored in the old column disappear if the table is rebuilt.
    citations = _legacy_citations(conn)

    # ---- recover what can be recovered before removing unenforceable rows
    conn.exec_driver_sql(
        "UPDATE plan_decisions SET submitted_by = ("
        " SELECT p.submitted_by FROM transaction_plans p"
        " WHERE p.workspace_id = plan_decisions.workspace_id"
        "   AND p.plan_id = plan_decisions.plan_id)"
        " WHERE EXISTS ("
        " SELECT 1 FROM transaction_plans p"
        " WHERE p.workspace_id = plan_decisions.workspace_id"
        "   AND p.plan_id = plan_decisions.plan_id)"
    )
    _quarantine_invalid_decisions(conn)

    # ---- constraints: rebuild tables the old schema created without them
    _dedupe(conn, "idempotency_keys", "workspace_id, actor_id, operation, client_key")
    for name in (
        "workspace_invitations", "evidence_editions", "transaction_plans",
        "plan_evidence", "plan_decisions", "idempotency_keys", "audit_events",
    ):
        if _needs_rebuild(conn, tables[name]):
            _rebuild_table(conn, tables[name])

    # ---- unique parent indexes the workspace-scoped FKs depend on
    _ensure_unique_index(
        conn, "uq_transaction_plan_workspace_plan", "transaction_plans",
        "workspace_id, plan_id",
    )
    _ensure_unique_index(
        conn, "uq_transaction_plan_workspace_plan_submitter", "transaction_plans",
        "workspace_id, plan_id, submitted_by",
    )
    _ensure_unique_index(
        conn, "uq_evidence_edition_workspace_edition", "evidence_editions",
        "workspace_id, edition_id",
    )
    _ensure_unique_index(
        conn, "uq_idempotency_workspace_actor_operation_key", "idempotency_keys",
        "workspace_id, actor_id, operation, client_key",
    )

    # ---- data that survived in older columns
    _restore_citations(conn, citations)
    conn.exec_driver_sql(
        "UPDATE idempotency_keys SET target_plan_id = NULL"
        " WHERE target_plan_id IS NOT NULL AND NOT EXISTS ("
        " SELECT 1 FROM transaction_plans t"
        " WHERE t.workspace_id = idempotency_keys.workspace_id"
        "   AND t.plan_id = idempotency_keys.target_plan_id)"
    )
    # Status is derived from the surviving decision, never the stale column alone.
    conn.exec_driver_sql(
        "UPDATE transaction_plans SET status = 'decided' WHERE EXISTS ("
        " SELECT 1 FROM plan_decisions d"
        " WHERE d.workspace_id = transaction_plans.workspace_id"
        "   AND d.plan_id = transaction_plans.plan_id)"
    )
    conn.exec_driver_sql(
        "UPDATE transaction_plans SET status = 'submitted'"
        " WHERE status = 'decided' AND NOT EXISTS ("
        " SELECT 1 FROM plan_decisions d"
        " WHERE d.workspace_id = transaction_plans.workspace_id"
        "   AND d.plan_id = transaction_plans.plan_id)"
    )


def _storage_tables() -> dict:
    from app.db.plans import (
        audit_events,
        evidence_editions,
        idempotency_keys,
        plan_decisions,
        plan_evidence,
        transaction_plans,
        workspace_invitations,
    )

    return {
        "audit_events": audit_events,
        "evidence_editions": evidence_editions,
        "idempotency_keys": idempotency_keys,
        "plan_decisions": plan_decisions,
        "plan_evidence": plan_evidence,
        "transaction_plans": transaction_plans,
        "workspace_invitations": workspace_invitations,
    }


def _in_migration_transaction(engine, work) -> None:
    """Run ``work(conn)`` and the integrity check in one SQLite transaction.

    The driver must not manage the transaction: one explicit transaction makes
    table creation, repairs and the foreign-key check atomic, so a failed check
    leaves the database exactly as it was.
    """
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        foreign_keys = conn.exec_driver_sql("PRAGMA foreign_keys").scalar()
        legacy_alter = conn.exec_driver_sql("PRAGMA legacy_alter_table").scalar()
        conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
        # Keep RENAME from rewriting other tables' REFERENCES clauses.
        conn.exec_driver_sql("PRAGMA legacy_alter_table=ON")
        try:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            try:
                work(conn)
                violations = [
                    tuple(row)
                    for row in conn.exec_driver_sql("PRAGMA foreign_key_check").all()
                ]
                if violations:
                    raise SystemExit(
                        "Foreign-key check failed after migration; no changes "
                        "were kept: " + "; ".join(str(row) for row in violations)
                    )
                conn.exec_driver_sql("COMMIT")
            except BaseException:
                try:
                    conn.exec_driver_sql("ROLLBACK")
                except Exception:
                    pass
                raise
        finally:
            conn.exec_driver_sql(
                f"PRAGMA legacy_alter_table={'ON' if legacy_alter else 'OFF'}"
            )
            conn.exec_driver_sql(
                f"PRAGMA foreign_keys={'ON' if foreign_keys else 'OFF'}"
            )


def migrate_plans(engine) -> None:
    """Bring a database upgraded from an earlier schema in line with a fresh install.

    ``create_all(checkfirst=True)`` only creates missing tables, so an existing
    database keeps its old columns, indexes and constraints. Restore columns,
    recover data still present in older columns, rebuild tables missing their
    constraints, and quarantine (never silently discard) records that cannot be
    enforced.
    """
    tables = _storage_tables()
    _in_migration_transaction(
        engine, lambda conn: _migrate(conn, tables)
    )


def initialize_storage(engine) -> None:
    """Create missing tables and upgrade existing ones in a single transaction."""
    from app.db.accounts import metadata as account_metadata
    from app.db.research import research_records

    tables = _storage_tables()

    def work(conn) -> None:
        research_records.create(conn, checkfirst=True)
        account_metadata.create_all(conn)
        _migrate(conn, tables)

    _in_migration_transaction(engine, work)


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
    from app.db.research import engine
    from app.market_data import read_snapshot

    if domain not in settings.ALLOWED_HOSTS:
        raise SystemExit(f"Check ALLOWED_HOSTS in {config} before changing the site's hostname.")
    # Table creation and the schema upgrade commit together or not at all.
    initialize_storage(engine)
    print(f"API storage initialized in {directory} for {domain}")
    try:
        read_snapshot(settings.MARKET_DATA_DIR)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Collecting market data for {settings.MARKET_DATA_DIR / 'latest.json'} ({exc})")
        if not refresh_market(settings.MARKET_DATA_DIR):
            print("Snapshot published with feed errors or empty results. "
                  "Run pa_site.py collect to retry.", file=sys.stderr)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init").add_argument("domain")
    commands.add_parser("serve")
    commands.add_parser("collect", help="Refresh the market snapshot in the configured API directory")
    args = parser.parse_args()

    os.umask(0o077)
    directory = Path.home() / "trade-data"
    if args.command == "init":
        directory.mkdir(mode=0o700, exist_ok=True)
    elif not (directory / ".env").is_file():
        parser.error("Run init with your PythonAnywhere hostname first.")
    os.chdir(directory)  # The shared Settings class reads .env from the working directory.
    os.environ["ENVIRONMENT"] = "production"
    os.environ["DEBUG"] = "false"
    if args.command == "init":
        initialize(directory, args.domain)
        return
    if args.command == "collect":
        from app.core.config import settings

        raise SystemExit(0 if refresh_market(settings.MARKET_DATA_DIR) else 1)

    socket = os.environ.get("DOMAIN_SOCKET")
    if not socket:
        parser.error("PythonAnywhere supplies DOMAIN_SOCKET to the web worker.")
    import uvicorn

    uvicorn.run("app.main:app", uds=socket, workers=1)


if __name__ == "__main__":
    main()
