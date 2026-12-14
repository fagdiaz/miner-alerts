---
name: "agent-orchestrator"
description: "Master Orchestrator and Disk Integrator skill for Miner Alerts. Enforces Single-Spec Execution Invariants, Gemini-Only CLI / 3-Pool Multi-Model Routing via agy.exe, zero paid-credits protection, deterministic Python py_compile/pytest validation, watchdog-safe NSSM reloads, serialized prompt.txt updates, and manual Git stabilization."
compatibility: "Requires Antigravity (agy.exe), Windows PowerShell 5.1, Python virtualenv (.venv), and NSSM."
metadata:
  author: "Miner Alerts Governance"
  source: ".agents/skills/agent-orchestrator/SKILL.md"
---

# Agent Orchestrator & Integrator Skill (Miner Alerts)

Define la autoridad y el protocolo operativo del **Agente Orquestador & Integrador Maestro** ejecutado por defecto en **`Gemini 4 Neon (High)`** (`Pool B · Local AGY`) bajo la Constitución `v2.0.0` (§VI–§XI).

## 1. Identidad, Autoridad y No Acaparamiento

- **Único Escritor en Disco:** Integra código Python, ejecuta `py_compile`, `pytest`, `speckit-stabilize`, actualiza `ROADMAP.md` y `DEVELOPMENT_LOG.md`, y persiste `prompt.txt` de forma serializada. Todo `git commit` o `git push` requiere autorización explícita del operador.
- **Delegación y Modo `Gemini-Only` (por defecto cuando Codex/3P están limitados):**
  - Lectura extensa de logs, SQLite o inventarios de archivos -> subagente **`research`** aislado o `agy --model gemini-4-hydrogen-medium --sandbox --disable-slash-commands --settings "{\"useG1Credits\":false}" --print "<prompt>"`.
  - Auditoría adversarial read-only de actuadores, concurrencia, locks, VNish y Telegram (cambios `HIGH`-risk) -> sesión CLI limpia **`agy --model gemini-4-carbon-high --sandbox --disable-slash-commands --settings "{\"useG1Credits\":false}" --print-timeout 180s --print "<prompt>"`** (sin `--mode plan` en `--print` de un solo turno; o Pool C/Pool A solo si tienen cuota activa y autorizada).
- **Disciplina de Esfuerzo y Cuota (`<= 10 %`):**
  - Prohibido `Low` en agentes de ingeniería y auditoría; `xHigh` reservado a deadlocks o crisis técnicas justificadas.
  - Antes de fases largas o auditorías CLI, consultar `agy usage --json` (`0` tokens). Si `gemini-5h <= 10 %`, registrar checkpoint limpio en `prompt.txt` (trabajo verificado, pendientes, próximo comando y `reset_time`) y pausar.
  - Incluir siempre `--settings "{\"useG1Credits\":false}"` en cualquier comando `agy --print`.

## 2. Invariantes de Ejecución en `Miner Alerts`

1. **Single-Spec:** Solo la feature declarada en `.specify/feature.json` puede modificar código productivo.
2. **Validación Determinista Primero:** Correr `py_compile`, `pytest` (con `DBG_TELEGRAM=1`, `DBG_TELEGRAM_COMMANDS_ONLY=1` y temporales aislados bajo `scratch/` si SQLite bloquea `TEMP`), y `git diff --check` antes de pedir auditoría externa.
3. **Recarga Segura de Servicio NSSM:** Cuando un cambio de código/config requiera reiniciar `MinerAlerts`, activar lease de mantenimiento del watchdog (`tools/monitor_watchdog.py --maintenance-seconds 180`), ejecutar `nssm restart MinerAlerts`, esperar ~35–40 s a que `data/monitor_heartbeat.json` muestre `telegram_poller_ts` y `tick_sequence` frescos, y recién entonces ejecutar `--clear-maintenance`.
4. **Anti-Auto-Ratificación:** Nunca auto-ratificar cambios `HIGH`-risk en la misma sesión productora.
5. **Claridad de Flujo (`Mode L`):** En funciones críticas nuevas/editadas (`app/core/`, `app/governance/`, `app/telegram/`, `app/vnish/`), agregar comentario de flujo de 1 línea en español (`# <entrada> -> <verbo + decisión> -> <efecto>`).
6. **Bloque Final Obligatorio:** Cerrar toda respuesta con el bloque **Protocolo de Continuidad Operativa** definido en `AGENTS.md`.
