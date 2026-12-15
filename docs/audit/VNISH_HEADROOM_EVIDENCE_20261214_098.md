# Evidencia de margen VNish y permanencia por tier (Spec 098 · 3,8 días)

> Tipo: evidencia fechada (solo lectura) · Corte: 2026-12-14 20:25 UTC-3 · Ventana: 2026-12-11 01:30 a 2026-12-14 20:25 (~3,8 días tras arranque PID 8696) · Fuente: `data/miner_alerts.db` (`mode=ro`, `PRAGMA query_only=ON`).

## 1. Objetivo (`PERF-02` / cierre de Spec 098)

Evaluar el comportamiento real del `preset_switcher` nativo de VNish cruzando los nuevos eventos persistidos `firmware_events (category='tuning')` (commit `4dd41d4`) contra la telemetría 4028 (`10.911` muestras por minero) y eventos operativos, sin modificar perfiles ni activar actuadores.

## 2. Transiciones `tuning` y rendimiento efectivo (3,8 días)

Total persistido en SQLite al corte: **243 eventos `tuning`** (`78` con marca temporal de origen dentro de la ventana exacta de 3,8 días posteriores a la recarga `2026-12-11 01:29:47`).

| Minero | Rama | `preset_raised` | `preset_lowered` | `autotune_completed` | TH/s efect. | W DC prom. (min–max) | Temp prom. / pico | Reinicios inesp. |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| M23 | E1 | 5 | 7 | 0 | 90,08 | 2371,5 (2148–2499) | 80,91 / 84,0 °C | 1 |
| M24 | E1 | 6 | 14 | 0 | 79,39 | 1943,8 (1738–2498) | 80,78 / 87,0 °C | 1 |
| M25 | E2 | 20 | 7 | 1 | 81,90 | 2046,8 (1738–2499) | 79,98 / 89,0 °C | 6 |
| M26 | E2 | 17 | 1 | 1 | 85,33 | 2197,5 (1798–2299) | 79,44 / 84,0 °C | 5 (+1 auto) |

**Flota efectiva en la ventana (3,8 días):** **`336,70 TH/s`** (`99,98 %` respuestas OK, `99,95 %` con `3/3` placas).

## 3. Permanencia por tier DC (3/3 placas, día `11:00–18:00` vs. noche/resto)

| Minero | Día (`11:00–18:00`) | Noche / resto | Lectura de margen |
|---|---|---|---|
| M23 | `2300W`: 64,9 % · `2150W`: 18,9 % · `2500W`: 16,2 % | `2500W`: 68,9 % · `2150W`: 22,8 % · `2300W`: 8,3 % | Sube y sostiene `2500 W` de noche; regula limpio a `2300 W` de día sin reinicios. |
| M24 | `1800W`: 67,4 % · `2000W`: 14,0 % · `2150W`: 10,5 % · `1740W`: 4,9 % | `1800W`: 42,3 % · `2000W`: 42,0 % · `2300W`: 9,3 % | Mayor pérdida de producción en E1 (`-10,7 TH/s` vs. M23): sufre `14` bajadas térmicas y permanece mayormente en `1800–2000 W`. |
| M25 | `2300W`: 29,7 % · `1800W`: 25,9 % · `1740W`: 20,7 % · `2150W`: 16,4 % | `1800W`: 41,1 % · `2150W`: 29,2 % · `2300W`: 28,7 % | `6` reinicios inesperados obligan a escalar repetidamente (`20` subidas desde `1740–1800 W`). |
| M26 | `2300W`: 49,0 % · `2000W`: 29,3 % · `2150W`: 11,9 % · `1800W`: 9,9 % | `2300W`: 53,2 % · `2150W`: 42,1 % · `2000W`: 4,2 % | Alcanza su techo de contención (`2300 W`) ~52 % del tiempo; pierde tiempo al reiniciar con E2 (`5` inesp. + `1` auto). |

## 4. Hallazgo operativo vivo detectado en M24 (`2026-12-14 18:31–20:21`)

Durante el corte de hoy se detectaron **7 eventos consecutivos `firmware_settings_corrupted` en `S19JPRO-24`** inmediatamente después del downstep de emergencia térmico de las `18:27:50` (`86 °C -> 2000 W`):

- Mensaje exacto reportado por VNish: `Could not parse file /config/cgminer.conf trailing characters at line 71 column 2` (`issue_code: duplicate_field_error`).
- Registro horario: `18:31:22`, `18:51:21`, `19:11:21`, `19:26:22`, `19:41:22`, `20:01:23` y `20:21:22`.
- **Acción:** solo documentado para revisión del operador; no se intervino el firmware ni se reinició el minero sin autorización explícita.

## 5. Conclusiones y límites para el cierre de Spec 098

1. **E1 vs. E2 claramente separados:** en E1, M23 confirma margen nocturno real (`2500 W` el `68,9 %` de la noche) mientras M24 está limitado por disipación térmica individual (y ahora por el archivo `/config/cgminer.conf` corrupto reportado por VNish). En E2 (`4` cascadas correlacionadas en 3,8 días), la pérdida proviene principalmente de reinicios repetidos que devuelven a M25/M26 a tiers bajos (`1740–1800 W`).
2. **Spec 098 cumplida dentro de su alcance observacional (`[V]`):** colector `tuning` activo en producción (`243` eventos), aislamiento de incidentes verificado y cruce 4028/VNish completado.
3. **Bloqueos preservados (`[B]`):** siguen ausentes la medición AC/térmica física de E2, la telemetría de pool por worker y la prueba interactiva de `/firmware 23` en Telegram. **Spec 099 permanece bloqueada** hasta validación física y autorización explícita del operador.
