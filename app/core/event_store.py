import json
import shutil
import sqlite3
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Mapping, Optional, Sequence, Tuple, Union

from app.telegram.help_center import visible_line_width, wrap_mobile_lines

MOBILE_CARD_SEPARATOR = "─" * 28


SCHEMA_VERSION = 7


_TELEMETRY_COLUMNS = {
    "max_temp_c": "REAL",
    "chain_voltage_mv_avg": "REAL",
    "chain_power_w_total": "REAL",
    "frequency_mhz_avg": "REAL",
    "hw_errors_total": "INTEGER",
    "fan_rpm_max": "INTEGER",
    "fan_pwm_percent": "REAL",
    "diagnostic_flags_json": "TEXT NOT NULL DEFAULT '[]'",
    "accepted_shares_total": "INTEGER",
    "rejected_shares_total": "INTEGER",
    "stale_shares_total": "INTEGER",
    "chain_fault_count": "INTEGER",
    "chains_not_mining_count": "INTEGER",
    "chains_transitioning_count": "INTEGER",
    "quality_flags_json": "TEXT NOT NULL DEFAULT '[]'",
    # Spec 022 acquisition quality provenance (optional, may be NULL for legacy rows)
    "acquisition_authority": "TEXT",
    "acquisition_reason_code": "TEXT",
}

_FIRMWARE_EVENT_COLUMNS = {
    "source_ts_epoch": "REAL",
    "source_clock": "TEXT NOT NULL DEFAULT 'unparsed'",
}


class EventStore:
    def __init__(
        self,
        db_path: Path,
        *,
        on_error: Optional[Callable[[str], None]] = None,
        async_check: bool = True,
    ) -> None:
        self.path = Path(db_path).resolve()
        self._on_error = on_error
        self._lock = threading.RLock()
        self._connection: Optional[sqlite3.Connection] = None
        self._last_error: Optional[str] = None
        self._last_error_log_ts: Dict[str, float] = {}
        self._integrity_checked: bool = False
        self._integrity_failed: bool = False
        self._integrity_quarantine_path: Optional[Path] = None
        self._integrity_thread: Optional[threading.Thread] = None
        self._initialize(spawn_check=async_check)

    @property
    def available(self) -> bool:
        return self._connection is not None

    @property
    def last_error(self) -> Optional[str]:
        return self._last_error

    @property
    def schema_version(self) -> int:
        connection = self._connection
        if connection is None:
            return 0
        with self._lock:
            row = connection.execute("PRAGMA user_version").fetchone()
        return int(row[0]) if row else 0

    @property
    def integrity_checked(self) -> bool:
        return self._integrity_checked

    @property
    def integrity_failed(self) -> bool:
        return self._integrity_failed

    @property
    def integrity_quarantine_path(self) -> Optional[Path]:
        return self._integrity_quarantine_path

    def wait_for_integrity_check(self, timeout: float = 5.0) -> bool:
        """Wait for the asynchronous integrity check thread to complete.

        Returns True if the check completed within the timeout, False otherwise.
        """
        thread = self._integrity_thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=timeout)
            return not thread.is_alive()
        return True

    def _report_error(self, operation: str, exc: BaseException) -> None:
        message = f"EVENT_STORE operation={operation} error={type(exc).__name__}:{exc}"
        self._last_error = message
        now = time.monotonic()
        last_log = self._last_error_log_ts.get(operation)
        if self._on_error and (last_log is None or (now - last_log) >= 60.0):
            self._last_error_log_ts[operation] = now
            self._on_error(message)

    def _initialize(self, spawn_check: bool = True) -> None:
        connection = None
        try:
            if str(self.path) != ":memory:" and self.path.name != ":memory:":
                self.path.parent.mkdir(parents=True, exist_ok=True)
            connection = sqlite3.connect(
                str(self.path),
                timeout=5.0,
                check_same_thread=False,
            )
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("PRAGMA synchronous=NORMAL")
            connection.execute("PRAGMA busy_timeout=5000")
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("PRAGMA max_page_count=262144")
            self._connection = connection
            self._create_schema()
            if not self._integrity_failed:
                self._last_error = None
            if spawn_check:
                self._start_async_integrity_check()
        except (OSError, sqlite3.Error) as exc:
            if connection is not None:
                try:
                    connection.close()
                except Exception:
                    pass
            if self._connection is not None:
                try:
                    self._connection.close()
                except Exception:
                    pass
            self._connection = None
            self._report_error("initialize", exc)
            if self.path.exists() and spawn_check and isinstance(exc, sqlite3.DatabaseError):
                try:
                    self._handle_corruption(f"Startup initialization error: {type(exc).__name__}: {exc}")
                except Exception:
                    pass

    def _start_async_integrity_check(self) -> None:
        if str(self.path) == ":memory:" or self.path.name == ":memory:":
            self._integrity_checked = True
            self._integrity_failed = False
            return
        thread = threading.Thread(
            target=self._run_integrity_check,
            name="EventStoreIntegrityWorker",
            daemon=True,
        )
        self._integrity_thread = thread
        thread.start()

    def _run_integrity_check(self) -> None:
        corrupted = False
        reason = ""
        ro_conn = None
        try:
            resolved = self.path.resolve()
            if not resolved.exists():
                self._integrity_checked = True
                return
            uri = f"file:{resolved.as_posix()}?mode=ro"
            ro_conn = sqlite3.connect(uri, uri=True, timeout=5.0)
            cursor = ro_conn.execute("PRAGMA quick_check")
            rows = cursor.fetchall()
            if not rows or len(rows) != 1 or rows[0][0] != "ok":
                corrupted = True
                reason = "; ".join(str(r[0]) for r in rows) if rows else "empty quick_check result"
        except (sqlite3.DatabaseError, sqlite3.OperationalError, OSError) as exc:
            corrupted = True
            reason = f"{type(exc).__name__}: {exc}"
        finally:
            if ro_conn is not None:
                try:
                    ro_conn.close()
                except Exception:
                    pass

        if corrupted:
            self._handle_corruption(reason)
        else:
            self._integrity_checked = True
            self._integrity_failed = False

    def _handle_corruption(self, reason: str) -> None:
        with self._lock:
            if self._connection is not None:
                try:
                    self._connection.close()
                except Exception:
                    pass
                self._connection = None

            epoch = int(time.time())
            quarantine_path = self.path.parent / f"{self.path.stem}_corrupt_{epoch}{self.path.suffix}"
            try:
                if self.path.exists():
                    shutil.move(str(self.path), str(quarantine_path))
                wal_path = Path(str(self.path) + "-wal")
                if wal_path.exists():
                    shutil.move(str(wal_path), str(quarantine_path) + "-wal")
                shm_path = Path(str(self.path) + "-shm")
                if shm_path.exists():
                    shutil.move(str(shm_path), str(quarantine_path) + "-shm")
            except OSError as move_exc:
                self._report_error("quarantine_move", move_exc)

            self._integrity_failed = True
            self._integrity_quarantine_path = quarantine_path
            self._integrity_checked = True

            err = RuntimeError(
                f"DATABASE CORRUPTION DETECTED: {reason}. "
                f"Quarantined to {quarantine_path}. Recreating clean database."
            )
            self._report_error("integrity_corruption", err)

            self._initialize(spawn_check=False)

    def _create_schema(self) -> None:
        connection = self._connection
        if connection is None:
            return
        with self._lock, connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS telemetry_samples (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    observed_ts REAL NOT NULL,
                    miner_key TEXT NOT NULL,
                    miner_name TEXT NOT NULL,
                    host TEXT NOT NULL,
                    state TEXT NOT NULL,
                    responded INTEGER NOT NULL,
                    rate_ths REAL,
                    threshold_ths REAL NOT NULL,
                    active_boards INTEGER,
                    expected_boards INTEGER NOT NULL,
                    elapsed_seconds INTEGER,
                    max_temp_c REAL,
                    chain_voltage_mv_avg REAL,
                    chain_power_w_total REAL,
                    frequency_mhz_avg REAL,
                    hw_errors_total INTEGER,
                    fan_rpm_max INTEGER,
                    fan_pwm_percent REAL,
                    diagnostic_flags_json TEXT NOT NULL DEFAULT '[]',
                    accepted_shares_total INTEGER,
                    rejected_shares_total INTEGER,
                    stale_shares_total INTEGER,
                    chain_fault_count INTEGER,
                    chains_not_mining_count INTEGER,
                    chains_transitioning_count INTEGER,
                    quality_flags_json TEXT NOT NULL DEFAULT '[]'
                );

                CREATE INDEX IF NOT EXISTS ix_samples_miner_time
                    ON telemetry_samples(miner_key, observed_ts DESC);
                CREATE INDEX IF NOT EXISTS ix_samples_time
                    ON telemetry_samples(observed_ts);

                CREATE TABLE IF NOT EXISTS operational_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    occurred_ts REAL NOT NULL,
                    miner_key TEXT,
                    miner_name TEXT,
                    host TEXT,
                    event_type TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    classification TEXT,
                    previous_state TEXT,
                    new_state TEXT,
                    rate_ths REAL,
                    threshold_ths REAL,
                    previous_elapsed INTEGER,
                    current_elapsed INTEGER,
                    action_source TEXT,
                    action_ts REAL,
                    summary TEXT NOT NULL,
                    details_json TEXT NOT NULL DEFAULT '{}'
                );

                CREATE INDEX IF NOT EXISTS ix_events_time
                    ON operational_events(occurred_ts DESC);
                CREATE INDEX IF NOT EXISTS ix_events_miner_time
                    ON operational_events(miner_key, occurred_ts DESC);
                CREATE INDEX IF NOT EXISTS ix_events_type_time
                    ON operational_events(event_type, occurred_ts DESC);

                CREATE TABLE IF NOT EXISTS reboot_decisions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    evaluated_ts REAL NOT NULL,
                    miner_key TEXT NOT NULL,
                    miner_name TEXT NOT NULL,
                    host TEXT NOT NULL,
                    result TEXT NOT NULL,
                    state TEXT NOT NULL,
                    responded INTEGER NOT NULL,
                    rate_ths REAL,
                    threshold_ths REAL NOT NULL,
                    low_elapsed_seconds REAL,
                    active_boards INTEGER,
                    expected_boards INTEGER NOT NULL,
                    max_temp_c REAL,
                    chain_voltage_mv_avg REAL,
                    chain_power_w_total REAL,
                    frequency_mhz_avg REAL,
                    hw_errors_total INTEGER,
                    fan_rpm_max INTEGER,
                    fan_pwm_percent REAL,
                    diagnostic_flags_json TEXT NOT NULL DEFAULT '[]',
                    startup_guard_active INTEGER NOT NULL,
                    qa_mode INTEGER NOT NULL,
                    cooldown_remaining_seconds REAL,
                    window_count INTEGER NOT NULL,
                    window_seconds INTEGER NOT NULL,
                    details_json TEXT NOT NULL DEFAULT '{}'
                );

                CREATE INDEX IF NOT EXISTS ix_decisions_miner_time
                    ON reboot_decisions(miner_key, evaluated_ts DESC);
                CREATE INDEX IF NOT EXISTS ix_decisions_time
                    ON reboot_decisions(evaluated_ts DESC);
                CREATE INDEX IF NOT EXISTS ix_decisions_result_time
                    ON reboot_decisions(result, evaluated_ts DESC);

                CREATE TABLE IF NOT EXISTS firmware_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    collected_ts REAL NOT NULL,
                    source_ts_text TEXT NOT NULL,
                    source_ts_epoch REAL,
                    source_clock TEXT NOT NULL DEFAULT 'unparsed',
                    miner_key TEXT NOT NULL,
                    miner_name TEXT NOT NULL,
                    host TEXT NOT NULL,
                    source_tab TEXT NOT NULL,
                    source_fingerprint TEXT NOT NULL,
                    category TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    code TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    UNIQUE(miner_key, source_tab, source_fingerprint)
                );

                CREATE INDEX IF NOT EXISTS ix_firmware_events_collected
                    ON firmware_events(collected_ts DESC);
                CREATE INDEX IF NOT EXISTS ix_firmware_events_miner_source_time
                    ON firmware_events(miner_key, source_tab, source_ts_text DESC);
                CREATE INDEX IF NOT EXISTS ix_firmware_events_category_time
                    ON firmware_events(category, collected_ts DESC);

                CREATE TABLE IF NOT EXISTS collector_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    started_ts REAL NOT NULL,
                    completed_ts REAL NOT NULL,
                    status TEXT NOT NULL,
                    attempted INTEGER NOT NULL,
                    succeeded INTEGER NOT NULL,
                    failed INTEGER NOT NULL,
                    events_parsed INTEGER NOT NULL,
                    events_inserted INTEGER NOT NULL,
                    events_duplicate INTEGER NOT NULL,
                    events_failed INTEGER NOT NULL,
                    truncated_streams INTEGER NOT NULL,
                    summary TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS ix_collector_runs_completed
                    ON collector_runs(completed_ts DESC);
                """
            )
            existing_columns = {
                str(row[1])
                for row in connection.execute("PRAGMA table_info(telemetry_samples)").fetchall()
            }
            for column_name, column_type in _TELEMETRY_COLUMNS.items():
                if column_name not in existing_columns:
                    connection.execute(
                        f"ALTER TABLE telemetry_samples ADD COLUMN {column_name} {column_type}"
                    )
            firmware_columns = {
                str(row[1])
                for row in connection.execute("PRAGMA table_info(firmware_events)").fetchall()
            }
            for column_name, column_type in _FIRMWARE_EVENT_COLUMNS.items():
                if column_name not in firmware_columns:
                    connection.execute(
                        f"ALTER TABLE firmware_events ADD COLUMN {column_name} {column_type}"
                    )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS ix_firmware_events_source_epoch "
                "ON firmware_events(source_ts_epoch DESC)"
            )
            connection.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
            # Spec 023 T012: additive assessment tables (created on all schema versions)
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS incident_assessments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_ts REAL NOT NULL,
                    subject_type TEXT NOT NULL,
                    subject_ref TEXT NOT NULL,
                    miner_key TEXT,
                    ruleset_version TEXT NOT NULL,
                    window_start_ts REAL NOT NULL,
                    window_end_ts REAL NOT NULL,
                    assessment_now_ts REAL NOT NULL,
                    status TEXT NOT NULL,
                    evidence_digest TEXT NOT NULL,
                    findings_json TEXT NOT NULL DEFAULT '[]',
                    hypotheses_json TEXT NOT NULL DEFAULT '[]',
                    contradictions_json TEXT NOT NULL DEFAULT '[]',
                    missing_evidence_json TEXT NOT NULL DEFAULT '[]'
                );

                CREATE UNIQUE INDEX IF NOT EXISTS ux_assessment_replay
                    ON incident_assessments(subject_ref, ruleset_version, evidence_digest);

                CREATE INDEX IF NOT EXISTS ix_assessment_subject_time
                    ON incident_assessments(subject_type, subject_ref, assessment_now_ts DESC);

                CREATE TABLE IF NOT EXISTS assessment_fact_refs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    assessment_id INTEGER NOT NULL
                        REFERENCES incident_assessments(id) ON DELETE CASCADE,
                    source_table TEXT NOT NULL,
                    source_row_id INTEGER NOT NULL,
                    fact_code TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS ix_fact_refs_assessment
                    ON assessment_fact_refs(assessment_id);

                -- Spec 054: additive chain telemetry samples table (v7)
                CREATE TABLE IF NOT EXISTS chain_telemetry_samples (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    observed_ts REAL NOT NULL,
                    miner_key TEXT NOT NULL,
                    chain_id INTEGER NOT NULL,
                    state TEXT NOT NULL,
                    hr_realtime REAL NOT NULL,
                    hr_nominal REAL NOT NULL,
                    hr_deficit_pct REAL NOT NULL,
                    freq_avg REAL NOT NULL,
                    sensors_error_count INTEGER NOT NULL,
                    sensors_json TEXT NOT NULL DEFAULT '[]',
                    chips_total INTEGER NOT NULL DEFAULT 0,
                    chips_error_count INTEGER NOT NULL DEFAULT 0,
                    chips_throttled_count INTEGER NOT NULL DEFAULT 0,
                    chips_hw_errors_total INTEGER NOT NULL DEFAULT 0
                );

                CREATE INDEX IF NOT EXISTS ix_chain_telemetry_miner_time
                    ON chain_telemetry_samples(miner_key, observed_ts DESC);
                CREATE INDEX IF NOT EXISTS ix_chain_telemetry_miner_chain_time
                    ON chain_telemetry_samples(miner_key, chain_id, observed_ts DESC);
                CREATE INDEX IF NOT EXISTS ix_chain_telemetry_chain_error
                    ON chain_telemetry_samples(chain_id, sensors_error_count);
                CREATE INDEX IF NOT EXISTS ix_chain_telemetry_time
                    ON chain_telemetry_samples(observed_ts DESC);

                -- Spec 079: additive facility agent knowledge table
                CREATE TABLE IF NOT EXISTS facility_agent_knowledge (
                    miner_name TEXT PRIMARY KEY,
                    thermal_resistance REAL NOT NULL,
                    best_preset TEXT NOT NULL,
                    cohort TEXT NOT NULL,
                    last_chip_temp_c REAL,
                    last_inlet_temp_c REAL,
                    last_power_w REAL,
                    last_updated_ts REAL NOT NULL,
                    notes TEXT NOT NULL DEFAULT ''
                );

                -- Spec 083: additive facility agent actions table
                CREATE TABLE IF NOT EXISTS facility_agent_actions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_ts REAL NOT NULL,
                    miner_name TEXT NOT NULL,
                    electrical_group TEXT,
                    strategy TEXT NOT NULL,
                    from_preset TEXT NOT NULL,
                    to_preset TEXT NOT NULL,
                    action_status TEXT NOT NULL,
                    gate_name TEXT,
                    reason TEXT NOT NULL,
                    power_w REAL,
                    chip_temp_c REAL,
                    thermal_resistance REAL
                );
                CREATE INDEX IF NOT EXISTS ix_fga_actions_created
                    ON facility_agent_actions(created_ts DESC);
                CREATE INDEX IF NOT EXISTS ix_fga_actions_miner
                    ON facility_agent_actions(miner_name, created_ts DESC);

                -- Spec 084: additive governance snapshots table (PROP-020)
                CREATE TABLE IF NOT EXISTS governance_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_ts REAL NOT NULL,
                    miner_name TEXT NOT NULL,
                    fan_action TEXT,
                    fan_duty INTEGER,
                    target_power_w INTEGER,
                    current_power_w REAL,
                    chip_temp_c REAL,
                    fga_cohort TEXT,
                    fga_r_th REAL,
                    elevator_group TEXT,
                    elevator_gate_status TEXT,
                    solar_envelope_active INTEGER NOT NULL DEFAULT 0,
                    contingency_mode TEXT,
                    restart_required INTEGER NOT NULL DEFAULT 0,
                    is_deadlocked INTEGER NOT NULL DEFAULT 0,
                    details_json TEXT NOT NULL DEFAULT '{}'
                );
                CREATE INDEX IF NOT EXISTS ix_gov_snapshots_created
                    ON governance_snapshots(created_ts DESC);
                CREATE INDEX IF NOT EXISTS ix_gov_snapshots_miner
                    ON governance_snapshots(miner_name, created_ts DESC);
                """
            )


    def record_sample(
        self,
        *,
        observed_ts: float,
        miner_key: str,
        miner_name: str,
        host: str,
        state: str,
        responded: bool,
        rate_ths: Optional[float],
        threshold_ths: float,
        active_boards: Optional[int],
        expected_boards: int,
        elapsed_seconds: Optional[int],
        telemetry: Optional[Mapping[str, Any]] = None,
    ) -> bool:
        connection = self._connection
        if connection is None:
            return False
        try:
            normalized = telemetry or {}
            flags_json = json.dumps(
                list(normalized.get("diagnostic_flags") or []),
                ensure_ascii=True,
                separators=(",", ":"),
            )
            quality_flags_json = json.dumps(
                list(normalized.get("quality_flags") or []),
                ensure_ascii=True,
                separators=(",", ":"),
            )
            # Spec 022 acquisition quality: sanitize to str or None
            raw_authority = normalized.get("acquisition_authority")
            acq_authority = str(raw_authority) if raw_authority is not None else None
            raw_reason = normalized.get("acquisition_reason_code")
            acq_reason_code = str(raw_reason) if raw_reason is not None else None
            with self._lock, connection:
                connection.execute(
                    """
                    INSERT INTO telemetry_samples (
                        observed_ts, miner_key, miner_name, host, state, responded,
                        rate_ths, threshold_ths, active_boards, expected_boards,
                        elapsed_seconds, max_temp_c, chain_voltage_mv_avg,
                        chain_power_w_total, frequency_mhz_avg, hw_errors_total,
                        fan_rpm_max, fan_pwm_percent, diagnostic_flags_json,
                        accepted_shares_total, rejected_shares_total,
                        stale_shares_total, chain_fault_count,
                        chains_not_mining_count, chains_transitioning_count,
                        quality_flags_json,
                        acquisition_authority, acquisition_reason_code
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        float(observed_ts),
                        miner_key,
                        miner_name,
                        host,
                        state,
                        1 if responded else 0,
                        rate_ths,
                        float(threshold_ths),
                        active_boards,
                        int(expected_boards),
                        elapsed_seconds,
                        normalized.get("max_temp_c"),
                        normalized.get("chain_voltage_mv_avg"),
                        normalized.get("chain_power_w_total"),
                        normalized.get("frequency_mhz_avg"),
                        normalized.get("hw_errors_total"),
                        normalized.get("fan_rpm_max"),
                        normalized.get("fan_pwm_percent"),
                        flags_json,
                        normalized.get("accepted_shares_total"),
                        normalized.get("rejected_shares_total"),
                        normalized.get("stale_shares_total"),
                        normalized.get("chain_fault_count"),
                        normalized.get("chains_not_mining_count"),
                        normalized.get("chains_transitioning_count"),
                        quality_flags_json,
                        acq_authority,
                        acq_reason_code,
                    ),
                )
            self._last_error = None
            return True
        except (TypeError, ValueError, sqlite3.Error) as exc:
            self._report_error("record_sample", exc)
            return False

    def record_reboot_decision(
        self,
        *,
        evaluated_ts: float,
        miner_key: str,
        miner_name: str,
        host: str,
        result: str,
        state: str,
        responded: bool,
        rate_ths: Optional[float],
        threshold_ths: float,
        low_elapsed_seconds: Optional[float],
        active_boards: Optional[int],
        expected_boards: int,
        startup_guard_active: bool,
        qa_mode: bool,
        cooldown_remaining_seconds: Optional[float],
        window_count: int,
        window_seconds: int,
        telemetry: Optional[Mapping[str, Any]] = None,
        details: Optional[Mapping[str, Any]] = None,
    ) -> Optional[int]:
        connection = self._connection
        if connection is None:
            return None
        normalized = telemetry or {}
        try:
            flags_json = json.dumps(
                list(normalized.get("diagnostic_flags") or []),
                ensure_ascii=True,
                separators=(",", ":"),
            )
            details_json = json.dumps(
                dict(details or {}),
                ensure_ascii=True,
                sort_keys=True,
                separators=(",", ":"),
            )
            with self._lock, connection:
                cursor = connection.execute(
                    """
                    INSERT INTO reboot_decisions (
                        evaluated_ts, miner_key, miner_name, host, result, state,
                        responded, rate_ths, threshold_ths, low_elapsed_seconds,
                        active_boards, expected_boards, max_temp_c,
                        chain_voltage_mv_avg, chain_power_w_total,
                        frequency_mhz_avg, hw_errors_total, fan_rpm_max,
                        fan_pwm_percent, diagnostic_flags_json,
                        startup_guard_active, qa_mode, cooldown_remaining_seconds,
                        window_count, window_seconds, details_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        float(evaluated_ts),
                        miner_key,
                        miner_name,
                        host,
                        result,
                        state,
                        1 if responded else 0,
                        rate_ths,
                        float(threshold_ths),
                        low_elapsed_seconds,
                        active_boards,
                        int(expected_boards),
                        normalized.get("max_temp_c"),
                        normalized.get("chain_voltage_mv_avg"),
                        normalized.get("chain_power_w_total"),
                        normalized.get("frequency_mhz_avg"),
                        normalized.get("hw_errors_total"),
                        normalized.get("fan_rpm_max"),
                        normalized.get("fan_pwm_percent"),
                        flags_json,
                        1 if startup_guard_active else 0,
                        1 if qa_mode else 0,
                        cooldown_remaining_seconds,
                        int(window_count),
                        int(window_seconds),
                        details_json,
                    ),
                )
                self._last_error = None
                return int(cursor.lastrowid)
        except (TypeError, ValueError, sqlite3.Error) as exc:
            self._report_error("record_reboot_decision", exc)
            return None

    def record_event(
        self,
        *,
        occurred_ts: float,
        event_type: str,
        severity: str,
        summary: str,
        miner_key: Optional[str] = None,
        miner_name: Optional[str] = None,
        host: Optional[str] = None,
        classification: Optional[str] = None,
        previous_state: Optional[str] = None,
        new_state: Optional[str] = None,
        rate_ths: Optional[float] = None,
        threshold_ths: Optional[float] = None,
        previous_elapsed: Optional[int] = None,
        current_elapsed: Optional[int] = None,
        action_source: Optional[str] = None,
        action_ts: Optional[float] = None,
        details: Optional[Dict[str, Any]] = None,
    ) -> Optional[int]:
        connection = self._connection
        if connection is None:
            return None
        try:
            details_json = json.dumps(
                details or {},
                ensure_ascii=True,
                sort_keys=True,
                separators=(",", ":"),
            )
            with self._lock, connection:
                cursor = connection.execute(
                    """
                    INSERT INTO operational_events (
                        occurred_ts, miner_key, miner_name, host, event_type,
                        severity, classification, previous_state, new_state,
                        rate_ths, threshold_ths, previous_elapsed, current_elapsed,
                        action_source, action_ts, summary, details_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        float(occurred_ts),
                        miner_key,
                        miner_name,
                        host,
                        event_type,
                        severity,
                        classification,
                        previous_state,
                        new_state,
                        rate_ths,
                        threshold_ths,
                        previous_elapsed,
                        current_elapsed,
                        action_source,
                        action_ts,
                        summary,
                        details_json,
                    ),
                )
                self._last_error = None
                return int(cursor.lastrowid)
        except (TypeError, ValueError, sqlite3.Error) as exc:
            self._report_error("record_event", exc)
            return None

    def get_unattributed_mining_restart_ts(
        self, miner_key: str, *, now_ts: float, elapsed: int,
    ) -> Optional[float]:
        """Successful soft action near this uptime reset, not an attempted action.

        Each success can explain only one detection. No state_lock is held by
        the caller; this method uses only the existing SQLite lock.
        """
        if self._connection is None:
            return None
        reset_ts = now_ts - elapsed
        try:
            with self._lock:
                row = self._connection.execute(
                    """
                    SELECT s.occurred_ts FROM operational_events s
                    WHERE s.miner_key = ? AND s.event_type = 'auto_restart_mining_success'
                      AND s.occurred_ts BETWEEN ? AND ?
                      AND s.occurred_ts BETWEEN ? AND ?
                      AND NOT EXISTS (
                        SELECT 1 FROM operational_events r
                        WHERE r.miner_key = s.miner_key AND r.event_type = 'restart_detected'
                          AND r.occurred_ts >= s.occurred_ts AND r.occurred_ts <= ?
                      )
                    ORDER BY s.occurred_ts DESC LIMIT 1
                    """,
                    (miner_key, now_ts - 120, now_ts, reset_ts - 120, reset_ts + 10, now_ts),
                ).fetchone()
            return float(row[0]) if row else None
        except sqlite3.Error as exc:
            self._report_error("mining_restart_attribution", exc)
            return None

    def list_events(
        self,
        *,
        limit: int = 8,
        miner_key: Optional[str] = None,
    ) -> list[Dict[str, Any]]:
        connection = self._connection
        if connection is None:
            return []
        safe_limit = max(1, min(int(limit), 50))
        try:
            with self._lock:
                if miner_key:
                    rows = connection.execute(
                        """
                        SELECT * FROM operational_events
                        WHERE miner_key = ?
                        ORDER BY occurred_ts DESC, id DESC
                        LIMIT ?
                        """,
                        (miner_key, safe_limit),
                    ).fetchall()
                else:
                    rows = connection.execute(
                        """
                        SELECT * FROM operational_events
                        ORDER BY occurred_ts DESC, id DESC
                        LIMIT ?
                        """,
                        (safe_limit,),
                    ).fetchall()
            self._last_error = None
            return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            self._report_error("list_events", exc)
            return []

    def list_anomalies_24h(
        self,
        *,
        now_ts: Optional[float] = None,
        limit: int = 50,
        miner_key: Optional[str] = None,
    ) -> list[Dict[str, Any]]:
        """List operational anomalies (warning/critical events) in the last 24 hours."""
        connection = self._connection
        if connection is None:
            return []
        curr_ts = float(now_ts) if now_ts is not None else time.time()
        start_ts = curr_ts - 86400.0
        safe_limit = max(1, min(int(limit), 100))
        try:
            with self._lock:
                if miner_key:
                    rows = connection.execute(
                        """
                        SELECT * FROM operational_events
                        WHERE occurred_ts >= ? AND occurred_ts <= ?
                          AND severity IN ('warning', 'critical')
                          AND miner_key = ?
                        ORDER BY occurred_ts DESC, id DESC
                        LIMIT ?
                        """,
                        (start_ts, curr_ts, miner_key, safe_limit),
                    ).fetchall()
                else:
                    rows = connection.execute(
                        """
                        SELECT * FROM operational_events
                        WHERE occurred_ts >= ? AND occurred_ts <= ?
                          AND severity IN ('warning', 'critical')
                        ORDER BY occurred_ts DESC, id DESC
                        LIMIT ?
                        """,
                        (start_ts, curr_ts, safe_limit),
                    ).fetchall()
            self._last_error = None
            return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            self._report_error("list_anomalies_24h", exc)
            return []

    def get_event(self, event_id: int) -> Optional[Dict[str, Any]]:
        connection = self._connection
        if connection is None:
            return None
        try:
            with self._lock:
                row = connection.execute(
                    "SELECT * FROM operational_events WHERE id = ?",
                    (int(event_id),),
                ).fetchone()
            self._last_error = None
            return dict(row) if row else None
        except (TypeError, ValueError, sqlite3.Error) as exc:
            self._report_error("get_event", exc)
            return None

    def list_episode_events(
        self,
        event_id: int,
        *,
        max_window_seconds: float = 21_600.0,
        limit: int = 50,
    ) -> list[Dict[str, Any]]:
        connection = self._connection
        if connection is None:
            return []
        safe_window = max(300.0, min(float(max_window_seconds), 86_400.0))
        safe_limit = max(1, min(int(limit), 100))
        try:
            with self._lock:
                anchor = connection.execute(
                    "SELECT * FROM operational_events WHERE id = ?",
                    (int(event_id),),
                ).fetchone()
                if anchor is None:
                    return []
                anchor_ts = float(anchor["occurred_ts"])
                start_ts = anchor_ts - safe_window
                end_ts = min(time.time(), anchor_ts + safe_window)
                miner_key = anchor["miner_key"]
                if miner_key:
                    start_row = connection.execute(
                        """
                        SELECT occurred_ts FROM operational_events
                        WHERE miner_key = ?
                          AND event_type = 'state_transition'
                          AND previous_state = 'OK'
                          AND new_state IN ('LOW', 'OFFLINE', 'HASHBOARD')
                          AND occurred_ts <= ?
                          AND occurred_ts >= ?
                        ORDER BY occurred_ts DESC, id DESC
                        LIMIT 1
                        """,
                        (miner_key, anchor_ts, start_ts),
                    ).fetchone()
                    if start_row is not None:
                        start_ts = float(start_row["occurred_ts"])
                    end_row = connection.execute(
                        """
                        SELECT occurred_ts FROM operational_events
                        WHERE miner_key = ?
                          AND event_type = 'state_transition'
                          AND new_state = 'OK'
                          AND occurred_ts >= ?
                          AND occurred_ts <= ?
                        ORDER BY occurred_ts ASC, id ASC
                        LIMIT 1
                        """,
                        (miner_key, anchor_ts, anchor_ts + safe_window),
                    ).fetchone()
                    if end_row is not None:
                        end_ts = float(end_row["occurred_ts"])
                rows = connection.execute(
                    """
                    SELECT * FROM operational_events
                    WHERE occurred_ts >= ? AND occurred_ts <= ?
                      AND (
                        event_type IN ('state_transition', 'restart_detected')
                        OR event_type LIKE '%_reboot_%'
                        OR event_type LIKE '%_restart_%'
                      )
                    ORDER BY occurred_ts ASC, id ASC
                    LIMIT ?
                    """,
                    (start_ts, end_ts, safe_limit),
                ).fetchall()
            self._last_error = None
            return [dict(row) for row in rows]
        except (TypeError, ValueError, sqlite3.Error) as exc:
            self._report_error("list_episode_events", exc)
            return []

    def record_firmware_event(
        self,
        *,
        collected_ts: float,
        source_ts_text: str,
        source_ts_epoch: Optional[float] = None,
        source_clock: str = "unparsed",
        miner_key: str,
        miner_name: str,
        host: str,
        source_tab: str,
        source_fingerprint: str,
        category: str,
        severity: str,
        code: str,
        summary: str,
    ) -> Optional[int]:
        connection = self._connection
        if connection is None:
            return None
        try:
            safe_fingerprint = str(source_fingerprint).strip().lower()
            if len(safe_fingerprint) != 64 or any(
                character not in "0123456789abcdef" for character in safe_fingerprint
            ):
                raise ValueError("source_fingerprint must be a SHA-256 hex digest")
            safe_clock = str(source_clock).strip().lower()
            if safe_clock not in ("system_local", "fixed_utc_offset", "unparsed"):
                safe_clock = "unparsed"
            safe_source_epoch = (
                None if source_ts_epoch is None else float(source_ts_epoch)
            )
            with self._lock, connection:
                cursor = connection.execute(
                    """
                    INSERT OR IGNORE INTO firmware_events (
                        collected_ts, source_ts_text, source_ts_epoch, source_clock,
                        miner_key, miner_name, host,
                        source_tab, source_fingerprint, category, severity, code,
                        summary
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        float(collected_ts),
                        str(source_ts_text)[:32],
                        safe_source_epoch,
                        safe_clock,
                        str(miner_key)[:200],
                        str(miner_name)[:80],
                        str(host)[:255],
                        str(source_tab)[:20],
                        safe_fingerprint,
                        str(category)[:40],
                        str(severity)[:20],
                        str(code)[:64],
                        str(summary)[:160],
                    ),
                )
                if not cursor.rowcount and safe_source_epoch is not None:
                    connection.execute(
                        """
                        UPDATE firmware_events
                        SET source_ts_epoch = COALESCE(source_ts_epoch, ?),
                            source_clock = CASE
                                WHEN source_ts_epoch IS NULL THEN ?
                                ELSE source_clock
                            END
                        WHERE miner_key = ? AND source_tab = ? AND source_fingerprint = ?
                        """,
                        (
                            safe_source_epoch,
                            safe_clock,
                            str(miner_key)[:200],
                            str(source_tab)[:20],
                            safe_fingerprint,
                        ),
                    )
                self._last_error = None
                return int(cursor.lastrowid) if cursor.rowcount else 0
        except (TypeError, ValueError, sqlite3.Error) as exc:
            self._report_error("record_firmware_event", exc)
            return None

    def list_firmware_events(
        self,
        *,
        limit: int = 20,
        miner_key: Optional[str] = None,
        since_ts: Optional[float] = None,
        source_since_ts: Optional[float] = None,
        severities: Optional[Iterable[str]] = None,
        category: Optional[str] = None,
        source_until_ts: Optional[float] = None,
    ) -> list[Dict[str, Any]]:
        connection = self._connection
        if connection is None:
            return []
        safe_limit = max(1, min(int(limit), 1_000))
        clauses: list[str] = []
        params: list[Any] = []
        if miner_key:
            clauses.append("miner_key = ?")
            params.append(str(miner_key))
        if since_ts is not None:
            clauses.append("collected_ts >= ?")
            params.append(float(since_ts))
        if source_since_ts is not None:
            clauses.append("source_ts_epoch >= ?")
            params.append(float(source_since_ts))
        if source_until_ts is not None:
            clauses.append("source_ts_epoch <= ?")
            params.append(float(source_until_ts))
        if category is None:
            clauses.append("category != 'tuning'")
        else:
            clauses.append("category = ?")
            params.append(category)
        normalized_severities = tuple(
            str(value).lower() for value in (severities or ()) if str(value).strip()
        )
        if normalized_severities:
            placeholders = ",".join("?" for _ in normalized_severities)
            clauses.append(f"severity IN ({placeholders})")
            params.extend(normalized_severities)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(safe_limit)
        try:
            with self._lock:
                rows = connection.execute(
                    f"""
                    SELECT * FROM firmware_events
                    {where}
                    ORDER BY source_ts_text DESC, collected_ts DESC, id DESC
                    LIMIT ?
                    """,
                    params,
                ).fetchall()
            self._last_error = None
            return [dict(row) for row in rows]
        except (TypeError, ValueError, sqlite3.Error) as exc:
            self._report_error("list_firmware_events", exc)
            return []

    def record_collector_run(
        self,
        *,
        started_ts: float,
        completed_ts: float,
        status: str,
        attempted: int,
        succeeded: int,
        failed: int,
        events_parsed: int,
        events_inserted: int,
        events_duplicate: int,
        events_failed: int,
        truncated_streams: int,
        summary: str,
    ) -> Optional[int]:
        connection = self._connection
        if connection is None:
            return None
        safe_status = str(status).strip().lower()
        if safe_status not in ("ok", "partial", "failed"):
            safe_status = "failed"
        try:
            with self._lock, connection:
                cursor = connection.execute(
                    """
                    INSERT INTO collector_runs (
                        started_ts, completed_ts, status, attempted, succeeded,
                        failed, events_parsed, events_inserted, events_duplicate,
                        events_failed, truncated_streams, summary
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        float(started_ts),
                        float(completed_ts),
                        safe_status,
                        max(0, int(attempted)),
                        max(0, int(succeeded)),
                        max(0, int(failed)),
                        max(0, int(events_parsed)),
                        max(0, int(events_inserted)),
                        max(0, int(events_duplicate)),
                        max(0, int(events_failed)),
                        max(0, int(truncated_streams)),
                        str(summary)[:200],
                    ),
                )
            self._last_error = None
            return int(cursor.lastrowid)
        except (TypeError, ValueError, sqlite3.Error) as exc:
            self._report_error("record_collector_run", exc)
            return None

    def list_collector_runs(self, *, limit: int = 20) -> list[Dict[str, Any]]:
        connection = self._connection
        if connection is None:
            return []
        safe_limit = max(1, min(int(limit), 1_000))
        try:
            with self._lock:
                rows = connection.execute(
                    """
                    SELECT * FROM collector_runs
                    ORDER BY completed_ts DESC, id DESC
                    LIMIT ?
                    """,
                    (safe_limit,),
                ).fetchall()
            self._last_error = None
            return [dict(row) for row in rows]
        except (TypeError, ValueError, sqlite3.Error) as exc:
            self._report_error("list_collector_runs", exc)
            return []

    def latest_collector_run(self) -> Optional[Dict[str, Any]]:
        rows = self.list_collector_runs(limit=1)
        return rows[0] if rows else None

    def list_samples(
        self,
        *,
        miner_key: Optional[str] = None,
        since_ts: Optional[float] = None,
        limit: int = 10_000,
    ) -> list[Dict[str, Any]]:
        connection = self._connection
        if connection is None:
            return []
        safe_limit = max(1, min(int(limit), 100_000))
        clauses: list[str] = []
        params: list[Any] = []
        if miner_key:
            clauses.append("miner_key = ?")
            params.append(miner_key)
        if since_ts is not None:
            clauses.append("observed_ts >= ?")
            params.append(float(since_ts))
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(safe_limit)
        try:
            with self._lock:
                rows = connection.execute(
                    f"""
                    SELECT * FROM telemetry_samples
                    {where}
                    ORDER BY observed_ts DESC, id DESC
                    LIMIT ?
                    """,
                    params,
                ).fetchall()
            self._last_error = None
            return [dict(row) for row in rows]
        except (TypeError, ValueError, sqlite3.Error) as exc:
            self._report_error("list_samples", exc)
            return []

    def list_reboot_decisions(
        self,
        *,
        limit: int = 20,
        miner_key: Optional[str] = None,
        since_ts: Optional[float] = None,
    ) -> list[Dict[str, Any]]:
        connection = self._connection
        if connection is None:
            return []
        safe_limit = max(1, min(int(limit), 10_000))
        clauses: list[str] = []
        params: list[Any] = []
        if miner_key:
            clauses.append("miner_key = ?")
            params.append(miner_key)
        if since_ts is not None:
            clauses.append("evaluated_ts >= ?")
            params.append(float(since_ts))
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(safe_limit)
        try:
            with self._lock:
                rows = connection.execute(
                    f"""
                    SELECT * FROM reboot_decisions
                    {where}
                    ORDER BY evaluated_ts DESC, id DESC
                    LIMIT ?
                    """,
                    params,
                ).fetchall()
            self._last_error = None
            return [dict(row) for row in rows]
        except (TypeError, ValueError, sqlite3.Error) as exc:
            self._report_error("list_reboot_decisions", exc)
            return []

    def latest_reboot_decision(
        self,
        *,
        miner_key: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        decisions = self.list_reboot_decisions(limit=1, miner_key=miner_key)
        return decisions[0] if decisions else None

    def prune(
        self,
        *,
        now_ts: float,
        sample_retention_days: int,
        event_retention_days: int,
        decision_retention_days: Optional[int] = None,
    ) -> Dict[str, int]:
        connection = self._connection
        if connection is None:
            return {
                "samples": 0,
                "events": 0,
                "decisions": 0,
                "firmware_events": 0,
                "collector_runs": 0,
            }
        sample_cutoff = float(now_ts) - max(1, int(sample_retention_days)) * 86_400
        event_cutoff = float(now_ts) - max(1, int(event_retention_days)) * 86_400
        decision_days = event_retention_days if decision_retention_days is None else decision_retention_days
        decision_cutoff = float(now_ts) - max(1, int(decision_days)) * 86_400
        try:
            with self._lock, connection:
                sample_cursor = connection.execute(
                    "DELETE FROM telemetry_samples WHERE observed_ts < ?",
                    (sample_cutoff,),
                )
                event_cursor = connection.execute(
                    "DELETE FROM operational_events WHERE occurred_ts < ?",
                    (event_cutoff,),
                )
                decision_cursor = connection.execute(
                    "DELETE FROM reboot_decisions WHERE evaluated_ts < ?",
                    (decision_cutoff,),
                )
                firmware_cursor = connection.execute(
                    "DELETE FROM firmware_events WHERE collected_ts < ?",
                    (event_cutoff,),
                )
                collector_cursor = connection.execute(
                    "DELETE FROM collector_runs WHERE completed_ts < ?",
                    (event_cutoff,),
                )
                connection.execute(
                    "DELETE FROM governance_snapshots WHERE created_ts < ?",
                    (decision_cutoff,),
                )
            self._last_error = None
            return {
                "samples": max(0, int(sample_cursor.rowcount)),
                "events": max(0, int(event_cursor.rowcount)),
                "decisions": max(0, int(decision_cursor.rowcount)),
                "firmware_events": max(0, int(firmware_cursor.rowcount)),
                "collector_runs": max(0, int(collector_cursor.rowcount)),
            }
        except sqlite3.Error as exc:
            self._report_error("prune", exc)
            return {
                "samples": 0,
                "events": 0,
                "decisions": 0,
                "firmware_events": 0,
                "collector_runs": 0,
            }

    def prune_governance_snapshots(self, cutoff_ts: float) -> int:
        """Prune governance snapshots older than cutoff_ts (Spec 084 / PROP-020)."""
        connection = self._connection
        if connection is None:
            return 0
        try:
            with self._lock, connection:
                cur = connection.execute(
                    "DELETE FROM governance_snapshots WHERE created_ts < ?",
                    (float(cutoff_ts),),
                )
                return max(0, int(cur.rowcount))
        except sqlite3.Error as exc:
            self._report_error("prune_governance_snapshots", exc)
            return 0

    def count_rows(self, table_name: str) -> int:
        if table_name not in (
            "telemetry_samples",
            "operational_events",
            "reboot_decisions",
            "firmware_events",
            "collector_runs",
            "governance_snapshots",
        ):
            raise ValueError("Unsupported table")
        connection = self._connection
        if connection is None:
            return 0
        with self._lock:
            row = connection.execute(f"SELECT COUNT(*) AS count FROM {table_name}").fetchone()
        return int(row["count"])

    def checkpoint_wal(self, mode: str = "PASSIVE") -> Tuple[int, int, int]:
        """Execute PRAGMA wal_checkpoint(<mode>) under instance lock.

        Supported modes: PASSIVE, FULL, RESTART, TRUNCATE.
        Returns: (busy, log_frames, checkpointed_frames).
        """
        valid_modes = {"PASSIVE", "FULL", "RESTART", "TRUNCATE"}
        mode_upper = mode.strip().upper()
        if mode_upper not in valid_modes:
            raise ValueError(f"Invalid wal_checkpoint mode: {mode}. Must be one of {valid_modes}")

        connection = self._connection
        if connection is None:
            return (1, 0, 0)

        with self._lock:
            try:
                cursor = connection.execute(f"PRAGMA wal_checkpoint({mode_upper})")
                row = cursor.fetchone()
                if row:
                    return (int(row[0]), int(row[1]), int(row[2]))
                return (0, 0, 0)
            except sqlite3.OperationalError as exc:
                self._report_error(f"checkpoint_wal_{mode_upper.lower()}", exc)
                return (1, -1, -1)

    def close(self) -> None:
        if self._integrity_thread is not None and self._integrity_thread.is_alive():
            self._integrity_thread.join(timeout=1.0)
        connection = self._connection
        self._connection = None
        if connection is not None:
            with self._lock:
                try:
                    connection.close()
                except Exception:
                    pass

    def __enter__(self) -> "EventStore":
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()

    # ------------------------------------------------------------------
    # Spec 023 T012 — Assessment persistence (idempotent by replay key)
    # ------------------------------------------------------------------

    def save_assessment(
        self,
        *,
        subject_type: str,
        subject_ref: str,
        miner_key: Optional[str] = None,
        ruleset_version: str,
        window_start_ts: float,
        window_end_ts: float,
        assessment_now_ts: float,
        status: str,
        evidence_digest: str,
        findings_json: str = "[]",
        hypotheses_json: str = "[]",
        contradictions_json: str = "[]",
        missing_evidence_json: str = "[]",
    ) -> int:
        """Persist an assessment, idempotent by (subject_ref, ruleset_version, digest).

        Returns the ``id`` of the existing or newly created row.
        Raises ``RuntimeError`` if the store is unavailable.
        """
        connection = self._connection
        if connection is None:
            raise RuntimeError("EventStore unavailable")
        try:
            with self._lock, connection:
                existing = connection.execute(
                    "SELECT id FROM incident_assessments "
                    "WHERE subject_ref = ? AND ruleset_version = ? "
                    "  AND evidence_digest = ?",
                    (subject_ref, ruleset_version, evidence_digest),
                ).fetchone()
                if existing is not None:
                    return int(existing[0])
                cur = connection.execute(
                    """
                    INSERT INTO incident_assessments (
                        created_ts, subject_type, subject_ref, miner_key,
                        ruleset_version, window_start_ts, window_end_ts,
                        assessment_now_ts, status, evidence_digest,
                        findings_json, hypotheses_json, contradictions_json,
                        missing_evidence_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        float(assessment_now_ts),
                        subject_type,
                        subject_ref,
                        miner_key,
                        ruleset_version,
                        float(window_start_ts),
                        float(window_end_ts),
                        float(assessment_now_ts),
                        status,
                        evidence_digest,
                        findings_json,
                        hypotheses_json,
                        contradictions_json,
                        missing_evidence_json,
                    ),
                )
                return int(cur.lastrowid)  # type: ignore[arg-type]
        except (TypeError, ValueError, sqlite3.Error) as exc:
            self._report_error("save_assessment", exc)
            raise RuntimeError(f"save_assessment failed: {exc}") from exc

    def load_assessment(
        self,
        *,
        subject_ref: str,
        ruleset_version: str,
        evidence_digest: str,
    ) -> Optional[dict]:
        """Load an assessment by its replay key.

        Returns a dict of all columns or ``None`` if not found.
        """
        connection = self._connection
        if connection is None:
            return None
        try:
            with self._lock:
                row = connection.execute(
                    "SELECT * FROM incident_assessments "
                    "WHERE subject_ref = ? AND ruleset_version = ? "
                    "  AND evidence_digest = ?",
                    (subject_ref, ruleset_version, evidence_digest),
                ).fetchone()
            if row is None:
                return None
            return dict(row)
        except sqlite3.Error as exc:
            self._report_error("load_assessment", exc)
            return None

    def record_autopsy_assessment(
        self,
        *,
        miner_name: str,
        miner_key: Optional[str] = None,
        timestamp: float,
        root_cause_category: str,
        confidence: str,
        headline: str,
        summary_bullets: Sequence[str],
        remediation_suggestion: str,
        is_silicon_healthy: bool,
        evidence_digest: str,
    ) -> int:
        """Persist an autopsy assessment record in incident_assessments."""
        findings_json = json.dumps(list(summary_bullets or []), ensure_ascii=False)
        hypotheses_json = json.dumps(
            [
                {
                    "cause": root_cause_category,
                    "confidence": confidence,
                    "headline": headline,
                    "remediation": remediation_suggestion,
                    "is_silicon_healthy": bool(is_silicon_healthy),
                }
            ],
            ensure_ascii=False,
        )
        return self.save_assessment(
            subject_type="miner",
            subject_ref=miner_name,
            miner_key=miner_key,
            ruleset_version="autopsy_v1",
            window_start_ts=max(0.0, float(timestamp) - 300.0),
            window_end_ts=float(timestamp),
            assessment_now_ts=float(timestamp),
            status=root_cause_category,
            evidence_digest=evidence_digest,
            findings_json=findings_json,
            hypotheses_json=hypotheses_json,
            contradictions_json="[]",
            missing_evidence_json="[]",
        )

    def get_latest_autopsy_assessment(
        self,
        miner_name: str,
    ) -> Optional[dict]:
        """Fetch the most recent autopsy assessment for a miner."""
        connection = self._connection
        if connection is None:
            return None
        try:
            with self._lock:
                row = connection.execute(
                    """
                    SELECT * FROM incident_assessments
                    WHERE subject_ref = ? AND ruleset_version = 'autopsy_v1'
                    ORDER BY assessment_now_ts DESC, id DESC
                    LIMIT 1
                    """,
                    (miner_name,),
                ).fetchone()
            if row is None:
                return None
            return dict(row)
        except sqlite3.Error as exc:
            self._report_error("get_latest_autopsy_assessment", exc)
            return None

    def get_latest_autopsy_assessments_fleet(
        self,
        limit: int = 10,
    ) -> list[dict]:
        """Fetch the most recent autopsy assessments across the fleet."""
        connection = self._connection
        if connection is None:
            return []
        try:
            with self._lock:
                rows = connection.execute(
                    """
                    SELECT * FROM incident_assessments
                    WHERE ruleset_version = 'autopsy_v1'
                    ORDER BY assessment_now_ts DESC, id DESC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
            return [dict(r) for r in rows]
        except sqlite3.Error as exc:
            self._report_error("get_latest_autopsy_assessments_fleet", exc)
            return []

    def record_chain_samples(
        self,
        miner_key: str,
        samples: Iterable[Any],
        observed_ts: Optional[float] = None,
    ) -> int:
        """Record per-chain telemetry samples in chain_telemetry_samples table.

        Args:
            miner_key: Canonical miner key (e.g. S19JPRO-24).
            samples: Iterable of ChainTelemetry or Mapping objects.
            observed_ts: Optional timestamp (defaults to current time).

        Returns:
            Number of successfully inserted chain sample records.
        """
        connection = self._connection
        if connection is None:
            return 0
        ts = float(observed_ts if observed_ts is not None else time.time())
        inserted = 0
        try:
            with self._lock, connection:
                for s in samples:
                    if hasattr(s, "chain_id"):
                        c_id = int(s.chain_id)
                        c_state = str(s.state)
                        c_hr_real = float(s.hr_realtime_mhs)
                        c_hr_nom = float(s.hr_nominal_mhs)
                        c_deficit = float(s.hr_deficit_pct)
                        c_freq = float(s.freq_mhz_avg)
                        c_sensors_err = int(s.sensors_error_count)
                        c_sensors_json = s.sensors_json() if callable(getattr(s, "sensors_json", None)) else str(getattr(s, "sensors_json", "[]"))
                        c_chips_tot = int(getattr(s, "chips_total", 0))
                        c_chips_err = int(getattr(s, "chips_error_count", 0))
                        c_chips_throt = int(getattr(s, "chips_throttled_count", 0))
                        c_chips_hw = int(getattr(s, "chips_hw_errors_total", 0))
                    elif isinstance(s, dict):
                        c_id = int(s.get("chain_id", 0))
                        c_state = str(s.get("state", "unknown"))
                        c_hr_real = float(s.get("hr_realtime_mhs", 0.0))
                        c_hr_nom = float(s.get("hr_nominal_mhs", 0.0))
                        c_deficit = float(s.get("hr_deficit_pct", 0.0))
                        c_freq = float(s.get("freq_mhz_avg", 0.0))
                        c_sensors_err = int(s.get("sensors_error_count", 0))
                        s_json = s.get("sensors_json")
                        if isinstance(s_json, str):
                            c_sensors_json = s_json
                        else:
                            c_sensors_json = json.dumps(s.get("sensors") or [], ensure_ascii=True, separators=(",", ":"))
                        c_chips_tot = int(s.get("chips_total", 0))
                        c_chips_err = int(s.get("chips_error_count", 0))
                        c_chips_throt = int(s.get("chips_throttled_count", 0))
                        c_chips_hw = int(s.get("chips_hw_errors_total", 0))
                    else:
                        continue

                    connection.execute(
                        """
                        INSERT INTO chain_telemetry_samples (
                            observed_ts, miner_key, chain_id, state,
                            hr_realtime, hr_nominal, hr_deficit_pct, freq_avg,
                            sensors_error_count, sensors_json, chips_total,
                            chips_error_count, chips_throttled_count, chips_hw_errors_total
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            ts,
                            str(miner_key),
                            c_id,
                            c_state,
                            c_hr_real,
                            c_hr_nom,
                            c_deficit,
                            c_freq,
                            c_sensors_err,
                            c_sensors_json,
                            c_chips_tot,
                            c_chips_err,
                            c_chips_throt,
                            c_chips_hw,
                        ),
                    )
                    inserted += 1
            return inserted
        except (sqlite3.Error, ValueError, TypeError) as exc:
            self._report_error("record_chain_samples", exc)
            return 0

    def get_latest_chain_samples(self, miner_key: str) -> List[Dict[str, Any]]:
        """Retrieve the most recent chain samples for a miner."""
        connection = self._connection
        if connection is None:
            return []
        try:
            with self._lock:
                rows = connection.execute(
                    """
                    SELECT * FROM chain_telemetry_samples
                    WHERE miner_key = ?
                      AND observed_ts = (
                          SELECT MAX(observed_ts) FROM chain_telemetry_samples WHERE miner_key = ?
                      )
                    ORDER BY chain_id ASC
                    """,
                    (str(miner_key), str(miner_key)),
                ).fetchall()
                return [dict(r) for r in rows]
        except sqlite3.Error as exc:
            self._report_error("get_latest_chain_samples", exc)
            return []

    def get_chain_samples_window(
        self,
        miner_key: str,
        start_ts: float,
        end_ts: float,
        chain_id: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """Retrieve chain telemetry samples within a time window."""
        connection = self._connection
        if connection is None:
            return []
        try:
            with self._lock:
                if chain_id is not None:
                    rows = connection.execute(
                        """
                        SELECT * FROM chain_telemetry_samples
                        WHERE miner_key = ?
                          AND observed_ts >= ? AND observed_ts <= ?
                          AND chain_id = ?
                        ORDER BY observed_ts ASC
                        """,
                        (str(miner_key), float(start_ts), float(end_ts), int(chain_id)),
                    ).fetchall()
                else:
                    rows = connection.execute(
                        """
                        SELECT * FROM chain_telemetry_samples
                        WHERE miner_key = ?
                          AND observed_ts >= ? AND observed_ts <= ?
                        ORDER BY observed_ts ASC, chain_id ASC
                        """,
                        (str(miner_key), float(start_ts), float(end_ts)),
                    ).fetchall()
                return [dict(r) for r in rows]
        except sqlite3.Error as exc:
            self._report_error("get_chain_samples_window", exc)
            return []

    def get_chain_error_history(
        self,
        miner_key: Optional[str] = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        """Retrieve recent chain samples where sensors_error_count > 0, chips_error_count > 0, or deficit >= 10%."""
        connection = self._connection
        if connection is None:
            return []
        try:
            with self._lock:
                if miner_key:
                    rows = connection.execute(
                        """
                        SELECT * FROM chain_telemetry_samples
                        WHERE miner_key = ?
                          AND (sensors_error_count > 0 OR chips_error_count > 0 OR hr_deficit_pct >= 10.0)
                        ORDER BY observed_ts DESC
                        LIMIT ?
                        """,
                        (str(miner_key), int(limit)),
                    ).fetchall()
                else:
                    rows = connection.execute(
                        """
                        SELECT * FROM chain_telemetry_samples
                        WHERE (sensors_error_count > 0 OR chips_error_count > 0 OR hr_deficit_pct >= 10.0)
                        ORDER BY observed_ts DESC
                        LIMIT ?
                        """,
                        (int(limit),),
                    ).fetchall()
                return [dict(r) for r in rows]
        except sqlite3.Error as exc:
            self._report_error("get_chain_error_history", exc)
    def fetch_chain_samples_window(
        self,
        miner_key: str,
        chain_id: int,
        since_ts: float,
    ) -> List[Dict[str, Any]]:
        """Consulta de solo lectura acotada en <15ms con reintento ante busy (Spec 069)."""
        connection = self._connection
        if connection is None:
            return []
        try:
            with self._lock:
                cursor = execute_readonly_with_retry(
                    connection,
                    """
                    SELECT observed_ts, sensors_error_count, sensors_json, hr_deficit_pct, chips_error_count
                    FROM chain_telemetry_samples
                    WHERE miner_key = ? AND chain_id = ? AND observed_ts >= ?
                    ORDER BY observed_ts ASC
                    """,
                    (str(miner_key), int(chain_id), float(since_ts)),
                )
                return _cursor_rows_to_dicts(cursor)
        except sqlite3.Error as exc:
            self._report_error("fetch_chain_samples_window", exc)
            return []

    def upsert_facility_agent_knowledge(
        self,
        miner_name: str,
        thermal_resistance: float,
        best_preset: str,
        cohort: str,
        last_chip_temp_c: Optional[float] = None,
        last_inlet_temp_c: Optional[float] = None,
        last_power_w: Optional[float] = None,
        notes: str = "",
    ) -> bool:
        """Persist or update learned thermal/hardware profile for a miner (Spec 079)."""
        connection = self._connection
        if connection is None:
            return False
        now_ts = time.time()
        try:
            with self._lock, connection:
                connection.execute(
                    """
                    INSERT INTO facility_agent_knowledge (
                        miner_name, thermal_resistance, best_preset, cohort,
                        last_chip_temp_c, last_inlet_temp_c, last_power_w,
                        last_updated_ts, notes
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(miner_name) DO UPDATE SET
                        thermal_resistance=excluded.thermal_resistance,
                        best_preset=excluded.best_preset,
                        cohort=excluded.cohort,
                        last_chip_temp_c=excluded.last_chip_temp_c,
                        last_inlet_temp_c=excluded.last_inlet_temp_c,
                        last_power_w=excluded.last_power_w,
                        last_updated_ts=excluded.last_updated_ts,
                        notes=excluded.notes
                    """,
                    (
                        str(miner_name),
                        float(thermal_resistance),
                        str(best_preset),
                        str(cohort),
                        float(last_chip_temp_c) if last_chip_temp_c is not None else None,
                        float(last_inlet_temp_c) if last_inlet_temp_c is not None else None,
                        float(last_power_w) if last_power_w is not None else None,
                        now_ts,
                        str(notes),
                    ),
                )
            return True
        except sqlite3.Error as exc:
            self._report_error("upsert_facility_agent_knowledge", exc)
            return False

    def get_facility_agent_knowledge(
        self, miner_name: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Retrieve stored empirical knowledge for one or all miners (Spec 079)."""
        connection = self._connection
        if connection is None:
            return []
        try:
            with self._lock:
                if miner_name:
                    rows = connection.execute(
                        """
                        SELECT * FROM facility_agent_knowledge
                        WHERE miner_name = ?
                        """,
                        (str(miner_name),),
                    ).fetchall()
                else:
                    rows = connection.execute(
                        """
                        SELECT * FROM facility_agent_knowledge
                        ORDER BY miner_name ASC
                        """
                    ).fetchall()
                return [dict(r) for r in rows]
        except sqlite3.Error as exc:
            self._report_error("get_facility_agent_knowledge", exc)
            return []

    def record_facility_agent_action(
        self,
        *,
        miner_name: str,
        strategy: str,
        from_preset: str,
        to_preset: str,
        action_status: str,
        reason: str,
        electrical_group: Optional[str] = None,
        gate_name: Optional[str] = None,
        power_w: Optional[float] = None,
        chip_temp_c: Optional[float] = None,
        thermal_resistance: Optional[float] = None,
        created_ts: Optional[float] = None,
    ) -> bool:
        """Persist an FGA actuator cycle decision or execution (Spec 083 / PROP-019)."""
        connection = self._connection
        if connection is None:
            return False

        ts = float(created_ts if created_ts is not None else time.time())
        try:
            with self._lock, connection:
                connection.execute(
                    """
                    INSERT INTO facility_agent_actions (
                        created_ts, miner_name, electrical_group, strategy,
                        from_preset, to_preset, action_status, gate_name,
                        reason, power_w, chip_temp_c, thermal_resistance
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        ts,
                        str(miner_name),
                        str(electrical_group) if electrical_group is not None else None,
                        str(strategy),
                        str(from_preset),
                        str(to_preset),
                        str(action_status),
                        str(gate_name) if gate_name is not None else None,
                        str(reason),
                        float(power_w) if power_w is not None else None,
                        float(chip_temp_c) if chip_temp_c is not None else None,
                        float(thermal_resistance) if thermal_resistance is not None else None,
                    ),
                )
            return True
        except sqlite3.Error as exc:
            self._report_error("record_facility_agent_action", exc)
            return False

    def get_facility_agent_actions(
        self, miner_name: Optional[str] = None, limit: int = 20
    ) -> List[Dict[str, Any]]:
        """Retrieve stored FGA actions for audit and diagnostics (Spec 083 / PROP-019)."""
        connection = self._connection
        if connection is None:
            return []

        try:
            with self._lock:
                if miner_name:
                    rows = connection.execute(
                        """
                        SELECT * FROM facility_agent_actions
                        WHERE miner_name = ?
                        ORDER BY created_ts DESC, id DESC
                        LIMIT ?
                        """,
                        (str(miner_name), max(1, int(limit))),
                    ).fetchall()
                else:
                    rows = connection.execute(
                        """
                        SELECT * FROM facility_agent_actions
                        ORDER BY created_ts DESC, id DESC
                        LIMIT ?
                        """,
                        (max(1, int(limit)),),
                    ).fetchall()
                return [dict(r) for r in rows]
        except sqlite3.Error as exc:
            self._report_error("get_facility_agent_actions", exc)
            return []

    def record_governance_snapshot(
        self,
        *,
        miner_name: str,
        fan_action: Optional[str] = None,
        fan_duty: Optional[int] = None,
        target_power_w: Optional[int] = None,
        current_power_w: Optional[float] = None,
        chip_temp_c: Optional[float] = None,
        fga_cohort: Optional[str] = None,
        fga_r_th: Optional[float] = None,
        elevator_group: Optional[str] = None,
        elevator_gate_status: Optional[str] = None,
        solar_envelope_active: bool = False,
        contingency_mode: Optional[str] = None,
        restart_required: bool = False,
        is_deadlocked: bool = False,
        details: Optional[Dict[str, Any]] = None,
        created_ts: Optional[float] = None,
    ) -> bool:
        """Persist a consolidated governance snapshot per miner per tick (Spec 084 / PROP-020)."""
        connection = self._connection
        if connection is None:
            return False

        ts = float(created_ts if created_ts is not None else time.time())
        det_str = json.dumps(details or {})
        try:
            with self._lock, connection:
                connection.execute(
                    """
                    INSERT INTO governance_snapshots (
                        created_ts, miner_name, fan_action, fan_duty,
                        target_power_w, current_power_w, chip_temp_c,
                        fga_cohort, fga_r_th, elevator_group,
                        elevator_gate_status, solar_envelope_active,
                        contingency_mode, restart_required, is_deadlocked,
                        details_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        ts,
                        str(miner_name),
                        str(fan_action) if fan_action is not None else None,
                        int(fan_duty) if fan_duty is not None else None,
                        int(target_power_w) if target_power_w is not None else None,
                        float(current_power_w) if current_power_w is not None else None,
                        float(chip_temp_c) if chip_temp_c is not None else None,
                        str(fga_cohort) if fga_cohort is not None else None,
                        float(fga_r_th) if fga_r_th is not None else None,
                        str(elevator_group) if elevator_group is not None else None,
                        str(elevator_gate_status) if elevator_gate_status is not None else None,
                        1 if solar_envelope_active else 0,
                        str(contingency_mode) if contingency_mode is not None else None,
                        1 if restart_required else 0,
                        1 if is_deadlocked else 0,
                        det_str,
                    ),
                )
            return True
        except sqlite3.Error as exc:
            self._report_error("record_governance_snapshot", exc)
            return False

    def get_recent_governance_snapshots(
        self, miner_name: Optional[str] = None, limit: int = 50
    ) -> List[Dict[str, Any]]:
        """Retrieve recent governance snapshots for audit, telemetry, and diagnostics (Spec 084 / PROP-020)."""
        connection = self._connection
        if connection is None:
            return []

        try:
            with self._lock:
                if miner_name:
                    rows = connection.execute(
                        """
                        SELECT * FROM governance_snapshots
                        WHERE miner_name = ?
                        ORDER BY created_ts DESC, id DESC
                        LIMIT ?
                        """,
                        (str(miner_name), max(1, int(limit))),
                    ).fetchall()
                else:
                    rows = connection.execute(
                        """
                        SELECT * FROM governance_snapshots
                        ORDER BY created_ts DESC, id DESC
                        LIMIT ?
                        """,
                        (max(1, int(limit)),),
                    ).fetchall()
                return [dict(r) for r in rows]
        except sqlite3.Error as exc:
            self._report_error("get_recent_governance_snapshots", exc)
            return []


def _event_label(event: Dict[str, Any]) -> str:

    event_type = str(event.get("event_type") or "event")
    classification = str(event.get("classification") or "")
    if event_type == "restart_detected":
        if classification == "unexpected":
            return "REINICIO INESPERADO"
        if classification == "expected_manual":
            return "REINICIO ESPERADO (MANUAL)"
        if classification == "expected_auto":
            return "REINICIO ESPERADO (AUTO)"
        return "REINICIO DETECTADO"
    if event_type == "state_transition":
        previous_state = event.get("previous_state") or "?"
        new_state = event.get("new_state") or "?"
        return f"{previous_state} -> {new_state}"
    if event_type == "auto_reboot_success":
        return "AUTO-REBOOT ENVIADO"
    if event_type == "auto_reboot_failed":
        return "AUTO-REBOOT FALLIDO"
    return str(event.get("summary") or event_type).upper()


def render_event_list(events: list[Dict[str, Any]]) -> str:
    if not events:
        return "No hay eventos registrados."
    lines = [
        "📋 *EVENTOS RECIENTES*",
        MOBILE_CARD_SEPARATOR,
    ]
    for event in events:
        occurred = datetime.fromtimestamp(float(event["occurred_ts"])).strftime("%d/%m %H:%M")
        miner_name = str(event.get("miner_name") or "sistema")
        event_id = event["id"]
        label = _event_label(event)
        header_line = f"/e{event_id} {occurred} {miner_name}"
        if visible_line_width(header_line) > 32:
            lines.append(f"/e{event_id} {occurred}")
            lines.append(f"  Minero: {miner_name}")
        else:
            lines.append(header_line)
        for lbl_line in wrap_mobile_lines(label, width=28, indent="  • "):
            lines.append(lbl_line)
    lines.append(MOBILE_CARD_SEPARATOR)
    lines.append("💡 Ver detalle: /e<id>")
    return "\n".join(lines)


def _format_short_miner(m_raw: Optional[str]) -> str:
    """Derive clean short miner label (e.g. M23, M25, Sist)."""
    if not m_raw:
        return "Sist"
    s = str(m_raw).strip()
    s = s.replace("S19JPRO-", "").replace("s19jpro-", "").replace("S19-", "")
    if s.isdigit():
        return f"M{s}"
    return s[:6]


def render_anomalies_compact(events: list[Dict[str, Any]], now_ts: Optional[float] = None) -> str:
    """Format 24h operational anomalies into ultra-compact 1-row-per-anomaly view (Option 1)."""
    if not events:
        return (
            "📋 *ANOMALÍAS 24H (1 FILA)*\n"
            f"{MOBILE_CARD_SEPARATOR}\n"
            "✅ Cero anomalías en las últimas 24h.\n"
            f"{MOBILE_CARD_SEPARATOR}"
        )
    lines = [
        "📋 *ANOMALÍAS 24H (1 FILA)*",
        MOBILE_CARD_SEPARATOR,
    ]
    for ev in events:
        t_str = datetime.fromtimestamp(float(ev["occurred_ts"])).strftime("%H:%M")
        m_str = _format_short_miner(ev.get("miner_name") or ev.get("miner_key"))
        ev_type = str(ev.get("event_type") or "").strip()
        prev_el = ev.get("previous_elapsed")
        curr_el = ev.get("current_elapsed")
        summ = str(ev.get("summary") or "").strip()

        if ev_type == "restart_detected" and prev_el is not None:
            desc = f"Reinicio ({prev_el}s)"
        elif "chain_health" in ev_type:
            c_part = summ.split(":", 1)[-1].strip() if ":" in summ else summ
            desc = f"Placas: {c_part}"
        elif "predictive" in ev_type:
            desc = "Sensor térmico"
        elif summ:
            desc = summ.split("|")[0].strip()
        else:
            desc = ev_type

        row = f"• {t_str} {m_str} | {desc}"
        if visible_line_width(row) > 32:
            prefix = f"• {t_str} {m_str} | "
            max_desc = max(0, 32 - visible_line_width(prefix))
            if max_desc > 3:
                row = f"{prefix}{desc[:max_desc-1]}…"
            else:
                row = row[:32]
        lines.append(row)

    lines.append(MOBILE_CARD_SEPARATOR)
    lines.append(f"Total: {len(events)} anomalía{'s' if len(events) != 1 else ''} en 24h")
    lines.append("💡 Detalle: /anomalias detalle")
    return "\n".join(lines)


def render_anomalies_detailed(events: list[Dict[str, Any]], now_ts: Optional[float] = None) -> str:
    """Format 24h operational anomalies with brief explanation/description (Option 2)."""
    if not events:
        return (
            "🔍 *ANOMALÍAS 24H (DETALLE)*\n"
            f"{MOBILE_CARD_SEPARATOR}\n"
            "✅ Cero anomalías en las últimas 24h.\n"
            f"{MOBILE_CARD_SEPARATOR}"
        )
    lines = [
        "🔍 *ANOMALÍAS 24H (DETALLE)*",
        MOBILE_CARD_SEPARATOR,
    ]
    for ev in events:
        dt_str = datetime.fromtimestamp(float(ev["occurred_ts"])).strftime("%d/%m %H:%M")
        m_name = str(ev.get("miner_name") or ev.get("miner_key") or "Sistema")
        m_short = _format_short_miner(m_name)
        ev_id = ev.get("id")
        sev = str(ev.get("severity") or "warning").upper()
        ev_type = str(ev.get("event_type") or "evento")
        summ = str(ev.get("summary") or "").strip()
        prev_el = ev.get("previous_elapsed")
        curr_el = ev.get("current_elapsed")

        header = f"• /e{ev_id} [{dt_str}] {m_short}"
        if visible_line_width(f"{header} ({sev})") <= 32:
            lines.append(f"{header} ({sev})")
        else:
            lines.append(header)
            lines.append(f"  Severidad: {sev}")

        if summ:
            for s_line in wrap_mobile_lines(summ, width=28, indent="  "):
                lines.append(s_line)
        elif prev_el is not None and curr_el is not None:
            lines.append(f"  Uptime reiniciado: {prev_el}s ➔ {curr_el}s")
        else:
            lines.append(f"  Tipo: {ev_type}")

        details_raw = ev.get("details_json")
        if isinstance(details_raw, str) and details_raw:
            try:
                details_obj = json.loads(details_raw)
                if isinstance(details_obj, dict):
                    culprit = details_obj.get("culprit_chain")
                    if isinstance(culprit, dict):
                        c_id = culprit.get("chain_id")
                        c_reason = culprit.get("reason", "")
                        culprit_txt = f"Placa: Cadena {c_id} ({c_reason})" if c_reason else f"Placa: Cadena {c_id}"
                        for c_line in wrap_mobile_lines(culprit_txt, width=28, indent="  "):
                            lines.append(c_line)
            except Exception:
                pass

    lines.append(MOBILE_CARD_SEPARATOR)
    lines.append(f"Total: {len(events)} anomalía{'s' if len(events) != 1 else ''} en 24h")
    lines.append("💡 Detalle: /e<id>")
    lines.append("💡 Resumen: /anomalias")
    return "\n".join(lines)


def render_event_detail(
    event: Optional[Dict[str, Any]],
    *,
    related_events: Optional[list[Dict[str, Any]]] = None,
) -> str:
    if not event:
        return "Evento no encontrado."
    occurred = datetime.fromtimestamp(float(event["occurred_ts"])).strftime("%d/%m/%Y %H:%M:%S")
    lines = [
        f"🚨 *INCIDENTE #{event['id']}*",
        MOBILE_CARD_SEPARATOR,
        f"• Minero: {event.get('miner_name') or 'sistema'}",
        f"• Tipo: {_event_label(event).lower()}",
    ]
    classification = event.get("classification")
    if classification:
        classification_label = {
            "unexpected": "inesperado",
            "expected_manual": "esperado manual",
            "expected_auto": "esperado automatico",
        }.get(str(classification), str(classification))
        lines.append(f"• Clasificacion: {classification_label}")

    previous_elapsed = event.get("previous_elapsed")
    current_elapsed = event.get("current_elapsed")
    if previous_elapsed is not None and current_elapsed is not None:
        lines.append(f"• Uptime: {previous_elapsed}s -> {current_elapsed}s")

    new_state = event.get("new_state")
    rate_ths = event.get("rate_ths")
    if new_state or rate_ths is not None:
        signal = f"{float(rate_ths):.2f} TH/s" if rate_ths is not None else "N/A"
        lines.append(f"• Estado: {new_state or 'N/A'}")
        lines.append(f"  Hashrate: {signal}")

    action_source = event.get("action_source")
    if action_source:
        lines.append(f"• Accion: {action_source}")

    summary = str(event.get("summary") or "").strip()
    if summary:
        lines.append("• Resumen:")
        for s_line in wrap_mobile_lines(summary, width=28, indent="  "):
            lines.append(s_line)

    details_raw = event.get("details_json")
    if isinstance(details_raw, str) and details_raw:
        try:
            details_obj = json.loads(details_raw)
            if isinstance(details_obj, dict):
                culprit = details_obj.get("culprit_chain")
                if isinstance(culprit, dict):
                    c_id = culprit.get("chain_id")
                    c_reason = culprit.get("reason", "")
                    lines.append(f"• Causa física: Cadena {c_id}")
                    lines.append(f"  {c_reason}")
        except Exception:
            pass

    lines.append(f"• Fecha: {occurred}")


    if related_events:
        lines.append(MOBILE_CARD_SEPARATOR)
        lines.append("🔗 *EPISODIO RELACIONADO*")
        for related in related_events:
            related_time = datetime.fromtimestamp(
                float(related["occurred_ts"])
            ).strftime("%H:%M:%S")
            related_miner = str(related.get("miner_name") or "sistema")
            rel_label = _event_label(related)
            lines.append(f"• {related_miner} {rel_label}")
            meta = [related_time]
            r_prev = related.get("previous_elapsed")
            r_curr = related.get("current_elapsed")
            if r_prev is not None and r_curr is not None:
                meta.append(f"{r_prev}s -> {r_curr}s")
            lines.append(f"  {' | '.join(meta)}")

    lines.append(MOBILE_CARD_SEPARATOR)
    return "\n".join(lines)


def render_reboot_decision(decision: Optional[Dict[str, Any]]) -> str:
    if not decision:
        return "No hay decisiones de auto-reboot registradas."
    evaluated = datetime.fromtimestamp(float(decision["evaluated_ts"])).strftime("%d/%m/%Y %H:%M:%S")
    result = str(decision.get("result") or "unknown")
    rate = decision.get("rate_ths")
    threshold = decision.get("threshold_ths")
    rate_label = f"{float(rate):.2f} TH/s" if rate is not None else "N/A"
    threshold_label = f"{float(threshold):.2f} TH/s" if threshold is not None else "N/A"
    miner_label = str(decision.get('miner_name') or decision.get('miner_key') or "sistema")
    lines = [
        "🔄 *DIAGNÓSTICO AUTO-REBOOT*",
        MOBILE_CARD_SEPARATOR,
        f"• Minero: {miner_label}",
        f"• Resultado: {result}",
        f"• Estado: {decision.get('state') or 'N/A'}",
        f"• Hash: {rate_label}",
        f"  (umbral {threshold_label})",
    ]
    low_elapsed = decision.get("low_elapsed_seconds")
    if low_elapsed is not None:
        lines.append(f"• LOW sostenido: {float(low_elapsed):.0f}s")
    active_boards = decision.get("active_boards")
    expected_boards = decision.get("expected_boards")
    if active_boards is not None or expected_boards is not None:
        lines.append(f"• Boards: {active_boards if active_boards is not None else 'N/A'}/{expected_boards}")
    max_temp = decision.get("max_temp_c")
    frequency = decision.get("frequency_mhz_avg")
    hw_errors = decision.get("hw_errors_total")
    if max_temp is not None or frequency is not None or hw_errors is not None:
        temp_str = f"{float(max_temp):.1f}C" if max_temp is not None else "N/A"
        freq_str = f"{float(frequency):.1f}MHz" if frequency is not None else "N/A"
        hw_str = str(hw_errors) if hw_errors is not None else "N/A"
        lines.append("• Vnish:")
        lines.append(f"  T: {temp_str} | F: {freq_str}")
        lines.append(f"  HW Errs: {hw_str}")
    voltage = decision.get("chain_voltage_mv_avg")
    power = decision.get("chain_power_w_total")
    if voltage is not None or power is not None:
        volt_str = f"{float(voltage):.0f}mV" if voltage is not None else "N/A"
        pow_str = f"{float(power):.0f}W" if power is not None else "N/A"
        lines.append(f"• Cadena: {volt_str} / {pow_str}")
        lines.append("  (no es voltaje AC)")
    cooldown = decision.get("cooldown_remaining_seconds")
    if cooldown is not None:
        lines.append(f"• Cooldown restante: {float(cooldown):.0f}s")
    if result == "window":
        lines.append(
            f"• Ventana: {decision.get('window_count', 0)} en {decision.get('window_seconds', 0)}s"
        )
    details: Dict[str, Any] = {}
    details_raw = decision.get("details_json")
    if isinstance(details_raw, str) and details_raw:
        try:
            parsed_details = json.loads(details_raw)
            if isinstance(parsed_details, dict):
                details = parsed_details
        except (TypeError, ValueError, json.JSONDecodeError):
            details = {}
    if result == "fleet_incident":
        affected = details.get("affected_miners")
        affected_labels = ", ".join(str(item) for item in affected) if isinstance(affected, list) else "N/A"
        lines.append(
            f"• Flota afectada: {details.get('affected_count', 'N/A')} "
            f"(minimo {details.get('fleet_min_affected', 'N/A')})"
        )
        for aff_line in wrap_mobile_lines(
            f"Evidencia compartida: {affected_labels}",
            width=32,
            indent="  ",
            first_indent="• ",
        ):
            lines.append(aff_line)
        snapshot_age = details.get("fleet_snapshot_age_seconds")
        if snapshot_age is not None:
            lines.append(f"• Antiguedad snapshot: {float(snapshot_age):.0f}s")
    elif result == "high_temperature":
        observed_temp = details.get("max_temp_c", max_temp)
        limit_temp = details.get("thermal_limit_c")
        observed_label = f"{float(observed_temp):.1f}C" if observed_temp is not None else "N/A"
        limit_label = f"{float(limit_temp):.1f}C" if limit_temp is not None else "N/A"
        lines.append("• Bloqueo termico:")
        lines.append(f"  {observed_label} / limite {limit_label}")
    elif result == "firmware_transition":
        lines.append(
            f"• Cadenas en transicion: {details.get('chains_transitioning_count', 'N/A')}"
        )
        lines.append("• Observacion segura:")
        lines.append("  LOW debe sostenerse nuevamente")
        lines.append("  tras la transicion.")
    lines.append(f"• Fecha: {evaluated}")
    lines.append(MOBILE_CARD_SEPARATOR)
    return "\n".join(lines)


def _is_busy_or_snapshot_error(exc: sqlite3.OperationalError) -> bool:
    """Determine whether an OperationalError is caused by database lock or snapshot conflict."""
    error_name = getattr(exc, "sqlite_errorname", "") or ""
    error_code = getattr(exc, "sqlite_errorcode", None)
    err_str = str(exc).lower()
    if "snapshot" in err_str:
        return True
    if error_name in ("SQLITE_BUSY", "SQLITE_BUSY_SNAPSHOT", "SQLITE_LOCKED"):
        return True
    if error_code in (5, 517, 6):
        return True
    if "locked" in err_str or "busy" in err_str:
        return True
    return False


def create_readonly_connection(
    db_path: Union[str, Path],
    timeout: float = 3.0,
) -> sqlite3.Connection:
    """Create an isolated read-only SQLite connection using URI mode=ro."""
    resolved_path = Path(db_path).resolve()
    if not resolved_path.exists():
        raise FileNotFoundError(f"Database file does not exist: {resolved_path}")
    uri = f"file:{resolved_path.as_posix()}?mode=ro"
    connection = sqlite3.connect(
        uri,
        uri=True,
        timeout=timeout,
        check_same_thread=False,
    )
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA query_only = ON")
    except sqlite3.Error:
        pass
    try:
        connection.execute("PRAGMA synchronous = NORMAL")
    except sqlite3.Error:
        pass
    return connection


def open_readonly_connection(
    db_path: Union[str, Path],
    timeout: float = 3.0,
) -> Optional[sqlite3.Connection]:
    """Abre conexion SQLite en modo solo lectura de manera tolerante.

    Retorna la conexion configurada con PRAGMA query_only=ON, o None si el archivo no existe.
    """
    try:
        p = Path(db_path).expanduser()
        if not p.is_absolute() and not p.exists():
            repo_root = Path(__file__).resolve().parent.parent.parent
            if (repo_root / p).exists():
                p = repo_root / p
        resolved_path = p.resolve()
        if not resolved_path.exists():
            return None
        return create_readonly_connection(resolved_path, timeout=timeout)
    except Exception:
        return None


def _cursor_rows_to_dicts(cursor: sqlite3.Cursor) -> List[Dict[str, Any]]:
    """Convert cursor fetchall results to list of dicts, supporting Row, tuple, and dict."""
    rows = cursor.fetchall()
    if not rows:
        return []
    first = rows[0]
    if isinstance(first, dict):
        return rows
    if hasattr(first, "keys"):
        return [dict(r) for r in rows]
    cols = [c[0] for c in cursor.description] if cursor.description else []
    if cols:
        return [dict(zip(cols, r)) for r in rows]
    return []


def execute_readonly_with_retry(
    cursor_or_conn: Union[sqlite3.Cursor, sqlite3.Connection],
    sql: str,
    params: Sequence[Any] = (),
    *,
    max_retries: int = 3,
    initial_backoff: float = 0.1,
) -> sqlite3.Cursor:
    """Execute a read-only query with exponential backoff retries on SQLITE_BUSY_SNAPSHOT / locks."""
    attempt = 0
    while True:
        try:
            return cursor_or_conn.execute(sql, params)
        except sqlite3.OperationalError as exc:
            if _is_busy_or_snapshot_error(exc) and attempt < max_retries:
                sleep_sec = initial_backoff * (2 ** attempt)
                time.sleep(sleep_sec)
                attempt += 1
                continue
            raise


def fetch_chain_samples_window(
    target: Union[EventStore, sqlite3.Connection, sqlite3.Cursor, str, Path],
    miner_key: str,
    chain_id: int,
    since_ts: float,
) -> List[Dict[str, Any]]:
    """Helper de consulta en solo lectura para muestras por cadena con reintentos (Spec 069)."""
    if isinstance(target, EventStore):
        return target.fetch_chain_samples_window(miner_key, chain_id, since_ts)
    if isinstance(target, (str, Path)):
        conn = open_readonly_connection(target)
        if conn is None:
            return []
        try:
            cur = execute_readonly_with_retry(
                conn,
                """
                SELECT observed_ts, sensors_error_count, sensors_json, hr_deficit_pct, chips_error_count
                FROM chain_telemetry_samples
                WHERE miner_key = ? AND chain_id = ? AND observed_ts >= ?
                ORDER BY observed_ts ASC
                """,
                (str(miner_key), int(chain_id), float(since_ts)),
            )
            return _cursor_rows_to_dicts(cur)
        finally:
            conn.close()
    if isinstance(target, (sqlite3.Connection, sqlite3.Cursor)):
        cur = execute_readonly_with_retry(
            target,
            """
            SELECT observed_ts, sensors_error_count, sensors_json, hr_deficit_pct, chips_error_count
            FROM chain_telemetry_samples
            WHERE miner_key = ? AND chain_id = ? AND observed_ts >= ?
            ORDER BY observed_ts ASC
            """,
            (str(miner_key), int(chain_id), float(since_ts)),
        )
        return _cursor_rows_to_dicts(cur)
    return []

