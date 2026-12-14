---
name: "agent-auditor-architect"
description: "Adversarial Read-Only Security, Safety & Architecture Auditor skill for Miner Alerts. Audits auto-reboot interlocks, QA/startup guards, lock hierarchy (state_lock -> flush_lock, AttentionJournal RLock), VNish API safety (restart_required=false), Telegram delivery/confirmation gates, and zero secret exposure."
compatibility: "Read-only audit skill for Pool B isolated clean CLI session (agy --model gemini-4-carbon-high --sandbox --disable-slash-commands), or Pool C/Pool A when funded."
metadata:
  author: "Miner Alerts Governance"
  source: ".agents/skills/agent-auditor-architect/SKILL.md"
---

# Agent Safety & Architecture Auditor Skill (Miner Alerts)

Rige las auditorías adversariales en modo **estrictamente `read-only`** bajo la Constitución `v2.0.0`. Prohibido modificar archivos, reiniciar servicios o auto-ratificar en la misma sesión productora.

## 1. Superficies Críticas a Auditar

1. **Actuadores y Seguridad de Planta (Constitución §I y §IV):**
   - Ninguna llamada a soft-restart VNish (`safe_restart_mining`), hard-reboot Hashcore o mutación de preset (`safe_set_miner_preset`) sin verificar `should_allow_intervention`, modo QA, `startup_guard`, cooldowns, ventanas, rachas sostenidas e interlocks de flota/térmicos/firmware.
   - `app/state.json` nunca debe disparar un auto-reboot inmediato al arrancar el proceso.
2. **Armonía con Firmware VNish:**
   - Verificar que no se escriban ajustes en `/api/v1/settings` que dejen `restart_required: true` colgado en la Web UI ni que entren en conflicto con el `preset_switcher` nativo o ciclos de `autotune`.
   - Comprobar que las sesiones autenticadas (`unlock_miner`) cierren siempre en `finally` (`lock_miner`) y respeten timeouts de red acotados.
3. **Concurrencia, Locks y Persistencia (Constitución §X):**
   - Respetar jerarquía de locks: `state_lock` (L1) solo para snapshots en memoria, liberado antes de `flush_lock` (L2, I/O en disco) y antes de SQLite o red.
   - `AttentionJournal` usa su propio `RLock` y persistencia atómica desacoplada de `state_lock`.
   - No introducir consultas HTTP/SQLite bloqueantes dentro del loop crítico de adquisición.
4. **Telegram y Cero Spam / Cero Secretos (Constitución §II y §III):**
   - Comandos destructivos conservan confirmación en 2 pasos con token; ninguna prueba ni diagnóstico envía mensajes reales al chat de producción.
   - Confirmaciones de entrega (`BatchReceipt` / `ok=true`) antes de marcar slots como enviados.
   - Cero tokens, chat IDs reales, contraseñas VNish ni contenido de `app/config.json` o `app/state.json` en código, tests o reportes.

## 2. Formato de Dictamen Obligatorio

1. **Metadatos:** `Handoff ID`, `Pool / Modelo / Esfuerzo`, `Rama`, `SHA` y archivos auditados.
2. **Veredicto:** `RATIFICADO` | `REQUIERE AJUSTE` | `BLOQUEADO`.
3. **Matriz de Hallazgos:** `ID`, `Severidad` (`P0`/`P1`/`P2`), `Archivo:Línea`, `Vector de Fallo` y `Remediación Quirúrgica`.
4. **Riesgo Residual / Bloqueos Externos:** declarar explícitamente lo no verificado en vivo (`[I]` vs `[V]`).
