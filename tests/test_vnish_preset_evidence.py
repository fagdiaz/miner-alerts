from datetime import datetime, timezone

from app.core.event_store import EventStore
from app.telegram.fleet_cards import build_firmware_events_text
from app.vnish.logs import parse_vnish_log_text
from tools.vnish_log_collector import _store_events


NOW = datetime(2026, 12, 10, 22, tzinfo=timezone.utc).timestamp()
MINER = {"name": "23", "host": "test-23", "port": 4028}
KEY = "23|test-23:4028"


def parse(*lines, tab="status", limit=1000):
    return parse_vnish_log_text(
        "\n".join(lines), source_tab=tab, collected_ts=NOW,
        source_utc_offset_hours=0, max_events=limit,
    )


def test_preset_decisions_have_bounded_sanitized_summary_without_switch_duplicate():
    events = parse(
        "[2026/12/10 13:01:00] INFO: Raising preset to 2500 watt ~ 92 TH (temp=77, pwm=100)",
        "[2026/12/10 13:01:00] INFO: Switching preset to 2500 watt ~ 92 TH",
        "[2026/12/10 15:03:00] INFO: Lowering preset to 2150 watt ~ 83 TH (temp=84, pwm=100)",
        "[2026/12/10 15:04:00] INFO: Raising preset to 2500 watt ~ 92 TH (temp=77, pwm=100) secret=xyz",
    )
    assert [event.code for event in events] == ["preset_raised", "preset_lowered"]
    assert all((event.category, event.severity) == ("tuning", "info") for event in events)
    assert "2500 W" in events[0].summary and "77 C" in events[0].summary
    assert "2150 W" in events[1].summary and "84 C" in events[1].summary


def test_preset_does_not_evict_incidents_or_accept_old_and_future_timestamps():
    events = parse(
        "[2026/12/10 13:00:00] WARN: chain break",
        "[1999/12/31 21:00:00] INFO: Lowering preset to 2150 watt ~ 83 TH (temp=84, pwm=100)",
        "[2026/12/01 00:00:00] INFO: Raising preset to 2300 watt ~ 87 TH (temp=78, pwm=100)",
        "[2026/12/11 22:00:00] INFO: Raising preset to 2300 watt ~ 87 TH (temp=78, pwm=100)",
        "[2026/12/10 13:01:00] INFO: Raising preset to 2300 watt ~ 87 TH (temp=78, pwm=100)",
        limit=1,
    )
    assert [event.code for event in events] == ["chain_break", "preset_raised"]


def test_invalid_preset_metrics_are_ignored_and_autotune_success_is_not_in_progress():
    assert not parse(
        "[2026/12/10 13:00:00] INFO: Raising preset to 0 watt ~ 92 TH (temp=77, pwm=100)",
        "[2026/12/10 13:01:00] INFO: Raising preset to 2500 watt ~ 92 TH (temp=77, pwm=120)",
    )
    events = parse("[2026/12/10 13:00:00] INFO: Auto-tune finished successfully", tab="autotune")
    assert [event.code for event in events] == ["autotune_completed"]
    assert events[0].category == "tuning"


def test_collector_dedup_and_firmware_detail_keep_fault_evidence_visible(tmp_path):
    store = EventStore(tmp_path / "tuning.db")
    try:
        events = parse(
            "[2026/12/10 12:00:00] WARN: chain break",
            "[2026/12/10 13:01:00] INFO: Raising preset to 2500 watt ~ 92 TH (temp=77, pwm=100)",
            "[2026/12/10 15:03:00] INFO: Lowering preset to 2150 watt ~ 83 TH (temp=84, pwm=100)",
        )
        opts = dict(miner_key=KEY, miner_name="23", host="test-23")
        assert _store_events(store, events, **opts) == (3, 0, 0)
        assert _store_events(store, events, **opts) == (0, 3, 0)
        assert [row["code"] for row in store.list_firmware_events(miner_key=KEY)] == ["chain_break"]

        detail = build_firmware_events_text(store, [MINER], "23", now_ts=NOW)
        assert "2150 W" in detail and "2500 W" in detail
        assert "intencion" in detail
        assert "chain_break" in detail
        assert "2150 W" not in build_firmware_events_text(store, [MINER], "all", now_ts=NOW)
        stale = build_firmware_events_text(store, [MINER], "23", now_ts=NOW + 7 * 86400)
        assert "2150 W" not in stale and "sin decisiones recientes" in stale
    finally:
        store.close()
