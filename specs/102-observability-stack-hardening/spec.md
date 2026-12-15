# Spec 102 — Endurecimiento del stack opcional de observabilidad (`INFRA-01`)

> Tipo: especificación de infraestructura opcional · Fecha: 2026-12-14 · Riesgo: LOW/MEDIUM (solo Dockerfiles auxiliares, compose y docs; cero impacto sobre `MinerAlerts` ni ASICs) · Backlog: `INFRA-01` (P2).

## Hallazgos remediados (desde `docs/audit/OBSERVABILITY_STACK_AUDIT_20261214.md`)

1. **Rutas post-Spec 091 corregidas (`P1`):**
   - `Dockerfile.metrics`: copia `app/core/metrics_snapshot.py` y `tools/metrics_exporter.py` (elimina `pip install` innecesario de `prometheus-client` ya que el exporter usa stdlib puro).
   - `Dockerfile.dashboard`: copia `app/core/stability_profile.py`, `app/core/mining_quality.py` y `tools/operations_dashboard.py`.
   - `Dockerfile.diagnostics`: copia `app/network/cgminer_client.py` y `tools/miner_diagnostics.py`.
2. **Seguridad y aislamiento (`P1`/`P2`):**
   - `docker-compose.observability.yml`: Grafana restringido estrictamente a `127.0.0.1:3000:3000` (loopback-only), credenciales `admin/admin` reemplazadas por variables obligatorias fail-closed (`GRAFANA_ADMIN_USER`, `GRAFANA_ADMIN_PASSWORD`), red `internal_observability` con `internal: true` (exporter sin egreso externo ni puertos al host) y red separada `loopback_ui` solo para `prometheus`/`grafana`.
   - `Dockerfile.dashboard` y `Dockerfile.diagnostics` fijados en `python:3.12-slim-bookworm` con usuario no-root (`USER`).
3. **Verificación contractual (`[I]`):** pruebas herméticas en `tests/test_observability_stack_contracts.py` validando rutas `COPY`, `USER` no-root, compose loopback/secretos y ejecución real `--help` de los 3 entrypoints en árboles aislados con únicamente los archivos copiados por cada Dockerfile.
