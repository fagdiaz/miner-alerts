"""097: deterministic attention/delivery contracts; no live Telegram or ASIC IO."""
import datetime
import json
import queue
import threading
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.core import config as config_module
from app.core import pipeline
from app.core.event_store import EventStore
from app.telegram import sender
from app.telegram.attention import AttentionJournal, BatchReceipt, bounded_seconds, is_routine
from app.telegram.daily_digest import ARGENTINA_TZ, fetch_daily_digest_metrics, format_daily_digest


def observe(journal, now, state="LOW", key="m", **kwargs):
    return journal.observe(key, name=key, state=state, now=now, rate=0, boards=0,
                           expected=3, excluded=False, **kwargs)


def test_low_hashboard_share_timer_and_healthy_requires_two_minutes(tmp_path):
    journal = AttentionJournal(tmp_path / "attention.json")
    for now in range(0, 600, 30):
        assert observe(journal, now, "LOW" if now % 60 else "HASHBOARD") is None
    key, message = observe(journal, 600)
    assert "10 min" in message and "Acción:" in message and "no está confirmada" in message
    assert journal.reserve(key, 600)
    journal.receipt(key, True, 601)
    assert observe(journal, 630, "OK") is None
    observe(journal, 720, "OK")
    assert not journal.data["issues"]["m"].get("closed_at")
    observe(journal, 750, "OK")
    assert journal.data["issues"]["m"]["closed_at"] == 750
    observe(journal, 780)
    assert journal.data["issues"]["m"]["since"] == 780


def test_short_native_restart_recovers_without_push(tmp_path):
    journal = AttentionJournal(tmp_path / "attention.json")
    for now in range(0, 540, 30):
        assert observe(journal, now) is None
    for now in range(540, 690, 30):
        observe(journal, now, "OK")
    assert journal.summary(690)["resolved"] == 1
    assert not journal.summary(690)["open"]


def test_offline_five_minutes_independent_miners(tmp_path):
    journal = AttentionJournal(tmp_path / "attention.json")
    for now in range(0, 300, 30):
        assert observe(journal, now, "OFFLINE") is None
    assert observe(journal, 300, "OFFLINE") is not None
    assert observe(journal, 300, "OFFLINE", key="other") is None


def test_gap_is_not_sustained_evidence(tmp_path):
    journal = AttentionJournal(tmp_path / "attention.json")
    observe(journal, 0)
    assert observe(journal, 1000) is None
    assert journal.data["issues"]["m"]["since"] == 1000


def test_confirmed_incident_and_delivery_survive_reload_grace(tmp_path):
    path = tmp_path / "attention.json"
    journal = AttentionJournal(path)
    for now in range(0, 601, 30):
        notice = observe(journal, now)
    key = notice[0]
    assert journal.reserve(key, 600)
    journal.receipt(key, True, 601)
    reloaded = AttentionJournal(path)
    observe(reloaded, 700, "OK", suspended=True)
    assert not reloaded.data["issues"]["m"].get("closed_at")
    assert observe(reloaded, 1300)[0] == key
    assert not reloaded.reserve(key, 1300)
    assert reloaded.reserve(key, 601 + 21600)


def test_snooze_maintenance_close_notification_episode_only(tmp_path):
    journal = AttentionJournal(tmp_path / "attention.json")
    observe(journal, 0)
    journal.observe("m", name="m", state="LOW", now=30, rate=0, boards=0, expected=3, excluded=True)
    assert journal.data["issues"]["m"]["closure"] == "maintenance"
    assert observe(journal, 600) is None


@pytest.mark.parametrize("bad", [None, -1, 0, "invalid", float("nan"), float("inf"), 99999])
def test_invalid_thresholds_do_not_silence_alerts(bad):
    assert bounded_seconds({"seconds": bad}, "seconds", 300) == 300


def test_receipt_failure_is_retryable_without_every_tick_spam(tmp_path):
    path = tmp_path / "attention.json"
    journal = AttentionJournal(path)
    assert journal.reserve("digest:test", 1000)
    journal.receipt("digest:test", False, 1001)
    reloaded = AttentionJournal(path)
    assert not reloaded.delivered("digest:test")
    assert not reloaded.reserve("digest:test", 1299)
    assert reloaded.reserve("digest:test", 1300)
    reloaded.receipt("digest:test", True, 1301)
    assert AttentionJournal(path).delivered("digest:test")


def test_batch_receipt_requires_all_parts_and_fails_once():
    results = []
    receipt = BatchReceipt(3, results.append)
    receipt(True)
    receipt(True)
    assert results == []
    receipt(False)
    receipt(True)
    assert results == [False]
    results.clear()
    receipt = BatchReceipt(2, results.append)
    receipt(True)
    receipt(True)
    receipt(True)
    assert results == [True]


def test_concurrent_reservations_admit_one_message(tmp_path):
    journal = AttentionJournal(tmp_path / "attention.json")
    barrier = threading.Barrier(8)
    results = []
    def reserve():
        barrier.wait()
        results.append(journal.reserve("critical", 1000))
    threads = [threading.Thread(target=reserve) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sum(results) == 1
    assert json.loads(journal.path.read_text())["version"] == 1


def test_windows_transient_replace_retries_without_disabling_policy(monkeypatch, tmp_path):
    from pathlib import Path
    original = Path.replace
    calls = []
    def transient(path, target):
        calls.append(path)
        if len(calls) < 3:
            raise PermissionError("temporary scanner lock")
        return original(path, target)
    monkeypatch.setattr(Path, "replace", transient)
    monkeypatch.setattr("app.telegram.attention.time.sleep", lambda _: None)
    journal = AttentionJournal(tmp_path / "attention.json")
    assert journal.reserve("test", 1000) and journal.healthy
    assert len(calls) == 3


def test_offline_escalation_not_hidden_by_previous_degraded_notice(tmp_path):
    journal = AttentionJournal(tmp_path / "attention.json")
    for now in range(0, 601, 30):
        notice = observe(journal, now)
    assert journal.reserve(notice[0], 600)
    journal.receipt(notice[0], True, 601)
    for now in range(630, 931, 30):
        offline_notice = observe(journal, now, "OFFLINE")
    assert offline_notice[0] != notice[0]
    assert journal.reserve(offline_notice[0], 930)


def test_new_physical_hazard_after_recovery_not_hidden_for_six_hours(tmp_path):
    journal = AttentionJournal(tmp_path / "attention.json")
    key = journal.observe_hazard("m", "CRITICAL_HEAT", 1000)
    assert journal.reserve(key, 1000)
    journal.receipt(key, True, 1001)
    assert journal.observe_hazard("m", "CRITICAL_HEAT", 1030) == key
    for now in range(1060, 1181, 30):
        assert journal.observe_hazard("m", "SATURATED", now) is None
    new_key = journal.observe_hazard("m", "CRITICAL_HEAT", 1210)
    assert new_key != key and journal.reserve(new_key, 1210)
    fan_key = journal.observe_hazard("m", "FAN_DEFECT", 1240)
    assert journal.reserve(fan_key, 1240)


def test_summary_retains_multiple_recoveries_same_miner_and_routine_counts(tmp_path):
    journal = AttentionJournal(tmp_path / "attention.json")
    for base in (1000, 2000):
        observe(journal, base)
        for now in range(base + 30, base + 151, 30):
            observe(journal, now, "OK")
    journal.defer("POWER_CHANGE", 1000)
    journal.defer("POWER_CHANGE", 2000)
    summary = AttentionJournal(journal.path).summary(2100)
    assert summary["resolved"] == 2 and summary["consolidated"]["POWER_CHANGE"] == 2


@pytest.mark.parametrize("kind,reason,cooling,routine", [
    ("POWER_CHANGE", "any", None, True), ("LOW_HASHRATE", "m", None, True),
    ("COOLING_WARNING", "m", "SATURATED", True), ("COOLING_WARNING", "m", "CRITICAL_HEAT", False),
    ("COOLING_WARNING", "m", "FAN_DEFECT", False), ("COOLING_WARNING", "legacy", None, False),
    ("ERROR", "unknown", None, False), ("REBOOT", "correlated_restart_A", None, False),
    ("REBOOT", "auto_restart", None, True), ("STATUS", "fleet_restored", None, True),
    ("STATUS", "unknown", None, False), ("THERMAL_GUARD", "thermal_pause_m", None, False),
    ("THERMAL_GUARD", "thermal_resume_m", None, True),
])
def test_explicit_routing_fail_open(kind, reason, cooling, routine):
    assert is_routine(kind, reason, cooling_status=cooling) is routine


def setup_sender(monkeypatch, tmp_path, maxsize=30):
    from app import miner_monitor
    outbound = queue.Queue(maxsize=maxsize)
    monkeypatch.setattr(miner_monitor, "_TELEGRAM_QUEUE", outbound)
    monkeypatch.setattr(sender, "_TELEGRAM_QUEUE", outbound)
    monkeypatch.setattr(config_module, "_GLOBAL_LOADED_CONFIG", {
        "telegram_attention_enabled": True, "event_store_path": str(tmp_path / "events.db")})
    return outbound


def test_routines_deferred_commands_and_unknown_errors_admitted(monkeypatch, tmp_path):
    outbound = setup_sender(monkeypatch, tmp_path)
    sender.send_telegram("fake", "fake", "routine", "POWER_CHANGE")
    assert outbound.empty()
    sender.send_telegram("fake", "fake", "command", "POWER_CHANGE", is_command=True)
    sender.send_telegram("fake", "fake", "urgent", "ERROR")
    assert outbound.qsize() == 2
    assert len(outbound.get_nowait()) == 15  # legacy queue contract


@pytest.mark.parametrize("raw", ["not json", "[]", '{"version":1,"issues":{},"deliveries":{},"routine":[]}'])
def test_corrupt_journal_fails_open(monkeypatch, tmp_path, raw):
    (tmp_path / "telegram_attention.json").write_text(raw)
    outbound = setup_sender(monkeypatch, tmp_path)
    sender.send_telegram("fake", "fake", "fault", "LOW_HASHRATE")
    assert outbound.qsize() == 1


def test_unwritable_journal_fails_open(monkeypatch, tmp_path):
    outbound = setup_sender(monkeypatch, tmp_path)
    def fail(_):
        raise PermissionError("denied")
    monkeypatch.setattr(AttentionJournal, "_save", fail)
    sender.send_telegram("fake", "fake", "fault", "HASHBOARD")
    assert outbound.qsize() == 1


def test_queue_full_not_marked_delivered_and_callback_outside_queue_lock(monkeypatch, tmp_path):
    outbound = setup_sender(monkeypatch, tmp_path, maxsize=1)
    outbound.put(("occupied",))
    results = []
    def receipt(success):
        assert not sender._TELEGRAM_QUEUE_LOCK.locked()
        results.append(success)
    sender.send_telegram("fake", "fake", "digest", "DIGEST", delivery_callback=receipt)
    assert results == [False] and outbound.qsize() == 1


class StopWorker(BaseException):
    pass


@pytest.mark.parametrize("failure", [False, True])
def test_worker_confirms_whole_batch_only_after_transport(monkeypatch, tmp_path, failure):
    outbound = setup_sender(monkeypatch, tmp_path)
    results = []
    sender.send_telegram("fake", "fake", "x" * 5000, "DIGEST", delivery_callback=results.append)
    items = [outbound.get_nowait() for _ in range(outbound.qsize())]
    assert len(items) == 2 and results == []
    source = Mock(get=Mock(side_effect=[*items, StopWorker()]), qsize=Mock(return_value=0))
    monkeypatch.setattr(sender, "get_telegram_session", Mock())
    def transport(*args, **kwargs):
        if transport.calls == 0:
            assert results == []
        transport.calls += 1
        return None if failure and transport.calls == 2 else SimpleNamespace(status_code=200)
    transport.calls = 0
    monkeypatch.setattr(sender, "post_message", transport)
    with pytest.raises(StopWorker):
        sender.telegram_sender_worker("fake", source, False)
    assert results == [not failure]


def test_critical_heat_and_fan_fault_have_independent_delivered_slots(monkeypatch, tmp_path):
    outbound = setup_sender(monkeypatch, tmp_path)
    def notify(status):
        sender.send_telegram("fake", "fake", "critical", "COOLING_WARNING", "cooling_m", cooling_status=status)
    notify("SATURATED")
    assert outbound.empty()
    notify("CRITICAL_HEAT")
    item = outbound.get_nowait()
    item[15](True)
    notify("CRITICAL_HEAT")
    assert outbound.empty()
    notify("FAN_DEFECT")
    assert outbound.qsize() == 1


def test_digest_no_data_does_not_claim_healthy_or_nominal(tmp_path):
    metrics = fetch_daily_digest_metrics(tmp_path / "missing.db", [{"name": "m", "host": "fake", "port": 4028}])
    text = format_daily_digest(metrics)
    assert "100.0%" not in text and "Nominal" not in text
    assert "Salud actual no verificada" in text and "sin muestras" in text


def test_digest_repeated_restarts_require_planned_intervention(tmp_path):
    store = EventStore(tmp_path / "events.db")
    try:
        for now in (900, 920, 940):
            store.record_event(occurred_ts=now, miner_name="M26", event_type="restart_detected", severity="warning", summary="test")
        metrics = fetch_daily_digest_metrics(store.path, [], now_ts=1000)
        text = format_daily_digest(metrics)
        assert "Revisión programable" in text and "3 reinicios" in text
        assert "PSU" in text and "sin confirmar" in " ".join(text.split())
    finally:
        store.close()


def test_posttick_digest_waits_for_receipt_and_queries_outside_state_lock(monkeypatch, tmp_path):
    from app.telegram.attention import get_delivery_journal
    now = datetime.datetime(2026, 11, 16, 22, 1, tzinfo=ARGENTINA_TZ)
    context = SimpleNamespace(config={"event_store_path": str(tmp_path / "events.db"),
        "daily_digest_time": "22:00", "chain_telemetry_enabled": False,
        "chain_predictive_enabled": False}, bot_token="fake", chat_id="fake",
        qa_mode=False, qa_notify=False, miners=[], state_lock=threading.RLock(),
        state_manager=Mock(), event_store=None, last_daily_digest_date=None)
    monkeypatch.setattr(pipeline, "_LAST_DAILY_DIGEST_DATE", None)
    monkeypatch.setattr(pipeline, "argentina_now", lambda: now)
    sent = Mock()
    monkeypatch.setattr(pipeline, "send_telegram", sent)
    def metrics(**kwargs):
        assert not context.state_lock._is_owned()
        return {"data_status": "unavailable"}
    monkeypatch.setattr("app.telegram.daily_digest.fetch_daily_digest_metrics", metrics)
    tick = {"states": {}, "first_tick": False}
    hook = pipeline.PostTickHook()
    hook.execute(context, 1, now.timestamp(), tick)
    assert sent.call_count == 1 and context.last_daily_digest_date is None
    hook.execute(context, 2, now.timestamp() + 30, tick)
    assert sent.call_count == 1
    sent.call_args.kwargs["delivery_callback"](True)
    assert get_delivery_journal(context.config).delivered("digest:2026-11-16@22:00")
    hook.execute(context, 3, now.timestamp() + 60, tick)
    assert context.last_daily_digest_date == "2026-11-16@22:00" and sent.call_count == 1
