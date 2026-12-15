# Observabilidad y liveness

> Tipo: referencia operativa · Revisión: 2026-12-14.

## Monitor y watchdog

El monitor publica heartbeat con PID y timestamps de tick, poller y sender. El watchdog
es un proceso independiente que revisa vida del monitor y SCM, notifica según su política
y participa en la supervisión de recuperación del servicio. No es un actor sobre mineros.

```powershell
& .\.venv\Scripts\python.exe tools\monitor_watchdog.py --config app\config.json --no-notify
Get-Content -LiteralPath .\data\monitor_heartbeat.json
Get-Content -LiteralPath .\logs\watchdog.log -Tail 10
```

La consulta no sustituye la verificación de salud de ASICs. El lease de mantenimiento
para una recarga planificada se explica en el [runbook](RUNBOOK.md).

## Métricas

[tools/metrics_exporter.py](../../tools/metrics_exporter.py) consume un snapshot
sanitizado; el path por defecto del contrato es `diagnostics/metrics/current.json`.
No acepta `--config`. Ejemplo de consulta puntual sin abrir un listener:

```powershell
& .\.venv\Scripts\python.exe tools\metrics_exporter.py --snapshot-path diagnostics\metrics\current.json --dry-run
```

Para un listener local expresamente habilitado:

```powershell
& .\.venv\Scripts\python.exe tools\metrics_exporter.py --host 127.0.0.1 --port 9100 --snapshot-path diagnostics\metrics\current.json
```

La frescura del snapshot debe demostrarse: un servidor HTTP accesible no asegura datos
actuales. [metrics_sync.py](../../tools/metrics_sync.py) es un productor auxiliar que
escribe snapshots; su presencia no demuestra ejecución continua ni integración automática.

## Dashboard estático

Lectura de SQLite y escritura de HTML local, sin controles de hardware:

```powershell
& .\.venv\Scripts\python.exe tools\operations_dashboard.py --db data\miner_alerts.db --out diagnostics\dashboard\index.html --hours 24
```

Regenerar la vista para actualizarla y revisar antigüedad de datos. No exponer archivos
privados ni montar configuración/credenciales en un contenedor de reportes.

## Stack Docker opcional: endurecido estáticamente (`[I]`, despliegue en vivo opcional)

El manifiesto real es [docker-compose.observability.yml](../../docker-compose.observability.yml).
No existe la antigua ruta `observability/docker-compose.metrics.yml` usada por manuales previos.

Con Spec 102 (`INFRA-01`), se corrigieron y cubrieron por pruebas contractuales (`[I]`) las
brechas de la [auditoría del 14/12](../audit/OBSERVABILITY_STACK_AUDIT_20261214.md):

- [Dockerfile.metrics](../../Dockerfile.metrics), [Dockerfile.dashboard](../../Dockerfile.dashboard)
  y [Dockerfile.diagnostics](../../Dockerfile.diagnostics) copian las rutas actuales post-091
  (`app/core/*`, `app/network/cgminer_client.py`), fijan `python:3.12-slim-bookworm` y ejecutan
  como usuario no-root (`USER`). `tools/metrics_exporter.py` usa solo stdlib de Python.
- [docker-compose.observability.yml](../../docker-compose.observability.yml) liga tanto
  Prometheus (`127.0.0.1:9090:9090`) como Grafana (`127.0.0.1:3000:3000`) estrictamente a
  loopback, exige variables explícitas (`GRAFANA_ADMIN_USER`, `GRAFANA_ADMIN_PASSWORD`) sin
  credenciales hardcodeadas, y aísla `exporter` en `internal_observability` (`internal: true`)
  sin puertos al host ni egreso externo.

Esta verificación es estática y de contratos (`[I]`); no se ejecutó `docker compose up` en el
host de producción ni se certifica un despliegue activo (`[V]`).
