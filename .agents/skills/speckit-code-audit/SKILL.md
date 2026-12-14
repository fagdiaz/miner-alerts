---
name: "speckit-code-audit"
description: "Autonomous read-only Python code audit skill for Miner Alerts. Verifies Constitution v2.0.0 compliance across actuator safety gates, lock hierarchy, VNish session/preset contracts, Telegram no-spam/delivery confirmation, secret hygiene, and Mode L 1-line flow comments."
compatibility: "Read-only audit skill for Pool B (Gemini 4 Neon/Carbon) or isolated CLI."
metadata:
  author: "Miner Alerts Governance"
  source: ".agents/skills/speckit-code-audit/SKILL.md"
---

# Speckit Code Audit — Miner Alerts (Read-Only)

Ejecuta una auditoría estática y arquitectónica en **solo lectura** sin modificar archivos del repositorio.

## Lista de Verificación

1. **Constitución §I y §IV (Seguridad de Planta y Actuadores):**
   - Cero llamadas sin gate a reboot/restart/preset; QA mode, `startup_guard`, cooldowns, ventanas e interlocks preservados.
   - Sin mutaciones en `/api/v1/settings` que dejen `restart_required: true` ni sesiones `unlock_miner` sin `lock_miner` en `finally`.
2. **Constitución §II y §III (Configuración, Secretos y Telegram):**
   - Cero secretos, tokens, contraseñas o rutas de usuario hardcodeadas; toda nueva clave reflejada en `app/config.example.json`.
   - Confirmaciones 2-step intactas; ningún envío de prueba al chat de producción.
3. **Constitución §V y §X (Concurrencia, Locks y Windows):**
   - Respeto estricto de jerarquía `state_lock` (L1) -> `flush_lock` (L2); cero I/O de red o SQLite bajo `state_lock`.
   - Timeouts explícitos en sockets TCP 4028 y peticiones HTTP; consultas analíticas SQLite en `mode=ro` + `query_only=ON`.
4. **Constitución §VI y §XI (Evidencia y Claridad de Flujo):**
   - Cero inferencia de AC/ambiente desde sensores DC/chip; datos ausentes representados como `None`/desconocido.
   - En funciones críticas nuevas o tocadas (`app/core/`, `app/governance/`, `app/telegram/`, `app/vnish/`), comentarios de flujo `Mode L` en español (`<= 110` chars) respetando exclusiones anti-bloat.
