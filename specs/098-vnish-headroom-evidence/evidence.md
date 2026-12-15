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

## Revisión con telemetría disponible

SQLite de producción en `mode=ro` y `query_only`. El [cruce histórico E2](../../docs/audit/E2_HISTORY_20261210_098.md)
reprodujo los 11 episodios solo E2 con tres ventanas de agrupación, y
encontró 10 comparaciones con referencias de carga y horario parecidos.
No se cambió el monitor. El CSV físico es opcional para el diagnóstico
observacional; no se estima temperatura del elevador ni AC desde 4028.

## Validación y verificación de producción

- 2026-12-10 23:33 (UTC−3): `speckit-stabilize` 8/8; 1737 pruebas y
  75 subpruebas pasaron, con 4/4 mineros operativos en ese corte. El
  primer intento de recarga no se ejecutó por falta de permisos de Windows.
- 2026-12-11: se observó un arranque posterior a los cambios (01:29:48,
  PID 8696). El watchdog informó servicio Running, sin acciones ni
  supresión, a las 14:57. El heartbeat avanzó de 1617 a 1618, con poller y
  sender frescos y cola vacía. No se hizo una segunda recarga.
- SQLite de producción en modo solo lectura: 180 eventos `tuning` en
  cuatro mineros, 17 con fecha de origen de las últimas 24 h. Verifica
  que el colector ya persiste los nuevos eventos. La entrega de
  `/firmware <id>` al chat no se probó en este corte.
- Sin cambios de perfiles, ventilación, configuración ni acciones sobre
  los ASICs. El piloto 099 sigue bloqueado.

## Cierre observacional y publicación (2026-12-14)

- **Publicación Git:** entrega 2 de Spec 098 publicada como `4dd41d4` (16 archivos) tras
  `py_compile` PASS, suite completa `1737 passed, 75 subtests passed` (`111,51 s` bajo
  `DBG_TELEGRAM=1`, `DBG_TELEGRAM_COMMANDS_ONLY=1`), `git diff --check` limpio, `0` secretos y
  auditoría independiente read-only `MA-20261214-098-AUDIT` **RATIFICADA**.
- **Evidencia en vivo de 3,8 días (`2026-12-11 01:30` → `2026-12-14 20:25`, PID `8696`):**
  `243` eventos `tuning` totales en SQLite (`78` dentro de la ventana exacta de 3,8 días),
  `10.911` muestras 4028 por minero y `336,70 TH/s` efectivos de flota. Ver
  [evidencia de margen VNish y permanencia por tier](../../docs/audit/VNISH_HEADROOM_EVIDENCE_20261214_098.md).
- **Hallazgo vivo detectado en M24:** `7` eventos consecutivos `firmware_settings_corrupted`
  (`Could not parse file /config/cgminer.conf trailing characters at line 71 column 2`) entre
  `18:31:22` y `20:21:22` tras el downstep de emergencia térmico de las `18:27:50`; documentado
  para revisión del operador sin intervenir hardware.
- **Límites preservados (`[B]`):** prueba en vivo de `/firmware 23` en Telegram, captura AC/térmica
  física de E2 y métricas de pool por worker siguen pendientes. **Spec 099 sigue bloqueada.**
