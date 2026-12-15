# Marco de Trabajo Multi-Agente y Órdenes CLI — Miner Alerts

> Tipo: guía operativa de gobernanza · Revisión: 2026-12-14 · Subordinada a la [Constitución](../../.specify/memory/constitution.md) (`v2.0.0`) y [AGENTS](../../AGENTS.md).

## 1. Arquitectura de 3 Pools con Modo `Gemini-Only` de Primera Clase

`Miner Alerts` adopta la arquitectura de **Tres Pools de Cuota Independientes**, optimizada para operar **100 % en Pool B (Gemini 4 vía Antigravity / `agy.exe`)** cuando la cuota de Codex (Pool A) o Anthropic (Pool C) esté restringida o agotada, sin perder separación de roles ni revisión independiente.

```mermaid
flowchart TD
    subgraph PoolB["POOL B · ANTIGRAVITY GEMINI 4 (Motor Primario y Modo Gemini-Only)"]
        ORCH["Orquestador & Integrador Maestro\nGemini 4 Neon (Alto)\nÚnico escritor en disco, py_compile, pytest, speckit-stabilize y prompt.txt"]
        HYD["Escaneos & Lectura Rápida\nGemini 4 Hydrogen (Medio / Alto)\nInventarios read-only, logs/out.log y SQLite ro"]
        CARB["Arquitectura, Concurrencia & Auditoría Aislada\nGemini 4 Carbon (Alto; xHigh restringido)\nFSM, locks, VNish y revisión independiente por CLI --sandbox"]
        ORCH --- HYD
        ORCH --- CARB
    end

    subgraph PoolC["POOL C · ANTIGRAVITY ANTHROPIC (Opcional si 3p-weekly > 0%)"]
        OPUS["Auditoría Adversarial Cross-Family\nClaude Opus 5.5 (Alto)"]
        SONNET["Re-verificación R2 de Diffs y Tests\nClaude Sonnet 5.5 (Medio / Alto)"]
    end

    subgraph PoolA["POOL A · CODEX CLI (Opcional con cuota autorizada)"]
        ASTRA["Arquitectura & Ratificación\n6.2 Astra (Alto)"]
        SOL["Hardening & Micro-tareas\n6.2 Sol (Medio / Alto)"]
    end

    ORCH ==>|"Auditoría Read-Only Aislada (Default Gemini-Only)"| CARB
    ORCH -.->|"Auditoría Cross-Family (si hay cuota)"| PoolC
    ORCH -.->|"Canal Externo (si hay cuota autorizada)"| PoolA
```

---

## 2. Catálogo de Modelos, Roles y Restricciones

| Pool | Modelo (ID CLI exacto en `agy`) | Esfuerzo Permitido | Rol en `Miner Alerts` | Restricción |
| :--- | :--- | :---: | :--- | :--- |
| **Pool B** | `gemini-4-neon-high` / `gemini-4-neon-medium` | **`Alto`** *(default)* / `Medio` | **Orquestador & Integrador Maestro (`Local AGY`)**: código Python, `py_compile`, `pytest`, `speckit-stabilize`, docs y `prompt.txt`. | Único escritor en disco. Prohibido `Low`. |
| **Pool B** | `gemini-4-hydrogen-medium` / `gemini-4-hydrogen-high` | `Medio` / `Alto` | Lectura masiva read-only, escaneos de `specs/`, `docs/` y parseo de `logs/out.log`. | No usar para seguridad, locks o actuadores. |
| **Pool B** | `gemini-4-carbon-high` | **`Alto`** (`xhigh` restringido) | Análisis de concurrencia (`miner_monitor.py`, `pipeline.py`, `engine.py`, locks, FSM, actuadores) y **auditoría independiente read-only en sesión CLI limpia**. | `xHigh` solo ante crisis/deadlock justificado. |
| **Pool C** | `claude-opus-5-5-high` / `claude-sonnet-5-5-high` | `Medio` / **`Alto`** | Auditoría cross-family opcional cuando `3p-weekly > 0 %` en `agy usage --json`. | No asumir disponibilidad; usar fallback Pool B. |
| **Pool A** | `gpt-6.2-astra` / `gpt-6.2-sol` *(Codex CLI)* | `Medio` / **`Alto`** | Canal externo opcional cuando hay cuota disponible y autorización del operador. | Omitir en modo `Gemini-Only`. |

**Modelos vetados constitucionalmente:** `Gemini 3.8 Flash`, `Gemini 3.7 Flash`, `Claude 4.6`, `6 Luna`, `6.1 Terra` y serie `5.6`.

---

## 3. Órdenes Exactas de Ejecución CLI (Windows PowerShell 5.1)

> **Reglas críticas en este host Windows:**
> 1. No usar `&&` ni `||` en PowerShell 5.1 (usar `;` y verificar `$LASTEXITCODE`).
> 2. Toda invocación a `agy --print` **DEBE** incluir `--settings "{\"useG1Credits\":false}"` para impedir consumo de créditos pagos.
> 3. Para prompts largos o con comillas, guardar el prompt saneado (sin secretos ni `app/config.json`) en `scratch\<handoff_id>_prompt.md` y pasarlo como argumento directo a `--print (Get-Content -Raw ...)` (en `agy.exe` v1.5+, `--print` recibe el prompt como argumento).
> 4. **Nota práctica de `agy.exe v1.5+` en modo no interactivo:** Para auditorías multi-archivo que requieran leer archivos del disco desde una sesión del Orquestador, preferir un **subagente `research` aislado** (sandbox estrictamente de solo lectura sin espera de aprobación interactiva). En invocaciones CLI `agy --print`, omitir `--mode plan` (antepone `/plan` y dispara un bucle multi-paso), incluir siempre `--settings "{\"useG1Credits\":false}"`, usar prompts autocontenidos (`--disable-slash-commands`, verificado `[V]` en `3.2 s`) y limpiar la conversación sintética con `agy conversations clean -y <conversation_id>`.

### 3.1 Paso 0 — Preflight de Cuotas (`0` tokens, solo lectura)

Antes de lanzar una fase pesada o auditoría CLI, consultar el estado real de cuotas:

```powershell
agy usage --json | ConvertFrom-Json | ForEach-Object {
    foreach ($g in $_.command.data.groups) {
        foreach ($b in $g.buckets) {
            [pscustomobject]@{
                Group     = $g.name
                BucketId  = $b.id
                Remaining = "{0:P1}" -f $b.remaining_fraction
                Disabled  = [bool]$b.disabled
                ResetUtc  = $b.reset_time
            }
        }
    }
} | Format-Table -AutoSize
```

### 3.2 Auditoría Independiente Read-Only en Pool B (`Gemini-Only`, default)

Usar para validar cambios `HIGH`-risk (actuadores, concurrencia, VNish, Telegram) o auditorías de cierre sin auto-ratificación:

```powershell
# Solo lectura: prepara carpeta efímera y ejecuta auditoría en contexto limpio con Carbon High
New-Item -ItemType Directory -Force -Path "scratch" | Out-Null
$prompt = Get-Content -Raw "scratch\MA-20261214-AUDIT_prompt.md"

agy --model gemini-4-carbon-high --sandbox --disable-slash-commands --settings "{\"useG1Credits\":false}" --print-timeout 180s --print $prompt |
    Tee-Object -FilePath "scratch\MA-20261214-AUDIT_verdict.md"
```

### 3.3 Escaneo Rápido Read-Only en Pool B (`Gemini 4 Hydrogen`)

Útil para inventarios de archivos, búsqueda documental o revisión de logs grandes sin inflar la ventana del Orquestador:

```powershell
# Solo lectura: relevamiento rápido con Hydrogen Medium
$prompt = Get-Content -Raw "scratch\scan_prompt.md"

agy --model gemini-4-hydrogen-medium --sandbox --disable-slash-commands --settings "{\"useG1Credits\":false}" --print-timeout 90s --print $prompt
```

### 3.4 Auditoría Cross-Family Opcional en Pool C (`Anthropic`, solo si `3p-weekly > 0%`)

```powershell
# Solo lectura: ejecutar únicamente si agy usage --json confirma cuota 3p disponible
$prompt = Get-Content -Raw "scratch\MA-20261214-R2_prompt.md"

agy --model claude-sonnet-5-5-high --sandbox --disable-slash-commands --settings "{\"useG1Credits\":false}" --print-timeout 180s --print $prompt |
    Tee-Object -FilePath "scratch\MA-20261214-R2_verdict.md"
```

### 3.5 Nota de Ejecución desde Agentes en este Host

Si el wrapper de shell PowerShell del entorno queda colgado en esta estación Windows, invocar `agy.exe`, `git`, `nssm` y `.venv\Scripts\python.exe` mediante `subprocess.run([...])` en Python (sin `shell=True`), pasando el prompt como último argumento tras `--print` con codificación UTF-8 y tiempo límite explícito (`timeout`).

---

## 4. Cadena Determinista de Fallback y Anti-Auto-Ratificación

1. **La sesión productora (`Local AGY`) nunca auto-ratifica cambios `HIGH`-risk.**
2. **Ruta de auditoría independiente (`read-only`):**
   - **En modo `Gemini-Only` (o cuando Pool A/Pool C estén sin cuota):** ejecutar `agy --model gemini-4-carbon-high --sandbox --disable-slash-commands --settings "{\"useG1Credits\":false}" --print ...` (sección 3.2) o un subagente `research` en contexto limpio. Registrar en la evidencia: `Verificación Independiente: Pool B Aislado · Gemini 4 Carbon (High)`.
   - **Cuando Pool C o Pool A tengan cuota activa y autorizada:** puede enrutarse allí para validación cross-family.
3. **Limpieza post-auditoría:** si el CLI genera una conversación sintética y devuelve `conversation_id`, puede limpiarse con `agy conversations clean -y <conversation_id>` para mantener el historial ordenado.

---

## 5. Contrato de Handoff y Checkpoint de Cuota (`<= 10 %`)

1. **Todo despacho de auditoría incluye:** `Handoff ID` (`MA-YYYYMMDD-NN`), rama Git, `HEAD` SHA, feature activa (`.specify/feature.json`), archivos exactos acotados y veredicto esperado (`RATIFICADO` | `REQUIERE AJUSTE` | `BLOQUEADO`).
2. **Checkpoint preventivo (`<= 10 %` en `gemini-5h`):** al detectar `remaining_fraction <= 0.10` vía `agy usage --json`, detener el inicio de fases pesadas, registrar en `prompt.txt` lo verificado, lo pendiente, el próximo comando exacto y el `reset_time` observado, e informar al operador.
3. **Escritura serializada:** únicamente `Local AGY` actualiza `prompt.txt`.
