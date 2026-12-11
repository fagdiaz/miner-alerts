# Spec 098 — Explicar el margen disponible en VNish

> Tipo: diagnóstico y diseño · Fecha: 2026-12-10 · Alcance de entrega: herramienta offline y auditoría en sombra, sin despliegue · Riesgo: MEDIUM en solo lectura.

## Escenarios

- **P1.** Si un minero está frío, el operador distingue techo alcanzado,
  temperatura/tiempo insuficiente, ventilación, autotune, reinicio pendiente,
  contención, configuración incoherente y motivo desconocido. Una sola muestra
  nunca se presenta como permiso de subida.
- **P1.** Si la meta configurada es más alta que el techo comprobado, el informe
  identifica la discrepancia y separa la potencia medida del nivel configurado.
- **P2.** Si faltan datos actuales o se desconoce su semántica, el operador ve
  qué falta y su antigüedad; no recibe una orden de reinicio ni de cambio de preset.

## Requisitos

- FR-01: indicar fuente, edad y clase de cada sensor térmico; distinguir meta,
  preset configurado, preset/consumo ejecutado y techo.
- FR-02: desglosar gates térmicos, eléctricos, de ventilación, firmware y
  gobernanza cuando la evidencia los respalde; marcar inferencia o desconocido.
- FR-03: evaluar en sombra cuál sería la meta alcanzable sin modificar
  ventiladores, potencia, protecciones, reinicios ni comportamiento del poller.
- FR-04: producir informe local compacto, reutilizable por una vista de Telegram
  a demanda si no duplica una vista existente. Cero avisos extra por tick.
- FR-05: distinguir el diagnóstico de rendimiento de M23/M24 (E1) del de
  planta E2 (M25/M26); cruzar carga y eventos con medición independiente de
  AC a ambos lados del elevador, temperatura y calidad temporal. No usar DC de
  placa, tags del monitor o chip como fuente sustituta de AC o ambiente.

## Entidades y éxito

Entidades: observación por minero, techo efectivo, transición con marca temporal,
razón comprobada/inferida/desconocida y decisión de sombra. En QA, demostrar casos
de tope, déficit real, dato viejo, autotune, ventilación/interlock, disparidad de
sensores y presets. Registrar toda oportunidad con evidencia y ninguna salida
capaz de escribir configuración o reiniciar. Depende de 095 y del cierre de 097.
