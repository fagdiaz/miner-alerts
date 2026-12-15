from __future__ import annotations

import logging
import re
import threading
from typing import Any, Dict, List, Optional, Tuple

import requests

_LOGGER = logging.getLogger(__name__)

DEFAULT_HTTP_TIMEOUT = 2.5  # Seconds per request (R2 constraint)

# Serialización por host para evitar colisiones concurrentes sobre /config/cgminer.conf
_HOST_SETTINGS_LOCKS_GUARD = threading.Lock()
_HOST_SETTINGS_LOCKS: Dict[str, threading.Lock] = {}


def _get_host_settings_lock(host: str) -> threading.Lock:
    # Host de minero -> obtiene o crea lock exclusivo por IP -> serializa escrituras /api/v1/settings
    key = str(host or "").strip()
    with _HOST_SETTINGS_LOCKS_GUARD:
        lock = _HOST_SETTINGS_LOCKS.get(key)
        if lock is None:
            lock = threading.Lock()
            _HOST_SETTINGS_LOCKS[key] = lock
        return lock


def mask_secret(secret: Optional[str]) -> str:
    """Mask sensitive passwords or authentication tokens for safe logging."""
    if not secret:
        return "None"
    return "***"


def unlock_miner(
    host: str,
    password: str,
    timeout: float = DEFAULT_HTTP_TIMEOUT,
    session: Optional[requests.Session] = None,
) -> Tuple[bool, Optional[str], Optional[str]]:
    """
    Authenticate against Vnish REST API and obtain session token.
    
    Returns: (success: bool, token: Optional[str], error_message: Optional[str])
    """
    url = f"http://{host}/api/v1/unlock"
    payload = {"pw": password}
    requester = session or requests
    try:
        resp = requester.post(url, json=payload, timeout=timeout)
        if resp.status_code == 200:
            try:
                data = resp.json()
                token = data.get("token")
                if token:
                    return True, str(token), None
                return False, None, "missing_token_in_response"
            except Exception as parse_err:
                return False, None, f"json_decode_error: {parse_err}"
        elif resp.status_code == 401:
            auth_header = resp.headers.get("WWW-Authenticate", "")
            server_header = resp.headers.get("Server", "")
            if "antMiner" in auth_header or "Digest" in auth_header or "lighttpd" in server_header.lower():
                return False, None, "stock_firmware_fallback_detected"
            return False, None, "unauthorized_invalid_password"
        else:
            return False, None, f"http_status_{resp.status_code}"
    except requests.exceptions.Timeout:
        return False, None, "connection_timeout"
    except requests.exceptions.ConnectionError:
        return False, None, "connection_refused_or_offline"
    except Exception as exc:
        return False, None, f"request_error: {type(exc).__name__}"


def lock_miner(
    host: str,
    token: Optional[str],
    timeout: float = DEFAULT_HTTP_TIMEOUT,
    session: Optional[requests.Session] = None,
) -> bool:
    """
    Close authenticated session on Vnish miner.
    
    Returns: True if locked successfully or if token was empty.
    """
    if not token:
        return True
    url = f"http://{host}/api/v1/lock"
    headers = {"Authorization": f"Bearer {token}"}
    requester = session or requests
    try:
        resp = requester.post(url, headers=headers, timeout=timeout)
        return resp.status_code == 200
    except Exception:
        return False


def get_cooling_settings(
    host: str,
    token: str,
    timeout: float = DEFAULT_HTTP_TIMEOUT,
    session: Optional[requests.Session] = None,
) -> Tuple[bool, Optional[Dict[str, Any]], Optional[str]]:
    """
    Retrieve cooling settings from /api/v1/settings.
    
    Returns: (success: bool, cooling_dict: Optional[dict], error_message: Optional[str])
    """
    url = f"http://{host}/api/v1/settings"
    headers = {"Authorization": f"Bearer {token}"}
    requester = session or requests
    try:
        resp = requester.get(url, headers=headers, timeout=timeout)
        if resp.status_code == 200:
            data = resp.json()
            cooling = data.get("miner", {}).get("cooling")
            return True, cooling, None
        return False, None, f"http_status_{resp.status_code}"
    except requests.exceptions.Timeout:
        return False, None, "connection_timeout"
    except Exception as exc:
        return False, None, f"request_error: {type(exc).__name__}"


def set_manual_fan_duty(
    host: str,
    token: str,
    duty_percent: int,
    timeout: float = DEFAULT_HTTP_TIMEOUT,
    session: Optional[requests.Session] = None,
) -> Tuple[bool, Optional[str]]:
    """
    Set fan speed duty cycle in manual mode.
    Duty is clamped between 30% (hardware minimum) and 100% (maximum).
    
    Returns: (success: bool, error_message: Optional[str])
    """
    clamped_duty = max(30, min(100, int(duty_percent)))
    url = f"http://{host}/api/v1/settings"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    payload = {
        "miner": {
            "cooling": {
                "mode": {
                    "name": "manual",
                    "param": clamped_duty,
                }
            }
        }
    }
    requester = session or requests
    try:
        resp = requester.post(url, headers=headers, json=payload, timeout=timeout)
        if resp.status_code == 200:
            return True, None
        return False, f"http_status_{resp.status_code}"
    except requests.exceptions.Timeout:
        return False, "connection_timeout"
    except Exception as exc:
        return False, f"request_error: {type(exc).__name__}"


def safe_set_fan_duty(
    host: str,
    password: str,
    duty_percent: int,
    timeout: float = DEFAULT_HTTP_TIMEOUT,
) -> Tuple[bool, Optional[str]]:
    # Solicitud de PWM manual -> serializa por host, autentica y aplica cooling -> (ok, err)
    with _get_host_settings_lock(host):
        token = None
        try:
            ok, token, err = unlock_miner(host, password, timeout=timeout)
            if not ok or not token:
                return False, f"unlock_failed: {err}"
            return set_manual_fan_duty(host, token, duty_percent, timeout=timeout)
        finally:
            if token:
                try:
                    lock_miner(host, token, timeout=timeout)
                except Exception:
                    pass


def get_summary_cooling(
    host: str,
    timeout: float = DEFAULT_HTTP_TIMEOUT,
    session: Optional[requests.Session] = None,
) -> Tuple[bool, Optional[Dict[str, Any]], Optional[str]]:
    """
    Read unauthenticated cooling summary from /api/v1/summary.
    
    Returns: (success: bool, cooling_dict: Optional[dict], error_message: Optional[str])
    """
    url = f"http://{host}/api/v1/summary"
    requester = session or requests
    try:
        resp = requester.get(url, timeout=timeout)
        if resp.status_code == 200:
            data = resp.json()
            cooling = data.get("miner", {}).get("cooling")
            return True, cooling, None
        return False, None, f"http_status_{resp.status_code}"
    except requests.exceptions.Timeout:
        return False, None, "connection_timeout"
    except Exception as exc:
        return False, None, f"request_error: {type(exc).__name__}"


def read_miner_status_summary(
    host: str,
    timeout: float = DEFAULT_HTTP_TIMEOUT,
    session: Optional[requests.Session] = None,
) -> Tuple[bool, Optional[Dict[str, Any]], Optional[str]]:
    """
    Read unauthenticated miner status and operational summary from /api/v1/summary.
    
    Used by autotune stall watchdog (Spec 078) to monitor live miner_state,
    continuous state duration (miner_state_time), and realtime hashrate.
    
    Returns: (success: bool, summary_dict: Optional[dict], error_message: Optional[str])
    """
    url = f"http://{host}/api/v1/summary"
    requester = session or requests
    try:
        resp = requester.get(url, timeout=timeout)
        if resp.status_code == 200:
            data = resp.json()
            m = data.get("miner", {})
            mst = m.get("miner_status", {})
            state = mst.get("miner_state", "")
            state_time = int(mst.get("miner_state_time", 0))
            hr_realtime = float(m.get("hr_realtime", 0.0)) / 1e3
            power_usage = int(m.get("power_usage", 0) or m.get("power_consumption", 0))
            return True, {
                "miner_state": state,
                "miner_state_time": state_time,
                "hr_realtime_ths": hr_realtime,
                "power_usage_w": power_usage,
                "cooling": m.get("cooling", {}),
                "chip_temp": m.get("chip_temp", {}),
                "pcb_temp": m.get("pcb_temp", {}),
                "raw_miner": m,
            }, None
        return False, None, f"http_status_{resp.status_code}"
    except requests.exceptions.Timeout:
        return False, None, "connection_timeout"
    except Exception as exc:
        return False, None, f"request_error: {type(exc).__name__}"


def fetch_fleet_vnish_summaries(
    hosts: List[str],
    timeout: float = DEFAULT_HTTP_TIMEOUT,
    max_workers: int = 4,
) -> Dict[str, Dict[str, Any]]:
    """
    Query /api/v1/summary in parallel across multiple miner hosts (Single-Pass Ingestion).
    
    Guarantees non-blocking execution bounded by a single timeout window,
    avoiding port 80 socket exhaustion on ASIC control boards.
    
    Returns: Dict[host_ip, summary_dict] (contains entries only for reachable hosts).
    """
    valid_hosts = [h for h in hosts if h]
    if not valid_hosts:
        return {}

    import concurrent.futures

    results: Dict[str, Dict[str, Any]] = {}
    workers = min(max_workers, len(valid_hosts))
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as executor:
        future_to_host = {
            executor.submit(read_miner_status_summary, host, timeout=timeout): host
            for host in valid_hosts
        }
        for future in concurrent.futures.as_completed(future_to_host, timeout=timeout * 1.5):
            h = future_to_host[future]
            try:
                ok, summary, _ = future.result()
                if ok and summary:
                    results[h] = summary
            except Exception:
                pass
    return results


# ---------------------------------------------------------------------------
# Spec 040: Dynamic Power & Preset Balancer API methods
# ---------------------------------------------------------------------------

def get_available_presets(
    host: str,
    token: str,
    timeout: float = DEFAULT_HTTP_TIMEOUT,
    session: Optional[requests.Session] = None,
) -> Tuple[bool, Optional[List[Dict[str, Any]]], Optional[str]]:
    """
    Retrieve list of available overclocking presets from /api/v1/presets.
    
    Returns: (success: bool, presets_list: Optional[list], error_message: Optional[str])
    """
    url = f"http://{host}/api/v1/presets"
    headers = {"Authorization": f"Bearer {token}"}
    requester = session or requests
    try:
        resp = requester.get(url, headers=headers, timeout=timeout)
        if resp.status_code == 200:
            data = resp.json()
            if isinstance(data, list):
                return True, data, None
            elif isinstance(data, dict) and "presets" in data:
                return True, data["presets"], None
            return True, [], None
        return False, None, f"http_status_{resp.status_code}"
    except requests.exceptions.Timeout:
        return False, None, "connection_timeout"
    except Exception as exc:
        return False, None, f"request_error: {type(exc).__name__}"


def set_miner_preset(
    host: str,
    token: str,
    preset_name: str,
    timeout: float = DEFAULT_HTTP_TIMEOUT,
    session: Optional[requests.Session] = None,
    clamp_top_preset: bool = True,
    top_preset: Optional[str] = None,
    min_preset: Optional[str] = None,
    auto_restart_mining: bool = False,
) -> Tuple[bool, Optional[str]]:
    """
    Update active overclocking preset on Vnish miner.
    
    If top_preset is specified, explicitly sets preset_switcher.top_preset to that value.
    Otherwise if clamp_top_preset is True, clamps preset_switcher.top_preset to preset_name
    to prevent the internal Vnish temperature daemon from overriding the contingency preset in cold weather.
    If min_preset is specified, sets preset_switcher.min_preset to prevent Vnish from stepping down further.
    If auto_restart_mining is True and Vnish returns restart_required=True, automatically restarts mining.
    
    Returns: (success: bool, error_message: Optional[str])
    """
    url = f"http://{host}/api/v1/settings"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    clean_preset = str(preset_name).upper().rstrip("W").strip()
    overclock_dict: Dict[str, Any] = {
        "preset": clean_preset
    }
    switcher_dict: Dict[str, Any] = {}
    if top_preset is not None:
        switcher_dict["top_preset"] = str(top_preset).upper().rstrip("W").strip()
    elif clamp_top_preset:
        switcher_dict["top_preset"] = clean_preset

    if min_preset is not None:
        switcher_dict["min_preset"] = str(min_preset).upper().rstrip("W").strip()

    if switcher_dict:
        overclock_dict["preset_switcher"] = switcher_dict

    payload = {
        "miner": {
            "overclock": overclock_dict
        }
    }
    requester = session or requests
    try:
        resp = requester.post(url, headers=headers, json=payload, timeout=timeout)
        if resp.status_code == 200:
            if auto_restart_mining:
                try:
                    data = resp.json()
                    if isinstance(data, dict) and data.get("restart_required"):
                        restart_ok, restart_err = restart_mining(host, token, timeout=timeout, session=session)
                        if not restart_ok:
                            return True, f"preset_set_but_restart_failed: {restart_err}"
                except Exception:
                    pass
            return True, None
        return False, f"http_status_{resp.status_code}"
    except requests.exceptions.Timeout:
        return False, "connection_timeout"
    except Exception as exc:
        return False, f"request_error: {type(exc).__name__}"


def safe_set_miner_preset(
    host: str,
    password: str,
    preset_name: str,
    timeout: float = DEFAULT_HTTP_TIMEOUT,
    clamp_top_preset: bool = True,
    top_preset: Optional[str] = None,
    min_preset: Optional[str] = None,
    auto_restart_mining: bool = False,
) -> Tuple[bool, Optional[str]]:
    # Solicitud de preset -> serializa por host, autentica y aplica overclock -> (ok, err)
    with _get_host_settings_lock(host):
        token = None
        try:
            ok, token, err = unlock_miner(host, password, timeout=timeout)
            if not ok or not token:
                return False, f"unlock_failed: {err}"
            kwargs: Dict[str, Any] = {}
            if auto_restart_mining:
                kwargs["auto_restart_mining"] = auto_restart_mining
            if top_preset is not None:
                kwargs["top_preset"] = top_preset
            if min_preset is not None:
                kwargs["min_preset"] = min_preset
            return set_miner_preset(
                host,
                token,
                preset_name,
                timeout=timeout,
                clamp_top_preset=clamp_top_preset,
                **kwargs,
            )
        finally:
            if token:
                try:
                    lock_miner(host, token, timeout=timeout)
                except Exception:
                    pass


def set_preset_and_fan(
    host: str,
    token: str,
    preset_name: str,
    fan_duty: Optional[int] = None,
    timeout: float = DEFAULT_HTTP_TIMEOUT,
    session: Optional[requests.Session] = None,
    clamp_top_preset: bool = True,
    top_preset: Optional[str] = None,
    min_preset: Optional[str] = None,
    auto_restart_mining: bool = False,
) -> Tuple[bool, Optional[str]]:
    # Preset y PWM opcional -> envía un único POST atómico a /api/v1/settings -> evita colisión en cgminer.conf
    url = f"http://{host}/api/v1/settings"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    clean_preset = str(preset_name).upper().rstrip("W").strip()
    overclock_dict: Dict[str, Any] = {"preset": clean_preset}
    switcher_dict: Dict[str, Any] = {}
    if top_preset is not None:
        switcher_dict["top_preset"] = str(top_preset).upper().rstrip("W").strip()
    elif clamp_top_preset:
        switcher_dict["top_preset"] = clean_preset
    if min_preset is not None:
        switcher_dict["min_preset"] = str(min_preset).upper().rstrip("W").strip()
    if switcher_dict:
        overclock_dict["preset_switcher"] = switcher_dict

    miner_payload: Dict[str, Any] = {"overclock": overclock_dict}
    if fan_duty is not None:
        clamped_duty = max(30, min(100, int(fan_duty)))
        miner_payload["cooling"] = {
            "mode": {"name": "manual", "param": clamped_duty}
        }

    requester = session or requests
    try:
        resp = requester.post(url, headers=headers, json={"miner": miner_payload}, timeout=timeout)
        if resp.status_code == 200:
            if auto_restart_mining:
                try:
                    data = resp.json()
                    if isinstance(data, dict) and data.get("restart_required"):
                        restart_ok, restart_err = restart_mining(host, token, timeout=timeout, session=session)
                        if not restart_ok:
                            return True, f"preset_set_but_restart_failed: {restart_err}"
                except Exception:
                    pass
            return True, None
        return False, f"http_status_{resp.status_code}"
    except requests.exceptions.Timeout:
        return False, "connection_timeout"
    except Exception as exc:
        return False, f"request_error: {type(exc).__name__}"


def safe_set_preset_and_fan(
    host: str,
    password: str,
    preset_name: str,
    fan_duty: Optional[int] = None,
    timeout: float = DEFAULT_HTTP_TIMEOUT,
    clamp_top_preset: bool = True,
    top_preset: Optional[str] = None,
    min_preset: Optional[str] = None,
    auto_restart_mining: bool = False,
) -> Tuple[bool, Optional[str]]:
    # Transacción combinada -> serializa por host en un único unlock/POST/lock -> (ok, err)
    with _get_host_settings_lock(host):
        token = None
        try:
            ok, token, err = unlock_miner(host, password, timeout=timeout)
            if not ok or not token:
                return False, f"unlock_failed: {err}"
            return set_preset_and_fan(
                host,
                token,
                preset_name,
                fan_duty=fan_duty,
                timeout=timeout,
                clamp_top_preset=clamp_top_preset,
                top_preset=top_preset,
                min_preset=min_preset,
                auto_restart_mining=auto_restart_mining,
            )
        finally:
            if token:
                try:
                    lock_miner(host, token, timeout=timeout)
                except Exception:
                    pass


def get_overclock_settings(
    host: str,
    token: str,
    timeout: float = DEFAULT_HTTP_TIMEOUT,
    session: Optional[requests.Session] = None,
) -> Tuple[bool, Optional[Dict[str, Any]], Optional[str]]:
    """
    Retrieve active overclock and preset switcher settings from /api/v1/settings.
    
    Returns: (success: bool, settings_dict: Optional[dict], error_message: Optional[str])
    where settings_dict contains:
      - 'preset': active preset (e.g. '2300')
      - 'switcher_enabled': bool
      - 'top_preset': top preset ceiling (e.g. '2700')
      - 'min_preset': bottom preset floor (e.g. '1740')
      - 'rise_temp': temperature threshold to step up
      - 'decrease_temp': temperature threshold to step down
      - 'check_time': evaluation interval seconds
      - 'target_power_w': inferred target power in Watts (from top_preset if switcher enabled, else preset)
      - 'raw': complete overclock sub-dict
    """
    url = f"http://{host}/api/v1/settings"
    headers = {"Authorization": f"Bearer {token}"}
    requester = session or requests
    try:
        resp = requester.get(url, headers=headers, timeout=timeout)
        if resp.status_code == 200:
            data = resp.json()
            overclock = data.get("miner", {}).get("overclock", {})
            preset_switcher = overclock.get("preset_switcher", {})
            active_preset = overclock.get("preset")
            switcher_enabled = bool(preset_switcher.get("enabled", False))
            top_preset = preset_switcher.get("top_preset")
            min_preset = preset_switcher.get("min_preset")
            rise_temp = preset_switcher.get("rise_temp")
            decrease_temp = preset_switcher.get("decrease_temp")
            check_time = preset_switcher.get("check_time")

            target_power_w = None
            if switcher_enabled and top_preset:
                try:
                    target_power_w = float(str(top_preset).upper().rstrip("W").strip())
                except (ValueError, TypeError):
                    pass
            if target_power_w is None and active_preset:
                try:
                    target_power_w = float(str(active_preset).upper().rstrip("W").strip())
                except (ValueError, TypeError):
                    pass

            # Spec 081: Query /api/v1/status to discover if mining restart is required
            restart_required = False
            try:
                st_url = f"http://{host}/api/v1/status"
                st_resp = requester.get(st_url, headers=headers, timeout=timeout)
                if st_resp.status_code == 200:
                    st_data = st_resp.json()
                    if isinstance(st_data, dict):
                        restart_required = bool(st_data.get("restart_required", False))
            except Exception:
                pass

            result = {
                "preset": str(active_preset) if active_preset is not None else None,
                "switcher_enabled": switcher_enabled,
                "top_preset": str(top_preset) if top_preset is not None else None,
                "min_preset": str(min_preset) if min_preset is not None else None,
                "rise_temp": rise_temp,
                "decrease_temp": decrease_temp,
                "check_time": check_time,
                "target_power_w": target_power_w,
                "restart_required": restart_required,
                "raw": overclock,
            }
            return True, result, None
        return False, None, f"http_status_{resp.status_code}"
    except requests.exceptions.Timeout:
        return False, None, "connection_timeout"
    except Exception as exc:
        return False, None, f"request_error: {type(exc).__name__}"


def safe_get_overclock_settings(
    host: str,
    password: str,
    timeout: float = DEFAULT_HTTP_TIMEOUT,
) -> Tuple[bool, Optional[Dict[str, Any]], Optional[str]]:
    """
    Transactional wrapper for retrieving overclock settings:
    1. Authenticate (unlock)
    2. Read overclock settings
    3. Ensure session is locked in finally block
    
    Returns: (success: bool, settings_dict: Optional[dict], error_message: Optional[str])
    """
    token = None
    try:
        ok, token, err = unlock_miner(host, password, timeout=timeout)
        if not ok or not token:
            return False, None, f"unlock_failed: {err}"
        return get_overclock_settings(host, token, timeout=timeout)
    finally:
        if token:
            try:
                lock_miner(host, token, timeout=timeout)
            except Exception:
                pass


# ---------------------------------------------------------------------------
# Spec 048: Safe Fleet Shutdown & Mining Control API methods
# ---------------------------------------------------------------------------

def stop_mining(
    host: str,
    token: str,
    timeout: float = DEFAULT_HTTP_TIMEOUT,
    session: Optional[requests.Session] = None,
) -> Tuple[bool, Optional[str]]:
    """
    Halt mining hashboards via POST /api/v1/mining/stop.
    This drops DC hashboard power to 0V while keeping the control board
    and fans powered for safe thermal evacuation.
    
    Returns: (success: bool, error_message: Optional[str])
    """
    url = f"http://{host}/api/v1/mining/stop"
    headers = {"Authorization": f"Bearer {token}"}
    requester = session or requests
    try:
        resp = requester.post(url, headers=headers, timeout=timeout)
        if resp.status_code == 200:
            return True, None
        return False, f"http_status_{resp.status_code}"
    except requests.exceptions.Timeout:
        return False, "connection_timeout"
    except Exception as exc:
        return False, f"request_error: {type(exc).__name__}"


def resume_mining(
    host: str,
    token: str,
    timeout: float = DEFAULT_HTTP_TIMEOUT,
    session: Optional[requests.Session] = None,
) -> Tuple[bool, Optional[str]]:
    """
    Resume mining operations via POST /api/v1/mining/resume (or /mining/start fallback).
    
    Returns: (success: bool, error_message: Optional[str])
    """
    headers = {"Authorization": f"Bearer {token}"}
    requester = session or requests
    for endpoint in ("mining/resume", "mining/start"):
        url = f"http://{host}/api/v1/{endpoint}"
        try:
            resp = requester.post(url, headers=headers, timeout=timeout)
            if resp.status_code == 200:
                return True, None
        except requests.exceptions.Timeout:
            return False, "connection_timeout"
        except Exception as exc:
            return False, f"request_error: {type(exc).__name__}"
    return False, "http_status_resume_failed"


def safe_stop_mining(
    host: str,
    password: str,
    timeout: float = DEFAULT_HTTP_TIMEOUT,
) -> Tuple[bool, Optional[str]]:
    """
    Transactional wrapper to stop mining:
    1. Authenticate (unlock)
    2. Dispatch mining stop
    3. Ensure session is locked in finally block
    
    Returns: (success: bool, error_message: Optional[str])
    """
    token = None
    try:
        ok, token, err = unlock_miner(host, password, timeout=timeout)
        if not ok or not token:
            return False, f"unlock_failed: {err}"
        return stop_mining(host, token, timeout=timeout)
    finally:
        if token:
            try:
                lock_miner(host, token, timeout=timeout)
            except Exception:
                pass


def safe_resume_mining(
    host: str,
    password: str,
    timeout: float = DEFAULT_HTTP_TIMEOUT,
) -> Tuple[bool, Optional[str]]:
    """
    Transactional wrapper to resume mining:
    1. Authenticate (unlock)
    2. Dispatch mining resume
    3. Ensure session is locked in finally block
    
    Returns: (success: bool, error_message: Optional[str])
    """
    token = None
    try:
        ok, token, err = unlock_miner(host, password, timeout=timeout)
        if not ok or not token:
            return False, f"unlock_failed: {err}"
        return resume_mining(host, token, timeout=timeout)
    finally:
        if token:
            try:
                lock_miner(host, token, timeout=timeout)
            except Exception:
                pass


def get_miner_status(
    host: str,
    timeout: float = DEFAULT_HTTP_TIMEOUT,
    session: Optional[requests.Session] = None,
) -> Tuple[bool, Optional[Dict[str, Any]], Optional[str]]:
    """
    Read unauthenticated status from /api/v1/status.
    Returns: (success: bool, status_dict: Optional[dict], error_message: Optional[str])
    where status_dict contains 'miner_state' ('mining', 'stopped', 'paused', etc.),
    'restart_required', and 'reboot_required'.
    """
    url = f"http://{host}/api/v1/status"
    requester = session or requests
    try:
        resp = requester.get(url, timeout=timeout)
        if resp.status_code == 200:
            return True, resp.json(), None
        return False, None, f"http_status_{resp.status_code}"
    except requests.exceptions.Timeout:
        return False, None, "connection_timeout"
    except Exception as exc:
        return False, None, f"request_error: {type(exc).__name__}"


def parse_miner_status_flags(status_dict: Optional[Dict[str, Any]]) -> Tuple[str, bool, bool]:
    """
    Extract normalized (miner_state, restart_required, reboot_required) from status dict.
    Defaults: miner_state='', restart_required=False, reboot_required=False.
    """
    if not isinstance(status_dict, dict):
        return "", False, False
    st = str(status_dict.get("miner_state") or "").strip().lower()
    restart_req = bool(status_dict.get("restart_required", False))
    reboot_req = bool(status_dict.get("reboot_required", False))
    return st, restart_req, reboot_req


def restart_mining(
    host: str,
    token: str,
    timeout: float = DEFAULT_HTTP_TIMEOUT,
    session: Optional[requests.Session] = None,
) -> Tuple[bool, Optional[str]]:
    """
    Restart mining process via POST /api/v1/mining/restart (or /mining/start / /mining/resume fallback).
    
    Returns: (success: bool, error_message: Optional[str])
    """
    headers = {"Authorization": f"Bearer {token}"}
    requester = session or requests
    for endpoint in ("mining/restart", "mining/start", "mining/resume"):
        url = f"http://{host}/api/v1/{endpoint}"
        try:
            resp = requester.post(url, headers=headers, timeout=timeout)
            if resp.status_code == 200:
                return True, None
        except requests.exceptions.Timeout:
            return False, "connection_timeout"
        except Exception as exc:
            return False, f"request_error: {type(exc).__name__}"
    return False, "http_status_restart_failed"


def safe_restart_mining(
    host: str,
    password: str,
    timeout: float = DEFAULT_HTTP_TIMEOUT,
) -> Tuple[bool, Optional[str]]:
    """
    Transactional wrapper to restart mining:
    1. Authenticate (unlock)
    2. Dispatch mining restart
    3. Ensure session is locked in finally block
    
    Returns: (success: bool, error_message: Optional[str])
    """
    token = None
    try:
        ok, token, err = unlock_miner(host, password, timeout=timeout)
        if not ok or not token:
            return False, f"unlock_failed: {err}"
        return restart_mining(host, token, timeout=timeout)
    finally:
        if token:
            try:
                lock_miner(host, token, timeout=timeout)
            except Exception:
                pass


def check_miner_settings_health(
    host: str,
    password: str,
    timeout: float = DEFAULT_HTTP_TIMEOUT,
) -> Tuple[bool, str, Optional[str]]:
    """
    Check firmware settings health and parse integrity on Vnish ASIC (Spec 080).

    Validates if /api/v1/settings can be read and deserialized without throwing HTTP 500
    (e.g., duplicate JSON fields in /config/cgminer.conf), and checks /api/v1/status
    for failure_code 1002 (Failed to parse miner configuration).

    Returns: (is_healthy: bool, issue_code: str, details_message: Optional[str])
      - is_healthy: True if settings and status are sound.
      - issue_code: 'OK', 'duplicate_field_error', 'config_parse_failure', 'http_500_error', etc.
      - details_message: Diagnostic string or None.
    """
    # 1. Unauthenticated status check
    st_ok, st_data, _ = get_miner_status(host, timeout=timeout)
    if st_ok and isinstance(st_data, dict):
        m_state = str(st_data.get("miner_state", "")).strip().lower()
        f_code = st_data.get("failure_code")
        f_desc = str(st_data.get("description", "")).strip()
        if m_state == "failure" and (f_code == 1002 or "parse" in f_desc.lower()):
            return False, "config_parse_failure", f"Fallo 1002 en firmware: {f_desc or 'Failed to parse miner configuration'}"

    # 2. Authenticated settings probe
    token = None
    try:
        ok, token, err = unlock_miner(host, password, timeout=timeout)
        if not ok or not token:
            if err in ("connection_refused_or_offline", "connection_timeout"):
                return True, "unreachable", f"Minero no accesible: {err}"
            return False, "auth_failure", f"Fallo de autenticación en Vnish: {err}"

        url = f"http://{host}/api/v1/settings"
        headers = {"Authorization": f"Bearer {token}"}
        resp = requests.get(url, headers=headers, timeout=timeout)
        if resp.status_code == 200:
            return True, "OK", None
        elif resp.status_code == 500:
            err_msg = ""
            try:
                j = resp.json()
                err_msg = str(j.get("err", ""))
            except Exception:
                err_msg = resp.text[:200]
            if "duplicate field" in err_msg.lower() or "could not parse" in err_msg.lower():
                return False, "duplicate_field_error", f"Configuración corrupta en firmware: {err_msg}"
            return False, "http_500_error", f"Error 500 en settings de firmware: {err_msg}"
        else:
            return False, "http_error", f"HTTP {resp.status_code}: {resp.text[:120]}"
    except requests.exceptions.Timeout:
        return True, "timeout", "Timeout al consultar settings"
    except requests.exceptions.ConnectionError:
        return True, "offline", "Conexión rechazada u offline"
    except Exception as exc:
        return True, "request_error", f"Excepción en probe: {type(exc).__name__}"
    finally:
        if token:
            try:
                lock_miner(host, token, timeout=timeout)
            except Exception:
                pass
