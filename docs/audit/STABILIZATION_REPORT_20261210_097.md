# Estabilización 097 — Telegram orientado a intervención

> Tipo: evidencia de validación · Corte: 2026-12-10 21:42 UTC-3 · Rama: `codex/097-actionable-telegram-notifications` · HEAD inicial: `145661a`.

## Resultado

**Preflight PASS (8/8).** 097 está validada, desplegada y observada. Publicación
manual pendiente; el puntero de implementación sigue en 097. No se editó código
de producción ni se recargó el servicio para este cierre.

| Gate | Evidencia |
|---|---|
| Diff | PASS con `core.autocrlf=false` y `core.whitespace=cr-at-eol` solo para el proceso. El diff crudo acusa CRLF preexistente en el sender y el puntero; no se convirtió el archivo ni se cambió Git global. |
| Secretos / config | Config/state/DB no rastreados, índice sin cambios, config example alineada; preflight sin detección de token. |
| Sintaxis | `py_compile` del monitor y todos los Python tocados por 097, incluidos los nuevos, PASS. |
| Suite | 1712 pruebas y 75 subpruebas PASS en 115,54 s con ambas flags DBG activas. |
| Windows / flota | NSSM Running; lectura independiente de SCM PID 4736; heartbeat en avance y cola 0; API 4028 respondió 4/4, ~347,7 TH/s sumados en la lectura de cierre. Sin envío de comandos Telegram ni escritura a mineros. |
| DoD | Tareas 097 completas y evidencia fechada; defecto físico M26 y observación térmica 096 siguen abiertos. |

## Entrega observada

- `logs/out.log`: 23 slots `@22:00` con un `QUEUED` y un `CONFIRMED`
  cada uno, del 16/11 al 09/12. Sin confirmación el 30/11, dentro del hueco
  de telemetría; no se atribuye la causa de esa ausencia ni se afirma entrega
  ese día. El journal conserva recibos de 08/12 y 09/12
  (~22:00:16), y el marcador persistido del 09/12 coincide. No se certifica
  una garantía de entrega exactamente una vez ni el slot del 10/12, posterior al corte.
- 669 registros de rutina enviados al resumen en 23 fechas completas (17/11–09/12);
  mediana de 29 por día. Esto mide decisiones de consolidación, no el número de
  mensajes que habría recibido el chat sin 097. No hubo comparación directa con
  los mensajes del cliente Telegram ni se indujeron alertas físicas.
- La revisión del diff confirma que la política cambia notificaciones y recibos;
  no añade actos de gobierno sobre hardware. La remoción de `is_command=True`
  en un envío autónomo habilita consolidación, no cambia su acción de recuperación.

## Reproducción y límites

Se ejecutó desde PowerShell el script
`& ".agents/skills/speckit-stabilize/scripts/preflight_stabilize.ps1" -RunTests $true -CheckFleet $true`
con `DBG_TELEGRAM=1`, `DBG_TELEGRAM_COMMANDS_ONLY=1` y TEMP/TMP en un
subdirectorio ignorado de `scratch`. El primer pase falló por CRLF interpretado
como whitespace, ruta TEMP del sandbox con `#` en pruebas SQLite y restricciones
de named pipes/SCM/red. Con TEMP alternativo la suite dejó tres fallas IPC
de permisos; el conjunto IPC pasó 20/20 fuera del sandbox y el preflight completo
aprobó después. No se cambió el código ni se deshabilitaron tests.

No se purgaron logs ni respaldos, no se reinició un despliegue sano y no se
publicó un árbol mezclado con documentación de otras specs. El análisis 095
posterior es de solo lectura, sin activación de otra implementación.
