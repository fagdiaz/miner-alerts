# Spec 098 — Transiciones nativas de M23 y M24

> Evidencia del 10/12/2026 · Horario local UTC-3 · Solo lectura.

Se consultaron `status`, `miner` y `autotune` de ambos equipos por el
WebSocket de logs existente. No se guardaron payloads crudos. Se contaron
los mensajes `Raising`/`Lowering` y se comprobó `Switching` aparte para
no duplicar una transición. Se cruzaron con EventStore de solo lectura;
las medianas son de 180 s antes y hasta 180 s después, excluyendo los 30 s
posteriores inmediatos (cadencia de 4028). Los tiempos viejos de arranque
con reloj sin sincronizar no se usaron. El reloj de origen sigue siendo
el del firmware, no el del colector.

| Equipo | Hora | Mensaje nativo | W de cadenas antes → después | TH/s antes → después |
|---|---|---|---|---|
| M23 | 01:57:49 | Sube a 2500 a 77 °C | 2298 → 2499 | 87,7 → 91,9 |
| M23 | 11:58:41 | Sube a 2500 a 78 °C | 2298 → 2499 | 84,7 → 92,2 |
| M23 | 12:15:35 | Baja a 2300 a 84 °C | 2499 → 2298 | 94,0 → 86,7 |
| M23 | 16:07:07 | Baja a 2000 a 84 °C | 2148 → 1998 | 84,4 → 79,7 |
| M23 | 21:17:59 y 21:22:59 | Sube a 2150/2300 a 77/78 °C | 1998 → 2148 → 2298 | 81,5 → 83,5 y 84,2 → 86,6 |
| M24 | 01:41:59 | Sube a 2300 a 78 °C | 2148 → 2298 | 84,2 → 87,8 |
| M24 | 11:58:34 y 12:03:35 | Sube a 2000/2150 a 75/77 °C | 1849 → 1999 → 2148 | 76,4 → 81,2 y 82,2 → 83,7 |
| M24 | 14:42:55 | Baja a 2000 a 84 °C | 2148 → 1999 | 84,5 → 81,3 |

- **M23:** 6 subidas nativas a 2500 en siete días. VNish sí alcanzó su
  techo incluso al 100% PWM. La limitación térmica al mediodía/tarde queda
  respaldada por bajadas a 84–85 °C. El desajuste de la meta local explica
  la rama de ventilación, no un bloqueo del switcher.
- **M24:** 1 subida nativa a 2500 en siete días y ninguna en el último
  día consultado. Entre 14:44:13 y el corte 22:00 hubo 871 muestras 4028 con
  tres placas y respuesta, todas a 1999 W; máximo agregado 79–83 °C,
  ninguna estrictamente por debajo de 79 °C. Es coherente con la bajada
  térmica y poco margen posterior; el log no prueba todos los motivos
  posibles de no subir. No se observó autotune reciente en las pestañas
  consultadas (últimos registros de esa pestaña: 18/09 en M23, 28/11
  en M24); no se descarta actividad no retenida.
- **Calidad del historial:** la última línea de `status` fue 21:24:17
  para M23 y 14:44:13 para M24. No significa que la conexión haya fallado
  ni que el equipo estuviera parado. `firmware_events` conserva el
  arranque/enfriamiento común de las 11:45, pero el parser de ese corte
  no reconoce `Raising/Lowering/Switching preset`. No afirmar que no
  hubo cambios de preset por ausencia de filas en esa tabla. La captura
  nativa y el salto de W son evidencias distintas; ninguna mide AC.

Este corte no cambió el parser. El seguimiento 098 agrega `Raising` y
`Lowering` a la evidencia normalizada, conserva `Switching` fuera para
evitar doble conteo y los separa de los incidentes. Estos hallazgos no
habilitan cambio de perfiles ni piloto 099.
