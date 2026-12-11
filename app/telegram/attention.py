"""Notification-only incident tracking. Never changes mining or recovery state.

The journal lock has no dependency on monitor/queue locks. Only confirmed Bot API
receipts advance delivery markers; pending leases bound retries after lost replies.
"""
from __future__ import annotations

import copy
import json
import math
import threading
import time
from pathlib import Path
from typing import Any, Callable, Mapping

from app.core.config import log, resolve_db_path

RETRY_SECONDS = 300.0
REMINDER_SECONDS = 21600.0
ROUTINE_TYPES = frozenset({"POWER_CHANGE", "LOW_HASHRATE", "HASHBOARD", "OFFLINE", "PRESET_WATCHDOG"})


def is_routine(kind: str, reason: str, *, cooling_status: str | None = None) -> bool:
    """Explicit producer contracts; unknown alerts always pass through."""
    return (
        kind in ROUTINE_TYPES
        or kind == "STATUS" and (reason == "fleet_restored" or reason.startswith("recovered_"))
        or kind == "REBOOT" and reason == "auto_restart"
        or kind == "THERMAL_GUARD" and reason.startswith(("thermal_resume_", "thermal_unclamp_"))
        or kind == "COOLING_WARNING" and cooling_status in {"SATURATED", "ELEVATED", "HEALTHY"}
    )


class AttentionJournal:
    def __init__(self, path: Path):
        self.path = path
        self.lock = threading.RLock()
        self.healthy = True
        self.data: dict[str, Any] = {"version": 1, "issues": {}, "deliveries": {}, "routine": {}}
        try:
            if path.exists():
                raw = json.loads(path.read_text(encoding="utf-8"))
                if not isinstance(raw, dict) or raw.get("version") != 1 or not all(isinstance(raw.get(k), dict) for k in ("issues", "deliveries", "routine")):
                    raise ValueError("invalid journal schema")
                if not all(isinstance(v, dict) for k in ("issues", "deliveries", "routine") for v in raw[k].values()):
                    raise ValueError("invalid journal records")
                for issue in raw["issues"].values():
                    if not all(isinstance(issue.get(k), (int, float)) and math.isfinite(issue[k]) for k in ("since", "last_seen")):
                        raise ValueError("invalid incident timestamps")
                for receipt in raw["deliveries"].values():
                    if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in receipt.values()):
                        raise ValueError("invalid receipt timestamps")
                self.data = raw
        except (OSError, ValueError, TypeError):
            self.healthy = False
            log("[ATTENTION_STORE_ERROR] read failed; legacy alerts remain enabled")

    def _save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")
            for attempt in range(4):
                try:
                    temporary.replace(self.path)
                    break
                except PermissionError:
                    # Windows scanners can briefly hold the destination open.
                    if attempt == 3:
                        raise
                    time.sleep(0.05)
        except OSError:
            self.healthy = False
            raise

    def defer(self, kind: str, now: float) -> None:
        with self.lock:
            entries = self.data["routine"].setdefault(kind, {}).get("timestamps", [])
            self.data["routine"][kind] = {"timestamps": [t for t in entries if t >= now - 86400][-1999:] + [now]}
            self._save()

    def reserve(self, key: str, now: float, *, repeat_after: float = REMINDER_SECONDS) -> bool:
        with self.lock:
            receipts = self.data["deliveries"]
            record = receipts.get(key, {})
            if record.get("pending_until", 0) > now or now - record.get("sent_at", -1e20) < repeat_after:
                return False
            receipts[key] = {**record, "pending_until": now + RETRY_SECONDS, "updated_at": now}
            self.data["deliveries"] = {k: v for k, v in receipts.items() if now - v.get("updated_at", now) <= 172800}
            self._save()
            return True

    def receipt(self, key: str, success: bool, now: float) -> None:
        with self.lock:
            record = self.data["deliveries"].setdefault(key, {})
            record["updated_at"] = now
            # On failure keep the bounded lease: don't enqueue again every tick.
            if success:
                record.update(sent_at=now, pending_until=0)
            self._save()

    def delivered(self, key: str) -> bool:
        with self.lock:
            return "sent_at" in self.data["deliveries"].get(key, {})

    def observe(self, key: str, *, name: str, state: str, now: float,
                rate: float | None, boards: int | None, expected: int,
                excluded: bool, suspended: bool = False, offline_seconds: float = 300,
                degraded_seconds: float = 600) -> tuple[str, str] | None:
        """Correlate LOW/HASHBOARD/OFFLINE until 120s continuously healthy.

        Missing samples (>120s) never count as proof of continuity. An already
        confirmed issue survives monitor reload and remains open pending evidence.
        """
        if not self.healthy:
            return None
        if suspended:
            return None
        with self.lock:
            issues = self.data["issues"]
            issue = issues.get(key)
            if excluded:
                if issue and not issue.get("closed_at"):
                    issue["closed_at"] = now
                    issue["closure"] = "maintenance"
                    self._save()
                return None
            bad = state in {"LOW", "HASHBOARD", "OFFLINE"}
            if not bad:
                if issue and not issue.get("closed_at") and state == "OK":
                    if now - issue["last_seen"] > 120:
                        issue.pop("healthy_since", None)
                    issue.setdefault("healthy_since", now)
                    issue["last_seen"] = now
                    if now - issue["healthy_since"] >= 120:
                        issue.update(closed_at=now, closure="recovered")
                        recoveries = self.data.setdefault("recoveries", [])
                        self.data["recoveries"] = [t for t in recoveries if t >= now - 86400][-999:] + [now]
                    self._save()
                return None
            if issue is None or issue.get("closed_at"):
                issue = {"since": now, "name": name}
                issues[key] = issue
            elif now - issue["last_seen"] > 120 and not issue.get("escalated"):
                issue["since"] = now
                issue.pop("offline_since", None)
            issue.pop("healthy_since", None)
            issue.update(state=state, last_seen=now, rate=rate, boards=boards, expected=expected)
            if state == "OFFLINE":
                issue.setdefault("offline_since", now)
            else:
                issue.pop("offline_since", None)
            offline_due = state == "OFFLINE" and now - issue["offline_since"] >= offline_seconds
            degraded_due = now - issue["since"] >= degraded_seconds
            due = offline_due or degraded_due
            if due:
                issue["escalated"] = True
            self._save()
            if not due:
                return None
            minutes = int((now - issue["since"]) // 60)
            rate_text = f"{rate:.1f} TH/s" if rate is not None else "sin dato de hash"
            evidence = "Sin respuesta ASIC" if state == "OFFLINE" else f"{rate_text}; placas {boards}/{expected}"
            action = ("Verificá alimentación y conectividad del equipo; no reinicies repetidamente."
                      if state == "OFFLINE" else
                      "Revisá /why y los logs VNish del equipo; inspeccioná PSU/conexiones/placas si persiste. No fuerces subidas de potencia.")
            message = (f"🔴 INTERVENCIÓN NECESARIA — {name}\n"
                       f"Falla sostenida: {minutes} min ({state}).\n{evidence}.\n"
                       "El servicio no se ha restablecido de forma sostenida con la recuperación disponible.\n"
                       f"Acción: {action}\nLa causa física no está confirmada.")
            severity = "offline" if offline_due else "degraded"
            return f"incident:{key}:{issue['since']}:{severity}", message

    def summary(self, now: float) -> dict[str, Any]:
        with self.lock:
            issues = copy.deepcopy(list(self.data["issues"].values()))
            return {
                "open": [i for i in issues if not i.get("closed_at")],
                "resolved": sum(t >= now - 86400 for t in self.data.get("recoveries", [])),
                "consolidated": {kind: sum(t >= now - 86400 for t in record.get("timestamps", []))
                                 for kind, record in self.data["routine"].items()},
            }

    def observe_hazard(self, key: str, status: str, now: float) -> str | None:
        """A newly recovered/recurrent physical hazard gets a fresh alert identity."""
        with self.lock:
            hazards = self.data.setdefault("hazards", {})
            hazard = hazards.get(key)
            if status not in {"FAN_DEFECT", "CRITICAL_HEAT"}:
                if hazard and not hazard.get("closed_at"):
                    hazard.setdefault("healthy_since", now)
                    if now - hazard["last_seen"] > 120:
                        hazard["healthy_since"] = now
                    hazard["last_seen"] = now
                    if now - hazard["healthy_since"] >= 120:
                        hazard["closed_at"] = now
                    self._save()
                return None
            if not hazard or hazard.get("closed_at"):
                hazard = {"since": now}
                hazards[key] = hazard
            hazard.pop("healthy_since", None)
            hazard.update(status=status, last_seen=now)
            self._save()
            return f"cooling:{key}:{hazard['since']}:{status}"


_JOURNALS: dict[str, AttentionJournal] = {}
_JOURNAL_LOCK = threading.Lock()


def get_attention(config: Mapping[str, Any] | None) -> AttentionJournal | None:
    if not config or not bool(config.get("telegram_attention_enabled", False)):
        return None
    return get_delivery_journal(config)


def get_delivery_journal(config: Mapping[str, Any]) -> AttentionJournal:
    path = Path(resolve_db_path(config)).with_name("telegram_attention.json")
    with _JOURNAL_LOCK:
        if str(path) not in _JOURNALS:
            _JOURNALS[str(path)] = AttentionJournal(path)
        return _JOURNALS[str(path)]


def bounded_seconds(config: Mapping[str, Any], key: str, default: float) -> float:
    try:
        value = float(config.get(key, default))
        return value if math.isfinite(value) and 60 <= value <= 3600 else default
    except (TypeError, ValueError):
        return default


class BatchReceipt:
    """Notify once, only after every part succeeded; any failure fails the batch."""
    def __init__(self, count: int, callback: Callable[[bool], None]):
        self.remaining = count
        self.callback = callback
        self.finished = False
        self.lock = threading.Lock()

    def __call__(self, success: bool) -> None:
        with self.lock:
            if self.finished:
                return
            self.remaining -= 1
            if success and self.remaining:
                return
            self.finished = True
        try:
            self.callback(success)
        except Exception as exc:
            log(f"[TG_RECEIPT_ERROR] {type(exc).__name__}")
