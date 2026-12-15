"""Hermetic tests for Spec 101: VNish settings single-POST serialization, anti-spam, and self-healing."""

from __future__ import annotations

import threading
import time
from types import SimpleNamespace
from unittest import mock

import pytest

from app.governance.thermal_guard import (
    ACTION_EMERGENCY_DOWNSTEP,
    ACTION_THERMAL_UNCLAMP,
    process_emergency_thermal_guard,
)
from app.hardware import chain_collector
from app.hardware.chain_collector import evaluate_firmware_corruption_self_heal
from app.vnish import client as vnish_client


def test_safe_set_preset_and_fan_sends_single_atomic_post():
    mock_resp = mock.MagicMock(status_code=200)
    mock_resp.json.return_value = {"restart_required": False}
    with (
        mock.patch.object(vnish_client, "unlock_miner", return_value=(True, "tok123", None)) as m_unlock,
        mock.patch.object(vnish_client, "lock_miner", return_value=(True, None)) as m_lock,
        mock.patch.object(vnish_client.requests, "post", return_value=mock_resp) as m_post,
    ):
        ok, err = vnish_client.safe_set_preset_and_fan(
            "192.168.100.24",
            "pw",
            "2000",
            fan_duty=100,
            clamp_top_preset=True,
            top_preset="2000",
            min_preset="1740",
        )
        assert ok is True
        assert err is None
        m_unlock.assert_called_once()
        m_lock.assert_called_once()
        m_post.assert_called_once()
        payload = m_post.call_args.kwargs["json"]["miner"]
        assert payload["overclock"]["preset"] == "2000"
        assert payload["overclock"]["preset_switcher"]["top_preset"] == "2000"
        assert payload["overclock"]["preset_switcher"]["min_preset"] == "1740"
        assert payload["cooling"] == {"mode": {"name": "manual", "param": 100}}


def test_safe_set_preset_and_fan_omits_cooling_when_none():
    mock_resp = mock.MagicMock(status_code=200)
    with (
        mock.patch.object(vnish_client, "unlock_miner", return_value=(True, "tok", None)),
        mock.patch.object(vnish_client, "lock_miner", return_value=(True, None)),
        mock.patch.object(vnish_client.requests, "post", return_value=mock_resp) as m_post,
    ):
        ok, err = vnish_client.safe_set_preset_and_fan("192.168.100.24", "pw", "2000", fan_duty=None)
        assert ok is True
        assert err is None
        payload = m_post.call_args.kwargs["json"]["miner"]
        assert "overclock" in payload
        assert "cooling" not in payload


def test_per_host_settings_lock_serializes_concurrent_writes():
    events = []
    entered = threading.Event()
    release = threading.Event()

    def slow_unlock(host, pw, timeout=2.5):
        events.append(("unlock_start", threading.current_thread().name))
        if threading.current_thread().name == "t1":
            entered.set()
            release.wait(timeout=2.0)
        return True, "tok", None

    mock_resp = mock.MagicMock(status_code=200)
    with (
        mock.patch.object(vnish_client, "unlock_miner", side_effect=slow_unlock),
        mock.patch.object(vnish_client, "lock_miner", side_effect=lambda *a, **k: (events.append(("lock", threading.current_thread().name)) or (True, None))),
        mock.patch.object(vnish_client.requests, "post", return_value=mock_resp),
    ):
        t1 = threading.Thread(target=vnish_client.safe_set_miner_preset, args=("192.168.100.99", "pw", "2000"), name="t1")
        t2 = threading.Thread(target=vnish_client.safe_set_fan_duty, args=("192.168.100.99", "pw", 100), name="t2")
        t1.start()
        assert entered.wait(timeout=2.0)
        t2.start()
        time.sleep(0.05)
        # t2 must still be waiting on the host lock while t1 holds it
        assert ("unlock_start", "t2") not in events
        release.set()
        t1.join(timeout=2.0)
        t2.join(timeout=2.0)
        assert events.index(("lock", "t1")) < events.index(("unlock_start", "t2"))


def test_thermal_guard_downstep_uses_single_atomic_post_and_skips_fan_at_100():
    miner = {"name": "S19JPRO-24", "host": "192.168.100.24", "max_hardware_preset": "2500W"}
    state = SimpleNamespace(
        balancer_preset="2150",
        vnish_discovered_preset="2150",
        vnish_discovered_top_preset="2500",
        governor_duty=100,
        governor_last_power_w=2148.0,
        last_thermal_downstep_ts=0.0,
        last_thermal_pause_ts=0.0,
        thermal_pause_until_ts=None,
        thermal_lockout_until_ts=None,
        thermal_resume_preset=None,
    )
    cfg = {"emergency_thermal_protection_enabled": True}
    with mock.patch("app.vnish.client.safe_set_preset_and_fan", return_value=(True, None)) as m_combined:
        action = process_emergency_thermal_guard(
            miner, state, 86.0, cfg, 10000.0, "pw",
            send_telegram_fn=mock.MagicMock(), log_fn=mock.MagicMock(),
            bot_token="t", chat_id="c",
        )
        assert action == ACTION_EMERGENCY_DOWNSTEP
        m_combined.assert_called_once()
        # Fan already at 100% -> fan_duty is None so cooling section is omitted
        assert m_combined.call_args.kwargs["fan_duty"] is None


def test_thermal_guard_unclamp_applies_backoff_on_http_500():
    miner = {"name": "S19JPRO-24", "host": "192.168.100.24", "max_hardware_preset": "2500W"}
    state = SimpleNamespace(
        balancer_preset="2000",
        vnish_discovered_preset="2000",
        vnish_discovered_top_preset="2000",
        governor_duty=100,
        governor_last_power_w=1998.0,
        last_thermal_downstep_ts=1000.0,
        last_thermal_pause_ts=0.0,
        thermal_pause_until_ts=None,
        thermal_lockout_until_ts=9000.0,  # expired at now=10000
        thermal_resume_preset=None,
    )
    cfg = {"emergency_thermal_protection_enabled": True, "thermal_unclamp_retry_backoff_seconds": 900.0}
    mock_set_preset = mock.MagicMock(return_value=(False, "http_status_500"))
    mock_tg = mock.MagicMock()

    act = process_emergency_thermal_guard(
        miner, state, 79.0, cfg, 10000.0, "pw",
        safe_set_preset_fn=mock_set_preset,
        send_telegram_fn=mock_tg, log_fn=mock.MagicMock(),
        bot_token="t", chat_id="c",
    )
    assert act == ACTION_THERMAL_UNCLAMP
    assert state.thermal_lockout_until_ts == 10900.0
    # Next tick 30s later must NOT hammer UNCLAMP again because backoff is active
    mock_set_preset.reset_mock()
    act2 = process_emergency_thermal_guard(
        miner, state, 79.0, cfg, 10030.0, "pw",
        safe_set_preset_fn=mock_set_preset,
        send_telegram_fn=mock_tg, log_fn=mock.MagicMock(),
        bot_token="t", chat_id="c",
    )
    assert act2 is None
    mock_set_preset.assert_not_called()


@pytest.mark.parametrize(
    "overrides,expected_ok,expected_prefix",
    [
        ({}, True, "self_heal_approved"),
        ({"issue_code": "http_500_error"}, False, "non_parse_corruption"),
        ({"config": {"firmware_corruption_auto_reboot_enabled": False}}, False, "auto_reboot_disabled"),
        ({"streak": 1}, False, "awaiting_confirmation_1_of_2"),
        ({"process_uptime_s": 500.0}, False, "startup_guard_active"),
        ({"qa_mode": True, "qa_allow_actions": False}, False, "blocked_qa"),
        ({"gov_allowed": False, "gov_reason": "reboots_disabled"}, False, "blocked_governance:reboots_disabled"),
        ({"in_maintenance": True}, False, "blocked_maintenance"),
        ({"last_fleet_repair_ts": 9900.0}, False, "blocked_fleet_stagger"),
        ({"recent_miner_repairs_24h": [6000.0]}, False, "blocked_cooldown"),
        ({"recent_miner_repairs_24h": [100.0, 200.0]}, False, "blocked_24h_budget"),
    ],
)
def test_evaluate_firmware_corruption_self_heal_all_gates(overrides, expected_ok, expected_prefix):
    base = dict(
        issue_code="duplicate_field_error",
        streak=2,
        now_ts=10000.0,
        config={"firmware_corruption_auto_reboot_enabled": True, "startup_guard_seconds": 600},
        qa_mode=False,
        qa_allow_actions=False,
        gov_allowed=True,
        gov_reason="ok",
        process_uptime_s=1000.0,
        in_maintenance=False,
        recent_miner_repairs_24h=[],
        last_fleet_repair_ts=0.0,
    )
    base.update(overrides)
    ok, reason = evaluate_firmware_corruption_self_heal(**base)
    assert ok is expected_ok
    assert reason.startswith(expected_prefix)


def test_chain_collector_self_heal_full_lifecycle_and_no_spam():
    # Reset module-level states cleanly
    chain_collector._SETTINGS_HEALTH_TIMESTAMPS.clear()
    chain_collector._SETTINGS_CORRUPTION_ALERTS.clear()
    chain_collector._SETTINGS_CORRUPTION_STREAKS.clear()
    chain_collector._SETTINGS_CORRUPTION_REPAIR_HISTORY.clear()
    chain_collector._SETTINGS_CORRUPTION_PENDING_VERIFY.clear()
    chain_collector._LAST_FLEET_CORRUPTION_REPAIR_TS = 0.0
    chain_collector._COLLECTOR_PROCESS_START_TS = 1000.0

    miners = [{"name": "S19JPRO-24", "host": "192.168.100.24"}]
    cfg = {
        "vnish_api_password": "pw",
        "hashcore": {"enabled": True},
        "firmware_corruption_auto_reboot_enabled": True,
        "firmware_corruption_confirm_checks": 2,
    }
    fake_store = mock.MagicMock(available=True)
    tg_calls = []

    def fake_tg(*args, **kwargs):
        tg_calls.append((args, kwargs))

    with (
        mock.patch("app.vnish.chain_collector.fetch_miner_chains", return_value=(False, [], "skip")),
        mock.patch.object(chain_collector, "_send_telegram", side_effect=fake_tg),
        mock.patch.object(chain_collector, "_log"),
        mock.patch("app.vnish.check_miner_settings_health") as m_health,
        mock.patch("app.vnish.get_miner_status", return_value=(True, {"miner_state": "stopped", "restart_required": False}, None)),
        mock.patch("app.vnish.safe_resume_mining", return_value=(True, None)) as m_resume,
        mock.patch("app.network.hashcore_client.run_hashcore_cli", return_value=(True, "ok")) as m_hc,
        mock.patch("time.time") as m_time,
    ):
        # Check 1 (t=2000): streak=1 -> sends 1 alert WITHOUT is_command=True and WITH attention_key, NO reboot yet
        m_time.return_value = 2000.0
        m_health.return_value = (False, "duplicate_field_error", "Could not parse file /config/cgminer.conf")
        chain_collector._async_collect_chain_telemetry(
            miners, fake_store, config=cfg, bot_token="tok", chat_id="123"
        )
        m_hc.assert_not_called()
        assert len(tg_calls) == 1
        assert "is_command" not in tg_calls[0][1]
        assert "raid" not in tg_calls[0][1]
        assert tg_calls[0][1].get("attention_key") == "firmware_corrupt_24"

        # Check 2 (t=2310, >300s later): streak=2 -> triggers Hashcore reboot automatically!
        m_time.return_value = 2310.0
        chain_collector._async_collect_chain_telemetry(
            miners, fake_store, config=cfg, bot_token="tok", chat_id="123"
        )
        m_hc.assert_called_once()
        assert m_hc.call_args.args[2] == "reboot"
        assert "S19JPRO-24" in chain_collector._SETTINGS_CORRUPTION_PENDING_VERIFY
        assert any("AUTO-REPARACIÓN DE FIRMWARE" in c[0][2] for c in tg_calls)

        # Check 3 (t=2650, post-reboot): healthy HTTP 200 + stopped -> resumes mining & verifies self-heal!
        m_time.return_value = 2650.0
        m_health.return_value = (True, None, None)
        chain_collector._async_collect_chain_telemetry(
            miners, fake_store, config=cfg, bot_token="tok", chat_id="123"
        )
        m_resume.assert_called_once()
        assert "S19JPRO-24" not in chain_collector._SETTINGS_CORRUPTION_PENDING_VERIFY
        assert any("AUTO-REPARACIÓN VERIFICADA" in c[0][2] for c in tg_calls)


def test_chain_collector_respects_keyed_states_governance_and_http500_reset():
    from app.governance.intervention_policy import InterventionGovernance

    chain_collector._SETTINGS_HEALTH_TIMESTAMPS.clear()
    chain_collector._SETTINGS_CORRUPTION_ALERTS.clear()
    chain_collector._SETTINGS_CORRUPTION_STREAKS.clear()
    chain_collector._SETTINGS_CORRUPTION_REPAIR_HISTORY.clear()
    chain_collector._SETTINGS_CORRUPTION_PENDING_VERIFY.clear()
    chain_collector._LAST_FLEET_CORRUPTION_REPAIR_TS = 0.0
    chain_collector._COLLECTOR_PROCESS_START_TS = 1000.0

    miners = [{"name": "S19JPRO-24", "host": "192.168.100.24"}]
    cfg = {
        "vnish_api_password": "pw",
        "hashcore": {"enabled": True},
        "firmware_corruption_auto_reboot_enabled": True,
        "firmware_corruption_confirm_checks": 2,
        "startup_guard_seconds": 600,
    }
    fake_store = mock.MagicMock(available=True)
    keyed_states = {
        "S19JPRO-24|192.168.100.24:4028": SimpleNamespace(is_shutdown_maintenance=True, snooze_until_ts=0.0)
    }
    state_lock = threading.Lock()

    with (
        mock.patch("app.vnish.chain_collector.fetch_miner_chains", return_value=(False, [], "skip")),
        mock.patch.object(chain_collector, "_send_telegram"),
        mock.patch.object(chain_collector, "_log"),
        mock.patch("app.vnish.check_miner_settings_health") as m_health,
        mock.patch("app.network.hashcore_client.run_hashcore_cli", return_value=(True, "ok")) as m_hc,
        mock.patch("time.time") as m_time,
    ):
        # 1) Generic http_500_error + 1 duplicate_field_error must NOT reach streak=2
        m_time.return_value = 2000.0
        m_health.return_value = (False, "http_500_error", "HTTP 500")
        chain_collector._async_collect_chain_telemetry(miners, fake_store, config=cfg)
        assert chain_collector._SETTINGS_CORRUPTION_STREAKS["S19JPRO-24"] == 0

        m_time.return_value = 2310.0
        m_health.return_value = (False, "duplicate_field_error", "parse error")
        chain_collector._async_collect_chain_telemetry(miners, fake_store, config=cfg)
        assert chain_collector._SETTINGS_CORRUPTION_STREAKS["S19JPRO-24"] == 1
        m_hc.assert_not_called()

        # 2) Streak=2 with maintenance state keyed by 'name|host:port' must block reboot (P0-2)
        m_time.return_value = 2620.0
        chain_collector._async_collect_chain_telemetry(
            miners, fake_store, config=cfg, states=keyed_states, state_lock=state_lock
        )
        m_hc.assert_not_called()

        # 3) Clear maintenance, disable InterventionGovernance (Vnish Libre) -> must block reboot (P0-1)
        keyed_states["S19JPRO-24|192.168.100.24:4028"].is_shutdown_maintenance = False
        m_time.return_value = 2930.0
        with mock.patch.object(
            chain_collector,
            "_resolve_live_intervention_gov",
            return_value=InterventionGovernance(master_enabled=False, disabled_reason="vnish_libre"),
        ):
            chain_collector._async_collect_chain_telemetry(
                miners, fake_store, config=cfg, states=keyed_states, state_lock=state_lock
            )
        m_hc.assert_not_called()
