"""
chain_collector.py — ASIC Hashboard Chain Telemetry & Predictive Failure Collector (Spec 054, 069, 080, 089).

Decoupled hardware inspection routine extracted from miner_monitor.py.
Collects /api/v1/chains in background, records to SQLite EventStore,
evaluates chain health streaks and predictive failure risks, and dispatches
Telegram diagnostic alerts with dynamic resolution.
"""
from __future__ import annotations

import logging
import threading
import time
from typing import TYPE_CHECKING, Any, Callable, Dict, List, Optional, Set, Tuple

if TYPE_CHECKING:
    from app.core.event_store import EventStore

_logger = logging.getLogger("miner_alerts.hardware.chain_collector")

# In-memory tracking states (protegidos con _SELF_HEAL_LOCK fuera de I/O de red/Hashcore)
_CHAIN_HEALTH_STREAKS: Dict[str, Dict[str, Any]] = {}
_SETTINGS_HEALTH_TIMESTAMPS: Dict[str, float] = {}
_SETTINGS_CORRUPTION_ALERTS: Dict[str, float] = {}
_SETTINGS_CORRUPTION_STREAKS: Dict[str, int] = {}
_SETTINGS_CORRUPTION_REPAIR_HISTORY: Dict[str, List[float]] = {}
_SETTINGS_CORRUPTION_PENDING_VERIFY: Dict[str, float] = {}
_LAST_FLEET_CORRUPTION_REPAIR_TS: float = 0.0
_SELF_HEAL_LOCK = threading.Lock()
_COLLECTOR_PROCESS_START_TS: float = time.time()

_CORRUPTION_SELF_HEAL_CODES = frozenset({"duplicate_field_error", "config_parse_failure"})


def _lookup_miner_maintenance_snapshot(
    states: Optional[Dict[str, Any]],
    state_lock: Optional[threading.Lock],
    m_name: str,
    now_ts: float,
) -> bool:
    # Mapa states (clave 'name|host:port' o 'name') -> snapshot seguro bajo state_lock -> en mantenimiento/snooze
    if not states:
        return False

    def _scan() -> bool:
        prefix = f"{m_name}|"
        for k, st_obj in states.items():
            if k == m_name or str(k).startswith(prefix):
                if getattr(st_obj, "is_shutdown_maintenance", False):
                    return True
                if (getattr(st_obj, "snooze_until_ts", 0.0) or 0.0) > now_ts:
                    return True
        return False

    if state_lock is not None:
        with state_lock:
            return _scan()
    return _scan()


def _resolve_live_intervention_gov():
    # Estado de gobernanza -> lee singleton real get_intervention_gov() -> respeta Vnish Libre y reboots_enabled
    from app.governance.intervention_policy import InterventionGovernance

    try:
        from app.governance._orchestrator_state import get_intervention_gov
        gov = get_intervention_gov()
        if isinstance(gov, InterventionGovernance):
            return gov
    except Exception:
        pass
    try:
        import app.miner_monitor as _mm
        gov = getattr(_mm, "_GLOBAL_INTERVENTION_GOV", None)
        if isinstance(gov, InterventionGovernance):
            return gov
    except Exception:
        pass
    return InterventionGovernance()


def evaluate_firmware_corruption_self_heal(
    *,
    issue_code: Optional[str],
    streak: int,
    now_ts: float,
    config: Optional[dict],
    qa_mode: bool,
    qa_allow_actions: bool,
    gov_allowed: bool,
    gov_reason: str,
    process_uptime_s: float,
    in_maintenance: bool,
    recent_miner_repairs_24h: List[float],
    last_fleet_repair_ts: float,
) -> Tuple[bool, str]:
    # Diagnóstico de corrupción VNish -> evalúa gates de seguridad y presupuestos -> (ejecutar_reboot, motivo)
    cfg = config or {}
    if issue_code not in _CORRUPTION_SELF_HEAL_CODES:
        return False, "non_parse_corruption"
    if not bool(cfg.get("firmware_corruption_auto_reboot_enabled", True)):
        return False, "auto_reboot_disabled"

    confirm_checks = max(1, int(cfg.get("firmware_corruption_confirm_checks", 2)))
    if streak < confirm_checks:
        return False, f"awaiting_confirmation_{streak}_of_{confirm_checks}"

    startup_guard_s = max(0.0, float(cfg.get("startup_guard_seconds", 600.0)))
    if process_uptime_s < startup_guard_s:
        return False, "startup_guard_active"

    if qa_mode and not qa_allow_actions:
        return False, "blocked_qa"

    if not gov_allowed:
        return False, f"blocked_governance:{gov_reason}"

    if in_maintenance:
        return False, "blocked_maintenance"

    fleet_stagger_s = max(60.0, float(cfg.get("firmware_corruption_fleet_stagger_seconds", 600.0)))
    if last_fleet_repair_ts > 0.0 and (now_ts - last_fleet_repair_ts) < fleet_stagger_s:
        return False, "blocked_fleet_stagger"

    cooldown_s = max(600.0, float(cfg.get("firmware_corruption_reboot_cooldown_seconds", 7200.0)))
    if recent_miner_repairs_24h:
        last_miner_ts = max(recent_miner_repairs_24h)
        if (now_ts - last_miner_ts) < cooldown_s:
            return False, "blocked_cooldown"

    max_24h = max(1, int(cfg.get("firmware_corruption_max_reboots_24h", 2)))
    if len(recent_miner_repairs_24h) >= max_24h:
        return False, "blocked_24h_budget"

    return True, "self_heal_approved"


def _log(msg: str) -> None:
    """Dynamic logger delegating to miner_monitor.log if present."""
    try:
        import app.miner_monitor as mm
        log_fn = getattr(mm, "log", None)
        if log_fn:
            log_fn(msg)
            return
    except Exception:
        pass
    _logger.info(msg)


def _send_telegram(
    bot_token: str,
    chat_id: str,
    text: str,
    tag: str = "",
    rate_limit_key: str = "",
    **kwargs: Any,
) -> Any:
    """Dynamic telegram sender delegating to miner_monitor.send_telegram if present."""
    try:
        import app.miner_monitor as mm
        send_fn = getattr(mm, "send_telegram", None)
        if send_fn:
            return send_fn(bot_token, chat_id, text, tag, rate_limit_key, **kwargs)
    except Exception:
        pass
    return None


def _async_collect_chain_telemetry(
    miners_list: list,
    event_store_inst: Optional[Any],
    token: Optional[str] = None,
    miner_name_filter: Optional[str] = None,
    config: Optional[dict] = None,
    bot_token: Optional[str] = None,
    chat_id: Optional[str] = None,
    qa_mode: bool = False,
    qa_notify: bool = False,
    states: Optional[Dict[str, Any]] = None,
    state_lock: Optional[threading.Lock] = None,
) -> None:
    """Collect /api/v1/chains in background, record to EventStore, and evaluate predictive health (Spec 054)."""
    if event_store_inst is None or not event_store_inst.available:
        return
    try:
        from app.vnish.chain_collector import fetch_miner_chains
        from app.governance.chain_health import (
            assess_miner_chains,
            evaluate_chain_health_streak,
        )

        for m in miners_list:
            m_name = str(m.get("name", ""))
            if miner_name_filter and m_name != miner_name_filter:
                continue
            m_host = str(m.get("host", ""))
            if not m_host:
                continue
            ok, chains, err = fetch_miner_chains(m_host, token=token, timeout=2.5)
            if ok and chains:
                inserted = event_store_inst.record_chain_samples(m_name, chains)
                _log(f"[CHAIN_TELEMETRY] miner={m_name} collected={len(chains)} inserted={inserted}")

                # Spec 054 T008: Chain Health Assessment & Predictive Alerting
                try:
                    assessment = assess_miner_chains(m_name, chains)
                    streak_data = _CHAIN_HEALTH_STREAKS.setdefault(m_name, {})
                    min_streak = int(config.get("chain_health_min_streak", 2)) if config else 2
                    cooldown = float(config.get("chain_health_cooldown_s", 7200.0)) if config else 7200.0
                    sensor_alerts_enabled = bool(config.get("chain_health_sensor_alerts_enabled", False)) if config else False

                    # Check boot elapsed and warm-up state to suppress transient startup chain alerts
                    _m_st = None
                    if states:
                        if state_lock:
                            with state_lock:
                                for _k, _v in states.items():
                                    if _k.startswith(f"{m_name}|") or getattr(_v, "name", "") == m_name:
                                        _m_st = _v
                                        break
                        else:
                            for _k, _v in states.items():
                                if _k.startswith(f"{m_name}|") or getattr(_v, "name", "") == m_name:
                                    _m_st = _v
                                    break

                    _is_warming = False
                    _elapsed_s = None
                    if _m_st is not None:
                        _now_ts = time.time()
                        _autotune_grace_s = float(config.get("autotune_grace_period_seconds", 900.0)) if config else 900.0
                        _raw_elapsed = getattr(_m_st, "last_elapsed", None)
                        if _raw_elapsed is not None:
                            try:
                                _elapsed_s = float(_raw_elapsed)
                            except (TypeError, ValueError):
                                _elapsed_s = None
                        _reboot_pending = float(getattr(_m_st, "reboot_pending_until", 0.0))
                        _is_warming = (
                            (_elapsed_s is not None and 0 <= _elapsed_s < _autotune_grace_s)
                            or (_reboot_pending > _now_ts)
                        )

                    should_alert, alert_card = evaluate_chain_health_streak(
                        streak_data,
                        assessment,
                        min_streak=min_streak,
                        cooldown_s=cooldown,
                        alert_on_sensor_error=sensor_alerts_enabled,
                        is_warming_up=_is_warming,
                        elapsed_seconds=_elapsed_s,
                    )
                    if (_is_warming or (_elapsed_s is not None and _elapsed_s < 120.0)) and assessment.overall_status in ("CHAIN_FAULT", "CHAIN_SENSOR_ERROR"):
                        _log(f"[CHAIN_HEALTH] Alert suppressed for miner={m_name} during boot/warming_up (status={assessment.overall_status}, elapsed={_elapsed_s}s, warming={_is_warming})")
                    if should_alert and alert_card:
                        if bot_token and chat_id and ((not qa_mode) or qa_notify):
                            _send_telegram(
                                bot_token,
                                str(chat_id),
                                alert_card,
                                "CHAIN_HEALTH",
                                "chain_health_warning",
                            )
                        if event_store_inst and event_store_inst.available:
                            event_store_inst.record_event(
                                occurred_ts=time.time(),
                                miner_key=f"{m_name}|{m_host}",
                                miner_name=m_name,
                                host=m_host,
                                event_type="chain_health_warning",
                                severity="warning",
                                summary=assessment.summary,
                                details={
                                    "overall_status": assessment.overall_status,
                                    "faulty_chains": list(assessment.faulty_chains),
                                    "has_sensor_error": assessment.has_sensor_error,
                                },
                            )
                        _log(f"[CHAIN_HEALTH] Alert sent for miner={m_name} status={assessment.overall_status}")
                except Exception as _ch_exc:
                    _log(f"[CHAIN_HEALTH_ERR] assessment failed for {m_name}: {_ch_exc}")
            elif err:
                _log(f"[CHAIN_TELEMETRY] miner={m_name} host={m_host} error={err}")

            # Spec 080 / 101: Firmware Settings Corruption Watchdog & Autonomous Self-Healing
            try:
                from app.vnish import check_miner_settings_health, get_miner_status, safe_resume_mining, safe_restart_mining
                from app.telegram.fleet_cards import build_firmware_corruption_keyboard
                from app.governance.intervention_policy import ACTION_REBOOT_L2, should_allow_intervention
                from app.network.hashcore_client import run_hashcore_cli

                global _LAST_FLEET_CORRUPTION_REPAIR_TS
                now_ts = time.time()
                run_check = False
                with _SELF_HEAL_LOCK:
                    last_chk = _SETTINGS_HEALTH_TIMESTAMPS.get(m_name)
                    if last_chk is None or (now_ts - last_chk) >= 300.0:
                        _SETTINGS_HEALTH_TIMESTAMPS[m_name] = now_ts
                        run_check = True

                if run_check:
                    vnish_pw = str(config.get("vnish_api_password", "admin")) if config else "admin"
                    healthy, issue_code, issue_msg = check_miner_settings_health(m_host, vnish_pw, timeout=2.5)
                    short_id = m_name.replace("S19JPRO-", "").replace("s19jpro-", "").replace("S19-", "")
                    qa_allow_actions = bool((config or {}).get("qa_allow_real_actions", False))

                    if healthy:
                        with _SELF_HEAL_LOCK:
                            _SETTINGS_CORRUPTION_STREAKS[m_name] = 0
                            pending_since = _SETTINGS_CORRUPTION_PENDING_VERIFY.pop(m_name, None)
                        if pending_since is not None:
                            resumed_note = ""
                            in_maint_post = _lookup_miner_maintenance_snapshot(states, state_lock, m_name, now_ts)
                            gov_post = _resolve_live_intervention_gov()
                            gov_ok_post, _ = should_allow_intervention(ACTION_REBOOT_L2, gov_post, now_ts)
                            can_resume_post = (not qa_mode or qa_allow_actions) and not in_maint_post and gov_ok_post
                            st_ok, st_data, _ = get_miner_status(m_host, timeout=2.5)
                            if can_resume_post and st_ok and isinstance(st_data, dict):
                                m_st = str(st_data.get("miner_state", "")).lower()
                                r_req = bool(st_data.get("restart_required", False))
                                if r_req:
                                    r_ok, _ = safe_restart_mining(m_host, vnish_pw, timeout=4.0)
                                    resumed_note = " Flag restart_required limpiado." if r_ok else " Reinicio de minado pendiente."
                                elif m_st == "stopped":
                                    r_ok, _ = safe_resume_mining(m_host, vnish_pw, timeout=4.0)
                                    resumed_note = " Minado reanudado automáticamente." if r_ok else " Minado detenido: revisar arranque."
                            _log(f"[FIRMWARE_SELF_HEAL_VERIFIED] miner={m_name} host={m_host} clean_settings_http_200=True{resumed_note}")
                            if event_store_inst and event_store_inst.available:
                                event_store_inst.record_event(
                                    occurred_ts=now_ts,
                                    miner_key=f"{m_name}|{m_host}",
                                    miner_name=m_name,
                                    host=m_host,
                                    event_type="firmware_settings_self_healed",
                                    severity="info",
                                    summary=f"Configuración VNish reconstituida tras auto-reparación.{resumed_note}",
                                    details={"repaired_after_s": round(max(0.0, now_ts - pending_since), 1)},
                                )
                            if bot_token and chat_id and ((not qa_mode) or qa_notify):
                                _send_telegram(
                                    bot_token,
                                    str(chat_id),
                                    f"✅ *AUTO-REPARACIÓN VERIFICADA — {m_name}*\n"
                                    f"`/api/v1/settings` respondió HTTP 200 limpio tras reinicio automático.{resumed_note}",
                                    "FIRMWARE_CORRUPTION_ALERT",
                                    f"firmware_healed_{short_id}",
                                    attention_key=f"firmware_healed_{short_id}",
                                )
                    elif issue_code in ("duplicate_field_error", "config_parse_failure", "http_500_error"):
                        # Snapshot de mantenimiento y gobernanza fuera de _SELF_HEAL_LOCK (sin invertir locks)
                        in_maint = _lookup_miner_maintenance_snapshot(states, state_lock, m_name, now_ts)
                        gov = _resolve_live_intervention_gov()
                        gov_allowed, gov_reason = should_allow_intervention(ACTION_REBOOT_L2, gov, now_ts)

                        with _SELF_HEAL_LOCK:
                            if issue_code in _CORRUPTION_SELF_HEAL_CODES:
                                streak = _SETTINGS_CORRUPTION_STREAKS.get(m_name, 0) + 1
                                _SETTINGS_CORRUPTION_STREAKS[m_name] = streak
                            else:
                                # HTTP 500 genérico no acumula confirmación de corrupción de parseo
                                _SETTINGS_CORRUPTION_STREAKS[m_name] = 0
                                streak = 0

                            hist = [t for t in _SETTINGS_CORRUPTION_REPAIR_HISTORY.get(m_name, []) if now_ts - t <= 86400.0]
                            _SETTINGS_CORRUPTION_REPAIR_HISTORY[m_name] = hist

                            should_heal, heal_reason = evaluate_firmware_corruption_self_heal(
                                issue_code=issue_code,
                                streak=streak,
                                now_ts=now_ts,
                                config=config,
                                qa_mode=qa_mode,
                                qa_allow_actions=qa_allow_actions,
                                gov_allowed=gov_allowed,
                                gov_reason=gov_reason,
                                process_uptime_s=max(0.0, now_ts - _COLLECTOR_PROCESS_START_TS),
                                in_maintenance=in_maint,
                                recent_miner_repairs_24h=hist,
                                last_fleet_repair_ts=_LAST_FLEET_CORRUPTION_REPAIR_TS,
                            )
                            prev_fleet_ts = _LAST_FLEET_CORRUPTION_REPAIR_TS
                            if should_heal:
                                # Reserva atómica de stagger de flota antes de liberar el lock para I/O
                                _LAST_FLEET_CORRUPTION_REPAIR_TS = now_ts

                        healed_dispatched = False
                        if should_heal:
                            hashcore_cfg = (config or {}).get("hashcore", {})
                            hc_ok, hc_msg = run_hashcore_cli(
                                hashcore_cfg,
                                m,
                                "reboot",
                                config or {},
                                qa_mode,
                                qa_allow_actions,
                                log_fn=_log,
                            )
                            if hc_ok:
                                healed_dispatched = True
                                with _SELF_HEAL_LOCK:
                                    h_cur = [t for t in _SETTINGS_CORRUPTION_REPAIR_HISTORY.get(m_name, []) if now_ts - t <= 86400.0]
                                    h_cur.append(now_ts)
                                    _SETTINGS_CORRUPTION_REPAIR_HISTORY[m_name] = h_cur
                                    _SETTINGS_CORRUPTION_PENDING_VERIFY[m_name] = now_ts
                                    _SETTINGS_CORRUPTION_STREAKS[m_name] = 0
                                    _SETTINGS_CORRUPTION_ALERTS[m_name] = now_ts
                                _log(f"[FIRMWARE_SELF_HEAL] miner={m_name} host={m_host} code={issue_code} streak={streak} action=hashcore_reboot_ok")
                                if event_store_inst and event_store_inst.available:
                                    event_store_inst.record_event(
                                        occurred_ts=now_ts,
                                        miner_key=f"{m_name}|{m_host}",
                                        miner_name=m_name,
                                        host=m_host,
                                        event_type="firmware_settings_self_heal_reboot",
                                        severity="warning",
                                        summary=f"Auto-reparación ejecutada (reboot Hashcore) por {issue_code} ({streak} confirmaciones)",
                                        details={"issue_code": issue_code, "issue_msg": issue_msg, "streak": streak},
                                    )
                                if bot_token and chat_id and ((not qa_mode) or qa_notify):
                                    _send_telegram(
                                        bot_token,
                                        str(chat_id),
                                        f"🔧 *AUTO-REPARACIÓN DE FIRMWARE — {m_name}*\n"
                                        f"• Diagnóstico confirmado ({streak} checks): `{issue_code}`\n"
                                        f"• Acción: Reinicio automático vía Hashcore ejecutado para reconstituir `/config/cgminer.conf` desde NAND.\n"
                                        f"• Verificación post-arranque en curso.",
                                        "FIRMWARE_CORRUPTION_ALERT",
                                        f"firmware_self_heal_{short_id}",
                                        attention_key=f"firmware_self_heal_{short_id}",
                                    )
                            else:
                                with _SELF_HEAL_LOCK:
                                    if _LAST_FLEET_CORRUPTION_REPAIR_TS == now_ts:
                                        _LAST_FLEET_CORRUPTION_REPAIR_TS = prev_fleet_ts
                                _log(f"[FIRMWARE_SELF_HEAL_FAILED] miner={m_name} host={m_host} reason={hc_msg}")
                                heal_reason = f"hashcore_failed:{hc_msg}"

                        if not healed_dispatched:
                            alert_cooldown = max(900.0, float((config or {}).get("firmware_corruption_alert_cooldown_seconds", 3600.0)))
                            send_alert_now = False
                            with _SELF_HEAL_LOCK:
                                last_alert = _SETTINGS_CORRUPTION_ALERTS.get(m_name)
                                if last_alert is None or (now_ts - last_alert) >= alert_cooldown:
                                    _SETTINGS_CORRUPTION_ALERTS[m_name] = now_ts
                                    send_alert_now = True
                            if send_alert_now:
                                _log(f"[FIRMWARE_CORRUPT_ALERT] miner={m_name} host={m_host} code={issue_code} streak={streak} heal_gate={heal_reason} msg={issue_msg}")
                                if bot_token and chat_id and ((not qa_mode) or qa_notify):
                                    status_hint = (
                                        "Auto-reparación armada: se reiniciará automáticamente al confirmar en la próxima revisión."
                                        if heal_reason.startswith("awaiting_confirmation_")
                                        else f"Auto-reparación en espera (`{heal_reason}`). Podés reiniciar manualmente."
                                    )
                                    alert_text = (
                                        f"⚠️ *ALERTA DE FIRMWARE: CONFIGURACIÓN BLOQUEADA*\n\n"
                                        f"• Minero: *{m_name}* (`{m_host}`)\n"
                                        f"• Diagnóstico: `{issue_code}`\n"
                                        f"• Detalle: {issue_msg}\n\n"
                                        f"💡 *Impacto*: El firmware no puede parsear `/config/cgminer.conf`.\n"
                                        f"👉 *Estado*: {status_hint}"
                                    )
                                    kb = build_firmware_corruption_keyboard(short_id)
                                    _send_telegram(
                                        bot_token,
                                        str(chat_id),
                                        alert_text,
                                        "FIRMWARE_CORRUPTION_ALERT",
                                        f"firmware_corrupt_{short_id}",
                                        reply_markup=kb,
                                        attention_key=f"firmware_corrupt_{short_id}",
                                    )
                                if event_store_inst and event_store_inst.available:
                                    event_store_inst.record_event(
                                        occurred_ts=now_ts,
                                        miner_key=f"{m_name}|{m_host}",
                                        miner_name=m_name,
                                        host=m_host,
                                        event_type="firmware_settings_corrupted",
                                        severity="warning",
                                        summary=f"Configuración de firmware corrupta ({issue_code}): {issue_msg}",
                                        details={"issue_code": issue_code, "issue_msg": issue_msg, "streak": streak, "heal_gate": heal_reason},
                                    )
            except Exception as _fsc_exc:
                _log(f"[FIRMWARE_WATCHDOG_ERR] miner={m_name}: {_fsc_exc}")

            # Spec 081: Pending Preset Restart Status Discovery (PROP-017)
            try:
                from app.vnish import get_miner_status, parse_miner_status_flags
                _st_ok, _st_data, _ = get_miner_status(m_host)
                if _st_ok and _st_data:
                    _, _r_req, _ = parse_miner_status_flags(_st_data)
                    if _r_req:
                        _log(f"[PRESET_WATCHDOG_TELEMETRY] miner={m_name} host={m_host} restart_required=True detectado en telemetria de cadenas")
            except Exception as _pwt_exc:
                _log(f"[PRESET_WATCHDOG_TELEMETRY_ERR] miner={m_name}: {_pwt_exc}")
    except Exception as exc:
        _log(f"[CHAIN_TELEMETRY] worker error: {type(exc).__name__}: {exc}")


def _async_evaluate_predictive_chain_break(
    miners_list: list,
    event_store_inst: Optional[Any],
    miner_states: Dict[str, Any],
    state_lock: threading.Lock,
    config: Optional[dict] = None,
    bot_token: Optional[str] = None,
    chat_id: Optional[str] = None,
    qa_mode: bool = False,
    qa_notify: bool = False,
    now_ts: Optional[float] = None,
) -> None:
    """Hourly deep telemetry evaluation & predictive chain break alerting (Spec 069 / PROP-008)."""
    if event_store_inst is None or not event_store_inst.available:
        return
    cfg = config or {}
    if not bool(cfg.get("predictive_chain_break_enabled", True)):
        return

    try:
        from app.governance.chain_health import (
            PredictiveChainEngine,
            PredictiveChainRisk,
            build_predictive_chain_risk_card,
        )

        engine = PredictiveChainEngine()
        now = float(now_ts) if now_ts is not None else time.time()
        cooldown_s = float(cfg.get("chain_warning_cooldown_hours", 24.0)) * 3600.0
        persistence_hours = float(cfg.get("chain_sensor_error_persistence_hours", 12.0))
        since_ts = now - (persistence_hours * 3600.0)

        raw_risks: List[PredictiveChainRisk] = []

        for m in miners_list:
            m_name = str(m.get("name", ""))
            m_host = str(m.get("host", ""))
            if not m_name and not m_host:
                continue

            candidate_keys = [m_name]
            if m_name and m_host:
                candidate_keys.append(f"{m_name}|{m_host}")
            if m_host:
                candidate_keys.append(m_host)

            latest = None
            for ck in candidate_keys:
                latest = event_store_inst.get_latest_chain_samples(ck)
                if latest:
                    break

            chain_ids = [int(r["chain_id"]) for r in latest] if latest else [0, 1, 2]

            chain_samples_map: Dict[int, list] = {}
            for cid in chain_ids:
                samples: list = []
                for ck in candidate_keys:
                    samples = event_store_inst.fetch_chain_samples_window(ck, cid, since_ts)
                    if samples:
                        break
                chain_samples_map[cid] = samples

            for cid in chain_ids:
                c_samples = chain_samples_map.get(cid, [])
                if not c_samples:
                    continue
                sib_map = {sid: s_list for sid, s_list in chain_samples_map.items() if sid != cid}
                risk = engine.evaluate_chain_history(
                    samples=c_samples,
                    now_ts=now,
                    config=cfg,
                    miner_name=m_name,
                    chain_id=cid,
                    sibling_chains_samples=sib_map,
                )
                if risk is not None:
                    raw_risks.append(risk)

        correlated_risks = engine.correlate_electrical_group(
            raw_risks,
            miners_config=miners_list,
            now_ts=now,
        )

        for risk in correlated_risks:
            chain_key = str(risk.chain_id)
            target_miner_name = risk.miner_name

            should_alert = False
            with state_lock:
                st = None
                if target_miner_name.startswith("Grupo "):
                    grp_name = target_miner_name[6:].strip()
                    grp_key = f"group_{grp_name}"
                    member_names = {
                        str(m.get("name")) for m in miners_list
                        if str(m.get("electrical_group") or m.get("group") or m.get("elevator") or "").strip() == grp_name
                    }
                    member_states = [
                        s for k, s in miner_states.items()
                        if any(k == m_nm or k.startswith(f"{m_nm}|") or k.split("|")[0] == m_nm for m_nm in member_names)
                    ]
                    if member_states:
                        last_ts = max(float(s.chain_warnings_ts.get(grp_key, 0.0)) for s in member_states)
                        if (now - last_ts) >= cooldown_s:
                            for s in member_states:
                                s.chain_warnings_ts[grp_key] = now
                            should_alert = True
                    else:
                        should_alert = True
                else:
                    for k, s in miner_states.items():
                        if (
                            k == target_miner_name
                            or k.startswith(f"{target_miner_name}|")
                            or k.split("|")[0] == target_miner_name
                        ):
                            st = s
                            break

                    if st is not None:
                        last_ts = float(st.chain_warnings_ts.get(chain_key, 0.0))
                        if (now - last_ts) >= cooldown_s:
                            st.chain_warnings_ts[chain_key] = now
                            should_alert = True
                    else:
                        should_alert = True

            if should_alert:
                alert_card = build_predictive_chain_risk_card(risk)
                if bot_token and chat_id and ((not qa_mode) or qa_notify):
                    _send_telegram(
                        bot_token,
                        str(chat_id),
                        alert_card,
                        "CHAIN_PREDICTIVE",
                        "predictive_chain_break_warning",
                    )
                if event_store_inst and event_store_inst.available:
                    event_store_inst.record_event(
                        occurred_ts=now,
                        miner_key=risk.miner_name,
                        miner_name=risk.miner_name,
                        host="",
                        event_type="predictive_chain_break_warning",
                        severity=risk.severity.lower(),
                        summary=risk.message,
                        details={
                            "risk_type": risk.risk_type,
                            "chain_id": risk.chain_id,
                            "persistence_hours": risk.persistence_hours,
                            "error_sample_pct": risk.error_sample_pct,
                            "faulty_locs": list(risk.faulty_locs),
                        },
                    )
                _log(f"[PREDICTIVE_CHAIN] Alert sent for miner={risk.miner_name} chain={risk.chain_id} risk={risk.risk_type}")

    except Exception as exc:
        _log(f"[PREDICTIVE_CHAIN_ERR] worker failed: {type(exc).__name__}: {exc}")
