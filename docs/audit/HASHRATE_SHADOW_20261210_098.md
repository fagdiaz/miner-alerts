# Spec 098 — Diagnóstico de margen en sombra

> Tipo: evidencia analítica · 10/12/2026, zona UTC-3 · No cambia perfiles, ventilación ni servicio.

## Lectura nativa de M23 y M24

El mapa del config local es **E1 = M23/M24**, **E2 = M25/M26**. E1 es el
objetivo de rendimiento; E2, el de diagnóstico eléctrico por su concentración
de reinicios dentro del mismo par en la [095](HASHRATE_HISTORY_20261210_095.md).
No se verificó el cableado físicamente.

| Minero | VNish, 21:52:42 | Confirmación, 21:53:02 | Interpretación |
|---|---|---|---|
| M23 | 87,53 TH/s instantáneos; 2298 W informados; chip máx. 81 °C, PCB máx. 66 °C | 90,05 TH/s; 2298 W; 81/66 °C | Preset configurado 2300; techo VNish 2500 W; meta local de ventilación 2700 W |
| M24 | 80,07 TH/s instantáneos; 1999 W informados; chip máx. 80 °C, PCB máx. 65 °C | 78,26 TH/s; 1999 W; 80/65 °C | Preset base configurado 1850; techo VNish y meta local 2500 W. 1999 W no certifica un preset ejecutado |

- **Confirmado en ambos:** switcher habilitado, banda de subida/bajada
  79/84 °C, evaluación cada 300 s, piso 1740, `power_delta=0` y techo
  automático deshabilitado. Ventilación manual a 100%; el switcher tiene
  `ignore_fan_speed=true`, así que no aplica ese bloqueo nativo aunque los
  ventiladores estén al máximo. Ambos en `mining`, sin `restart_required` ni
  `reboot_required`; 3/3 placas en la muestra cercana de 4028.
- **Interpretación:** a 80–81 °C no se observó una condición instantánea
  favorable de subida. Una lectura de 77 °C por sí sola no dice cuánto duró,
  cuál sensor usa internamente el promedio, qué tier ejecutaba cada placa,
  ni cuál fue la decisión en una evaluación nativa. `/status`, `/summary`
  y `/settings` no expusieron motivo de switcher, fase interna de autotune o
  índice/tier efectivamente ejecutado. No se encontró en esta captura un
  bloqueo por restart, ventilador o pérdida de placas. No se puede descartar
  un veto térmico histórico, de potencia, autotune o protección no observado.
  La [guía de VNish](https://vnish-firmware.com/faq/auto-switching-presets-function/)
  describe la ventana y permite ignorar la restricción de ventiladores.
- **Sensores no equivalentes:** a las 21:48:07, máximos de sensores de
  cadena con estado `measure`: M23 chip/PCB 82/67 °C, M24 80/65 °C.
  A las 21:52:06 la serie agregada 4028 marcó 81/80 °C (M23/M24).
  Son instantes y mediciones diferentes; ninguna es temperatura ambiente o
  del elevador. Los W de cadena/firmware no son potencia real de entrada AC.

## Ventanas históricas y replay del gobernador

Corte SQLite: 10/12/2026 21:52:06. Se toman intervalos consecutivos de
hasta 45 s por minero, con respuesta, 3/3 placas y potencia de cadena de
al menos 500 W. Se mide la duración continua del proxy térmico 4028 bajo el
umbral actual; cualquier hueco o muestra inválida corta la ventana. No es
el promedio interno de VNish y la configuración actual no se da por vigente
en toda la historia.

Para repetir el corte, consultar `telemetry_samples` por
`miner_name, observed_ts, id` y usar `responded`, `active_boards`,
`expected_boards`, `chain_power_w_total` y `max_temp_c`. El sensor
nativo de placa/chip se toma de `chain_telemetry_samples.sensors_json`,
con su propio `observed_ts`; en este corte se reporta aparte porque lo
separan unos cuatro minutos del agregado. Tratar un intervalo 4028 de
más de 45 s como hueco del replay y no extrapolar una muestra nativa a
un tick posterior. El timestamp de la lectura autenticada refleja su
adquisición, no el instante en que el firmware cambió un preset.

| Minero | Últimas 24 h: corridas ≥5 min a ≤79 / <79 °C | Últimos 7 d: corridas ≥5 min a ≤79 / <79 °C | Tiempo en que cambia el gate de déficit al usar el techo actual, 24 h / 7 d |
|---|---:|---:|---:|
| M23 | 5 / 3 | 59 / 32 | 489,6 / 2399,2 min |
| M24 | 4 / 2 | 35 / 15 | 0 / 0 min |

El denominador observable fue de 1436,9 min en 24 h y 10073,8 min en siete
días, por minero. Las corridas frías son oportunidades de correlación, no
prueba de que debió subir. Ejemplo: M24 ya acumulaba cinco minutos a ≤79 °C
a las 00:51:45, alrededor de 2148 W de cadenas; no sabemos qué decidió VNish.

El [resolver local](../../app/governance/governance_context.py) prioriza la
meta explícita por minero. Con margen 120 W y timeout de recuperación 0,
el [gobernador](../../app/governance/fan_governor.py) evalúa el déficit
por debajo de 2580 W en M23 incluso cuando VNish ya está cerca de 2500 W.
En un replay puro, usar 2500 W de referencia mueve ese umbral a 2380 W:
en 2499 W sale de la rama de recuperación; **a 2298 W no cambia**. No se
simuló ninguna subida de TH/s ni se recomienda reducir ventilación. En
M24, ambas referencias ya coinciden: bajar ficticiamente la meta no
explica por qué se mantuvo alrededor de 2000 W. El paso siguiente es
correlacionar motivo de transición nativo, carga, temperatura de entrada y
errores de placa, no reiniciar ni escribir un preset para probarlo.

## Límite eléctrico y siguiente paso

La 095 encontró **11 episodios compartidos solo por M25/M26 en siete días**.
Prueba que ocurrieron juntos según el monitor, no por qué. No hay series
sincronizadas de AC o temperatura del elevador en EventStore. El DC de
hashboard y las etiquetas `electrical_phase_drop` no son mediciones AC.
Los registros de `governance_snapshots` llegan hasta el 07/10/2026; el
modelo y métodos existen, pero no se localizaron llamadores vigentes de
`record_governance_snapshot` en `app/`. No rellenar esa historia con
estado actual ni confundir el nombre de preset almacenado con el ejecutado.

Queda definido el [protocolo de captura para E2](../operations/ELEVATOR_2_MEASUREMENT.md).
Faltan fuente física, series alineadas y al menos un ciclo día/noche
instrumentado, además de exponer transiciones sanitizadas sin añadir
sondeo al loop. **099 sigue bloqueada.** La 098 queda en fase de evidencia:
no se activó código, control ni recomendaciones automáticas.
