# Evidencia 100 — Gobernanza de capacidad y retención dry-run de backups (`DATA-01`)

> Fecha: 2026-12-14 · Riesgo: MEDIUM (solo lectura / dry-run por defecto; sin borrado automático) · Rama: `codex/098-vnish-headroom-evidence` (publicación Git manual pendiente).

## 1. Validación automatizada (`[I]`)

- **Sintaxis (`py_compile`, 7 archivos):**
  `& ".\.venv\Scripts\python.exe" -m py_compile app\miner_monitor.py app\backup\health.py app\backup\capacity.py app\telegram\daily_digest.py tools\event_store_backup.py tools\run_event_store_backup.py tests\test_backup_capacity_retention.py` -> **PASS (`RC=0`)**.
- **Suite de regresión completa (`DBG_TELEGRAM=1`, `DBG_TELEGRAM_COMMANDS_ONLY=1`, temporales aislados en `scratch/`):**
  `& ".\.venv\Scripts\python.exe" -m pytest -q -p no:cacheprovider --basetemp scratch\...` -> **1746 passed, 75 subtests passed en 111,98 s (`0` fallos, `0` regresiones)**.
- **Higiene:** `git diff --check` -> **CLEAN (`RC=0`)** · Escaneo de secretos -> **PASS (`0` secretos)**.

## 2. Auditoría independiente de solo lectura (Constitución §VII)

- **Ronda 1 (`MA-20261214-100-AUDIT`, subagente `research` aislado):** `REQUIERE AJUSTE` — detectó 2 P1 (`bool` aceptado por `int()` en `BackupSettings.from_config`; tautología `target_bdir.parent.resolve()` + falta de `verified_root.is_symlink()`) y 3 P2 (unificación en `select_retention_generations`, bloqueo ante `truncated`, guarda defensiva en `daily_digest.py` y largo de comentario `Mode L`).
- **Remediación y Ronda 2 (`MA-20261214-100-AUDIT-R2`, mismo subagente `research` aislado):** **`RATIFICADO`** (`0` P0, `0` P1, `0` P2), con pruebas de regresión agregadas en `tests/test_backup_capacity_retention.py` y suite completa re-ejecutada en verde (`1746 + 75`).

## 3. Verificación en vivo de solo lectura sobre `backups/` real (`[V]` dry-run)

- Comando 1: `& ".\.venv\Scripts\python.exe" tools\run_event_store_backup.py --config app\config.json --capacity-report` -> **`RC=0`**, `capacity_state="ok"`, `retention_mode="dry_run_only"`.
- Comando 2: `& ".\.venv\Scripts\python.exe" tools\event_store_backup.py --config app\config.json --action retention-dry-run` -> **`RC=0`**, `status="dry_run"`.
- Inventario real observado al `2026-12-14`:
  - Copias verificadas en `backups/verified/`: **`31`** (`14,29 GiB` totales; última `20261214T060001Z_9f736ed7` de `615,5 MB`; `0` directorios corruptos/inválidos; `0 B` en `temporary/`).
  - Espacio libre en disco `F:`: **`95,46 GiB`** (`164` copias estimadas restantes sobre `minimum_free_bytes = 1 GiB`).
  - Simulación bajo política vigente (`daily=14, weekly=8, monthly=12`): **`18` copias retenidas (`9,01 GiB`)** y **`13` copias liberables (`5,28 GiB`)**.
  - **Cero mutaciones verificadas:** `verified_dirs_before = 31`, `verified_dirs_after = 31`.

## 4. Pendientes explícitos

- **Publicación Git (`[P]`):** commit y push manuales bajo autorización explícita del operador.
- **Activación en `MinerAlerts` (`[P]`):** `tools/run_event_store_backup.py` corre como proceso independiente a las `03:00` (toma los cambios automáticamente en la próxima corrida); para que el reporte diario del daemon en memoria lea la nueva línea de aviso de capacidad en `daily_digest.py` se requiere reinicio elevado de `MinerAlerts`.
- **Depuración física (`[B]`):** el borrado real (`--action retention-apply`) permanece deshabilitado por defecto hasta revisión y autorización explícita del operador.
