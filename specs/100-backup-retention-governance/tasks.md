# Tareas 100 — Gobernanza de capacidad y retención dry-run de backups (`DATA-01`)

- [x] B01: Extender `BackupSettings` y `inspect_backup()` en `app/backup/health.py` con campos de retención/capacidad retrocompatibles (rechazando `bool`/floats en enteros) y lectura O(1) de `capacity` desde `last_run.json`.
- [x] B02: Implementar evaluador de solo lectura `app/backup/capacity.py` (validación de marcador, rechazo de symlinks/escapes, detección de directorios inválidos, retención con pinning de la copia más reciente y proyección de espacio libre/copias restantes) con comentarios `Mode L`.
- [x] B03: Endurecer `EventStoreBackup.apply_retention()` y agregar `--action capacity-report` / `--config` en `tools/event_store_backup.py` (marcador, `.backup.lock` en apply, bloqueo en escaneo truncado, `target_bdir.resolve().parent`, `kept_bytes`/`reclaimable_bytes`/`skipped_invalid`/`delete_failures`).
- [x] B04: Integrar `RetentionPolicy` configurada, resumen dry-run `capacity` en `last_run.json` (sin borrado automático) y flag `--capacity-report` en `tools/run_event_store_backup.py`.
- [x] B05: Exponer aviso compacto de presión de capacidad en `app/telegram/daily_digest.py` leyendo solo metadatos O(1) de `backup_status["capacity"]` con parseo defensivo.
- [x] B06: Actualizar `app/config.example.json` y `docs/operations/BACKUP_AND_RESTORE.md`.
- [x] B07: Agregar suite hermética `tests/test_backup_capacity_retention.py` cubriendo umbrales de espacio, presupuesto, directorios corruptos/symlinks, `.backup.lock`, pinning de copia más reciente, rechazo de `bool`, zero-auto-delete y digest.
- [x] B08: Ejecutar `py_compile`, regresión completa `pytest` (`1746 + 75` PASS), dry-run en vivo de solo lectura sobre `backups/` real (`31 -> 31`, `0` mutaciones), auditoría independiente read-only (`MA-20261214-100-AUDIT-R2` `RATIFICADO`) y cierre documental (`evidence.md`, `DEVELOPMENT_LOG.md`, `prompt.txt`, `ROADMAP.md`).
