# Plan 100 — Gobernanza de capacidad y retención dry-run de backups

> Tipo: plan de implementación · Fecha: 2026-12-14 · Subordinado a Constitución `v2.0.0`.

## Auditoría previa de arquitectura y concurrencia (§X)

- **Locks y rutas críticas:** `app/telegram/callbacks.py:362` y `app/telegram/commands/help.py:101` invocan `fetch_daily_digest_metrics()` dentro de `with state_lock:`. Por ello `inspect_backup()` y `daily_digest.py` **NO deben recorrer `verified/` ni calcular `disk_usage` ni abrir SQLite**; consumen únicamente el subobjeto compacto `capacity` persistido atómicamente en `last_run.json` por el proceso aislado `tools/run_event_store_backup.py` (lectura acotada `<= 64 KiB`, O(1)).
- **Concurrencia de respaldos:** El job programado corre fuera de `MinerAlerts` usando `.backup.lock` (`O_CREAT | O_EXCL`). `apply_retention(dry_run=False)` debe adquirir el mismo `.backup.lock` para impedir borrados concurrentes con un respaldo activo.
- **Retrocompatibilidad de contratos y tests:** Preservar firmas y valores de retorno de `BackupSettings`, `inspect_backup`, `RetentionPolicy.select_generations`, `EventStoreBackup.apply_retention` y `format_daily_digest` cubiertos por `tests/test_backup_reliability.py`, `tests/test_event_store_backup.py` y `tests/test_daily_digest.py`.

## Pasos de implementación

1. **`app/backup/health.py`:** Extender `BackupSettings` con campos opcionales retrocompatibles (`daily_generations`, `weekly_generations`, `monthly_generations`, `warn_free_bytes`, `max_total_bytes`, `retention_auto_apply=False`) y propagar subobjeto `capacity` válido desde `last_run.json` en `inspect_backup()`.
2. **`app/backup/capacity.py` (nuevo módulo):** Implementar `select_retention_generations()` (con fijación garantizada de la copia verificada más reciente), `inspect_backup_capacity()` y `summarize_capacity_for_status()` con comentarios `Mode L` (§XI), límites de recorrido (`max_entries=512`), rechazo de symlinks/escapes y cálculo de espacio/copias restantes.
3. **`tools/event_store_backup.py`:** Reutilizar la lógica compartida en `apply_retention()`, validar marcador de raíz, adquirir `.backup.lock` en `dry_run=False`, bloquear si `kept` quedara vacío, reportar bytes y `skipped_invalid`, y agregar `--action capacity-report` + `--config`.
4. **`tools/run_event_store_backup.py`:** Pasar `RetentionPolicy` desde `BackupSettings`, adjuntar `capacity` (dry-run, sin borrados) a `last_run.json` y agregar flag `--capacity-report`.
5. **`app/telegram/daily_digest.py`:** Mostrar línea compacta de advertencia de capacidad solo cuando `backup_status["capacity"]["capacity_state"]` no sea `"ok"`.
6. **Configuración y documentación:** Actualizar `app/config.example.json` y `docs/operations/BACKUP_AND_RESTORE.md`.
7. **Validación y auditoría:** Pruebas herméticas en `tests/test_backup_capacity_retention.py`, regresión completa `pytest`, dry-run en vivo sobre `backups/` real (verificando 0 eliminaciones), auditoría independiente read-only y reporte `speckit-stabilize`.
