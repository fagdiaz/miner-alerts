# Observación D+1 de Spec 096 bajo calor diurno (28,4 días)

> Tipo: evidencia fechada (solo lectura) · Corte: 2026-12-14 20:25 UTC-3 · Ventana: 2026-11-16 11:10 a 2026-12-14 20:25 (~28,4 días) · Fuente: `data/miner_alerts.db` (`mode=ro`, `PRAGMA query_only=ON`).

## 1. Resumen ejecutivo (`OP-02`)

La observación continua posterior a la recarga final de Spec 096 (`2026-11-16 11:06:28`, commit `3028a18`) abarca **28,4 días completos** (`78.163` muestras por minero, `23.126` en franja diurna de calor `11:00–18:00` UTC-3):

- **Seguridad de actuadores (Spec 096):** **0 hard reboots (L2)** disparados sobre `312.652` evaluaciones en `reboot_decisions`. En **E1 (`M23`/`M24`)**, `0` soft restarts automáticos (L1) y apenas `5` y `7` reinicios inesperados en 28,4 días pese a `1.223` y `1.335` ticks `>= 84 °C`, confirmando que el arreglo de Spec 096 eliminó los reinicios inducidos por el monitor durante cambios nativos del `preset_switcher` de VNish.
- **Disponibilidad y producción efectiva (28,4 días):** flota en **`343,72 TH/s`** efectivos promedio (`99,98 %` de muestras con respuesta y `99,95 %` con `3/3` placas activas).
- **Límite físico preservado (`OP-01` permanece abierto):** **E2 (`M25`/`M26`)** concentró `31` y `30` reinicios inesperados, `4` + `4` `expected_auto`, `53` y `55` eventos `chain_break` y `27` eventos `elevator_cascade_detected`, distribuidos tanto en horario diurno (`17`+`17`) como fuera de esa franja (`14`+`13`). La contención a `2300 W` en `M26` mantuvo su temperatura máxima en `85 °C` (`0` ticks `>= 85,5 °C`), pero **no eliminó los `chain_break` compartidos en E2**. La causa eléctrica/física de E2 sigue indeterminada por ausencia de medición AC y térmica de gabinete (`[B]`).

## 2. Telemetría continua de 28,4 días vs. calor diurno (`11:00–18:00`)

| Minero | Ventana | Muestras | Resp. OK | 3/3 placas | TH/s efect. | W DC prom. | Temp prom. | Temp pico | Ticks >=84 °C | Ticks >=85,5 °C | Ticks >=87 °C |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| M23 | 28,4 d | 78.163 | 78.153 | 78.149 | 89,32 | 2334,7 | 80,54 °C | 86,0 °C | 1.223 | 2 | 0 |
| M24 | 28,4 d | 78.163 | 78.154 | 78.151 | 82,34 | 2062,5 | 80,76 °C | 87,0 °C | 1.335 | 15 | 1 |
| M25 | 28,4 d | 78.163 | 78.154 | 78.126 | 86,21 | 2214,9 | 80,49 °C | 89,0 °C | 1.000 | 10 | 5 |
| M26 | 28,4 d | 78.163 | 78.156 | 78.117 | 85,85 | 2222,4 | 78,83 °C | 85,0 °C | 298 | 0 | 0 |
| M23 | Día 11–18 | 23.126 | 23.117 | 23.113 | 87,60 | 2276,0 | 81,61 °C | 86,0 °C | 1.002 | 2 | 0 |
| M24 | Día 11–18 | 23.126 | 23.120 | 23.119 | 81,05 | 2013,6 | 82,01 °C | 87,0 °C | 1.065 | 11 | 1 |
| M25 | Día 11–18 | 23.126 | 23.118 | 23.098 | 84,47 | 2173,3 | 81,33 °C | 89,0 °C | 744 | 10 | 5 |
| M26 | Día 11–18 | 23.126 | 23.120 | 23.090 | 84,71 | 2187,8 | 80,25 °C | 85,0 °C | 268 | 0 | 0 |

*(Los watts mostrados corresponden a `chain_power_w_total` DC reportado por API 4028; no equivalen a consumo ni tensión AC.)*

## 3. Eventos operativos, reinicios y decisiones de actuadores

| Minero | `restart_detected` inesperado (día / resto) | `restart_detected` `expected_auto` (día / resto) | `auto_restart_mining` L1 | Hard reboot L2 | `chain_break` VNish |
|---|---:|---:|---:|---:|---:|
| M23 | 5 (5 / 0) | 0 (0 / 0) | 0 | 0 | 2 |
| M24 | 7 (6 / 1) | 0 (0 / 0) | 0 | 0 | 2 |
| M25 | 31 (17 / 14) | 4 (3 / 1) | 4 | 0 | 53 |
| M26 | 30 (17 / 13) | 4 (3 / 1) | 5 | 0 | 55 |

- `electrical_phase_drop`: `1` evento global (`elevator_1,elevator_2`).
- `elevator_cascade_detected`: `27` eventos de reinicio correlacionado.
- `reboot_decisions`: `311.890` `not_candidate`, `111` `not_sustained`, `59` `ineligible_signal`, `0` reboots L2 ejecutados.

## 4. Conclusión y límites

- **`OP-02` (observación D+1 de Spec 096):** **Cumplida (`[V]`)** con 28,4 días continuos bajo calor diurno real. No se detectan regresiones de Spec 096 ni interferencia del monitor con el `preset_switcher` nativo de VNish.
- **`OP-01` (causa física de M26 / E2):** Permanece **abierto (`[B]`)**. Los datos de 28,4 días confirman que los `chain_break` y cascadas persisten en E2 fuera de picos térmicos (`M26` nunca alcanzó `85,5 °C`); su diagnóstico requiere inspección física y medición eléctrica AC de E2/PSU/cableado.
