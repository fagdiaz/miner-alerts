# Spec 099 — Piloto de producción sostenible

> Tipo: diseño futuro · Fecha: 2026-12-10 · Estado: bloqueada por evidencia/autorización · Riesgo: HIGH.

## Escenarios

- **P1.** Con un candidato diagnosticado y márgenes comprobados, el operador
  compara un cambio reversible en un minero contra su propio baseline y su
  compañero de rama, sin cambiar simultáneamente a los demás.
- **P1.** Con una falla de placa, un reinicio nuevo, calor excesivo, desviación
  eléctrica, pérdida de telemetría o degradación del vecino, se detiene el piloto,
  se conserva la evidencia y se vuelve a la política anterior según el procedimiento.
- **P2.** Con un pico superior pero igual o menor producción diaria, se rechaza
  el cambio. El resultado puede ser mantener los perfiles actuales.

## Requisitos

- FR-01: un minero y una variable por piloto; primero corrección verificable
  dentro del techo ya aprobado, no overclock ni aumento de capacidad por rama.
- FR-02: preservar VNish como regulador normal; sin segundo controlador,
  relajación de interlocks, voltaje/frecuencia manual, desactivar protecciones
  ni crear reinicios en bucle.
- FR-03: registrar readback, línea base, gates de paro, payload permitido,
  estado de rollback, responsable y autorización antes del cambio real.
- FR-04: evaluar trabajo local durante todo el período, calidad de shares,
  disponibilidad, por cadena, confort térmico y métricas AC de la rama.

## Éxito y bloqueos

Primero cerrar 095/098, verificar habilitación eléctrica/térmica por técnico y
obtener autorización explícita. M26 se mantiene en contención hasta diagnóstico.
Para aceptar: ganancia que supere ruido de períodos comparables, sin nuevos
reinicios no atribuidos, fallas de placa, degradación del vecino ni riesgo
térmico/eléctrico atribuible. Sin esos datos, el resultado es no concluyente.
