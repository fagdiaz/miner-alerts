# Auditoría de rendimiento sostenible

> Tipo: evidencia fechada de solo lectura · Corte: 2026-12-10 21:22:36 UTC-3 · Estado: diagnóstico; sin cambios de planta.

## Resumen operativo

La primera oportunidad es recuperar tiempo en niveles que la flota **ya alcanzó**, no subir el techo por una lectura de 77 °C. Prioridad técnica: M23 y M24 dentro de sus límites; confirmar el comportamiento de M25 sin usarlo como primer piloto; mantener M26 en su techo de contención hasta aclarar chain breaks y margen eléctrico. El objetivo es maximizar trabajo válido por día, incluyendo las pérdidas por autotune, reinicios y desconexiones.

## Medición

Se consultó `data/miner_alerts.db` con SQLite `mode=ro` y `PRAGMA query_only=ON`. Ventanas cerradas de 2 h, 24 h y 7 días hasta el corte. Se contrastaron `telemetry_samples`, `chain_telemetry_samples`, `operational_events`, `firmware_events`, `governance_snapshots`, proyección de claves permitidas del config local y estado persistido del monitor. No se consultó directamente el firmware ni se envió ningún comando. El último snapshot por minero del monitor para settings relevado fue a las 21:23:06.

| Minero | Última lectura: TH/s / W cadenas / °C máx. agregado | TH/s efectivos 24 h | TH/s efectivos 7 días | Meta local / máximo local / techo VNish observado | Preset configurado leído por monitor |
|---|---|---:|---:|---|---:|
| M23 | 86,07 / 2148 / 78 | 87,69 | 86,62 | 2700 / 2500 / 2500 | 2300 |
| M24 | 82,28 / 1999 / 81 | 84,85 | 82,39 | 2500 / 2500 / 2500 | 1850 |
| M25 | 86,34 / 2299 / 81 | 89,88 | 87,19 | 2500 / 2500 / 2500 | 1800 |
| M26 | 88,21 / 2299 / 80 | 86,09 | 85,84 | 2500 / 2300 / 2300 | 1800 |
| Flota | 342,91 / 8745 / — | **348,51** | **342,04** | — | — |

En el corte, 4/4 respondían con 3/3 placas y 100% PWM reportado. El estado persistía `RECOVERY_MAX_COOLING` en 4/4 y `restart_required=false`; esto no equivale a una comprobación independiente desde firmware. M26 estaba a ≈2300 W de cadenas aunque el campo de settings decía `1800`: preset configurado, techo y potencia ejecutada **no son intercambiables**.

| Minero | Ventana 24 h: p95 °C agregada | Mayor tramo observado ≤77 °C | Medianas históricas 7 d: W cadenas → TH/s (muestras) |
|---|---:|---:|---|
| M23 | 83 | 12 min | ≈2000 → 81,5 (4131); ≈2500 → 93,5 (4857) |
| M24 | 83 | 18,5 min | ≈2000 → 81,6 (5548); ≈2300 → 88,1 (2516) |
| M25 | 83 | 31 min | ≈2300 → 87,0 (5984); ≈2500 → 93,6 (6390) |
| M26 | 83 | 6 h 51 min | ≈2150 → 84,5 (3086); ≈2300 → 87,9 (14546); sin cohorte ≈2500 en esa ventana |

La diferencia de M23 entre cohortes ≈2000/2500 W fue 12 TH/s **mientras estaba minando**. No es una promesa ni un efecto causal: cambian ambiente, exposición y episodios. M24 no estuvo continuamente a ≤79 °C más de 90 s en las últimas 2 h del corte; en esa ventana **no** hay evidencia para atribuirle su tier a un fallo del switcher. M26 sí tuvo un tramo frío largo y operaba cerca de su techo; ese caso no justifica elevarlo.

### Método y límites

- Por minero, ordenar `telemetry_samples` por `observed_ts, id`, deduplicar timestamps y mantener cada muestra hasta la siguiente solo si el intervalo es ≤45 s con polling de 30 s. Sumar `rate_ths × segundos` de observaciones respondidas con valor no negativo; dividir por el tiempo total. Tiempo desconocido no aporta trabajo a esta cota inferior; no se etiqueta como OFFLINE. Cobertura temporal en 24 h: ~99,99%; en 7 días: ~99,97%. Estados y reinicios se validan por separado: no basta detectar una caída entre dos uptimes contiguos.
- Cohortes exploratorias: respuesta, 3 placas y tasa numérica; bandas de W de cadenas `[1940,2060)`, `[2090,2200)`, `[2240,2360)`, `[2440,2560)`. P95 por rango más cercano, no interpolado. Para tramos térmicos, ambos extremos deben estar dentro del umbral, responder con 3 placas y no exceder 45 s entre ellos. No son intervalos confirmados del reloj interno de VNish.
- La métrica reconstruye **trabajo local**; no equivale a hashrate aceptado por la pool. Para shares, separar reinicio de contador, dificultad y tramo no observado; usar datos de worker/pool si están disponibles. No convertir W de cadenas en W a pared ni voltaje DC en AC. Para eficiencia real hacen falta energía AC en el mismo intervalo y, si se compara rentabilidad, tarifa y retribución de pool.
- A las 21:18, M23 tenía 77 °C máximo de chip y 62 °C máximo de placa en la telemetría desglosada. En cambio `normalize_vnish_stats()` recoge múltiples campos que contienen `temp` (excluye entrada al reconocerla) y persiste un máximo agregado como `max_temp_c`. No comparar ese campo indistintamente con umbrales de chip, PCB o temperatura de entrada.
- `operational_events` registró reinicios correlacionados de M25/M26 el 09/12 21:28 y de los cuatro el 10/12 11:45. En las 24 h de recolección, M25 tuvo un registro `chain_break` con hora de origen 09/12 21:28:20; M26, dos registros con la misma hora de origen 21:28:22. No se cuentan como dos fallas independientes. `electrical_phase_drop` es una clasificación del software, **no** una medición de red.

## Hallazgos y decisiones

| Prioridad | Evidencia | Siguiente paso |
|---|---|---|
| P0 | Reinicios correlacionados en ambas ramas y fallas de cadena en el histórico; sin registro AC sincronizado en esta auditoría | Medición de entrada/salida de elevadores bajo carga por técnico calificado, correlación con placas/PSU/conexiones y temperatura de entrada. Sin subir M26 ni aumentar el límite de ninguna rama. |
| P1 | Las metas locales de M23 y M26 superan en 200 W los techos nativos observados. `governor_cycle.py` prioriza la meta local. `fan_governor.py` puede mantener refrigeración máxima indefinidamente ante déficit; timeout local = 0 | Reproducir decisiones con un objetivo alcanzable y probarlo solo en sombra. Esto explica un **incentivo a enfriar** aun cerca del techo; no demuestra el motivo de cada tier bajo ni que bajar PWM mejoraría el hashrate. |
| P1 | `governance_snapshots` no tiene entradas posteriores al 07/10 en la DB consultada. El lector REST obtiene banda y período, pero el estado persistido consultado no conserva el contexto completo de cada transición | Verificar en consulta acotada y de solo lectura banda, piso/techo, condición de ventiladores, límites adicionales, motivo nativo y `restart_required`. Capturar variante de firmware, fuente y edad; si falta evidencia, responder `desconocido`. |
| P1 | Histórico del 24/09: un slot llamado 2500 en M23 ejecutaba parámetros de un perfil inferior. Histórico del 16/11: se retiró 80/85 y se documentó 79/84/300, luego de incidentes | No asumir tier por etiqueta ni restaurar un snapshot viejo. Contrastar watts, frecuencia, estado de autotune y presets vigentes antes de proponer cambios. |
| P2 | PWM saturado gran parte del tiempo y p95 agregado de 83 °C en todos | Revisar entrada de aire, recirculación, filtros/obstrucciones y sensores por placa antes de alterar temperatura objetivo o ventiladores. Verificar impacto en ambos equipos del mismo grupo. |

El fabricante de firmware describe que el switcher usa una ventana y que la velocidad de ventiladores puede bloquear la subida incluso con temperatura favorable. Eso vuelve útil verificar el modo realmente habilitado, **no desactivar el interlock**. Un artefacto histórico del 16/11 tenía `ignore_fan_speed=true` para otra política (80/85); no prueba su valor actual. La [guía de VNish](https://vnish-firmware.com/faq/auto-switching-presets-function/) es una referencia funcional, no evidencia del build instalado. Bitmain distingue [temperatura de PCB](https://support.bitmain.com/hc/en-us/articles/360005088914-Miner-Normal-Operating-Temperature-Range) de entrada de aire y publica [especificaciones de alimentación y potencia de pared](https://support.bitmain.com/hc/en-us/articles/4403035442585-How-to-set-up-a-new-S19j-Pro); ninguna cifra sustituye el dimensionamiento y la medición de esta instalación.

## Plan y control de cambios

- [095: baseline comparativo](../../specs/095-sustainable-production-evidence/plan.md): repetir análisis desde copia verificada, fechar exposiciones, separar pool/AC/ASIC y ordenar oportunidades por minero.
- **098: diagnóstico del límite.** Recuperar contexto de por qué no sube y comparar resolución de meta en sombra. Primero informe local; vista Telegram a demanda solo si no duplica una existente.
- **099: piloto dentro del techo vigente.** Un equipo, una variable, observación térmica y eléctrica, vecino sin cambios y rollback autorizado. Sin cambios globales, operación paralela ni segundo controlador.

Este corte no cierra físicamente M26 ni certifica D+1 de 096. 097 permanece activa y sin publicación confirmada en esta revisión. No se modificó el proceso de servicio, firmware, configuración ni protecciones.
