# Tareas 098 — diagnóstico y cierre operativo

- [x] E01: Relevar contratos de lectura, temperaturas, contexto de gobernador, persistencia disponible y límites de status/summary/settings.
- [x] E02: Reproducir discrepancias de meta y potencia de M23/M24 sin escribir configuración ni accionar hardware.
- [x] E03: Definir unidad, procedencia, calidad y cadencia por señal AC/térmica de E2; marcar medios ausentes.
- [x] E04a: Preparar importación y cruce offline: validar CSV, consultar SQLite de solo lectura y producir informe JSON; probar casos incompletos y captura sintética.
- [x] E04b: Contrastar logs nativos de M23/M24 y registrar las limitaciones del parser actual sin cambiar el colector.
- [x] E06a: Comparar episodios E2 contra períodos de carga/horario comparables en EventStore, declarando cobertura y límites de los proxies.

- [x] E07: Normalizar cambios nativos de preset en el colector y distinguir final de autotune; preservar eventos de fallas, límites de lectura y retención.
- [x] E08: Mostrar evidencia de preset en `/firmware <id>` desde SQLite, sin avisos ni efectos sobre diagnóstico de fallas o decisiones de control.
- [x] E09: Auditar eventos históricos de E2 por uptime y origen VNish; distinguir asociación y causa no verificable.

La puerta de regresión completa y el despliegue (colector, recarga de
MinerAlerts, heartbeat y flota) se registran por separado en `evidence.md`.

## No incluidos en esta entrega

- snapshots amplios de gobernanza, automatización de perfiles y causas
  eléctricas deducidas por software.
- E06: la comparación histórica no depende de instrumentación nueva. La
  atribución física y el margen eléctrico no son verificables sin esas
  señales; no se habilita una intervención en 099.
