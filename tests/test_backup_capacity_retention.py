"""Hermetic unit and regression tests for Spec 100 (DATA-01: backup capacity & retention governance)."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import sqlite3
from pathlib import Path
from unittest import mock

import pytest

from app.backup.capacity import (
    inspect_backup_capacity,
    select_retention_generations,
    summarize_capacity_for_status,
)
from app.backup.health import BackupSettings, inspect_backup
from app.telegram.daily_digest import format_daily_digest
from tools.event_store_backup import EventStoreBackup, LOCK_FILENAME, ROOT_MARKER_FILENAME, RetentionPolicy
from tools.run_event_store_backup import run_job


def _make_verified_copy(
    root: Path,
    backup_id: str,
    completed_iso: str,
    *,
    payload_bytes: bytes = b"sqlite-dummy-payload-data",
) -> Path:
    folder = root / "verified" / backup_id
    folder.mkdir(parents=True, exist_ok=True)
    db_file = folder / "miner_alerts.db"
    db_file.write_bytes(payload_bytes)
    sha = hashlib.sha256(payload_bytes).hexdigest()
    manifest = {
        "manifest_version": 1,
        "tool_version": "1.0.0",
        "backup_id": backup_id,
        "method": "sqlite_connection_backup",
        "started_ts": completed_iso,
        "completed_ts": completed_iso,
        "duration_seconds": 1.2,
        "source_kind": "event_store",
        "source_schema_version": 7,
        "database_file": "miner_alerts.db",
        "size_bytes": len(payload_bytes),
        "sha256": sha,
        "page_size": 4096,
        "page_count": 1,
        "integrity_result": "ok",
        "table_counts": {},
    }
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return folder


def _make_marked_root(tmp_path: Path) -> Path:
    root = tmp_path / "backups"
    root.mkdir(parents=True, exist_ok=True)
    (root / ROOT_MARKER_FILENAME).write_text("v1\n", encoding="utf-8")
    return root


def test_backup_settings_parses_retention_and_capacity_defaults():
    settings = BackupSettings.from_config({"backup": {"enabled": True, "root": "backups"}})
    assert settings.daily_generations == 14
    assert settings.weekly_generations == 8
    assert settings.monthly_generations == 12
    assert settings.warn_free_bytes == 5368709120
    assert settings.max_total_bytes == 0
    assert settings.retention_auto_apply is False


def test_backup_settings_rejects_invalid_retention_or_capacity_values():
    with pytest.raises(ValueError, match="invalid_backup_retention"):
        BackupSettings.from_config({"backup": {"enabled": True, "daily_generations": 0}})
    with pytest.raises(ValueError, match="invalid_backup_limits"):
        BackupSettings.from_config({"backup": {"enabled": True, "warn_free_bytes": -1}})
    with pytest.raises(ValueError, match="invalid_backup_limits"):
        BackupSettings.from_config({"backup": {"enabled": True, "max_total_bytes": -5}})
    with pytest.raises(ValueError, match="invalid_backup_settings"):
        BackupSettings.from_config({"backup": {"enabled": True, "retention_auto_apply": "yes"}})
    # Reject Python bools coerced to int/float (P1 hardening from MA-20261214-100-AUDIT)
    with pytest.raises(ValueError, match="invalid_backup_limits"):
        BackupSettings.from_config({"backup": {"enabled": True, "minimum_free_bytes": False}})
    with pytest.raises(ValueError, match="invalid_backup_retention"):
        BackupSettings.from_config({"backup": {"enabled": True, "daily_generations": True}})
    with pytest.raises(ValueError, match="invalid_backup_retention"):
        BackupSettings.from_config({"backup": {"enabled": True, "daily_generations": 7.5}})


def test_select_retention_generations_always_pins_newest():
    records = [
        {"backup_id": "b_old", "completed_ts": "2026-11-01T06:00:00Z"},
        {"backup_id": "b_new", "completed_ts": "2026-12-14T06:00:00Z"},
    ]
    kept, to_delete = select_retention_generations(records, daily=0, weekly=0, monthly=0, pin_newest=True)
    assert kept == {"b_new"}
    assert to_delete == {"b_old"}


def test_inspect_backup_capacity_missing_and_invalid_root(tmp_path: Path):
    missing = inspect_backup_capacity(tmp_path / "does_not_exist")
    assert missing["capacity_state"] == "missing_root"
    assert missing["retention_mode"] == "dry_run_only"

    unmarked = tmp_path / "unmarked"
    unmarked.mkdir()
    inv = inspect_backup_capacity(unmarked)
    assert inv["capacity_state"] == "invalid_root"
    assert inv["reason_code"] == "missing_root_marker"


def test_inspect_backup_capacity_dry_run_and_budget_warning(tmp_path: Path):
    root = _make_marked_root(tmp_path)
    # 5 daily copies in the same week/month, policy daily=2, weekly=1, monthly=1 -> keeps 2, 3 reclaimable
    base = dt.datetime(2026, 12, 10, 6, 0, 0, tzinfo=dt.timezone.utc)
    for i in range(5):
        ts = (base + dt.timedelta(days=i)).isoformat().replace("+00:00", "Z")
        _make_verified_copy(root, f"2026121{i}T060000Z_aaaaaaaa", ts, payload_bytes=b"X" * 1024)

    fake_usage = mock.MagicMock(total=100 * 1024**3, free=50 * 1024**3)
    with mock.patch("app.backup.capacity.shutil.disk_usage", return_value=fake_usage):
        ok_rep = inspect_backup_capacity(root, daily=2, weekly=1, monthly=1, warn_free_bytes=5 * 1024**3)
        assert ok_rep["capacity_state"] == "ok"
        assert ok_rep["verified_count"] == 5
        assert ok_rep["kept_count"] == 2
        assert ok_rep["reclaimable_count"] == 3
        assert ok_rep["reclaimable_bytes"] > 0
        assert ok_rep["retention_mode"] == "dry_run_only"
        assert ok_rep["estimated_copies_remaining"] > 0

        budget_rep = inspect_backup_capacity(root, daily=2, weekly=1, monthly=1, max_total_bytes=2048)
        assert budget_rep["capacity_state"] == "warn_budget"
        assert budget_rep["reason_code"] == "exceeds_max_total_bytes"

    # Verify dry-run deleted nothing
    assert len(list((root / "verified").iterdir())) == 5


def test_inspect_backup_capacity_free_space_thresholds_and_corrupt_dirs(tmp_path: Path):
    root = _make_marked_root(tmp_path)
    _make_verified_copy(root, "20261214T060000Z_11111111", "2026-12-14T06:00:00Z", payload_bytes=b"A" * 2048)
    orphan = root / "verified" / "orphan_corrupt_dir"
    orphan.mkdir()
    (orphan / "manifest.json").write_text("{broken-json", encoding="utf-8")

    with mock.patch("app.backup.capacity.shutil.disk_usage", return_value=mock.MagicMock(total=100 * 1024**3, free=2 * 1024**3)):
        warn_rep = inspect_backup_capacity(root, minimum_free_bytes=1 * 1024**3, warn_free_bytes=5 * 1024**3)
        assert warn_rep["capacity_state"] == "warn_free_space"

    with mock.patch("app.backup.capacity.shutil.disk_usage", return_value=mock.MagicMock(total=100 * 1024**3, free=500 * 1024**2)):
        blk_rep = inspect_backup_capacity(root, minimum_free_bytes=1 * 1024**3, warn_free_bytes=5 * 1024**3)
        assert blk_rep["capacity_state"] == "blocked_space"

    with mock.patch("app.backup.capacity.shutil.disk_usage", return_value=mock.MagicMock(total=100 * 1024**3, free=50 * 1024**3)):
        unc_rep = inspect_backup_capacity(root, minimum_free_bytes=1 * 1024**3, warn_free_bytes=5 * 1024**3)
        assert unc_rep["capacity_state"] == "warn_unclassified"
        assert len(unc_rep["unclassified_dirs"]) == 1
        assert unc_rep["unclassified_dirs"][0]["name"] == "orphan_corrupt_dir"


def test_apply_retention_hardening_marker_lock_and_pin(tmp_path: Path):
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    src_db = src_dir / "miner_alerts.db"
    src_db.write_bytes(b"")

    # Without marker -> blocked_path
    unmarked = tmp_path / "unmarked_root"
    unmarked.mkdir()
    tool_bad = EventStoreBackup(str(src_db), str(unmarked), retention_policy=RetentionPolicy(daily=1, weekly=0, monthly=0))
    res_bad = tool_bad.apply_retention(dry_run=True)
    assert res_bad["status"] == "blocked_path"
    assert res_bad["reason_code"] == "missing_root_marker"

    # With marker + 3 copies -> dry_run keeps 1, lists 2 to_delete with byte counts
    root = _make_marked_root(tmp_path)
    _make_verified_copy(root, "20261212T060000Z_aaaaaaaa", "2026-12-12T06:00:00Z", payload_bytes=b"1" * 512)
    _make_verified_copy(root, "20261213T060000Z_bbbbbbbb", "2026-12-13T06:00:00Z", payload_bytes=b"2" * 512)
    _make_verified_copy(root, "20261214T060000Z_cccccccc", "2026-12-14T06:00:00Z", payload_bytes=b"3" * 512)
    (root / "verified" / "junk_dir").mkdir()

    tool = EventStoreBackup(str(src_db), str(root), retention_policy=RetentionPolicy(daily=1, weekly=0, monthly=0))
    dry = tool.apply_retention(dry_run=True)
    assert dry["status"] == "dry_run"
    assert dry["kept"] == ["20261214T060000Z_cccccccc"]
    assert len(dry["to_delete"]) == 2
    assert dry["kept_bytes"] > 0
    assert dry["reclaimable_bytes"] > 0
    assert any(item["name"] == "junk_dir" for item in dry["skipped_invalid"])

    # Active .backup.lock blocks apply_retention(dry_run=False)
    lock_file = root / LOCK_FILENAME
    lock_file.write_text("pid=99999\n", encoding="utf-8")
    locked = tool.apply_retention(dry_run=False)
    assert locked["status"] == "skipped_locked"
    assert len(list((root / "verified").iterdir())) == 4  # 3 copies + junk_dir untouched
    lock_file.unlink()

    # Manual apply deletes only the 2 expired valid copies, preserving newest + junk_dir untouched
    applied = tool.apply_retention(dry_run=False)
    assert applied["status"] == "applied"
    assert applied["kept"] == ["20261214T060000Z_cccccccc"]
    assert len(applied["deleted"]) == 2
    assert applied["reclaimed_bytes"] > 0
    assert (root / "verified" / "20261214T060000Z_cccccccc").is_dir()
    assert (root / "verified" / "junk_dir").is_dir()


def test_run_job_publishes_capacity_summary_and_never_auto_deletes(tmp_path: Path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    db_path = data_dir / "miner_alerts.db"
    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA user_version = 7;")
    conn.execute("CREATE TABLE telemetry_samples (id INTEGER PRIMARY KEY);")
    conn.commit()
    conn.close()

    root = _make_marked_root(tmp_path)
    staging = tmp_path / "staging"
    staging.mkdir()
    # Pre-seed 2 older backups so policy daily=1, weekly=0, monthly=0 marks them reclaimable
    _make_verified_copy(root, "20261101T060000Z_old00001", "2026-11-01T06:00:00Z", payload_bytes=b"O" * 1024)
    _make_verified_copy(root, "20261102T060000Z_old00002", "2026-11-02T06:00:00Z", payload_bytes=b"O" * 1024)

    cfg_path = tmp_path / "config.json"
    cfg_path.write_text(
        json.dumps(
            {
                "event_store_path": str(db_path),
                "backup": {
                    "enabled": True,
                    "root": str(root),
                    "staging_root": str(staging),
                    "minimum_free_bytes": 1024,
                    "warn_free_bytes": 1024,
                    "daily_generations": 1,
                    "weekly_generations": 0,
                    "monthly_generations": 0,
                    "retention_auto_apply": True,  # Even if True, Spec 100 job stays dry_run_only
                },
            }
        ),
        encoding="utf-8",
    )

    code, res = run_job(cfg_path)
    assert code == 0
    assert res["result"] == "verified"
    assert "capacity" in res
    assert res["capacity"]["retention_mode"] == "dry_run_only"
    assert res["capacity"]["verified_count"] == 3
    assert res["capacity"]["reclaimable_count"] == 2
    # Zero automatic deletions occurred
    assert len(list((root / "verified").iterdir())) == 3

    # inspect_backup surfaces O(1) capacity metadata from last_run.json
    health = inspect_backup(root)
    assert health["verified"] is True
    assert health["capacity"]["verified_count"] == 3
    assert health["capacity"]["reclaimable_count"] == 2


def test_daily_digest_displays_capacity_warning_only_on_pressure():
    base_metrics = {
        "fleet_uptime_pct": 99.9,
        "active_miners_count": 4,
        "total_miners_count": 4,
        "avg_hashrate_ths": 340.0,
        "avg_efficiency_j_th": 26.5,
        "shares_accepted_pct": 99.9,
        "shares_rejected_pct": 0.1,
        "incidents_24h": 0,
        "reboots_24h": 0,
        "restarts_detected_24h": 0,
        "current_health_verified": True,
        "backup_status": {
            "verified": True,
            "state": "verified",
            "size_mb": 587.0,
            "time_str": "03:00",
            "capacity": summarize_capacity_for_status(
                {
                    "capacity_state": "ok",
                    "reason_code": "ok",
                    "verified_count": 10,
                    "verified_gb": 5.5,
                    "reclaimable_count": 0,
                    "reclaimable_gb": 0.0,
                    "disk_free_gb": 95.0,
                }
            ),
        },
    }
    text_ok = format_daily_digest(base_metrics, date_str="14/12/2026")
    assert "Capacidad:" not in text_ok

    base_metrics["backup_status"]["capacity"]["capacity_state"] = "warn_budget"
    base_metrics["backup_status"]["capacity"]["verified_gb"] = 14.3
    base_metrics["backup_status"]["capacity"]["reclaimable_count"] = 12
    base_metrics["backup_status"]["capacity"]["reclaimable_gb"] = 5.4
    text_warn = format_daily_digest(base_metrics, date_str="14/12/2026")
    assert "Capacidad: 14.3 GB" in text_warn
    assert "12 liberables" in text_warn
    assert "dry-run" in text_warn

    # Malformed/None capacity fields must not crash digest rendering
    base_metrics["backup_status"]["capacity"] = {
        "capacity_state": "warn_budget",
        "verified_gb": None,
        "disk_free_gb": "bad",
        "reclaimable_count": None,
        "reclaimable_gb": None,
    }
    text_bad = format_daily_digest(base_metrics, date_str="14/12/2026")
    assert "Capacidad: 0.0 GB" in text_bad
