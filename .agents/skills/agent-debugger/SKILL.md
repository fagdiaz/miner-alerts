---
name: "agent-debugger"
description: "Forensic runtime & hardware telemetry diagnostic skill for Miner Alerts. Troubleshoots miner restarts, chain breaks, VNish preset transitions, Telegram delivery drops, watchdog alerts, and SQLite EventStore anomalies strictly separating measured facts from physical hypotheses."
compatibility: "Read-only diagnostic skill for Pool B (Gemini 4 Neon/Carbon/Hydrogen) on Windows Python."
metadata:
  author: "Miner Alerts Governance"
  source: ".agents/skills/agent-debugger/SKILL.md"
---

# Agent Forensic Debugger Skill (Miner Alerts)

Guía el diagnóstico forense basado en evidencia (Constitución §VI: **Evidencia Antes que Causalidad**). Nunca adivinar causas físicas ni mutar perfiles, firmware o servicio durante el diagnóstico.

## 1. Fuentes de Evidencia (Solo Lectura)

1. **Servicio y Watchdog:** `sc.exe query MinerAlerts`, `nssm status MinerAlerts`, `data/monitor_heartbeat.json` (edad de tick, `telegram_poller_ts`, `telegram_sender_ts`, `queue_depth`, `pid`) y `logs/watchdog.log`.
2. **Logs Operativos:** `logs/out.log` y `logs/err.log` (buscar transiciones FSM, `COOLING_WARNING`, `BALANCER`, `TG DAILY_ONLY`, excepciones y reinicios).
3. **EventStore SQLite (obligatorio `mode=ro` + `PRAGMA query_only=ON`):** abrir `data/miner_alerts.db` estrictamente en solo lectura, sin migraciones ni escrituras, para cruzar `restart_detected`, `firmware_events` (separando fallas de `category='tuning'`), y `chain_telemetry_samples`.
4. **Telemetría Viva ASIC / VNish (solo GET / TCP 4028):** consultar TCP 4028 (`summary`/`stats`/`devs`) y GET `/api/v1/status` o `/api/v1/summary` con timeout acotado (`<= 5s`). Si se lee `/api/v1/settings`, cerrar siempre la sesión VNish en `finally`.

## 2. Reglas de Rigor Forense

- **No confundir correlación con causa:** un reinicio compartido en una rama (`elevator_1` / `elevator_2`) indica exposición compartida, no identifica por sí solo calle, elevador, PSU, cableado o placa.
- **No sustituir sensores ausentes:** jamás inferir tensión/corriente AC ni temperatura ambiente/de elevador desde watts DC de placa o sensores de chip 4028. Si falta el dato, reportarlo como `desconocido / no medido`.
- **Ventanas comparables:** al evaluar episodios históricos, contrastar contra controles equivalentes de horario y carga, reportando tamaño de muestra, huecos y episodios sin control.
- **Trazabilidad:** registrar corte temporal exacto (UTC-3), comandos de lectura y evidencia reproducible antes de proponer una corrección.
