from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any


JSON_FIELDS = {
    "jobs": {"launch_payload"},
    "reservations": {"provider_response"},
    "runs": {"provider_response"},
}

DATETIME_FIELDS = {
    "deadline_at",
    "created_at",
    "updated_at",
    "last_seen_at",
    "fired_at",
}


class SchedulerStore:
    def __init__(self, db_path: str):
        self.db_path = db_path

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        return connection

    def init_db(self) -> None:
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.executescript(
                """
                PRAGMA foreign_keys = ON;

                CREATE TABLE IF NOT EXISTS metadata (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS jobs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    workload_type TEXT NOT NULL,
                    description TEXT,
                    sku TEXT NOT NULL,
                    region TEXT NOT NULL,
                    estimated_gpu_hours REAL NOT NULL,
                    estimated_runtime_hours REAL NOT NULL,
                    estimated_power_kw REAL NOT NULL,
                    max_budget_usd REAL NOT NULL,
                    deadline_at TEXT NOT NULL,
                    status TEXT NOT NULL,
                    launch_payload TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS rules (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    job_id INTEGER NOT NULL UNIQUE,
                    buy_target_total_cost REAL NOT NULL,
                    fallback_buy_cap_total_cost REAL NOT NULL,
                    sell_target_total_cost REAL,
                    status TEXT NOT NULL,
                    last_estimated_total_cost REAL,
                    last_market_price REAL,
                    last_seen_at TEXT,
                    last_event TEXT,
                    error_message TEXT,
                    fired_at TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(job_id) REFERENCES jobs(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS reservations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    job_id INTEGER NOT NULL,
                    rule_id INTEGER NOT NULL,
                    sku TEXT NOT NULL,
                    region TEXT NOT NULL,
                    reserved_gpu_hours REAL NOT NULL,
                    unit_price_per_gpu_hour REAL NOT NULL,
                    total_cost_usd REAL NOT NULL,
                    status TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    provider_trade_id TEXT,
                    provider_response TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(job_id) REFERENCES jobs(id) ON DELETE CASCADE,
                    FOREIGN KEY(rule_id) REFERENCES rules(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    job_id INTEGER NOT NULL,
                    rule_id INTEGER NOT NULL,
                    reservation_id INTEGER,
                    action TEXT NOT NULL,
                    trigger_reason TEXT NOT NULL,
                    status TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL UNIQUE,
                    provider_id TEXT,
                    provider_response TEXT,
                    error_message TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(job_id) REFERENCES jobs(id) ON DELETE CASCADE,
                    FOREIGN KEY(rule_id) REFERENCES rules(id) ON DELETE CASCADE,
                    FOREIGN KEY(reservation_id) REFERENCES reservations(id) ON DELETE SET NULL
                );
                """
            )

    def clear_scheduler_state(self) -> None:
        with self._connect() as connection:
            connection.execute("DELETE FROM runs")
            connection.execute("DELETE FROM reservations")
            connection.execute("DELETE FROM rules")
            connection.execute("DELETE FROM jobs")

    def get_metadata(self, key: str) -> str | None:
        with self._connect() as connection:
            row = connection.execute("SELECT value FROM metadata WHERE key = ?", (key,)).fetchone()
        return None if row is None else row["value"]

    def set_metadata(self, key: str, value: str) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO metadata(key, value)
                VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, value),
            )

    def create_job(self, payload: dict[str, Any]) -> dict[str, Any]:
        now = payload["created_at"]
        with self._connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO jobs(
                    name, workload_type, description, sku, region, estimated_gpu_hours,
                    estimated_runtime_hours, estimated_power_kw, max_budget_usd, deadline_at,
                    status, launch_payload, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload["name"],
                    payload["workload_type"],
                    payload.get("description"),
                    payload["sku"],
                    payload["region"],
                    payload["estimated_gpu_hours"],
                    payload["estimated_runtime_hours"],
                    payload["estimated_power_kw"],
                    payload["max_budget_usd"],
                    self._encode(payload["deadline_at"]),
                    payload["status"],
                    self._encode(payload["launch_payload"]),
                    self._encode(now),
                    self._encode(payload["updated_at"]),
                ),
            )
            return self.get_job(cursor.lastrowid, connection=connection)

    def list_jobs(self) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute("SELECT * FROM jobs ORDER BY id").fetchall()
        return [self._row_to_dict(row, "jobs") for row in rows]

    def get_job(self, job_id: int, connection: sqlite3.Connection | None = None) -> dict[str, Any] | None:
        owned_connection = connection is None
        connection = connection or self._connect()
        try:
            row = connection.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            return None if row is None else self._row_to_dict(row, "jobs")
        finally:
            if owned_connection:
                connection.close()

    def update_job(self, job_id: int, changes: dict[str, Any]) -> dict[str, Any] | None:
        return self._update("jobs", job_id, changes)

    def delete_job(self, job_id: int) -> None:
        with self._connect() as connection:
            connection.execute("DELETE FROM jobs WHERE id = ?", (job_id,))

    def create_rule(self, payload: dict[str, Any]) -> dict[str, Any]:
        with self._connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO rules(
                    job_id, buy_target_total_cost, fallback_buy_cap_total_cost, sell_target_total_cost,
                    status, last_estimated_total_cost, last_market_price, last_seen_at, last_event,
                    error_message, fired_at, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload["job_id"],
                    payload["buy_target_total_cost"],
                    payload["fallback_buy_cap_total_cost"],
                    payload.get("sell_target_total_cost"),
                    payload["status"],
                    payload.get("last_estimated_total_cost"),
                    payload.get("last_market_price"),
                    self._encode(payload.get("last_seen_at")),
                    payload.get("last_event"),
                    payload.get("error_message"),
                    self._encode(payload.get("fired_at")),
                    self._encode(payload["created_at"]),
                    self._encode(payload["updated_at"]),
                ),
            )
            return self.get_rule(cursor.lastrowid, connection=connection)

    def list_rules(self) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute("SELECT * FROM rules ORDER BY id").fetchall()
        return [self._row_to_dict(row, "rules") for row in rows]

    def get_rule(self, rule_id: int, connection: sqlite3.Connection | None = None) -> dict[str, Any] | None:
        owned_connection = connection is None
        connection = connection or self._connect()
        try:
            row = connection.execute("SELECT * FROM rules WHERE id = ?", (rule_id,)).fetchone()
            return None if row is None else self._row_to_dict(row, "rules")
        finally:
            if owned_connection:
                connection.close()

    def get_rule_for_job(self, job_id: int) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM rules WHERE job_id = ?", (job_id,)).fetchone()
        return None if row is None else self._row_to_dict(row, "rules")

    def update_rule(self, rule_id: int, changes: dict[str, Any]) -> dict[str, Any] | None:
        return self._update("rules", rule_id, changes)

    def create_reservation(self, payload: dict[str, Any]) -> dict[str, Any]:
        with self._connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO reservations(
                    job_id, rule_id, sku, region, reserved_gpu_hours, unit_price_per_gpu_hour,
                    total_cost_usd, status, reason, provider_trade_id, provider_response, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload["job_id"],
                    payload["rule_id"],
                    payload["sku"],
                    payload["region"],
                    payload["reserved_gpu_hours"],
                    payload["unit_price_per_gpu_hour"],
                    payload["total_cost_usd"],
                    payload["status"],
                    payload["reason"],
                    payload.get("provider_trade_id"),
                    self._encode(payload.get("provider_response")),
                    self._encode(payload["created_at"]),
                    self._encode(payload["updated_at"]),
                ),
            )
            return self.get_reservation(cursor.lastrowid, connection=connection)

    def list_reservations(self) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute("SELECT * FROM reservations ORDER BY id DESC").fetchall()
        return [self._row_to_dict(row, "reservations") for row in rows]

    def get_reservation(self, reservation_id: int, connection: sqlite3.Connection | None = None) -> dict[str, Any] | None:
        owned_connection = connection is None
        connection = connection or self._connect()
        try:
            row = connection.execute("SELECT * FROM reservations WHERE id = ?", (reservation_id,)).fetchone()
            return None if row is None else self._row_to_dict(row, "reservations")
        finally:
            if owned_connection:
                connection.close()

    def get_active_reservation_for_job(self, job_id: int) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT *
                FROM reservations
                WHERE job_id = ? AND status IN ('RESERVED', 'SCHEDULED', 'RUNNING')
                ORDER BY id DESC
                LIMIT 1
                """,
                (job_id,),
            ).fetchone()
        return None if row is None else self._row_to_dict(row, "reservations")

    def update_reservation(self, reservation_id: int, changes: dict[str, Any]) -> dict[str, Any] | None:
        return self._update("reservations", reservation_id, changes)

    def create_run(self, payload: dict[str, Any]) -> dict[str, Any]:
        with self._connect() as connection:
            try:
                cursor = connection.execute(
                    """
                    INSERT INTO runs(
                        job_id, rule_id, reservation_id, action, trigger_reason, status, idempotency_key,
                        provider_id, provider_response, error_message, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        payload["job_id"],
                        payload["rule_id"],
                        payload.get("reservation_id"),
                        payload["action"],
                        payload["trigger_reason"],
                        payload["status"],
                        payload["idempotency_key"],
                        payload.get("provider_id"),
                        self._encode(payload.get("provider_response")),
                        payload.get("error_message"),
                        self._encode(payload["created_at"]),
                        self._encode(payload["updated_at"]),
                    ),
                )
                run_id = cursor.lastrowid
            except sqlite3.IntegrityError:
                existing = connection.execute(
                    "SELECT * FROM runs WHERE idempotency_key = ?",
                    (payload["idempotency_key"],),
                ).fetchone()
                return self._row_to_dict(existing, "runs")
            return self.get_run(run_id, connection=connection)

    def list_runs(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM runs ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [self._row_to_dict(row, "runs") for row in rows]

    def get_run(self, run_id: int, connection: sqlite3.Connection | None = None) -> dict[str, Any] | None:
        owned_connection = connection is None
        connection = connection or self._connect()
        try:
            row = connection.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
            return None if row is None else self._row_to_dict(row, "runs")
        finally:
            if owned_connection:
                connection.close()

    def update_run(self, run_id: int, changes: dict[str, Any]) -> dict[str, Any] | None:
        return self._update("runs", run_id, changes)

    def count_by_status(self, table: str, status: str) -> int:
        with self._connect() as connection:
            row = connection.execute(
                f"SELECT COUNT(*) AS count FROM {table} WHERE status = ?",
                (status,),
            ).fetchone()
        return int(row["count"])

    def _update(self, table: str, record_id: int, changes: dict[str, Any]) -> dict[str, Any] | None:
        if not changes:
            return self._get_by_table(table, record_id)
        encoded_changes = {key: self._encode(value) for key, value in changes.items()}
        assignments = ", ".join(f"{column} = ?" for column in encoded_changes)
        with self._connect() as connection:
            connection.execute(
                f"UPDATE {table} SET {assignments} WHERE id = ?",
                tuple(encoded_changes.values()) + (record_id,),
            )
            return self._get_by_table(table, record_id, connection=connection)

    def _get_by_table(
        self,
        table: str,
        record_id: int,
        connection: sqlite3.Connection | None = None,
    ) -> dict[str, Any] | None:
        owned_connection = connection is None
        connection = connection or self._connect()
        try:
            row = connection.execute(f"SELECT * FROM {table} WHERE id = ?", (record_id,)).fetchone()
            return None if row is None else self._row_to_dict(row, table)
        finally:
            if owned_connection:
                connection.close()

    def _row_to_dict(self, row: sqlite3.Row | None, table: str) -> dict[str, Any]:
        if row is None:
            return {}
        payload = dict(row)
        for field in JSON_FIELDS.get(table, set()):
            if payload.get(field):
                payload[field] = json.loads(payload[field])
            elif field in payload:
                payload[field] = {} if field == "launch_payload" else None
        for field in DATETIME_FIELDS:
            value = payload.get(field)
            if value:
                payload[field] = datetime.fromisoformat(value)
        return payload

    def _encode(self, value: Any) -> Any:
        if isinstance(value, datetime):
            return value.isoformat()
        if isinstance(value, (dict, list)):
            return json.dumps(value)
        if hasattr(value, "value"):
            return value.value
        return value
