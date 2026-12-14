---
name: "speckit-doc-audit"
description: "Read-only documentation consistency audit skill for Miner Alerts. Verifies synchronization across constitution.md, AGENTS.md, MULTI_AGENT_FRAMEWORK.md, ROADMAP.md, SPEC_PROGRAM.md, DELIVERY_PLAN.md, DEVELOPMENT_LOG.md, active spec artifacts, and DOCUMENTATION_POLICY.md."
compatibility: "Read-only audit skill for Pool B (Gemini 4 Hydrogen/Neon/Carbon)."
metadata:
  author: "Miner Alerts Governance"
  source: ".agents/skills/speckit-doc-audit/SKILL.md"
---

# Speckit Doc Audit — Miner Alerts (Read-Only)

Audita en **solo lectura** que la documentación canónica respete `docs/governance/DOCUMENTATION_POLICY.md` y no contradiga el código ni la Constitución `v2.0.0`.

## Controles Obligatorios

1. **Sincronización Canónica:**
   - `.specify/feature.json` apunta a la única spec activa y no existen números de spec hardcodeados en `AGENTS.md` ni en índices permanentes.
   - `AGENTS.md`, `.specify/memory/constitution.md`, `docs/speckit/MULTI_AGENT_FRAMEWORK.md` y `speckit-stabilize` concuerdan en modelos vigentes (cero referencias residuales a `Gemini 3.8 Flash`, `Claude 4.6` u otros modelos retirados).
   - `ROADMAP.md`, `SPEC_PROGRAM.md` y `DELIVERY_PLAN.md` reflejan estados honestos (`[I]` vs `[V]` vs `[B]`), sin promocionar pruebas unitarias a observación D+1 ni a reparación física.
2. **Higiene Editorial (`DOCUMENTATION_POLICY.md`):**
   - UTF-8, enlaces relativos al repositorio válidos (cero `file:///` ni rutas de usuario locales dentro de docs del repo).
   - Bloques Mermaid válidos (etiquetas con caracteres especiales entre comillas).
   - `docs/audit/DEVELOPMENT_LOG.md` estrictamente en orden cronológico inverso y sin alteraciones del historial previo.
3. **Higiene de Secretos y Stack:**
   - Cero credenciales, tokens Telegram, chat IDs de producción o contenido de `app/config.json`.
   - Cero referencias huérfanas a stacks ajenos (C#/.NET, React, GraphQL, Entity Framework).
