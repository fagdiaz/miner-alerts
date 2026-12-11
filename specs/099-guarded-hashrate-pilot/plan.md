# Plan 099 — Piloto reversible, sin aumentar techos

> Tipo: diseño · Fecha: 2026-12-10 · No autoriza cambios.

1. Con 095/098 cerradas, verificar si M23 es candidato (primero resolver desajuste
   de meta y techo) o si M24 tiene más margen en condiciones comparables. M25
   requiere aclarar reincidencias; excluir M26 de subidas. No partir de un preset
   o golden profile histórico sin verificar su procedencia y techo actual.
2. Técnico calificado: confirmar capacidad continua real del circuito/elevador,
   voltaje AC bajo carga, corriente, energía y termometría de entrada. Usar
   PDU/UPS/medidor apropiado o exportación existente con reloj alineado, muestreo
   apto para la duración de eventos y cobertura conocida. No inferir caídas de AC
   desde el DC de las placas; no intervenir tableros desde el software.
3. Preparar y revisar procedimiento y preflight: QA/mock de cambio, bloqueos y
   reversión, solo una variable (por ejemplo meta de recuperación si 098 la valida)
   sin superar techo vigente; baseline y rollback con respaldo verificable,
   readback y dueño único de la actuación. Sin correcciones simultáneas en
   compuertas de ventilación, temperatura, balanceador, watchdog o switcher.
4. Con aprobación manual, observar primero al menos 60 min vigilados una vez que
   el equipo salga de autotune; después ≥48 h con dos ciclos térmicos completos.
   Referencia: mismo minero en tiempo comparable, vecino del mismo elevador sin
   cambios y otro elevador como referencia de eventos comunes. Comparar producción
   total del par y de la flota, incluidos arranque y recuperación. No promover
   un candidato si mejora individualmente pero empeora su rama bajo calor o carga.
   Si no se observaron las condiciones relevantes de carga y temperatura,
   extender la prueba o declarar el resultado no concluyente. Vigilar
   límites ya aprobados, pérdida de placas, reboot, errores/shares, tendencia térmica
   y AC, ausencia de telemetría y cambios en el vecino. Ante disparador, abortar
   según runbook; no reintentar automáticamente. Después de revertir, verificar
   readback y recuperación sin subir límites para completar una prueba.
5. Gate inicial de evaluación: mejora diaria de al menos 3% para el candidato y
   mayor que la variación basal por bloques comparables, sin caída en trabajo de
   rama, ni peor disponibilidad, rechazos o degradación térmica/eléctrica.
   Es criterio de ensayo, no pronóstico. Si cobertura/condiciones no son
   comparables, extender o declarar no concluyente. Documentar el costo de energía
   si hay medición y tarifa; no usar solo máximos ni J/TH de cadenas.
6. Cerrar evidencia y revisión documental. Expandir solo a otro equipo por turno
   y con nuevo go/no-go. Cualquier aumento de techo necesita revisión separada
   de la capacidad y autorización; queda fuera de 099.

Estimación: 0,5–1 día de preparación, más observación ≥48 h y una ventana
adicional para correcciones o rollback. Fecha condicionada a medición y aprobación.
