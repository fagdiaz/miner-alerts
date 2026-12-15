# Evidencia 101 — Prevención de corrupción `/config/cgminer.conf`, anti-spam y auto-reparación (`OP-03`)

> Fecha: 2026-12-14 · Riesgo: HIGH (escritura VNish + actuador de auto-reparación) · Rama: `codex/098-vnish-headroom-evidence` (Git manual pendiente).

## 1. Reparación en vivo de `S19JPRO-24` (`[V]`)

- Diagnóstico previo (`21:44 UTC-3`): `GET /api/v1/settings` devolvía HTTP `500` (`Could not parse file /config/cgminer.conf trailing characters at line 71 column 2`), `restart_required: true`, disparado tras `EMERGENCY DOWNSTEP` de las `18:27:50` (dos `POST /api/v1/settings` consecutivos sin lock por host).
- Acción autorizada: reinicio de hardware vía Hashcore CLI (`toolkit_cli.bat reboot 192.168.100.24-192.168.100.24`, `RC=0`) + `POST /api/v1/mining/restart` para limpiar `restart_required`.
- Verificación post-arranque: `GET /api/v1/settings` -> **`HTTP 200 OK` (limpio)**, `preset=2000`, `top_preset=2500`, `min_preset=1740`, `rise_temp=79`, `decrease_temp=84`, `check_time=300`, `restart_required=False`, pools ViaBTC (`btc.viabtc.io:3333` `fagdiaz.024`) activas, `miner_state=mining` (`75,4 TH/s`, `1998 W`, `60–62 °C`, `3/3` placas).

## 2. Validación automatizada de código (`[I]`)

- **Sintaxis (`py_compile`, 6 archivos):** `PASS (RC=0)`.
- **Suite de regresión completa (`DBG_TELEGRAM=1`, `DBG_TELEGRAM_COMMANDS_ONLY=1`, temporales aislados en `scratch/`):**
  **1764 passed, 75 subtests passed en 107,81 s (`0` fallos, `0` regresiones)**.
- **`git diff --check`:** `CLEAN (RC=0)`.

## 3. Auditoría independiente adversarial read-only (Constitución §VII)

- **Ronda 1 (`MA-20261214-101-AUDIT`, subagente `research` aislado):** `BLOQUEADO` — detectó 2 P0 (`get_intervention_gov()` real y claves `name|host:port` en `states`), 3 P1 (`_SELF_HEAL_LOCK`, reset de streak en `http_500_error`, `startup_guard_seconds` completo) y 2 P2 (re-chequeo de gates post-reboot y `governor_duty` condicionado a `ok_f`).
- **Remediación y Ronda 2 (`MA-20261214-101-AUDIT-R2`):** **`RATIFICADO`** (`0` P0, `0` P1, `0` P2), con pruebas de regresión en `tests/test_vnish_settings_self_heal.py` y suite completa en verde (`1764 + 75`).

## 4. Despliegue en vivo en `MinerAlerts` (`[V]` · `2026-12-14 22:32:45 UTC-3`)

- Lease watchdog activado (`--maintenance-seconds 180`, `RC=0`), `nssm restart MinerAlerts` (`RC=0`), nuevo **PID `3248`** (`SERVICE_RUNNING`, `tick_sequence=3`, `queue_depth=0`, `EVENT_STORE schema=7`, `Startup safety guard activo por 600 segundos`, `0` excepciones), lease limpiado (`--clear-maintenance`, `RC=0`) y `monitor_watchdog.py --no-notify` **`RC=0` (saludable)**.
- Flota post-recarga (4/4 `mining`, `12/12` placas, **`367,81 TH/s`** totales):
  - `S19JPRO-23`: `95,47 TH/s` · `2499 W` · `83 °C`
  - `S19JPRO-24`: `83,93 TH/s` · `1998 W` · `83 °C` · `GET /api/v1/settings` `HTTP 200` · `restart_required=False`
  - `S19JPRO-25`: `81,67 TH/s` · `1848 W` · `81 °C`
  - `S19JPRO-26`: `106,74 TH/s` · `2149 W` · `80 °C`
- **Único pendiente (`[P]`):** publicación Git manual en commits separados (cierres `OP-02`/098 + `INFRA-01`, Spec 100 `DATA-01` y Spec 101 `OP-03`).
