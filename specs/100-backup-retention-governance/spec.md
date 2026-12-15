# Spec 100 — Gobernanza de capacidad y retención dry-run de backups (`DATA-01`)

> Tipo: especificación activa · Fecha: 2026-12-14 · Riesgo: MEDIUM (solo lectura / dry-run por defecto; sin borrado automático habilitado) · Backlog: `DATA-01` (P1).

## Contexto y motivación

Desde el despliegue de Spec 094 (`2026-11-15`), el respaldo automático diario de las 03:00 ha generado **31 copias verificadas** en `backups/verified/` que ya ocupan **14,29 GiB** (con un crecimiento actual de ~587–593 MiB/día). Hoy existen brechas concretas:

1. `BackupSettings.from_config()` ignora `daily_generations`, `weekly_generations` y `monthly_generations` de la configuración y carece de umbrales de advertencia de espacio (`warn_free_bytes`, `max_total_bytes`).
2. `EventStoreBackup.apply_retention()` no verifica el marcador `.miner-alerts-backup-root-v1`, no toma `.backup.lock` al aplicar, no fija explícitamente la copia válida más reciente ante desvío de reloj y no informa bytes retenidos, recuperables ni directorios inválidos/huérfanos.
3. No existe un reporte determinista de capacidad/retención dry-run ni visibilidad de presión de disco en el reporte diario (sin bloquear `state_lock`).

## Escenarios

- **P1 (Capacidad y proyección):** El operador consulta el estado de capacidad de respaldos y ve copias verificadas, GiB ocupados en `verified/` y `temporary/`, espacio libre real del disco, copias estimadas restantes antes de `minimum_free_bytes`, directorios corruptos/huérfanos y qué copias serían retenidas o liberables bajo la política configurada (`daily`/`weekly`/`monthly`) **sin borrar ningún archivo**.
- **P1 (Seguridad fail-closed en retención):** La tarea programada diaria **nunca ejecuta borrado destructivo automático** (`retention_mode: "dry_run_only"`). Incluso si se invoca `apply_retention(dry_run=False)` manualmente vía CLI, exige marcador de raíz, bloque exclusivo `.backup.lock`, contención dentro de `verified/` (sin symlinks ni escapes) y **conserva siempre la copia verificada más reciente**.
- **P2 (Visibilidad sin impacto en `state_lock`):** `run_event_store_backup.py` persiste un resumen compacto `capacity` dentro de `last_run.json` (escritura atómica). `inspect_backup()` y `daily_digest.py` lo leen en O(1) sin abrir SQLite, sin hashear y sin recorrer directorios bajo `state_lock`, mostrando aviso solo si hay presión de espacio o presupuesto excedido.

## Requisitos funcionales

- **FR-01:** Extender `BackupSettings` (`app/backup/health.py`) de forma 100 % retrocompatible con `daily_generations` (`14`), `weekly_generations` (`8`), `monthly_generations` (`12`), `warn_free_bytes` (`5 GiB`), `max_total_bytes` (`0` = desactivado) y `retention_auto_apply` (`false`).
- **FR-02:** Crear evaluador de solo lectura `app/backup/capacity.py` (`inspect_backup_capacity`) que valide `.miner-alerts-backup-root-v1`, recorra acotadamente `verified/` y `temporary/` rechazando symlinks/escapes, separe directorios inválidos/corruptos, evalúe retención UTC fijando la copia válida más reciente y clasifique `capacity_state` (`ok`, `warn_free_space`, `warn_budget`, `warn_unclassified`, `blocked_space`, `invalid_root`, `missing_root`).
- **FR-03:** Endurecer `EventStoreBackup.apply_retention()` en `tools/event_store_backup.py`: validar marcador de raíz, adquirir `.backup.lock` cuando `dry_run=False`, rechazar symlinks/escapes, fijar la copia válida más reciente, reportar `kept_bytes`, `reclaimable_bytes`/`reclaimed_bytes` y `skipped_invalid` manteniendo intactas las claves previas (`status`, `kept`, `to_delete`/`deleted`), y agregar `--action capacity-report` + soporte `--config`.
- **FR-04:** En `tools/run_event_store_backup.py`, inyectar la `RetentionPolicy` configurada a `EventStoreBackup`, adjuntar resumen compacto `capacity` (dry-run, cero borrados) a `last_run.json` y exponer `--capacity-report` en solo lectura.
- **FR-05:** En `app/backup/health.py` y `app/telegram/daily_digest.py`, leer `capacity` desde `last_run.json` en O(1) y mostrar aviso compacto solo ante advertencia/bloqueo de capacidad, preservando el formato normal cuando `capacity_state == "ok"` o ausente.
- **FR-06:** Documentar las claves nuevas en `app/config.example.json` y el procedimiento dry-run en `docs/operations/BACKUP_AND_RESTORE.md`. Probar el dry-run en solo lectura contra `backups/` real verificando 0 mutaciones.

## Criterios de éxito y límites

- 100 % de pruebas existentes + nuevas pruebas herméticas de Spec 100 en PASS (`0` fallos).
- Dry-run ejecutado en vivo contra `backups/` real con inventario exacto (`31` copias / `14,29 GiB` sin borrar nada).
- Auditoría independiente de solo lectura vía `agy` CLI (`Gemini 4 Carbon High`) o subagente limpio **RATIFICADA**.
- **Fuera de alcance:** borrado automático en tarea programada, réplica a disco externo/nube y cambios sobre ASICs/VNish.
