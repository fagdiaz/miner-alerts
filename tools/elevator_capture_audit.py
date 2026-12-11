#!/usr/bin/env python3
"""Validate normalized E2 captures and cross-check a read-only EventStore."""

from __future__ import annotations

import argparse
from bisect import bisect_left
import csv
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import re
import sqlite3
import sys


SERIES_HEADER = ("source_id,electrical_group,point,start_utc,end_utc,quantity,value,unit,"
                 "sample_interval_s,clock_error_ms,quality").split(",")
EVENT_HEADER = ("source_id,point,start_utc,end_utc,event_type,residual_vrms,nominal_vrms,"
                "waveform_ref,clock_error_ms,quality").split(",")
UNITS = dict(voltage_rms_min="V", voltage_rms_max="V", current_rms="A", active_power="W",
             power_factor="1", energy="Wh", temperature="degC")
AC = {"e2_upstream", "e2_downstream", "e1_reference"}
THERMAL = {"e2_cabinet_air", "e2_case_surface", "ambient_reference", "m25_inlet", "m26_inlet"}
QUALITY = {"ok", "missing", "invalid", "clock_unsynced"}
EVENT_TYPES = {"sag", "interruption", "swell", "other"}
MINERS = {side: (side[-2:], "S19JPRO-" + side[-2:]) for side in ("M25", "M26")}
POLL_S = 30
MAX_BYTES = 64 * 1024 * 1024


@dataclass(frozen=True)
class Interval:
    source_id: str
    point: str
    start: float
    end: float
    clock_ms: float | None
    quality: str

    @property
    def aligned(self) -> bool:
        return self.quality == "ok" and self.clock_ms is not None and self.clock_ms <= 1000

    @property
    def skew(self) -> float:
        return (self.clock_ms or 0) / 1000


@dataclass(frozen=True)
class Sample(Interval):
    quantity: str
    value: float | None
    cadence: float


@dataclass(frozen=True)
class PowerEvent(Interval):
    kind: str
    residual_v: float | None
    nominal_v: float | None


def timestamp(value: str) -> float:
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})", value):
        raise ValueError("timestamp ISO 8601 sin zona o con formato invalido")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if not 2000 <= parsed.year <= 2100:
        raise ValueError("timestamp fuera de la ventana operativa 2000-2100")
    return parsed.timestamp()


def iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, timezone.utc).isoformat(timespec="microseconds")


def number(value: str | None, *, optional: bool = False) -> float | None:
    if not value and optional:
        return None
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("numero no finito")
    return result


def _parse(row: dict[str, str], events: bool) -> Sample | PowerEvent:
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", row["source_id"]) or row["quality"] not in QUALITY:
        raise ValueError("source_id o quality invalido")
    ok = row["quality"] == "ok"
    clock = number(row["clock_error_ms"], optional=not ok)
    if clock is not None and clock < 0:
        raise ValueError("clock_error_ms negativo")
    start, end = timestamp(row["start_utc"]), timestamp(row["end_utc"])
    if end <= start:
        raise ValueError("el intervalo no tiene duracion positiva")
    point = row["point"]
    base = (row["source_id"], point, start, end, clock, row["quality"])
    if events:
        tag = row["event_type"]
        if point not in AC or tag not in EVENT_TYPES:
            raise ValueError("punto o tipo de evento AC invalido")
        residual = number(row["residual_vrms"], optional=not ok or tag == "other")
        nominal = number(row["nominal_vrms"], optional=not ok or tag == "other")
        if (residual is not None and residual < 0) or (nominal is not None and nominal <= 0):
            raise ValueError("Vrms residual o nominal invalido")
        if ok and tag in {"sag", "interruption"} and residual >= nominal:
            raise ValueError("el hueco no esta por debajo del nominal")
        return PowerEvent(*base, tag, residual, nominal)
    quantity, unit = row["quantity"], row["unit"]
    if row["electrical_group"] != "elevator_2" or UNITS.get(quantity) != unit:
        raise ValueError("grupo, magnitud o unidad invalida")
    if point not in (THERMAL if quantity == "temperature" else AC):
        raise ValueError("punto no valido para la magnitud")
    cadence = number(row["sample_interval_s"])
    if cadence <= 0 or end - start > cadence + 0.001:
        raise ValueError("cadencia invalida o menor que el intervalo")
    value = number(row["value"], optional=not ok)
    if value is not None and (
        (quantity == "power_factor" and not -1 <= value <= 1)
        or (quantity in {"voltage_rms_min", "voltage_rms_max", "current_rms", "energy"} and value < 0)
    ):
        raise ValueError("valor fuera del dominio de la magnitud")
    return Sample(*base, quantity, value, cadence)


def load_csv(path: Path, *, events: bool = False) -> tuple[list, str]:
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError(f"{path.name}: supera 64 MiB; separar la captura por periodo")
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    expected = EVENT_HEADER if events else SERIES_HEADER
    if reader.fieldnames != expected:
        raise ValueError(f"{path.name}: encabezado distinto del contrato")
    records, sources = set(), {}
    for row in reader:
        try:
            if None in row or None in row.values():
                raise ValueError("cantidad de columnas invalida")
            record = _parse(row, events)
            channel = (record.point, getattr(record, "quantity", getattr(record, "kind", "")))
            key = (*channel, record.start, record.end)
            if key in sources and sources[key] != record:
                raise ValueError("registros contradictorios para el mismo intervalo")
            sources[key] = record
            records.add(record)
        except (ValueError, OverflowError) as exc:
            raise ValueError(f"{path.name}:{reader.line_num}: {exc}") from None
    result = sorted(records, key=lambda r: (r.start, r.end, r.point, getattr(r, "quantity", getattr(r, "kind", ""))))
    if not events:
        ends = {}
        for record in result:
            channel = (record.point, record.quantity)
            if record.start < ends.get(channel, -math.inf):
                raise ValueError(f"{path.name}: intervalos solapados en {record.point}:{record.quantity}")
            ends[channel] = record.end
    return result, sha256(raw).hexdigest()


def overlap(a: float, b: float, c: float, d: float) -> bool:
    return a <= d and c <= b


def coverage(rows: list[Sample], start: float, end: float, limit: float) -> float:
    cursor, seconds = start, 0.0
    for row in sorted(rows, key=lambda r: r.start):
        if not row.aligned or row.cadence > limit:
            continue
        left, right = max(cursor, row.start), min(end, row.end)
        if right > left:
            seconds += right - left
            cursor = right
    return round(seconds, 6)


def _linked(a: PowerEvent, b: PowerEvent) -> bool:
    skew = a.skew + b.skew
    return overlap(a.start - skew, a.end + skew, b.start, b.end)


def correlate(events: list[PowerEvent], upstream: list[Sample], lo: float, hi: float,
              upstream_floor: float | None) -> tuple[str, list[PowerEvent]]:
    nearby = [e for e in events if overlap(e.start - e.skew, e.end + e.skew, lo, hi)]
    dips = [e for e in nearby if e.aligned and e.kind in {"sag", "interruption"}]
    downstream = [e for e in nearby if e.point == "e2_downstream" and e.kind in {"sag", "interruption"}]
    if len(downstream) != 1 or not downstream[0].aligned:
        return "inconclusive", nearby
    down = downstream[0]
    if any(e.point == "e2_upstream" and _linked(e, down) for e in dips):
        return "candidate_upstream", nearby
    if upstream_floor is not None and not any(e.point == "e2_upstream" for e in nearby):
        # Cover the full event and 1 s uncertainty for an aligned upstream clock.
        a, b = down.start - down.skew - 1, down.end + down.skew + 1
        window = [s for s in upstream if s.start < b and s.end > a]
        if (window and all(s.aligned and s.cadence <= 5 and s.value >= upstream_floor for s in window)
                and coverage(window, a, b, 5) >= b - a - 1e-6):
            return "candidate_local_e2", nearby
    return "inconclusive", nearby


def summarize(rows: list[Sample], start: float, end: float) -> dict:
    channels: dict[tuple[str, str], list[Sample]] = {}
    for row in rows:
        if overlap(row.start, row.end, start, end):
            channels.setdefault((row.point, row.quantity), []).append(row)
    result = {}
    required = [(p, "voltage_rms_min") for p in ("e2_upstream", "e2_downstream")]
    required += [(p, "temperature") for p in ("ambient_reference", "m25_inlet", "m26_inlet")]
    for p, quantity in sorted(set(channels) | set(required)):
        samples = channels.get((p, quantity), [])
        limit = 30 if quantity == "temperature" else 5
        valid = [s for s in samples if s.aligned and s.cadence <= limit and s.start < end and s.end > start]
        values = [s.value for s in valid]
        result[f"{p}:{quantity}"] = {
            "covered_s": coverage(valid, start, end, limit),
            "without_usable_coverage_rows": len(samples) - len(valid),
            "unit": UNITS[quantity],
            "min": min(values) if values else None,
            "max": max(values) if values else None,
        }
    return result


def _read_db(path: Path, start: float, end: float) -> tuple[list, list, list, list]:
    miners = (*MINERS["M25"], *MINERS["M26"])
    window = (start - 900, end + 900, *miners)
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=3)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        restarts = db.execute("""
            SELECT id,occurred_ts,miner_name,classification,current_elapsed FROM operational_events
            WHERE event_type='restart_detected' AND occurred_ts BETWEEN ? AND ?
            AND miner_name IN (?,?,?,?) ORDER BY occurred_ts,id
        """, (start, end + 120, *miners)).fetchall()
        transitions = db.execute("""
            SELECT id,occurred_ts,miner_name,previous_state,new_state FROM operational_events
            WHERE event_type='state_transition' AND occurred_ts BETWEEN ? AND ?
            AND miner_name IN (?,?,?,?) ORDER BY occurred_ts,id
        """, (start, end, *miners)).fetchall()
        fw = db.execute("""
            SELECT DISTINCT source_ts_epoch,source_clock,miner_name,code,severity FROM firmware_events
            WHERE source_ts_epoch BETWEEN ? AND ? AND miner_name IN (?,?,?,?)
            ORDER BY source_ts_epoch
        """, window).fetchall()
        telemetry = db.execute("""
            SELECT observed_ts,miner_name,state,responded,rate_ths,chain_power_w_total,max_temp_c
            FROM telemetry_samples WHERE observed_ts BETWEEN ? AND ? AND miner_name IN (?,?,?,?)
            ORDER BY observed_ts,id
        """, window).fetchall()
    return restarts, transitions, fw, telemetry


def event_dict(e: PowerEvent) -> dict:
    return {"point": e.point, "source_id": e.source_id, "start_utc": iso(e.start), "end_utc": iso(e.end),
            "kind": e.kind, "residual_vrms": e.residual_v, "nominal_vrms": e.nominal_v,
            "duration_ms": round((e.end - e.start) * 1000, 3),
            "quality": e.quality, "clock_error_ms": e.clock_ms}


def audit(samples: list[Sample], events: list[PowerEvent], path: Path, upstream_floor: float | None) -> dict:
    if not samples:
        raise ValueError("la captura de tendencias no tiene muestras")
    start, end = min(s.start for s in samples), max(s.end for s in samples)
    if end - start > 31 * 86400:
        raise ValueError("la ventana supera 31 dias")
    restarts, transitions, fw, telemetry = _read_db(path, start, end)
    telemetry_times = [r["observed_ts"] for r in telemetry]
    fw_times = [r["source_ts_epoch"] for r in fw]
    sample_times = [s.start for s in samples]
    max_sample_span = max(s.end - s.start for s in samples)
    groups: list[list] = []
    for row in restarts:
        if not groups or row["occurred_ts"] - groups[-1][0]["occurred_ts"] > 120:
            groups.append([])
        groups[-1].append(row)
    def context_for(before: float, after: float) -> dict:
        around = samples[bisect_left(sample_times, before - max_sample_span):bisect_left(sample_times, after)]
        context = telemetry[bisect_left(telemetry_times, before):bisect_left(telemetry_times, after)]
        firmware = fw[bisect_left(fw_times, before):bisect_left(fw_times, after)]
        return {
            "context_utc": [iso(before), iso(after)],
            "firmware": [{"origin_utc": iso(r["source_ts_epoch"]), "source_clock": r["source_clock"],
                          "miner": "M" + r["miner_name"][-2:], "code": r["code"], "severity": r["severity"]}
                         for r in firmware],
            "trend": summarize(around, before, after),
            "telemetry_4028": [
                {"ts_utc": iso(r["observed_ts"]), "miner": "M" + r["miner_name"][-2:],
                 "state": r["state"], "responded": bool(r["responded"]), "rate_ths": r["rate_ths"],
                 "chain_w": r["chain_power_w_total"], "max_temp_4028_c": r["max_temp_c"]} for r in context
            ],
        }

    episodes = []
    matched_events = set()
    for group in groups:
        detection = group[0]["occurred_ts"]
        estimates = [row["occurred_ts"] - row["current_elapsed"] for row in group
                     if row["current_elapsed"] is not None and 0 <= row["current_elapsed"] <= 120]
        if detection > end and not any(start <= t <= end for t in estimates):
            continue
        anchors = [row["occurred_ts"] - (row["current_elapsed"] if row["current_elapsed"] is not None
                   and 0 <= row["current_elapsed"] <= 120 else 0) for row in group]
        lo, hi = min(anchors) - POLL_S, max(anchors) + POLL_S
        before, after = min(anchors) - 600, max(anchors) + 300
        around = samples[bisect_left(sample_times, before - max_sample_span):bisect_left(sample_times, after)]
        incoming = [s for s in around if s.point == "e2_upstream" and s.quantity == "voltage_rms_min"]
        pattern, nearby = correlate(events, incoming, lo, hi, upstream_floor)
        matched_events.update(nearby)
        episodes.append({
            "detection_utc": iso(detection), "boot_estimates_utc": [iso(t) for t in estimates],
            "match_window_utc": [iso(lo), iso(hi)],
            "miners": sorted({"M" + row["miner_name"][-2:] for row in group}),
            "monitor_event_ids": [row["id"] for row in group],
            "monitor_classification": [row["classification"] for row in group],
            "assessment": pattern,
            "events": [event_dict(e) for e in nearby],
            **context_for(before, after),
        })
    # An electrical event can precede LOW without any detected uptime reset.
    unmatched = [
        {"event": event_dict(e), **context_for(e.start - 600, e.end + 300)}
        for e in events if e.point == "e2_downstream" and e.aligned
        and e.kind in {"sag", "interruption"} and e not in matched_events
        and overlap(e.start, e.end, start, end)
    ]
    return {"window_utc": [iso(start), iso(end)], "window_s": round(end-start, 3),
            "upstream_floor_v": upstream_floor, "event_rows": len(events),
            "native_events": [event_dict(e) for e in events],
            "downstream_events_without_monitored_restart": unmatched,
            "monitor_transitions": [
                {"id": r["id"], "ts_utc": iso(r["occurred_ts"]), "miner": "M" + r["miner_name"][-2:],
                 "previous_state": r["previous_state"], "new_state": r["new_state"]} for r in transitions
            ],
            "monitor_sample_counts": {mid: sum(r["miner_name"] in names and start <= r["observed_ts"] <= end
                                              for r in telemetry) for mid, names in MINERS.items()},
            "coverage": summarize(samples, start, end), "episodes": episodes,
            "scope": "offline candidates; not electrical causality"}


def main() -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--samples", required=True, type=Path)
    cli.add_argument("--events", type=Path, help="normalized native event export, optional")
    cli.add_argument("--db", required=True, type=Path, help="read-only EventStore or verified backup")
    cli.add_argument("--upstream-floor-v", help="independently established floor; omitted => no local attribution")
    args = cli.parse_args()
    try:
        floor = number(args.upstream_floor_v, optional=True)
        if floor is not None and floor <= 0:
            raise ValueError("upstream-floor-v debe ser positivo")
        samples, sig = load_csv(args.samples)
        events, esig = load_csv(args.events, events=True) if args.events else ([], None)
        report = audit(samples, events, args.db, floor)
        report["input_sha256"] = {"samples": sig, "events": esig}
        report["native_event_export_provided"] = args.events is not None
        print(json.dumps(report, indent=2, allow_nan=False))
    except (OSError, ValueError, csv.Error, sqlite3.Error) as exc:
        print(f"E2 capture audit: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
