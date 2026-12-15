"""Daily Executive Digest generation and scheduling (Spec 034).

Aggregates 24-hour fleet telemetry from SQLite (uptime %, average TH/s,
J/TH efficiency, mining shares quality, operational incidents) and formats
a clean executive brief for scheduled morning dispatch and /digest on-demand.
"""

from __future__ import annotations

import datetime
import json
import sqlite3
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.telegram.fleet_cards import MOBILE_CARD_SEPARATOR
from app.telegram.help_center import visible_line_width, wrap_mobile_lines

ARGENTINA_TZ = datetime.timezone(datetime.timedelta(hours=-3))


def get_due_digest_slot(
    now_dt: datetime.datetime,
    target_time_str: str = "08:00",
    last_sent_date: Optional[str] = None,
) -> Optional[str]:
    """Return slot identifier (e.g. '2026-09-25@08:00') if a digest is due, else None."""
    today_str = now_dt.strftime("%Y-%m-%d")
    raw = (target_time_str or "08:00").strip()
    raw_slots = [s.strip() for s in raw.split(",") if s.strip()]
    if not raw_slots:
        raw_slots = ["08:00"]

    parsed_slots = []
    for s in raw_slots:
        try:
            parts = s.split(":")
            h = int(parts[0])
            m = int(parts[1]) if len(parts) > 1 else 0
            parsed_slots.append((h, m, f"{h:02d}:{m:02d}"))
        except Exception:
            continue
    parsed_slots.sort()

    last_sent = str(last_sent_date or "")

    for h, m, slot_str in reversed(parsed_slots):
        is_past = (now_dt.hour > h) or (now_dt.hour == h and now_dt.minute >= m)
        if is_past:
            slot_id = f"{today_str}@{slot_str}"
            if len(parsed_slots) == 1 and last_sent == today_str:
                return None
            if slot_id in last_sent:
                return None
            if last_sent == today_str and slot_str == parsed_slots[0][2]:
                return None
            return slot_id
    return None


def is_digest_due(
    now_dt: datetime.datetime,
    target_time_str: str = "08:00",
    last_sent_date: Optional[str] = None,
) -> bool:
    """Return True if local time is at or after target_time_str and not yet sent today."""
    return get_due_digest_slot(now_dt, target_time_str, last_sent_date) is not None


def inspect_latest_backup(
    backup_root: Optional[Path | str] = None, *, now_ts: Optional[float] = None,
    max_age_seconds: float = 108000, enabled: bool = True,
) -> Dict[str, Any]:
    """Inspect verified producer metadata without hashing inside the monitor."""
    from app.backup.health import inspect_backup
    return inspect_backup(backup_root or "backups", now_ts=now_ts,
                          max_age_seconds=max_age_seconds, enabled=enabled)


def fetch_daily_digest_metrics(
    db_path: Path | str,
    miners: List[Dict[str, Any]],
    now_ts: Optional[float] = None,
    backup_root: Optional[Path | str] = None,
    states: Optional[Dict[str, Any]] = None,
    backup_config: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Query SQLite database for 24h executive telemetry metrics."""
    curr_ts = now_ts if now_ts is not None else time.time()
    start_ts = curr_ts - 86400.0
    from app.backup.health import BackupSettings
    try:
        if backup_config is not None:
            settings = BackupSettings.from_config(backup_config)
            backup_health = inspect_latest_backup(settings.root, now_ts=curr_ts,
                max_age_seconds=settings.max_age_hours * 3600, enabled=settings.enabled)
        else:
            backup_health = inspect_latest_backup(backup_root, now_ts=curr_ts)
    except (ValueError, TypeError):
        backup_health = {"verified": False, "state": "failed", "reason": "invalid_config"}

    nominal_ths_total = sum(float(m.get("threshold_ths", 100.0)) for m in miners)
    total_miners_count = len(miners)

    res: Dict[str, Any] = {
        "window_start_ts": start_ts,
        "window_end_ts": curr_ts,
        "total_samples": 0,
        "fleet_uptime_pct": None,
        "active_miners_count": 0,
        "total_miners_count": total_miners_count,
        "avg_hashrate_ths": 0.0,
        "nominal_hashrate_ths": nominal_ths_total,
        "avg_efficiency_j_th": None,
        "shares_accepted_pct": 100.0,
        "shares_rejected_pct": 0.0,
        "hw_errors_delta": 0,
        "incidents_24h": 0,
        "reboots_24h": 0,
        "restarts_detected_24h": 0,
        "backup_status": backup_health,
        "snoozed_miners": [],
        "operator_actions": [],
        "planned_actions": [],
        "data_status": "unavailable",
        "current_health_verified": False,
        "shares_verified": False,
    }

    # Identify currently snoozed miners
    if states:
        from app.telegram.snooze import is_miner_snoozed
        res["current_health_verified"] = len(states) >= len(miners)
        for m in miners:
            key = f"{m['name']}|{m['host']}:{m.get('port', 4028)}"
            st = states.get(key)
            if st is None or getattr(st, "state", None) not in {"OK", "LOW", "HASHBOARD", "OFFLINE"}:
                res["current_health_verified"] = False
            if is_miner_snoozed(st, curr_ts):
                disp_n = m["name"].replace("S19JPRO-", "").replace("s19jpro-", "")
                res["snoozed_miners"].append(disp_n)
            elif st is not None:
                status = getattr(st, "state", None)
                if status in {"LOW", "HASHBOARD", "OFFLINE"}:
                    res["operator_actions"].append(
                        f"{m['name']}: {status} actual. Revisar /why y logs VNish; verificar alimentación/conexiones si persiste."
                    )
                temperature = getattr(st, "last_max_chip_temp", None)
                if temperature is not None and temperature >= 84.5:
                    res["operator_actions"].append(
                        f"{m['name']}: {temperature:.1f}°C. Revisar ventiladores y flujo de aire; no forzar potencia."
                    )

    db_p = Path(db_path).expanduser()
    if not db_p.is_absolute() and not db_p.exists():
        repo_root = Path(__file__).resolve().parent.parent.parent
        if (repo_root / db_p).exists():
            db_p = repo_root / db_p
    if not db_p.exists():
        return res

    from app.core.event_store import open_readonly_connection, execute_readonly_with_retry
    # mode=ro timeout=2.0 via open_readonly_connection
    conn = open_readonly_connection(db_p)
    if conn is None:
        return res

    try:
        cursor = conn.cursor()

        # 1. Total samples & Uptime
        execute_readonly_with_retry(
            cursor,
            """
            SELECT count(id),
                   count(CASE WHEN state = 'OK' OR (responded = 1 AND rate_ths >= threshold_ths) THEN 1 END)
            FROM telemetry_samples
            WHERE observed_ts >= ? AND observed_ts <= ?
            """,
            (start_ts, curr_ts),
        )
        row = cursor.fetchone()
        if row and row[0] > 0:
            res["total_samples"] = row[0]
            ok_samples = row[1]
            res["fleet_uptime_pct"] = (ok_samples / row[0]) * 100.0
            res["data_status"] = "available"

        # 2. Average hashrate per miner in 24h
        execute_readonly_with_retry(
            cursor,
            """
            SELECT miner_name, avg(rate_ths)
            FROM telemetry_samples
            WHERE observed_ts >= ? AND observed_ts <= ? AND rate_ths IS NOT NULL
            GROUP BY miner_name
            """,
            (start_ts, curr_ts),
        )
        miner_avgs = cursor.fetchall()
        if miner_avgs:
            res["avg_hashrate_ths"] = sum(row[1] for row in miner_avgs)
            res["active_miners_count"] = len(miner_avgs)

        # 3. Energy efficiency (J/TH = Watts / TH/s)
        execute_readonly_with_retry(
            cursor,
            """
            SELECT avg(chain_power_w_total / rate_ths)
            FROM telemetry_samples
            WHERE observed_ts >= ? AND observed_ts <= ?
              AND rate_ths > 5.0
              AND chain_power_w_total > 500.0
            """,
            (start_ts, curr_ts),
        )
        eff_row = cursor.fetchone()
        if eff_row and eff_row[0] is not None:
            res["avg_efficiency_j_th"] = float(eff_row[0])

        # 4. Shares delta in 24h
        execute_readonly_with_retry(
            cursor,
            """
            SELECT miner_name,
                   max(accepted_shares_total) - min(accepted_shares_total),
                   max(rejected_shares_total) - min(rejected_shares_total),
                   max(hw_errors_total) - min(hw_errors_total)
            FROM telemetry_samples
            WHERE observed_ts >= ? AND observed_ts <= ?
              AND accepted_shares_total IS NOT NULL
            GROUP BY miner_name
            """,
            (start_ts, curr_ts),
        )
        shares_rows = cursor.fetchall()
        total_acc = sum(max(0, r[1] or 0) for r in shares_rows)
        total_rej = sum(max(0, r[2] or 0) for r in shares_rows)
        total_hw = sum(max(0, r[3] or 0) for r in shares_rows)
        res["hw_errors_delta"] = total_hw

        if (total_acc + total_rej) > 0:
            res["shares_verified"] = True
            res["shares_accepted_pct"] = (total_acc / (total_acc + total_rej)) * 100.0
            res["shares_rejected_pct"] = (total_rej / (total_acc + total_rej)) * 100.0

        # 5. Operational incidents in 24h (warning/critical events)
        execute_readonly_with_retry(
            cursor,
            """
            SELECT count(id)
            FROM operational_events
            WHERE occurred_ts >= ? AND occurred_ts <= ?
              AND severity IN ('warning', 'critical')
            """,
            (start_ts, curr_ts),
        )
        inc_row = cursor.fetchone()
        if inc_row:
            res["incidents_24h"] = inc_row[0]

        # Observed process restarts are distinct from reboot commands.
        execute_readonly_with_retry(
            cursor,
            "SELECT count(id) FROM operational_events "
            "WHERE occurred_ts >= ? AND occurred_ts <= ? "
            "AND event_type = 'restart_detected'",
            (start_ts, curr_ts),
        )
        res["restarts_detected_24h"] = cursor.fetchone()[0]
        execute_readonly_with_retry(
            cursor,
            "SELECT miner_name, count(*) FROM operational_events "
            "WHERE occurred_ts >= ? AND occurred_ts <= ? AND event_type = 'restart_detected' "
            "AND (classification IS NULL OR classification NOT LIKE 'expected%') "
            "GROUP BY miner_name HAVING count(*) >= 3 ORDER BY count(*) DESC LIMIT 8",
            (start_ts, curr_ts),
        )
        for miner_name, count in cursor.fetchall():
            res["planned_actions"].append(
                f"{miner_name or 'Equipo sin identificar'}: {count} reinicios en24h. Revisar logs VNish, PSU y conexiones; causa física sin confirmar."
            )

        # 6. Reboots executed in 24h
        execute_readonly_with_retry(
            cursor,
            """
            SELECT count(id)
            FROM operational_events
            WHERE occurred_ts >= ? AND occurred_ts <= ?
              AND event_type IN ('reboot_action', 'reboot_execute',
                                 'auto_reboot_success', 'manual_reboot_success')
            """,
            (start_ts, curr_ts),
        )
        rb_row = cursor.fetchone()
        reboots = rb_row[0] if rb_row else 0

        # Also check reboot_decisions if available
        execute_readonly_with_retry(
            cursor,
            """
            SELECT count(id)
            FROM reboot_decisions
            WHERE evaluated_ts >= ? AND evaluated_ts <= ?
              AND result = 'executed'
            """,
            (start_ts, curr_ts),
        )
        dec_row = cursor.fetchone()
        if dec_row:
            reboots = max(reboots, dec_row[0])
        res["reboots_24h"] = reboots

        # 7. Persistent degraded hardware / sensor anomalies in 24h
        res["degraded_sensors"] = []
        try:
            execute_readonly_with_retry(
                cursor,
                """
                SELECT miner_key, chain_id, sensors_json, count(id)
                FROM chain_telemetry_samples
                WHERE observed_ts >= ? AND observed_ts <= ?
                  AND sensors_error_count > 0
                GROUP BY miner_key, chain_id
                HAVING count(id) >= 3
                """,
                (start_ts, curr_ts),
            )
            degraded_rows = cursor.fetchall()
            for r in degraded_rows:
                m_key, c_id, s_raw, _ = r
                disp_m = str(m_key).replace("S19JPRO-", "").replace("s19jpro-", "")
                err_locs = []
                if s_raw:
                    try:
                        s_data = json.loads(s_raw)
                        err_locs = [
                            str(s.get("loc"))
                            for s in s_data
                            if isinstance(s, dict)
                            and str(s.get("state")).lower() in ("error", "err", "fault")
                            and s.get("loc") is not None
                        ]
                    except Exception:
                        pass
                loc_str = f"loc {','.join(err_locs)}" if err_locs else "I2C"
                res["degraded_sensors"].append(f"M{disp_m} C{c_id} ({loc_str})")
        except Exception:
            pass

    except Exception:
        res["data_status"] = "partial" if res["total_samples"] else "unavailable"
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass

    return res


def format_daily_digest(metrics: Dict[str, Any], date_str: Optional[str] = None) -> str:
    """Format the aggregated metrics into a Telegram executive brief (mobile <= 32 cols)."""
    if not date_str:
        dt = datetime.datetime.now(ARGENTINA_TZ)
        date_str = dt.strftime("%d/%m/%Y")

    uptime_pct = metrics.get("fleet_uptime_pct")
    active_m = metrics.get("active_miners_count", 0)
    total_m = metrics.get("total_miners_count", 0)

    avg_ths = metrics.get("avg_hashrate_ths", 0.0)

    eff = metrics.get("avg_efficiency_j_th")
    if eff is not None and eff > 0:
        eff_str = f"{eff:.1f} J/TH"
    else:
        eff_str = "N/D (sin watts)"

    acc_pct = metrics.get("shares_accepted_pct", 100.0)
    rej_pct = metrics.get("shares_rejected_pct", 0.0)

    incidents = metrics.get("incidents_24h", 0)
    reboots = metrics.get("reboots_24h", 0)
    restarts = metrics.get("restarts_detected_24h", 0)

    backup = metrics.get("backup_status", {})
    backup_cap = backup.get("capacity") if isinstance(backup.get("capacity"), dict) else None
    cap_state = str(backup_cap.get("capacity_state", "ok")) if backup_cap else "ok"
    if backup.get("verified"):
        b_time = backup.get("time_str", "03:00")
        b_size = backup.get("size_mb", 0.0)
        backup_lines = [
            "• Backup SQLite: ✅ OK",
            f"  ({b_size:.1f} MB a las {b_time})",
        ]
    else:
        labels = {
            "disabled": "Deshabilitado", "missing": "Sin copias verificadas",
            "stale": "Copia vencida", "failed": "Falló la verificación o tarea",
            "running": "Respaldo en curso",
        }
        label = labels.get(backup.get("state"), "Sin backups recientes")
        backup_lines = ["• Backup SQLite:", f"  ⚠️ {label}"]
    if backup_cap and cap_state in {"blocked_space", "warn_free_space", "warn_budget", "warn_unclassified"}:
        try:
            free_gb = float(backup_cap.get("disk_free_gb") or 0.0)
            used_gb = float(backup_cap.get("verified_gb") or 0.0)
            recl_cnt = int(backup_cap.get("reclaimable_count") or 0)
            recl_gb = float(backup_cap.get("reclaimable_gb") or 0.0)
        except (TypeError, ValueError):
            free_gb, used_gb, recl_cnt, recl_gb = 0.0, 0.0, 0, 0.0
        backup_lines.extend(wrap_mobile_lines(f"⚠️ Capacidad: {used_gb:.1f} GB ({free_gb:.1f} GB libres)", width=28, indent="  "))
        if recl_cnt > 0:
            backup_lines.extend(wrap_mobile_lines(f"{recl_cnt} liberables ({recl_gb:.1f} GB, dry-run)", width=28, indent="  "))

    snoozed = metrics.get("snoozed_miners", [])
    degraded = metrics.get("degraded_sensors", [])

    header = f"☀️ *Reporte Diario* ({date_str})"
    if visible_line_width(header) > 32:
        header = f"☀️ *Reporte Diario*\n  ({date_str})"

    uptime_text = f"{uptime_pct:.1f}%" if uptime_pct is not None else "N/D (sin muestras)"
    lines = [
        header,
        MOBILE_CARD_SEPARATOR,
        "Últimas24h · hora argentina",
    ]
    actions = metrics.get("operator_actions", [])
    planned = metrics.get("planned_actions", [])
    lines.append("🔴 Requiere tu revisión:" if actions else "✅ Sin fallas actuales registradas" if metrics.get("current_health_verified") else "⚠️ Salud actual no verificada")
    for item in actions[:8]:
        lines.extend(wrap_mobile_lines(str(item), width=30, indent="  "))
    if planned:
        lines.append("🛠 Revisión programable:")
        for item in planned[:8]:
            lines.extend(wrap_mobile_lines(str(item), width=30, indent="  "))
    if not backup.get("verified") and backup.get("state") != "disabled":
        lines.extend(wrap_mobile_lines("Revisar el respaldo: no hay una copia reciente verificada.", width=30, indent="  "))
    lines.extend([
        MOBILE_CARD_SEPARATOR,
        f"• Uptime Flota: {uptime_text}",
        "  (sobre muestras disponibles)",
        f"• Hash: {avg_ths:.1f} TH/s",
        f"  ({active_m}/{total_m} con muestras)",
        f"• Eficiencia: {eff_str}",
        f"• Shares: {acc_pct:.2f}% OK" if metrics.get("shares_verified", True) else "• Shares: N/D (sin variación)",
        f"  ({rej_pct:.2f}% rechazos)" if metrics.get("shares_verified", True) else "  No se presume aceptación100%",
        f"• Eventos 24h: {incidents} registros",
        f"• Reinicios detectados: {restarts}",
        f"• Reboots ejecutados: {reboots}",
    ])
    if metrics.get("data_status") in {"unavailable", "partial"}:
        lines.append("⚠️ Historial incompleto / sin datos")
    attention = metrics.get("attention_summary", {})
    if attention:
        lines.append(f"• Recuperaciones: {attention.get('resolved', 0)}")
        counts = attention.get("consolidated", {})
        lines.append(f"• Ajustes de potencia: {counts.get('POWER_CHANGE', 0)}")
        lines.append(f"• Enfriamiento preventivo: {counts.get('COOLING_WARNING', 0)}")
    lines.extend(wrap_mobile_lines("Cambios normales de potencia y recuperaciones: consolidados. Protecciones y recuperación automática continúan activas.", width=30))
    lines.extend(backup_lines)

    if degraded:
        lines.append("• Hardware / Sensores:")
        for item in degraded:
            for s_line in wrap_mobile_lines(f"⚠️ {item}", width=28, indent="  "):
                lines.append(s_line)

    if snoozed:
        lines.append(f"• Mantenimiento: 🔕 {len(snoozed)}")
        names_str = ", ".join(snoozed)
        for s_line in wrap_mobile_lines(f"({names_str})", width=28, indent="  "):
            lines.append(s_line)

    lines.append(MOBILE_CARD_SEPARATOR)
    return "\n".join(lines)
