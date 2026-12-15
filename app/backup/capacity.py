"""Read-only backup capacity, disk headroom, and dry-run retention evaluator (Spec 100)."""

from __future__ import annotations

import datetime as dt
import os
import re
import shutil
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

from app.backup.health import BackupSettings, absolute_path, read_small_json

ROOT_MARKER_FILENAME = ".miner-alerts-backup-root-v1"
DEFAULT_MAX_SCAN_ENTRIES = 512
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_GIB = float(1024 ** 3)


def _parse_utc_timestamp(ts_str: str) -> dt.datetime:
    # ISO timestamp de manifest -> normaliza a datetime UTC -> orden determinista de generaciones
    clean = str(ts_str).replace("Z", "+00:00")
    parsed = dt.datetime.fromisoformat(clean)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc)


def select_retention_generations(
    records: Sequence[Mapping[str, Any]],
    *,
    daily: int = 14,
    weekly: int = 8,
    monthly: int = 12,
    pin_newest: bool = True,
) -> Tuple[Set[str], Set[str]]:
    # Registros verificados -> aplica unión UTC daily/weekly/monthly con pin del más reciente -> (kept, to_delete)
    if not records:
        return set(), set()

    def _sort_key(rec: Mapping[str, Any]) -> Tuple[dt.datetime, str]:
        return _parse_utc_timestamp(str(rec.get("completed_ts", "1970-01-01T00:00:00Z"))), str(rec["backup_id"])

    sorted_records = sorted(records, key=_sort_key, reverse=True)
    daily_buckets: Dict[str, str] = {}
    weekly_buckets: Dict[str, str] = {}
    monthly_buckets: Dict[str, str] = {}

    for rec in sorted_records:
        bid = str(rec["backup_id"])
        stamp = _parse_utc_timestamp(str(rec.get("completed_ts", "1970-01-01T00:00:00Z")))
        day_key = stamp.strftime("%Y-%m-%d")
        iso_year, iso_week, _ = stamp.isocalendar()
        week_key = f"{iso_year}-W{iso_week:02d}"
        month_key = stamp.strftime("%Y-%m")

        if day_key not in daily_buckets and len(daily_buckets) < max(0, int(daily)):
            daily_buckets[day_key] = bid
        if week_key not in weekly_buckets and len(weekly_buckets) < max(0, int(weekly)):
            weekly_buckets[week_key] = bid
        if month_key not in monthly_buckets and len(monthly_buckets) < max(0, int(monthly)):
            monthly_buckets[month_key] = bid

    kept_ids = set(daily_buckets.values()) | set(weekly_buckets.values()) | set(monthly_buckets.values())
    if pin_newest and sorted_records:
        kept_ids.add(str(sorted_records[0]["backup_id"]))
    all_ids = {str(r["backup_id"]) for r in sorted_records}
    return kept_ids, all_ids - kept_ids


def _folder_size_bounded(folder: Path, *, max_files: int = 64) -> int:
    # Directorio local acotado -> suma st_size sin seguir symlinks -> bytes totales aproximados
    total = 0
    seen = 0
    try:
        for entry in folder.iterdir():
            if seen >= max_files:
                break
            seen += 1
            if entry.is_symlink():
                continue
            try:
                if entry.is_file():
                    total += entry.stat().st_size
                elif entry.is_dir():
                    for sub in entry.iterdir():
                        if seen >= max_files:
                            break
                        seen += 1
                        if not sub.is_symlink() and sub.is_file():
                            total += sub.stat().st_size
            except OSError:
                continue
    except OSError:
        return total
    return total


def scan_verified_backups(
    backup_root: Path,
    *,
    max_entries: int = DEFAULT_MAX_SCAN_ENTRIES,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, str]], bool]:
    # Directorio verified/ -> valida contención, manifest v1 y tamaño real -> (válidos, inválidos, truncado)
    verified_root = backup_root / "verified"
    if verified_root.is_symlink():
        return [], [{"name": "verified", "reason": "symlink_rejected"}], False
    if not verified_root.exists():
        return [], [], False

    resolved_verified = verified_root.resolve()
    valid_records: List[Dict[str, Any]] = []
    invalid_entries: List[Dict[str, str]] = []
    truncated = False

    entries = sorted(verified_root.iterdir(), key=lambda p: p.name, reverse=True)
    for idx, entry in enumerate(entries):
        if idx >= max_entries:
            truncated = True
            break
        if entry.is_symlink():
            invalid_entries.append({"name": entry.name, "reason": "symlink_rejected"})
            continue
        if not entry.is_dir():
            invalid_entries.append({"name": entry.name, "reason": "not_directory"})
            continue
        try:
            if entry.resolve().parent != resolved_verified:
                invalid_entries.append({"name": entry.name, "reason": "path_escape"})
                continue
            manifest_path = entry / "manifest.json"
            db_path = entry / "miner_alerts.db"
            if manifest_path.is_symlink() or db_path.is_symlink():
                invalid_entries.append({"name": entry.name, "reason": "symlink_rejected"})
                continue
            manifest = read_small_json(manifest_path)
            db_stat = db_path.stat()
            completed = _parse_utc_timestamp(str(manifest["completed_ts"]))
            db_file_name = manifest.get("database_file", "miner_alerts.db")
            declared_size = manifest.get("size_bytes")
            size_mismatch = declared_size is not None and int(declared_size) != db_stat.st_size
            if (
                manifest.get("manifest_version") != 1
                or manifest.get("integrity_result") != "ok"
                or manifest.get("backup_id") != entry.name
                or db_file_name != "miner_alerts.db"
                or not _SHA256_RE.fullmatch(str(manifest.get("sha256", "")))
                or size_mismatch
                or db_stat.st_size <= 0
            ):
                invalid_entries.append({"name": entry.name, "reason": "invalid_manifest"})
                continue
            manifest_size = manifest_path.stat().st_size
            valid_records.append(
                {
                    "backup_id": entry.name,
                    "completed_ts": completed.isoformat().replace("+00:00", "Z"),
                    "completed_epoch": completed.timestamp(),
                    "size_bytes": db_stat.st_size,
                    "total_dir_bytes": db_stat.st_size + manifest_size,
                    "schema_version": manifest.get("source_schema_version"),
                }
            )
        except FileNotFoundError:
            invalid_entries.append({"name": entry.name, "reason": "incomplete_backup"})
        except (OSError, ValueError, KeyError, TypeError):
            invalid_entries.append({"name": entry.name, "reason": "invalid_manifest"})

    return valid_records, invalid_entries, truncated


def inspect_backup_capacity(
    root: str | Path,
    settings: Optional[BackupSettings] = None,
    *,
    now_ts: Optional[float] = None,
    daily: Optional[int] = None,
    weekly: Optional[int] = None,
    monthly: Optional[int] = None,
    minimum_free_bytes: Optional[int] = None,
    warn_free_bytes: Optional[int] = None,
    max_total_bytes: Optional[int] = None,
    max_entries: int = DEFAULT_MAX_SCAN_ENTRIES,
) -> Dict[str, Any]:
    # Raíz y política -> evalúa espacio y retención dry-run -> informe sin mutaciones
    backup_root = absolute_path(root)
    evaluated_ts = time.time() if now_ts is None else float(now_ts)

    eff_daily = daily if daily is not None else (settings.daily_generations if settings else 14)
    eff_weekly = weekly if weekly is not None else (settings.weekly_generations if settings else 8)
    eff_monthly = monthly if monthly is not None else (settings.monthly_generations if settings else 12)
    eff_min_free = minimum_free_bytes if minimum_free_bytes is not None else (settings.minimum_free_bytes if settings else 1073741824)
    eff_warn_free = warn_free_bytes if warn_free_bytes is not None else (settings.warn_free_bytes if settings else 5368709120)
    eff_max_total = max_total_bytes if max_total_bytes is not None else (settings.max_total_bytes if settings else 0)

    policy = {"daily": int(eff_daily), "weekly": int(eff_weekly), "monthly": int(eff_monthly)}

    if not backup_root.exists():
        return {
            "capacity_state": "missing_root",
            "reason_code": "backup_root_missing",
            "retention_mode": "dry_run_only",
            "root": str(backup_root),
            "evaluated_ts": evaluated_ts,
            "policy": policy,
            "verified_count": 0,
            "verified_bytes": 0,
            "temporary_bytes": 0,
            "unclassified_dirs": [],
            "kept_ids": [],
            "reclaimable_ids": [],
            "kept_bytes": 0,
            "reclaimable_bytes": 0,
        }

    if not (backup_root / ROOT_MARKER_FILENAME).is_file():
        return {
            "capacity_state": "invalid_root",
            "reason_code": "missing_root_marker",
            "retention_mode": "dry_run_only",
            "root": str(backup_root),
            "evaluated_ts": evaluated_ts,
            "policy": policy,
            "verified_count": 0,
            "verified_bytes": 0,
            "temporary_bytes": 0,
            "unclassified_dirs": [],
            "kept_ids": [],
            "reclaimable_ids": [],
            "kept_bytes": 0,
            "reclaimable_bytes": 0,
        }

    valid_records, invalid_entries, truncated = scan_verified_backups(backup_root, max_entries=max_entries)
    kept_ids, reclaimable_ids = select_retention_generations(
        valid_records,
        daily=eff_daily,
        weekly=eff_weekly,
        monthly=eff_monthly,
        pin_newest=True,
    )

    by_id = {rec["backup_id"]: rec for rec in valid_records}
    verified_bytes = sum(int(rec["total_dir_bytes"]) for rec in valid_records)
    kept_bytes = sum(int(by_id[bid]["total_dir_bytes"]) for bid in kept_ids if bid in by_id)
    reclaimable_bytes = sum(int(by_id[bid]["total_dir_bytes"]) for bid in reclaimable_ids if bid in by_id)

    temp_root = backup_root / "temporary"
    temporary_bytes = _folder_size_bounded(temp_root, max_files=max_entries) if temp_root.is_dir() and not temp_root.is_symlink() else 0

    try:
        usage = shutil.disk_usage(str(backup_root))
        disk_total_bytes = int(usage.total)
        disk_free_bytes = int(usage.free)
    except OSError:
        disk_total_bytes = 0
        disk_free_bytes = 0

    latest_rec = max(valid_records, key=lambda r: (r["completed_epoch"], r["backup_id"])) if valid_records else None
    latest_size = int(latest_rec["total_dir_bytes"]) if latest_rec else 0
    avg_size = int(verified_bytes / len(valid_records)) if valid_records else 0
    est_unit_size = max(latest_size, avg_size)

    usable_free = max(0, disk_free_bytes - int(eff_min_free))
    estimated_copies_remaining = int(usable_free // est_unit_size) if est_unit_size > 0 else None

    effective_warn_free = max(int(eff_min_free), int(eff_warn_free))
    if disk_free_bytes < int(eff_min_free):
        capacity_state = "blocked_space"
        reason_code = "below_minimum_free_bytes"
    elif disk_free_bytes < effective_warn_free:
        capacity_state = "warn_free_space"
        reason_code = "below_warn_free_bytes"
    elif int(eff_max_total) > 0 and verified_bytes > int(eff_max_total):
        capacity_state = "warn_budget"
        reason_code = "exceeds_max_total_bytes"
    elif invalid_entries:
        capacity_state = "warn_unclassified"
        reason_code = "unclassified_verified_entries"
    else:
        capacity_state = "ok"
        reason_code = "ok"

    return {
        "capacity_state": capacity_state,
        "reason_code": reason_code,
        "retention_mode": "dry_run_only",
        "root": str(backup_root),
        "evaluated_ts": evaluated_ts,
        "scan_truncated": truncated,
        "policy": policy,
        "thresholds": {
            "minimum_free_bytes": int(eff_min_free),
            "warn_free_bytes": int(eff_warn_free),
            "max_total_bytes": int(eff_max_total),
        },
        "verified_count": len(valid_records),
        "verified_bytes": verified_bytes,
        "verified_gb": round(verified_bytes / _GIB, 2),
        "temporary_bytes": temporary_bytes,
        "latest_backup_id": latest_rec["backup_id"] if latest_rec else None,
        "latest_size_bytes": latest_size,
        "disk_total_bytes": disk_total_bytes,
        "disk_free_bytes": disk_free_bytes,
        "disk_free_gb": round(disk_free_bytes / _GIB, 2),
        "estimated_copies_remaining": estimated_copies_remaining,
        "kept_count": len(kept_ids),
        "reclaimable_count": len(reclaimable_ids),
        "kept_bytes": kept_bytes,
        "kept_gb": round(kept_bytes / _GIB, 2),
        "reclaimable_bytes": reclaimable_bytes,
        "reclaimable_gb": round(reclaimable_bytes / _GIB, 2),
        "kept_ids": sorted(kept_ids),
        "reclaimable_ids": sorted(reclaimable_ids),
        "unclassified_dirs": invalid_entries,
    }


def summarize_capacity_for_status(report: Mapping[str, Any]) -> Dict[str, Any]:
    # Reporte completo de capacidad -> proyecta resumen compacto para last_run.json -> lectura O(1) en digest
    return {
        "capacity_state": str(report.get("capacity_state", "unknown")),
        "reason_code": str(report.get("reason_code", "unknown")),
        "retention_mode": str(report.get("retention_mode", "dry_run_only")),
        "verified_count": int(report.get("verified_count", 0)),
        "verified_gb": float(report.get("verified_gb", 0.0)),
        "reclaimable_count": int(report.get("reclaimable_count", 0)),
        "reclaimable_gb": float(report.get("reclaimable_gb", 0.0)),
        "disk_free_gb": float(report.get("disk_free_gb", 0.0)),
        "estimated_copies_remaining": report.get("estimated_copies_remaining"),
        "unclassified_count": len(report.get("unclassified_dirs") or ()),
    }
