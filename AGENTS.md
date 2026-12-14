<!-- SPECKIT START -->
# Miner Alerts Agent Instructions

## 1. Source Of Truth & Precedence

Before planning or editing, read:

1. `.specify/feature.json` to identify the active feature directory (never hardcode an active spec).
2. The active feature's `spec.md`, `plan.md`, `tasks.md`, and `evidence.md` when present.
3. `.specify/memory/constitution.md` (`v2.0.0`).
4. `docs/speckit/ROADMAP.md` as the working backlog for priorities, bug fixes, and audit items.
5. `docs/speckit/SPEC_PROGRAM.md` for spec sequence, dependencies, risk classes, and shared gates.
6. `docs/speckit/DELIVERY_PLAN.md` for estimated implementation and observation windows; runtime evidence may move dates.
7. `docs/speckit/MULTI_AGENT_FRAMEWORK.md` for 3-Pool routing, Gemini-Only CLI commands (`agy.exe`), and quota discipline.

When sources conflict, apply Constitution precedence:
`(1)` live Python code and verified runtime behavior > `(2)` same-SHA test/audit evidence > `(3)` `.specify/memory/constitution.md` > `(4)` `ROADMAP.md` / `SPEC_PROGRAM.md` / canonical docs > `(5)` `MULTI_AGENT_FRAMEWORK.md` & skills > `(6)` `DEVELOPMENT_LOG.md` & `prompt.txt`.

Active implementation plan:
Declarado exclusivamente en `.specify/feature.json`. Consultar el plan de esa feature; no mantener aquí un número de spec fijo.

Active production observation gate:
Consultar `docs/operations/PRODUCTION_BASELINE.md` para el último corte fechado y sus límites. La salud en vivo requiere evidencia actual; este archivo no fija una versión, cantidad de tests o rendimiento permanente.

Do not infer runtime safety from checked tasks alone (`[I]` != `[V]`). Runtime evidence and logs take precedence.
Documentation navigation and maintenance rules: `docs/README.md` and `docs/governance/DOCUMENTATION_POLICY.md`. Documentation-only and governance edits do not require a service restart.

## 2. Current Technical Baseline

- Runtime: Windows, PowerShell 5.1, Python virtualenv (`.venv\Scripts\python.exe`), NSSM service `MinerAlerts`.
- Main script & architecture: `app/miner_monitor.py` + decoupled hooks/modules under `app/core/`, `app/governance/`, `app/telegram/`, `app/vnish/`.
- Config example: `app/config.example.json`.
- Local runtime files (MUST NEVER be committed): `app/config.json`, `app/state.json`, `data/miner_alerts.db`, `data/telegram_attention.json`, `data/monitor_heartbeat.json`.
- Integrations: Telegram Bot API polling, ASIC API TCP 4028, VNish HTTP API, SQLite EventStore (WAL), Hashcore Toolkit CLI.

## 3. Single-Spec Execution Invariant, Evidence Honesty & Flow Clarity

1. **Máximo Una Spec a la Vez en Implementación (Constitution §IX)**: Está terminantemente prohibido implementar código o alterar archivos de producción de más de una spec de manera concurrente. Aunque múltiples specs futuras pueden diseñarse y planificarse en paralelo (`spec.md`, `plan.md`, `tasks.md`), la ejecución de código es estrictamente secuencial y atómica: cada spec completa su ciclo (`Diseño -> QA -> Código -> Tests -> Auditoría Independiente -> speckit-stabilize -> Release manual`) antes de activar la siguiente en `.specify/feature.json`.
2. **Análisis Profundo Pre-Implementación (Constitution §X)**: Antes de escribir código productivo, auditar arquitectura, variables compartidas (`states`), jerarquía de locks (`state_lock` L1 -> `flush_lock` L2, `AttentionJournal` `RLock`), hilos concurrentes, efectos en planta y contratos de prueba. Prohibidos los refactors a medias o parches superficiales.
3. **Evidencia Antes que Causalidad (Constitution §VI)**: Separar hechos medidos de correlaciones o hipótesis físicas. Nunca inferir AC/ambiente desde DC/4028 ni marcar `[V]` sin evidencia real en vivo.
4. **Claridad de Flujo `Mode L` (Constitution §XI)**: En funciones críticas nuevas o modificadas (`app/core/`, `app/governance/`, `app/telegram/`, `app/vnish/`), incluir comentario de flujo de 1 línea en español (`# <entrada> -> <verbo + decisión> -> <efecto>`, `<= 110` chars). No reordenar código legacy sin motivo.

## 4. Stabilization Priority

Prioritize changes that reduce production risk:

1. False alert reduction and clearer alert evidence.
2. Auto-reboot safety, startup guard behavior, cooldown/window correctness, and VNish harmony (`restart_required: false`).
3. Telegram command reliability and confirmed delivery diagnostics without live spam.
4. Log/SQLite clarity for production diagnosis without debug spam.
5. Windows validation, watchdog lease hygiene, and release discipline.

Avoid unrelated feature expansion while P0/P1 safety or observability issues remain open.

## 5. Required Validation

- Python syntax: `& ".\.venv\Scripts\python.exe" -m py_compile app\miner_monitor.py` (plus every modified `.py` module).
- Diagnostics syntax: `& ".\.venv\Scripts\python.exe" -m py_compile tools\miner_diagnostics.py` (or modified `tools\*.py`) when diagnostics tools change.
- Full regression suite: `& ".\.venv\Scripts\python.exe" -m pytest -q` (with isolated `TMP`/`TEMP`/`--basetemp` under `scratch\` if SQLite temp locks occur on Windows).
- Telegram changes: test under `DBG_TELEGRAM=1` and `DBG_TELEGRAM_COMMANDS_ONLY=1`; never send dummy messages to production chats.
- Auto-reboot changes: validate QA blocked mode first; real actions require explicit approval and controlled production conditions.
- Config changes: update `app/config.example.json` and docs only, unless local `app/config.json` alignment is explicitly requested.
- Diff hygiene: `git diff --check` and secret scan before stabilization or commit.

## 6. 3-Pool Multi-Model Routing, Gemini-Only CLI & Quota Discipline

See `docs/speckit/MULTI_AGENT_FRAMEWORK.md` for full CLI templates and fallback rules:

1. **Pool B — Antigravity Gemini 4 (`Local AGY` · Modo `Gemini-Only` de primera clase)**:
   - **`Gemini 4 Neon (High)`** (`Medium` solo para ediciones mecánicas acotadas): **Orquestador & Único Integrador en Disco** (`Local AGY`). Ejecuta edición de código, `py_compile`, `pytest`, `speckit-stabilize`, actualización documental y `prompt.txt`.
   - **`Gemini 4 Hydrogen (Medium / High)`** (o subagente `research`): escaneos masivos read-only, lectura de logs/SQLite e inventarios.
   - **`Gemini 4 Carbon (High` default; `xHigh` estrictamente restringido)**: diseño profundo, depuración de concurrencia/locks/FSM y **auditoría independiente read-only en sesión CLI limpia** (sin auto-ratificación).
2. **Pools Cross-Family Opcionales (solo cuando tienen cuota disponible y autorizada)**:
   - **Pool C — Antigravity Anthropic (`Claude Opus 5.5 High` / `Claude Sonnet 5.5 Medium–High`)**: auditoría cross-family cuando `3p-weekly > 0%`.
   - **Pool A — Codex CLI (`6.2 Astra` / `6.2 Sol`)**: canal externo solo cuando hay cuota disponible y autorización explícita.
3. **Órdenes CLI Verificadas (Windows PowerShell 5.1 · Cero Créditos Pagos)**:
   - **Preflight de cuota (`0` tokens):** `agy usage --json`
   - **Auditoría Independiente Read-Only en Pool B (Gemini-Only):**
     `agy --model gemini-4-carbon-high --sandbox --disable-slash-commands --settings "{\"useG1Credits\":false}" --print-timeout 180s --print (Get-Content -Raw "scratch\audit_prompt.md")`
   - **Escaneo Rápido Read-Only en Pool B:**
     `agy --model gemini-4-hydrogen-medium --sandbox --disable-slash-commands --settings "{\"useG1Credits\":false}" --print-timeout 90s --print (Get-Content -Raw "scratch\scan_prompt.md")`
4. **Disciplina Estricta & Checkpoint `<= 10 %`**:
   - Esfuerzo `Low` / `Bajo` **ESTRICTAMENTE PROHIBIDO** para desarrollo y auditoría. Modelos retirados (`Gemini 3.8 Flash`, `Gemini 3.7 Flash`, `Claude 4.6`, `6 Luna`, `6.1 Terra`, serie `5.6`) **ESTRICTAMENTE PROHIBIDOS**.
   - **Anti-Auto-Ratificación**: cambios `HIGH`-risk nunca se auto-ratifican en el mismo turno productor; ejecutar revisión read-only en sesión CLI limpia (`gemini-4-carbon-high`) o subagente `research` aislado.
   - Con **`<= 10 %` de cuota 5h** verificada en `agy usage --json`, registrar checkpoint limpio en `prompt.txt` (con `reset_time`) y pausar fases largas.
   - Solo **`Local AGY`** escribe `prompt.txt` de forma serializada.

## 7. Spec Definition Of Done

Every implemented spec must:

1. Complete and check actionable tasks in `tasks.md` (marking blocked external checks honestly as `[B]`).
2. Record exact validation commands, test totals, and runtime/blocked checks in `evidence.md`.
3. Prepend one concise newest-first entry to `docs/audit/DEVELOPMENT_LOG.md` (immutable append-only history).
4. Update `docs/speckit/ROADMAP.md` (and `SPEC_PROGRAM.md` / `DELIVERY_PLAN.md` when state changes).
5. Pass independent read-only audit for `HIGH`-risk changes (no self-ratification).
6. Execute `speckit-stabilize` as the authoritative quality, documentary normalization, and safe closeout gate. If any gate fails, remediate findings in `STABILIZATION_REPORT_*.md`.
7. Keep Git commits and pushes strictly manual, feature-scoped, and explicitly authorized by the user.

## 8. Mandatory Console Notification Block

End **EVERY** response with:

```markdown
---
### 📌 Protocolo de Continuidad Operativa
* **Canal / Pool / Agente:** `[Local AGY (Pool B · Gemini 4) | Subagente (research/browser) | Pool B CLI Aislado (agy.exe) | Pool C Anthropic (opcional) | Pool A Codex (opcional)]`
* **Modelo Sugerido:** `[Gemini 4 Hydrogen | Gemini 4 Neon | Gemini 4 Carbon | Claude Sonnet 5.5 | Claude Opus 5.5 | 6.2 Astra | 6.2 Sol]`
* **Nivel de Razonamiento:** `[Medio | Alto | Muy Alto / xHigh (exclusivo)]`
* **Estado de Contexto:** `[Saludable | Recomendar /compact | Relevo preventivo a nueva sesión]`
* **Objetivo Inmediato:** `<Acción concreta siguiente>`
---
```

<!-- SPECKIT END -->
