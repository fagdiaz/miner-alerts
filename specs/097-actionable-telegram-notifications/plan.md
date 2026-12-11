# Plan 097

1. Baseline096 publicada3028a18/145661a; cierre software confirmado, D+1 se mantiene como seguimiento. Activar solo097;095 sigue planificada.
2. Nueva política modular app/telegram/attention.py: clasificación explícita de rutinas, incidentes temporales y journal atómico con lock propio. Detección llama al observador con datos adquiridos, no hace IO a mineros. La política no modifica MinerState ni toma state_lock.
3. Sender: política opt-in, comandos siempre responden. Tipos de estado rutinarios sustituidos por incidentes sostenidos; cooling utiliza severidad estructurada. Confirmaciones de automatismos que marcaban is_command=True se corrigen solo donde no son comandos. Tipos desconocidos fail-open.
4. Confirmación opcional por lote en sender, manteniendo tupla legacy15 campos cuando no se solicita recibo. Callback recibe éxito solo después de todos los fragmentos confirmados. Nunca toma state_lock. Journal bajo lock propio, escrituras atómicas; no red dentro de locks.
5. PostTick: snapshot de estados bajo state_lock; consultasSQL fuera. Reserva duradera de slot, confirmación desde worker, actualización de marcadorlegacy desde PostTick, no desde worker. Reserva expira con reintento acotado tras fallo.
6. Digest: acciones actuales/recurrentes, datos históricos y cobertura explícita, éxito automático separado de falla pendiente. No inferir capacidad/costo/causa eléctrica.
7. Tests antes/con código; QA HIGH, py_compile, pytest completo bajoDBG_TELEGRAM=1/COMMANDS_ONLY=1. Ejemplos locales, sin mensajes de prueba. Configexample/documentación alineados; configreal solo para activar política y22:00.
8. Gate speckit-stabilize: diff/secretos/documentos/tests, leasewatchdog, reload monitor, lectura de4mineros y observación. PowerShell en este host se bloquea al arrancar; usar equivalentesCMD/Python documentados, sin afirmar ejecución dePS. Gitmanual sin autorización nueva097.

## Concurrencia y fallos

DetectionHook es dueño de observaciones; journal compartido con sender se protege con RLock y nunca obtiene locks de contexto/cola. Callback se ejecuta fuera del lock de cola. Snapshot de estados copia campos escalares. No mantener state_lock duranteSQL. Batches con recibo no se coalescen ni se deduplican porhash. Excepciones delcallback se registran y no derriban sender. Persistencia inválida no crea alertas falsas saludables; reevalúa con evidencia actual.
