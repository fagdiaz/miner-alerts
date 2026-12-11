# Spec 095 — Producción histórica por minero, elevador y flota

> Tipo: evidencia analítica · Corte fijo: 10/12/2026 21:22:36 UTC-3 · Solo lectura, sin cambios de perfiles.

## Producción

Mapa de referencia del config local: E1 = M23/M24 y E2 = M25/M26. Se usó el
mapa para todo el cálculo; no apareció un histórico independiente que pruebe
el cableado en cada fecha. La pertenencia de los episodios se cruzó con los
eventos de monitor; no se atribuyó su causa por pertenencia.

| Equipo o grupo | TH/s efectivos 24 h | TH/s efectivos 7 d | TH/s efectivos 30 d | Minutos degradados 7 d | Minutos degradados 30 d |
|---|---:|---:|---:|---:|---:|
| M23 | 87,69 | 86,62 | 85,29 | 4,5 | 14,5 |
| M24 | 84,86 | 82,40 | 79,55 | 4,5 | 52,0 |
| M25 | 89,89 | 87,19 | 83,88 | 37,5 | 164,5 |
| M26 | 86,09 | 85,84 | 82,38 | 34,5 | 184,6 |
| E1 | 172,55 | 169,02 | 164,83 | 4,5 | 59,5 |
| E2 | 175,98 | 173,03 | 166,27 | 38,0 | 264,6 |
| Flota | **348,53** | **342,05** | **331,10** | **38,0** | **319,6** |

Los minutos de grupo son tiempo observado con al menos un integrante
`LOW`/`HASHBOARD`/`OFFLINE`, no la suma de minutos individuales.
Cobertura conjunta: ~100% en 24 h, 99,97% en siete días y **95,86% en 30 días**.
El hueco principal es **29 h 42 min** entre el 30/11 08:20 y el 01/12 14:02.
Sin inventar producción para ese lapso, 331,10 TH/s es la cota medible sobre
todo el mes; **345,4 TH/s** es la tasa sobre el tiempo cubierto. La diferencia
no es evidencia de una caída de rendimiento ni se cuenta como OFFLINE. La
mejor media de un día completo observado fue ~364 TH/s (03/12); no prueba
que pueda sostenerse bajo cualquier condición.

## Reinicios: individual, de rama y comunes

| Ventana | Registros de reinicio | Individual | Solo E1 | Solo E2 | Ambas ramas, cuatro mineros |
|---|---:|---:|---:|---:|---:|
| 24 h | 6 | 0 | 0 | 1 | 1 |
| 7 días | 26 | 0 | 0 | **11** | 1 |
| 30 días | 97 | 29 | 2 | **28** | 2 |

Agrupación por primer evento en ventanas de 120 s con al menos una detección
por minero; no se mezclan registros de acción con reinicio detectado. Incluye
esperados y no atribuidos, manteniendo su clasificación. De **72 registros no
atribuidos** en el mes, **62** corresponden a M25/M26. En los logs VNish con
hora de origen, se contaron 53 y 45 timestamps distintos de `chain_break`
para M25/M26 (M23/M24: 3 y 2); son señales, no un conteo de fallas físicas ni
de reinicios independientes. Marca de cadena y reinicio comparten causa
posible, no demostrada.

- **09/12 21:28:** solo M25/M26. En los diez minutos previos, E2 registraba
  ~4297 W de cadenas y 79 °C de máximo agregado como medianas, frente a
  ~3997 W y 79 °C en E1. No fue un episodio exclusivamente de calor diurno.
- **10/12 11:45:** los cuatro. Diez minutos previos: E1 ~4446 W y 82 °C;
  E2 ~4797 W y 83 °C, en las mismas métricas. El software registró
  `electrical_phase_drop`; eso no identifica una caída AC medida ni su origen.

## Cruce de temperatura, carga y tensión

Se compararon bandas de temperatura agregada a carga de cadenas parecida.
Para la banda de **4400 a <4800 W conjuntos** se tomaron medias horarias por
cohorte con al menos 30 muestras (≈15 min de muestras nominales) y se comparó
la mediana de los bloques. Solo se incluyeron ambos mineros respondiendo con
todas las placas y todas las señales necesarias. Esto describe producción
estable, no incluye el costo de fallas del cuadro anterior.

| Elevador | ≤79 °C | 80–82 °C | ≥83 °C |
|---|---|---|---|
| E1 | 177,9 TH/s (46 bloques) | 177,6 (336) | 175,7 (123) |
| E2 | 175,8 TH/s (114 bloques) | 176,4 (353) | 175,7 (109) |

E1 muestra una diferencia descriptiva de ~2,2 TH/s entre extremos de esa
banda; E2 no muestra un gradiente claro ahí. Las ventanas no están pareadas
por firmware, hora, carga exacta o reparto dentro del par: **no es el efecto
causal del calor**. En siete días la franja 11:00–17:00 dio 336,6 TH/s de
flota vs 344,0 fuera de esa franja. Hora local es un indicador de exposición,
no una medición de ambiente.

- **Temperatura:** hay máximo agregado de 4028 y datos de chip/PCB por cadena
  (unos 8300 instantes por minero en 30 días). No se encontró una serie
  actual de ambiente, entrada de aire ni temperatura del elevador. La tabla
  con último inlet guardado no se actualiza desde el 07/10.
- **Tensión:** hay voltaje DC medio de cadenas, no entrada/salida AC.
  En los episodios, la mediana del mínimo DC de ambos equipos no cambió
  entre las ventanas anteriores de 10 min y 2 min. Promedios y muestras de
  30 s no descartan un transitorio breve. Tampoco se encontró registro
  sincronizado de tensión, corriente y energía AC en las fuentes locales
  revisadas. No se calcula J/TH de pared ni sensibilidad al voltaje.
- **Pool:** hay contadores locales aceptadas/rechazadas/stale; no hay
  historial de dificultad ni trabajo de pool por worker para convertirlos
  a TH/s aceptados. Solo se compararon deltas entre muestras continuas,
  sin regresión de uptime/contador. No se convierte el conteo en ingreso.

## Evidencia y reproducibilidad

1. Abrir SQLite v7 en `mode=ro` con `PRAGMA query_only=ON` y transacción de
   lectura. Para el corte exacto usar `2026-12-10T21:22:36.999-03:00`.
   Consultas limitadas al intervalo solicitado y al registro anterior al
   borde. Se verificó también SHA-256 del respaldo de las 03:00 de ese día
   (`integrity_result=ok`) y se repitió el método hasta su propio corte
   02:59:48: **343,70 TH/s** en siete días, 11 episodios solo E2; correcto
   que no incluya el episodio posterior de cuatro equipos.
2. En `telemetry_samples`, ordenar por `observed_ts,id`, tomar último por
   instante/minero. Integrar `rate_ths × delta` si el siguiente instante
   está a ≤45 s, ambas muestras existen para ese minero, la primera
   respondió y la tasa es finita/no negativa. Excluir tasa residual en
   `OFFLINE`. El denominador nominal incluye también huecos; reportar
   cobertura individual/conjunta. Se incluyó la muestra previa al borde,
   por eso el corte difiere centésimas del [exploratorio](HASHRATE_AUDIT_20261210.md).
3. Para correlación usar `operational_events.restart_detected`, unir
   alias por minero y separar `classification`. En `firmware_events`
   contar hora de origen distinta por minero y código, no hora de colecta.
   Cruces térmicos: carga suma de `chain_power_w_total` en bandas de
   400 W por par, 800 W de flota; máxima `max_temp_c` de integrantes.
   No identificar el térmico agregado como chip, PCB o ambiente.
4. Artefacto de ejecución (ignorado, solo local):
   `& ".\.venv\Scripts\python.exe" scratch/spec095-readonly-analysis.py`;
   acepta ruta opcional a una DB de backup. No exporta muestras ni secretos.
   Chequeos de clasificación de grupos, límite de episodio y tasa residual
   ejecutados en el script; en esta auditoría no se agrega código de producción.

## Decisión

1. **E2 primero para confiabilidad.** Con un técnico y la instrumentación
   disponible, registrar AC de entrada/salida, carga y temperatura del
   elevador junto con inlet de ambos mineros. Anotar resolución, tiempo de
   medición y fuente. Correlacionar contra logs antes de diagnosticar
   elevador, red, PSU, conexión o placa. Mantener contención de M26.
2. **E1 primero para recuperar hashrate dentro de límites.** M23 tiene
   discrepancia de meta/techo; M24 tiene la menor producción media del grupo.
   En 098, explicar en sombra qué limita a cada uno y mirar el par completo:
   que uno suba no sirve si el vecino pierde más trabajo.
3. **099 sigue bloqueada.** Sin datos sincronizados para comprobar márgenes y
   sin cierre de publicación previo, no hay piloto ni aumento de potencia.
   El análisis local concluye; diagnóstico físico y atribución térmica/
   eléctrica quedan abiertos. No se activó otra spec ni se tocó producción.
