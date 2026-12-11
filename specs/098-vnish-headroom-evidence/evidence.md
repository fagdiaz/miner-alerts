# Evidencia 098 — primera ejecución en sombra

> 10/12/2026 · Solo lectura · La última spec desplegada sigue siendo 097.

- Dependencias de la fase analítica: 097 publicada como `f9e907b` y [095
  ejecutada localmente](../../docs/audit/HASHRATE_HISTORY_20261210_095.md).
- [Corte, cifras y método](../../docs/audit/HASHRATE_SHADOW_20261210_098.md):
  SQLite `mode=ro` con `PRAGMA query_only=ON`; cortes de 24 h / 7 días.
  Dos proyecciones nativas por minero, con GET de status/summary/settings.
  Settings requirió obtener y cerrar una sesión VNish; se confirmaron ambas
  operaciones. No se enviaron cambios de configuración o comandos de minería.
- [Protocolo AC/temperatura de E2](../../docs/operations/ELEVATOR_2_MEASUREMENT.md):
  exportación de instrumentos, puntos de medición, alineación temporal,
  aceptación y límites de atribución. Aún sin instrumentos conectados ni
  captura física verificada.
- `& ".\.venv\Scripts\python.exe" -m py_compile app\miner_monitor.py`: OK.
- `& ".\.venv\Scripts\python.exe" -m pytest -q -p no:cacheprovider tests/test_fan_governor.py tests/test_vnish_client.py tests/test_emergency_thermal_guard.py`:
  79 pruebas aprobadas. Replay de `compute_governor_step` en memoria:
  2298/2380/2499/2580 W, restart pendiente, térmica ausente y emergencia a 95 °C;
  7/7 aserciones. Sin ejecutar escrituras que una decisión pueda proponer.
- Pendientes de cierre: retención de transiciones con causa nativa, muestras
  día/noche con AC/ambiente reales y revisión de atribución. No se certificó
  `speckit-stabilize` para 098 y la 099 no se habilitó. No hubo cambios de
  perfil, servicio, estado persistido ni configuración.

## Preparación de captura y logs nativos

- Importación offline en `tools/elevator_capture_audit.py`: CSV normalizado,
  hashes de origen, cobertura por canal y eventos nativos cruzados con 4028,
  reinicios y códigos de firmware. El EventStore se abre en `mode=ro` y
  `query_only`, sin migraciones ni acceso al monitor. Flujo completo probado
  con CSV/SQLite sintéticos, comprobando que no cambia el hash de la base.
- Lectura acotada vía `collect_vnish_tab`, sin persistir en EventStore.
  El [informe de transiciones](../../docs/audit/VNISH_TRANSITIONS_20261210_098.md)
  corrobora tier efectivo por saltos observados de potencia. El parser
  actual no retiene los cambios de preset nativos; queda abierto E04.
- Sintaxis: `& ".\.venv\Scripts\python.exe" -m py_compile app\miner_monitor.py tools\elevator_capture_audit.py`.
- Pruebas: `& ".\.venv\Scripts\python.exe" -m pytest -q -p no:cacheprovider --basetemp $bt tests/test_elevator_capture_audit.py tests/test_vnish_logs.py tests/test_spec093_elevator_and_firmware_recovery.py tests/test_fan_governor.py`:
  70 aprobadas. `$bt`, `TMP` y `TEMP` apuntaron a un directorio nuevo
  bajo `scratch/`. La primera corrida con el TEMP del entorno no pudo
  reabrir una base temporal del test de colector; pasó al usar ese aislamiento.
- No se encontró captura AC/térmica real disponible. La lectura de logs
  no inició un nuevo colector ni cambió perfiles/configuración/servicio.

## Cierre de la entrega offline

[Speckit-stabilize](../../docs/audit/STABILIZATION_REPORT_20261210_098.md):
8/8, 1733 pruebas y 75 subpruebas. Sin recarga: el servicio estaba Running
y no incorpora ningún cambio en este alcance. Esta validación no cubre
instrumentación física ni persistencia de transiciones nativas.
