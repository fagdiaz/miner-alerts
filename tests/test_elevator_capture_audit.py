from contextlib import closing
import csv
import hashlib
import json
import sqlite3
import sys

import pytest

from tools import elevator_capture_audit as capture


EPOCH = capture.timestamp("2026-12-10T12:00:00Z")


def sample(point, start, end, value=230, *, cadence=5, clock=100, quality="ok"):
    return capture.Sample("meter", point, start, end, clock, quality,
                          "voltage_rms_min", value, cadence)


def dip(point, start=10, end=10.05, *, clock=100, quality="ok"):
    return capture.PowerEvent("meter", point, start, end, clock, quality,
                              "sag", 110, 230)


def write_csv(path, header, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(header)
        writer.writerows(rows)


def series(point, start=0, end=5, *, qty="voltage_rms_min", value=230,
           unit="V", cadence=5, clock=100, quality="ok", source="sensor"):
    return (source, "elevator_2", point, capture.iso(EPOCH + start),
            capture.iso(EPOCH + end), qty, value, unit, cadence, clock, quality)


def events_row(point, start, end, *, tag="sag", clock=100, residual=110):
    return ("meter", point, capture.iso(EPOCH + start), capture.iso(EPOCH + end),
            tag, residual, 230, "", clock, "ok")


def test_import_normalizes_bom_offset_and_exact_duplicates(tmp_path):
    path = tmp_path / "ac.csv"
    row = series("e2_upstream")
    other_zone = (*row[:3], "2026-12-10T09:00:00-03:00", "2026-12-10T09:00:05-03:00", *row[5:])
    write_csv(path, capture.SERIES_HEADER, [row, other_zone])
    rows, digest = capture.load_csv(path)
    assert rows == [capture.Sample(
        "sensor", "e2_upstream", EPOCH, EPOCH + 5, 100, "ok", "voltage_rms_min", 230, 5)]
    assert digest == hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.mark.parametrize("row", [
    series("e2_upstream", unit="mV"),
    series("e2_upstream", qty="temperature", unit="degC"),
    series("e2_upstream", value="NaN"),
    series("e2_upstream", clock=-50),
    series("e2_upstream", start=5, end=5),
    series("e2_upstream", cadence=0),
    (*series("e2_upstream")[:3], "2026-12-10T12:00:00", *series("e2_upstream")[4:]),
])
def test_import_rejects_bad_rows(tmp_path, row):
    path = tmp_path / "bad.csv"
    write_csv(path, capture.SERIES_HEADER, [row])
    with pytest.raises(ValueError, match=r"bad.csv:2:"):
        capture.load_csv(path)


def test_import_rejects_conflicts_and_overlaps(tmp_path):
    path = tmp_path / "bad.csv"
    first = series("e2_upstream")
    write_csv(path, capture.SERIES_HEADER, [first, series("e2_upstream", value=228)])
    with pytest.raises(ValueError, match="contradictorios"):
        capture.load_csv(path)
    write_csv(path, capture.SERIES_HEADER, [first, series("e2_upstream", start=4, end=9)])
    with pytest.raises(ValueError, match="solapados"):
        capture.load_csv(path)


def test_missing_or_slow_samples_do_not_establish_coverage(tmp_path):
    path = tmp_path / "temp.csv"
    write_csv(path, capture.SERIES_HEADER, [
        series("m25_inlet", qty="temperature", unit="degC", quality="missing", value="", clock=""),
        series("m25_inlet", 5, 30, qty="temperature", unit="degC", value=32, cadence=60),
        series("m25_inlet", 30, 45, qty="temperature", unit="degC", value=30, cadence=15),
    ])
    rows, _ = capture.load_csv(path)
    assert capture.summarize(rows, EPOCH, EPOCH + 45)["m25_inlet:temperature"] == {
        "covered_s": 15, "without_usable_coverage_rows": 2, "unit": "degC", "min": 30, "max": 30,
    }


def test_native_overlap_and_no_inference_when_ambiguous():
    both = [dip("e2_upstream", 10.15, 10.19), dip("e2_downstream")]
    assert capture.correlate(both, [], 9, 12, None)[0] == "candidate_upstream"
    both.append(dip("e2_downstream", 11.1, 11.2))
    assert capture.correlate(both, [], 9, 12, 210)[0] == "inconclusive"


@pytest.mark.parametrize(("source", "floor", "expected"), [
    ([sample("e2_upstream", 8, 12)], 210, "candidate_local_e2"),
    ([sample("e2_upstream", 8, 12)], None, "inconclusive"),
    ([sample("e2_upstream", 8, 10), sample("e2_upstream", 10.5, 12)], 210, "inconclusive"),
    ([sample("e2_upstream", 8, 12, clock=1400)], 210, "inconclusive"),
    ([sample("e2_upstream", 8, 12, value=198)], 210, "inconclusive"),
    ([sample("e2_upstream", 8, 12, cadence=60)], 210, "inconclusive"),
])
def test_only_complete_aligned_input_can_support_local_hypothesis(source, floor, expected):
    assert capture.correlate([dip("e2_downstream")], source, 0, 30, floor)[0] == expected


def test_dip_with_uncertain_clock_cannot_establish_correlation():
    assert capture.correlate([dip("e2_downstream", clock=1200)], [], 0, 30, None)[0] == "inconclusive"


def test_end_to_end_with_synthetic_telemetry_and_capture(tmp_path, monkeypatch, capsys):
    db = tmp_path / "monitor.db"
    with closing(sqlite3.connect(db)) as con, con:
        con.executescript("""
            CREATE TABLE operational_events(id,occurred_ts,miner_name,event_type,
                classification,current_elapsed,previous_state,new_state);
            CREATE TABLE telemetry_samples(id,observed_ts,miner_name,state,responded,
                rate_ths,chain_power_w_total,max_temp_c);
            CREATE TABLE firmware_events(source_ts_epoch,source_clock,miner_name,code,severity);
        """)
        con.executemany("INSERT INTO operational_events VALUES (?,?,?,?,?,?,?,?)", [
            (1, EPOCH+41, "25", "restart_detected", "unexpected", 2, None, None),
            (2, EPOCH+42, "S19JPRO-26", "restart_detected", "unexpected", 3, None, None),
            (3, EPOCH+20, "S19JPRO-23", "restart_detected", "unexpected", 5, None, None),
            (4, EPOCH+29, "25", "state_transition", None, None, "OK", "OFFLINE"),
        ])
        con.execute("INSERT INTO telemetry_samples VALUES (?,?,?,?,?,?,?,?)",
                    (1, EPOCH+25, "25", "OK", 1, 92, 2100, 81))
        con.execute("INSERT INTO firmware_events VALUES (?,?,?,?,?)",
                    (EPOCH+35, "fixed_utc_offset", "25", "chain_break", "critical"))
    samples, events = tmp_path / "series.csv", tmp_path / "events.csv"
    write_csv(samples, capture.SERIES_HEADER, [
        series("e2_upstream", start=25, end=30),
        series("e2_downstream", start=25, end=30, value=111),
        series("e2_cabinet_air", 25, 40, qty="temperature", unit="degC", value=35, cadence=15),
    ])
    write_csv(events, capture.EVENT_HEADER, [
        events_row("e2_upstream", 29, 29.06), events_row("e2_downstream", 29, 29.06),
    ])
    db_hash = hashlib.sha256(db.read_bytes()).hexdigest()
    monkeypatch.setattr(sys, "argv", ["audit", "--samples", str(samples), "--events", str(events), "--db", str(db)])
    assert capture.main() == 0
    report = json.loads(capsys.readouterr().out)
    assert report["monitor_sample_counts"] == {"M25": 1, "M26": 0}
    assert report["monitor_transitions"][0]["new_state"] == "OFFLINE"
    assert report["native_event_export_provided"]
    assert report["downstream_events_without_monitored_restart"] == []
    assert len(report["episodes"]) == 1
    ep = report["episodes"][0]
    assert ep["miners"] == ["M25", "M26"]
    assert ep["assessment"] == "candidate_upstream"
    assert ep["firmware"][0]["code"] == "chain_break"
    assert ep["telemetry_4028"][0]["chain_w"] == 2100
    assert ep["trend"]["e2_cabinet_air:temperature"]["max"] == 35
    assert report["coverage"]["m26_inlet:temperature"]["covered_s"] == 0
    assert hashlib.sha256(db.read_bytes()).hexdigest() == db_hash


def test_missing_database_is_not_created(tmp_path):
    path = tmp_path / "missing.db"
    with pytest.raises(sqlite3.OperationalError):
        capture.audit([sample("e2_upstream", EPOCH, EPOCH + 5)], [], path, None)
    assert not path.exists()


def test_downstream_event_can_be_reviewed_without_restart(tmp_path):
    db = tmp_path / "empty.db"
    with closing(sqlite3.connect(db)) as con, con:
        con.executescript("""
            CREATE TABLE operational_events(id,occurred_ts,miner_name,event_type,
                classification,current_elapsed,previous_state,new_state);
            CREATE TABLE telemetry_samples(id,observed_ts,miner_name,state,responded,
                rate_ths,chain_power_w_total,max_temp_c);
            CREATE TABLE firmware_events(source_ts_epoch,source_clock,miner_name,code,severity);
        """)
    data = [sample("e2_downstream", EPOCH, EPOCH + 5)]
    events = [dip("e2_downstream", EPOCH + 3, EPOCH + 3.1)]
    report = capture.audit(data, events, db, None)
    assert report["episodes"] == []
    assert len(report["downstream_events_without_monitored_restart"]) == 1
    assert report["monitor_sample_counts"] == {"M25": 0, "M26": 0}
