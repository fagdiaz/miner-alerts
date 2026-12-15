# Auditoría estática del stack opcional de observabilidad (`INFRA-01`)

> Tipo: auditoría estática (`[I]` únicamente — sin `docker build` ni ejecución de contenedores) · Revisión: 2026-12-14 · Subordinada a `docs/speckit/ROADMAP.md`.

## 1. Alcance y límites

Revisión de solo lectura sobre `docker-compose.observability.yml`, `Dockerfile.metrics`, `Dockerfile.dashboard`, `Dockerfile.diagnostics`, `requirements-observability.txt`, `observability/` y documentación relacionada. No se ejecutó Docker ni se certifica despliegue en vivo (`[I] != [V]`).

## 2. Hallazgos accionables

### P1 — Builds de Docker rotos tras desacoplamiento (Spec 091) y exposición de seguridad

| ID | Archivo:Línea | Hallazgo | Impacto |
|---|---|---|---|
| INF-01 | `Dockerfile.metrics:9` | `COPY app/metrics_snapshot.py app/` apunta a ruta obsoleta; el módulo vive en `app/core/metrics_snapshot.py` (importado en `tools/metrics_exporter.py:30`). Copiar solo el módulo sin `app/core/__init__.py` para evitar arrastrar `state_manager`/`engine`. | Build falla. |
| INF-02 | `Dockerfile.dashboard:5-6` | `COPY app/stability_profile.py` y `COPY app/mining_quality.py` fallan; ambos módulos migraron a `app/core/` (`tools/operations_dashboard.py:22-23`). | Build falla. |
| INF-03 | `Dockerfile.diagnostics:5` | Copia únicamente `tools/miner_diagnostics.py` y omite `app/network/cgminer_client.py` (importado en `tools/miner_diagnostics.py:26`). | `ModuleNotFoundError` al arrancar. |
| INF-04 | `docker-compose.observability.yml:53-54` | Grafana publica `"3000:3000"` en `0.0.0.0`, contradiciendo la política loopback-only declarada en `:5` (Prometheus sí usa `127.0.0.1:9090` en `:35`). | Exposición en LAN. |
| INF-05 | `docker-compose.observability.yml:49-50` | Credenciales por defecto hardcodeadas (`GF_SECURITY_ADMIN_USER=admin`, `GF_SECURITY_ADMIN_PASSWORD=admin`). | Riesgo de acceso no autorizado. |

### P2 — Endurecimiento, dependencias y deriva documental

| ID | Archivo:Línea | Hallazgo |
|---|---|---|
| INF-06 | `Dockerfile.dashboard:1-10`, `Dockerfile.diagnostics:1-8` | Sin directiva `USER` (ejecutan como `root`, a diferencia de `Dockerfile.metrics:13-14` `exporteruser`). |
| INF-07 | `docker-compose.observability.yml:64-66` | La red `internal_observability` define `internal: false` (permite egreso externo). |
| INF-08 | `requirements-observability.txt:2`, `Dockerfile.metrics:6-7` | Instala `prometheus-client==0.20.0`, sin uso real en `tools/metrics_exporter.py:17-39` (usa stdlib `http.server`). |
| INF-09 | `docs/operations/OBSERVABILITY.md:56-62`, `docs/architecture/TECHNOLOGY_STRATEGY.md:39-43` | Documentan brechas de `Dockerfile.metrics` y Grafana `3000`/credenciales, pero omiten la rotura de `Dockerfile.dashboard` y `Dockerfile.diagnostics`. |

## 3. Controles verificados consistentes (`[I]`)

- Flags CLI coinciden con los scripts actuales: `tools/metrics_exporter.py:278-281` (`--snapshot-path`, `--port`), `tools/operations_dashboard.py:699-701` (`--db`, `--out`, `--hours`) y `tools/miner_diagnostics.py:421-422` (`--config`, `--out`).
- `.dockerignore:15-24` excluye correctamente `app/config.json`, `app/state.json`, `data` y `*.db*`.
- `exporter` en compose usa `read_only: true` (`:14`), monta `./diagnostics/metrics:ro` (`:16`) y no publica puertos al host.
- `observability/prometheus/prometheus.yml:10` (`exporter:9100`), datasources/dashboards de Grafana y las métricas PromQL coinciden con `tools/metrics_exporter.py:117-221`.
