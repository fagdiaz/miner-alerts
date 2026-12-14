---
name: "agent-hardening-tester"
description: "Hermetic pytest Hardening & Concurrency Testing skill for Miner Alerts. Designs deterministic unit, regression, and edge-case tests for FSM streaks, auto-reboot QA gates, VNish preset parsing/recovery, Telegram attention/delivery receipts, and SQLite EventStore isolation without touching live ASICs or Telegram."
compatibility: "Requires Python virtualenv (.venv) and pytest on Windows."
metadata:
  author: "Miner Alerts Governance"
  source: ".agents/skills/agent-hardening-tester/SKILL.md"
---

# Agent Hardening & Testing Skill (Miner Alerts)

Diseña pruebas extremas, deterministas y **100 % herméticas** en `tests/` bajo la Constitución `v2.0.0`.

## 1. Invariantes de Hermeticidad en Tests

1. **Cero Tráfico Real:** `pytest` jamás debe enviar mensajes reales a Telegram, emitir comandos TCP 4028 / HTTP VNish a IPs de planta, ejecutar Hashcore real ni mutar `app/config.json`, `app/state.json` o `data/miner_alerts.db`.
2. **Aislamiento Windows / SQLite:** cuando un entorno Windows presente bloqueos de permisos en `%TEMP%` con SQLite temporal, ejecutar `pytest` con `TMP`, `TEMP` y `--basetemp` apuntando a un subdirectorio nuevo bajo `scratch/` y `-p no:cacheprovider`.
3. **Entorno Telegram Seguro:** para pruebas de comandos/mensajería, ejecutar bajo `DBG_TELEGRAM=1` y `DBG_TELEGRAM_COMMANDS_ONLY=1` con mocks de transporte HTTP.

## 2. Casos de Borde Obligatorios por Subsistema

- **FSM y Actuadores:** `startup_guard` activo, QA bloqueando reboot real, `state.json` con fallas previas al arranque (cero auto-reboot inmediato), cooldown activo, ventana de reboot cerrada, rachas no sostenidas (`fails_before_alert`), `autotune` en curso y concurrencia L1/L2.
- **VNish y Térmica:** preset inexistente (400), fallo al guardar preset antes de reanudar (no reanudar si falla ajuste), `restart_required: true`, bucket `tuning` aislado para que no desplace incidentes críticos, timestamps fuera de rango o reloj desfasado.
- **Telegram y Atención:** fallos transitorios de red con reintentos, confirmación multichunk (`BatchReceipt`) antes de marcar slot enviado, separación entre aviso preventivo saturado y escalada crítica (`FAN_DEFECT`, `CRITICAL_HEAT`), y persistencia atómica de `AttentionJournal`.
- **EventStore y Backups:** apertura `mode=ro` con `PRAGMA query_only=ON`, corrupción controlada, verificación de hashes sin mutación de la base productiva.

## 3. Comando Estándar de Validación

```powershell
& ".\.venv\Scripts\python.exe" -m py_compile app\miner_monitor.py
& ".\.venv\Scripts\python.exe" -m pytest -q
```
