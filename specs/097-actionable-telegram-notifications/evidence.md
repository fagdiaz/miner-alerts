# Evidencia097

## Diagnóstico16/11/2026

- Rama inicial limpia codex/096-native-switcher-restart-safety, HEAD145661a (documentación), código0963028a18 publicado.
- TelegramDesktop leído sin enviar comandos ni mensajes; contraste conlogs. Hasta14:24local:21avisosPOWER_CHANGE y8COOLING_WARNING; un episodioM26 produjo HASHBOARD/LOW/HASHBOARD/recuperación. Digest10:00 sin acciones humanas claras. Configuraba10:00,22:00; operador eligió22:00.
- Persistencia de digest se marcaba en enqueue, no en entrega; SQL bajo state_lock. Watchdog independiente conserva avisos reales; lease evita los correspondientes a recargas planificadas.
- Protección nativa79/84/300s y caps2500/2500/2500/2300 no se alteran. Hallazgos físicos no resueltos por notificaciones.

## QA previo

QA previo: PASS, riesgo HIGH. Contratos inspeccionados: cola 15 campos, confirmación HTTP 093, detección/guardas 096, digest y locks. Diseño exige recibos negativos, persistencia y fail-open; comandos y actuadores sin cambios. Sintaxis baseline py_compile en miner_monitor/sender/daily_digest/engine/pipeline PASS. PowerShell no disponible funcionalmente en esta sesión (arranque bloqueado documentado); preflight equivalente por CMD/Python.

## Implementación y Validación (N003-N007)

- Política de atención implementada en `app/telegram/attention.py`: `AttentionJournal` atómico (RLock independiente, sin dependencias con `state_lock`), `BatchReceipt` para confirmación tras entrega completa de multichunk por Bot API, clasificación estricta `is_routine()`.
- Integración en `app/telegram/sender.py`: supresión de rutinas a `journal.defer(...)`, reserva atómica y confirmación de transporte.
- Integración en `app/core/engine.py` (DetectionHook): escalamiento de incidentes solo tras fallas sostenidas (OFFLINE >= 300s, LOW/HASHBOARD >= 600s). Separación de alertas críticas térmicas (FAN_DEFECT, CRITICAL_HEAT).
- Integración en `app/core/pipeline.py` (PostTickHook) y `app/telegram/daily_digest.py`: reporte accionable a las 22:00 con snapshot aislado, resumen de rutinas y recuperaciones.
- Pruebas unitarias y de integración:
  - `tests/test_actionable_telegram.py`: 45/45 tests PASS (0.90s).
  - Suite de regresión completa: 1712 tests pass, 75 subtests pass (46.89s) bajo `DBG_TELEGRAM=1` y `DBG_TELEGRAM_COMMANDS_ONLY=1`.
  - py_compile: 100% PASS en todos los módulos de producción y pruebas.
  - Secret scan: 0 credenciales en diff/archivos modificados.
  - Config alignment: 0 claves huérfanas frente a `config.example.json`.

## Despliegue y Verificación en Vivo (N008)

- Configuración respaldada: `diagnostics/telegram-097/config.pre_097.json` y `app/config.json.bak_097`.
- `app/config.json` actualizado atómicamente: `"telegram_attention_enabled": true`, `"daily_digest_time": "22:00"`, `"telegram_attention_offline_seconds": 300`, `"telegram_attention_degraded_seconds": 600`.
- Recarga de servicio: lease de mantenimiento en watchdog de 180s aplicado. `nssm restart MinerAlerts` ejecutado en 2.20s. Nuevo PID: 10332.
- Verificación de arranque:
  - `CONFIG path=... exists=true sha=c006e1e3` cargado.
  - `Startup safety guard activo por 600 segundos`.
  - `EVENT_STORE enabled=true schema=7`.
  - Sin excepciones en `logs/out.log` ni `logs/err.log`.
- Verificación de flota vía API 4028:
  - S19JPRO-23: 87.2 TH/s, 100% fan, 3/3 placas OK.
  - S19JPRO-24: 80.1 TH/s, 100% fan, 3/3 placas OK.
  - S19JPRO-25: 86.9 TH/s, 100% fan, 3/3 placas OK.
  - S19JPRO-26: 83.5 TH/s, 100% fan, 3/3 placas OK.
  - Hashrate total de flota: ~338-343 TH/s.
- Watchdog: evaluación en verde (`healthy=true suppressed=false reasons=none`).
- Tareas R001-N009 completadas. Publicación git manual pendiente de autorización.

## Revalidación y cierre técnico 10/12/2026

[Evidencia de estabilización](../../docs/audit/STABILIZATION_REPORT_20261210_097.md):
preflight 8/8, 1712 pruebas y 75 subpruebas aprobadas. 23 slots de las 22:00
confirmados entre 16/11 y 09/12, 669 rutinas consolidadas en 23 fechas completas.
Servicio y cuatro mineros respondieron a consultas; sin reinicio, despliegue nuevo
ni modificaciones de perfiles. Publicación Git manual pendiente y sin cambio
de feature activa.
