# Tareas 098 — entrega offline

- [x] E01: Relevar contratos de lectura, temperaturas, contexto de gobernador, persistencia disponible y límites de status/summary/settings.
- [x] E02: Reproducir discrepancias de meta y potencia de M23/M24 sin escribir configuración ni accionar hardware.
- [x] E03: Definir unidad, procedencia, calidad y cadencia por señal AC/térmica de E2; marcar medios ausentes.
- [x] E04a: Preparar importación y cruce offline: validar CSV, consultar SQLite de solo lectura y producir informe JSON; probar casos incompletos y captura sintética.
- [x] E04b: Contrastar logs nativos de M23/M24 y registrar las limitaciones del parser actual sin cambiar el colector.

## No incluidos en esta entrega

- E04: diferido. Retener telemetría de transición en el colector; esta entrega
  solo analiza los logs nativos e importa CSV a memoria, sin persistencia.
- E05: parcial. Replay del gobernador cubierto; faltan QA/semántica de
  transiciones nativas y autotune para una eventual integración.
- E06: bloqueado por falta de una captura AC/térmica real día/noche. La
  validación de software offline no cierra esta observación ni habilita 099.
