<!--
SYNC IMPACT REPORT
- Initial Miner Alerts constitution for Speckit.
- Scope: Windows Python monitor for ASIC miners, Telegram bot, Hashcore Toolkit CLI.
- Dependent artifacts:
  * AGENTS.md
  * docs/speckit/README.md
  * docs/speckit/MULTI_AGENT_FRAMEWORK.md
  * docs/speckit/ROADMAP.md
  * docs/speckit/SPEC_PROGRAM.md
  * docs/speckit/DELIVERY_PLAN.md
  * docs/speckit/RUNBOOK.md
  * .agents/skills/agent-orchestrator/SKILL.md
  * .agents/skills/agent-auditor-architect/SKILL.md
  * .agents/skills/agent-debugger/SKILL.md
  * .agents/skills/agent-hardening-tester/SKILL.md
  * .agents/skills/speckit-code-audit/SKILL.md
  * .agents/skills/speckit-doc-audit/SKILL.md
  * .agents/skills/speckit-stabilize/SKILL.md
- Amendment 1.1.0: require explicit implementation and stabilization windows
  without allowing schedule pressure to bypass runtime evidence.
- Amendment 1.2.0: require one dependency/risk program for future specs and keep
  planned, blocked, no-build, implemented and runtime-verified states distinct.
- Amendment 1.4.0: formalize Gemini 3.7 Flash High Maximization & Scaled Delegation Rule.
- Amendment 1.5.0: upgrade Primary Engine to Gemini 3.8 Flash High.
- Amendment 1.6.0: Single-Spec Execution Invariant & Pre-Implementation Deep Analysis Rule.
- Amendment 2.0.0 (2026-12-14): MAJOR governance modernization synthesized from AgyPulse,
  ResourceOptimizer v1.2.0, and OneITB23 v2.2.0, tailored to Miner Alerts (Python/ASIC/Windows):
  * Retires obsolete model references (Gemini 3.8 Flash, Claude 4.6) and formalizes
    3-Pool Multi-Model Routing with first-class Gemini-Only CLI execution via `agy.exe`
    (Pool B: Gemini 4 Neon/Carbon/Hydrogen; Pool C: Anthropic; Pool A: Codex).
  * Mandates zero paid-credits CLI protection (`--settings "{\"useG1Credits\":false}"`),
    zero-token quota preflight (`agy usage --json`), and `<= 10%` 5-hour quota checkpointing.
  * Mandates anti-self-ratification for HIGH-risk production changes via isolated read-only
    CLI (`agy --model gemini-4-carbon-high --mode plan --sandbox ...`) or clean `research` subagent.
  * Elevates Evidence Before Causality, explicit `[I]`/`[V]`/`[P]`/`[B]` verification states,
    canonical source precedence, and `Mode L` 1-line Spanish flow comments on new/edited critical
    Python functions.
  * Removes hardcoded historical test counts from the constitution (requiring current full-suite
    pass with 0 regressions recorded in `evidence.md`).
-->

# Miner Alerts Constitution

## Core Principles

### I. Production Safety First

The monitor MUST prefer safe observation over automated action when evidence is incomplete. Changes that affect state transitions, alert policies, manual reboot, auto-reboot, degraded mode, startup guard, cooldowns, thermal/fan governance, VNish API presets, or Hashcore execution require explicit validation evidence. False alerts, dirty `restart_required` firmware flags, and unnecessary reboots are production incidents.

### II. Single Source Of Truth For Runtime Configuration

Runtime configuration lives in `app/config.json` and MUST NOT be committed. Documentation and examples use `app/config.example.json` only. Secrets, Telegram tokens, chat IDs from production, miner credentials, OAuth/CLI credentials, and local state (`app/state.json`, `data/*.db`, `data/*.json`) MUST NOT enter specs, docs, or commits.

### III. Telegram Commands Are Operational Controls

Telegram handlers MUST be treated as production control paths. User commands must reply deterministically, avoid silent drops, and preserve confirmation flows for dangerous actions. Click-safe command aliases are allowed only when they map to existing safe behavior and do not bypass confirmation. Automated tests and diagnostics MUST NEVER send synthetic spam to production chats.

### IV. Auto-Reboot Requires Evidence And Gates

Auto-reboot and soft-restart changes MUST preserve QA guardrails, startup guard, sustained failure requirements, cooldowns, reboot windows, fleet/thermal/firmware interlocks, and persisted-state sanitization. `state.json` MUST NOT become a direct trigger for immediate auto-reboot on process start.

### V. Windows Compatibility Is Required

The project targets Windows with PowerShell 5.1, Python virtualenv (`.venv\Scripts\python.exe`), NSSM service `MinerAlerts`, Telegram polling, ASIC API 4028, VNish HTTP API, SQLite EventStore, and Hashcore Toolkit CLI. Validation instructions MUST use Windows-compatible commands (no bash-only `&&`/`||` chaining) and isolated temporary directories under `scratch/` when SQLite file locks are involved.

### VI. Evidence-Based Completion & Evidence Before Causality

`py_compile` is required but insufficient for production-affecting changes. Every finding and completed spec MUST uphold strict evidentiary honesty:

1. **Evidence Before Causality**: Distinguish measured facts from correlation and physical hypothesis. Missing or unreliable telemetry (e.g. AC mains voltage/current, ambient/inlet temperature, elevator cabinet heat, or pool difficulty) MUST be reported as unknown rather than estimated from DC board watts, chip sensors, or converted to zero.
2. **Explicit Verification States**: Never conflate implementation with runtime proof:
   - `[x] [I]`: Implemented with clean `py_compile` and deterministic isolated `pytest` verification.
   - `[x] [V]`: Verified in live Windows/NSSM/fleet runtime with factual commands, timestamps, PID, and logs on the candidate SHA.
   - `[ ] [P]`: Pending.
   - `[ ] [B]`: Blocked by an explicitly named external measurement, physical check, or operator decision.
3. **Exact Traceability**: Each completed spec MUST record exact commands run, `pytest` totals with 0 failures/regressions, Telegram checks when relevant, observed logs, and any blocked runtime validation in `evidence.md`. Duration gates (such as D+1 observation windows) MUST finish naturally and MUST NOT be shortened or extrapolated.

### VII. 3-Pool Multi-Model Routing, Gemini-Only CLI Doctrine & Quota Discipline

Development operates under **Three Independent Quota Pools**, with **`Pool B · Gemini 4`** as the primary self-sufficient engine and **first-class `Gemini-Only` CLI execution** via `agy.exe` whenever external quotas (Codex / Anthropic) are constrained:

1. **Integrator Role Discipline (Non-Hoarding Rule)**:
   - **`Local AGY` (`Pool B · Gemini 4 Neon (High)`, or `Medium` only for bounded mechanical edits)** is the **Master Orchestrator & Sole Disk Integrator**: owns code integration, `py_compile`, `pytest`, `speckit-stabilize`, canonical documentation updates, and serialized `prompt.txt`.
   - **`Gemini 4 Hydrogen (Medium / High)`** (or isolated `research` subagent): high-speed read-only codebase inventories, log/SQLite surveys, and doc scans.
   - **`Gemini 4 Carbon (High` default; `xHigh` strictly restricted)**: deep architectural analysis, multi-threading/lock/FSM debugging (`miner_monitor.py`, `pipeline.py`, `engine.py`, `state_manager.py`, actuadores), and **independent clean-context read-only audits** via CLI.
2. **Optional Cross-Family Pools (When Funded)**:
   - **Pool C — Antigravity Anthropic (`Claude Opus 5.5 High` / `Claude Sonnet 5.5 Medium–High`)**: independent quota bucket (`3p-*` in `agy usage --json`) for adversarial cross-family security/concurrency audits and surgical `R2` diff reviews when available.
   - **Pool A — Codex CLI (`6.2 Astra` / `6.2 Sol`)**: external cross-family channel for architecture ratification or bounded hardening when quota is available and explicitly authorized.
3. **Anti-Self-Ratification & Deterministic Non-Blocking Fallback**:
   - The producing session (`Local AGY`) MUST NOT self-ratify `HIGH`-risk changes (actuators, concurrency, locks, VNish writes, Telegram delivery/routing).
   - Fallback chain for independent read-only verification:
     1. If cross-family quota is authorized and available (`Pool A` or `Pool C`), route there.
     2. Otherwise (**Gemini-Only mode**, default when Codex/3P quotas are exhausted or restricted), invoke an **isolated clean-context read-only audit** via `agy.exe` (`--model gemini-4-carbon-high --sandbox --disable-slash-commands --settings "{\"useG1Credits\":false}" --print "<prompt>"`, omitting `--mode plan` in single-turn `--print` calls so `/plan` does not open a multi-turn loop) or an isolated `research` subagent, recording `Pool`, `Model`, `Effort`, `Handoff ID`, and `SHA`.
4. **Zero Paid-Credits CLI Shield & Effort / Quota Discipline**:
   - Every non-interactive `agy.exe --print` invocation MUST pass `--settings "{\"useG1Credits\":false}"` so development CLI calls never consume paid AI credits.
   - Effort `Low` / `Bajo` is **STRICTLY PROHIBITED** for engineering, planning, debugging, and auditing agents. `xHigh` / `Muy Alto` is **STRICTLY RESTRICTED** to critical deadlock/concurrency or safety arbitration. Retired models (`Gemini 3.8 Flash`, `Gemini 3.7 Flash`, `Claude 4.6`, `6 Luna`, `6.1 Terra`, series `5.6`) are **STRICTLY PROHIBITED**.
   - **Preflight & `<= 10%` Quota Checkpoint**: Before starting heavy multi-step phases or CLI audits, inspect `agy usage --json` (`0` tokens). At **`<= 10%` remaining 5-hour quota** in the active development pool, record a clean checkpoint in `prompt.txt` (verified work, pending tasks, next exact command, and verified `reset_time`) and pause long work until reset or explicit pool switch. Do not run token-burning polling loops or guess unavailable quota values.

### VIII. Serialized Continuity, Handoff Protocol & Console Notification

1. **Serialized `prompt.txt`**: Only the Master Orchestrator (`Local AGY`) updates `prompt.txt` at session closeout or quota checkpoint, keeping it concise, factual, and ready for instant pickup (active spec, verified state, pending items, and exact reading directives).
2. **Mandatory Console Continuity Block**: Every agent response MUST conclude with the standardized **Protocolo de Continuidad Operativa** block defined in `AGENTS.md` (Canal/Pool, Modelo Sugerido, Nivel de Razonamiento, Estado de Contexto, Objetivo Inmediato).

### IX. Single-Spec Execution Invariant (Máximo Una Spec a la Vez)

At any given moment, **AT MOST ONE SPEC MAY BE ACTIVELY IMPLEMENTED OR MODIFIED IN CODE**:

1. **Sequential Atomic Lifecycle**: Multiple future specs may be designed, drafted, and planned in advance (`spec.md`, `plan.md`, `tasks.md`), but production code modifications are strictly sequential and governed by `.specify/feature.json`.
2. **No Spec Cross-Contamination**: Agents MUST NOT mix production code changes belonging to multiple specs within the same turn or branch. Documentation-only or repo-governance updates do not alter production runtime and do not require a service restart, but MUST be kept clearly separated from feature code commits.
3. **Full Spec Closeout Gate**: Before activating a new spec for code modification in `.specify/feature.json`, the preceding active spec MUST complete its lifecycle:
   - Actionable tasks checked in `tasks.md` (or honestly marked blocked `[B]`).
   - Full `py_compile` + `pytest` regression validation passing with 0 failures and 0 regressions (exact totals recorded in `evidence.md`).
   - Preflight verification and documentary normalization via `speckit-stabilize`.
   - Newest-first reverse-chronological minute prepended to `docs/audit/DEVELOPMENT_LOG.md` (never rewriting history).
   - Manual, user-authorized, feature-scoped Git commit and push.

### X. Pre-Implementation Deep Analysis & Engineering Professionalism

Before modifying or refactoring production code in any spec, the agent MUST perform an exhaustive, deep technical analysis:

1. **State & Concurrency Audit**: Identify all shared state variables (e.g. `states`, `is_shutdown_maintenance`, `governor_duty`), lock hierarchies (`state_lock` L1 -> `flush_lock` L2, `AttentionJournal` `RLock`), SQLite WAL access, and thread boundaries involved.
2. **No Half-Baked Refactors**: Code extractions must be complete, modular, typed, and adhere to clean architecture (high cohesion, low coupling, single responsibility). Retaining dead legacy code or creating partial wrappers without migrating callers is strictly prohibited.
3. **Test Invariant Respect**: Verify existing test contracts and harness mocks. Modernize brittle test assumptions thoughtfully without weakening production safety invariants.

### XI. Flow Clarity (`Mode L`) & Immutable Closeout Traceability

1. **Canonical One-Line Spanish Flow Comment (`Mode L`)**: Newly authored or modified non-trivial production Python functions in critical paths (`app/core/`, `app/governance/`, `app/telegram/`, `app/vnish/`) SHOULD carry a concise single-line Spanish flow comment (`<= 110` chars, keeping English code identifiers intact):
   `# <entrada u origen> -> <verbo en presente + decisión> -> <efecto o consumidor>`
2. **Anti-Bloat & Safe Ordering**: Exclude dataclasses/DTOs, trivial getters/properties, constants, and `tests/`. Default to `Mode L` (comments only, zero speculative reordering of legacy code).
3. **Immutable Append-Only Development Log**: `docs/audit/DEVELOPMENT_LOG.md` MUST only receive concise newest-first entries at the top; prior history MUST NEVER be deleted, truncated, or rewritten.

## Development Workflow And Quality Gates

- Read `.specify/feature.json`, the active spec directory, this constitution, `docs/speckit/SPEC_PROGRAM.md`, `docs/speckit/ROADMAP.md`, `docs/speckit/DELIVERY_PLAN.md`, and `docs/speckit/MULTI_AGENT_FRAMEWORK.md` before implementation.
- Future specs MUST preserve their declared dependencies, risk class, and action boundary. A planned spec is not active or implemented merely because its design artifacts exist.
- Reserve a post-rollout observation/fix window for every production-affecting spec. Estimated dates MUST move rather than compress safety gates.
- Do not touch `app/config.json` or `app/state.json` unless the task explicitly requires local runtime alignment.
- Keep changes minimal and scoped. Prefer deterministic checks first (`py_compile`, `pytest`, `git diff --check`, preflight scripts) before invoking expensive review passes.
- For monitor code changes, run `& ".\.venv\Scripts\python.exe" -m py_compile app\miner_monitor.py` plus modified modules and full `pytest` suite.
- For Telegram changes, validate under `DBG_TELEGRAM=1` and `DBG_TELEGRAM_COMMANDS_ONLY=1` without sending live test spam.
- For auto-reboot changes, validate QA blocked behavior before production behavior.
- Commits and pushes are strictly manual, feature-scoped, and require explicit user authorization.

## Governance

This Constitution supersedes conflicting repository guidance. When sources conflict, apply this strict precedence:
1. Executable Python code and verified live runtime behavior (NSSM service, logs, SQLite, ASIC 4028/VNish responses).
2. Same-SHA `pytest` and stabilization/audit evidence (`evidence.md`, `STABILIZATION_REPORT_*.md`).
3. This Constitution (`.specify/memory/constitution.md`).
4. `docs/speckit/ROADMAP.md`, `docs/speckit/SPEC_PROGRAM.md`, and canonical contracts in `docs/operations/` and `docs/architecture/`.
5. `docs/speckit/MULTI_AGENT_FRAMEWORK.md` and skill playbooks (`.agents/skills/`).
6. Historical entries in `docs/audit/DEVELOPMENT_LOG.md` and derived continuity summaries (`prompt.txt`).

Amendments MUST include a Sync Impact Report, dependent skill/doc review, and Semantic Versioning (`MAJOR.MINOR.PATCH`).

**Version**: 2.0.0 | **Ratified**: 2026-07-11 | **Last Amended**: 2026-12-14
