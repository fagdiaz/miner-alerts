# Spec 101 — Prevención de corrupción `/config/cgminer.conf`, anti-spam y auto-reparación (`OP-03`)

> Tipo: hotfix / especificación de estabilidad P1 · Fecha: 2026-12-14 · Riesgo: HIGH (escritura VNish + actuador de auto-reparación).

## Causa raíz medida en producción (`S19JPRO-24`, `2026-12-14 18:27–21:41`)

1. `app/governance/thermal_guard.py` (`ACTION_EMERGENCY_DOWNSTEP` y `ACTION_THERMAL_RESUME`) emitía dos `POST /api/v1/settings` consecutivos sin pausa ni lock por host (`set_preset` + `set_fan(100)`), colisionando con el `preset_switcher` nativo de VNish sobre `/config/cgminer.conf` (`trailing characters at line 71 column 2`, `HTTP 500`).
2. `app/hardware/chain_collector.py:209` enviaba la alerta con `is_command=True` (saltando `AttentionJournal` 6 h) cada 15–20 min y `thermal_guard.py:491` reintentaba `UNCLAMP` cada tick contra HTTP 500 sin backoff.

## Solución implementada

- **Prevención raíz (`app/vnish/client.py`, `app/governance/thermal_guard.py`):** lock exclusivo por host (`_get_host_settings_lock`) en escrituras `/api/v1/settings` y helper atómico `safe_set_preset_and_fan` (un solo `POST` con `overclock` + `cooling`, omitiendo `cooling` si PWM ya es `100 %`).
- **Anti-spam (`app/hardware/chain_collector.py`, `app/governance/thermal_guard.py`):** remoción de `is_command=True`/`raid=`, cooldown local `3600 s` + `attention_key` en `AttentionJournal`, y backoff de reintento (`900 s`) en `UNCLAMP` ante fallo HTTP 500.
- **Auto-reparación segura con gates (`app/hardware/chain_collector.py`):** tras 2 detecciones consecutivas confirmadas (`duplicate_field_error`/`config_parse_failure`), respetando `startup_guard`, `qa_mode`, `InterventionGovernance (ACTION_REBOOT_L2)`, mantenimiento/snooze, escalonamiento de flota (`600 s`), cooldown (`7200 s`) y tope `2/24 h`, ejecuta reboot vía Hashcore CLI, verifica recuperación `HTTP 200` y reanuda minado si quedó `stopped`.
