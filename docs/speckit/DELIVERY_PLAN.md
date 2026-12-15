# Ventanas de entrega y observación

> Tipo: planificación temporal · Revisión: 2026-12-14 · Zona: America/Argentina/Buenos_Aires (UTC-3).

Las fechas estiman trabajo; no certifican ejecución ni autorizan actuaciones. No
se crearon recordatorios o automatizaciones al normalizar este documento.

## Ventana anterior (16/11)

| Paquete | Implementación y activación | Observación | Pendiente |
|---|---|---|---|
| 094 | Cerrada y publicada | Backup automático 16/11 a 03:00 verificado | Capacidad y decisión de retención |
| 096 | Código validado; recarga final 16/11 a 11:06:28 | Capturas 11:06:49–11:17:49:660.1 s sin reinicios | D+1 bajo calor diurno; código publicado como `3028a18` |
| 097 | Implementación16/11 y gate de regresión | Recarga controlada y observación; slot22:00 pendiente | Volumen24h y cierre de entrega real |
| 095 | No activa | Inicia tras097 | Análisis de disponibilidad/rendimiento; medición física cuando exista fuente |

## Rendimiento sostenible

Estado del 10/12/2026: 097 tiene [gate técnico y observación aprobados](../audit/STABILIZATION_REPORT_20261210_097.md);
publicada como `f9e907b`. 095 tiene [análisis local reproducido](../audit/HASHRATE_HISTORY_20261210_095.md),
sin cambiar feature activa. Los plazos siguientes no autorizan intervenciones.

| Paquete | Diseño / ejecución | Observación / revisión |
|---|---|---|
| 095 | Línea base local 24 h / 7 / 30 días completada | Revisión física cuando exista medición sincronizada; pool pendiente de fuente |
| 098 | Publicada (`115f461` + `4dd41d4`) y cerrada en alcance observacional (14/12) | [Evidencia 3,8 d `tuning`/4028](../audit/VNISH_HEADROOM_EVIDENCE_20261214_098.md) (`243` eventos `tuning`); captura AC/E2 y prueba chat `/firmware 23` siguen `[B]` |
| 100 | `DATA-01` (14/12): capacidad y retención dry-run de backups sin borrado automático | Revisión del dry-run contra los `14,29 GB` reales en `backups/verified/`; borrado real permanece deshabilitado hasta autorización explícita |
| 099 | Bloqueada por medición física de E2, revisión M24 y aprobación manual | ≥60 min vigilados y ≥48 h después de autotune; reservar otra ventana para corrección/reversión |

Una revisión D+1 requiere un intervalo completo posterior al cambio efectivo y
comprobar continuidad; llegar al 17/11 no la aprueba automáticamente. Las recargas,
cambios de código o de política que afecten el resultado reinician la ventana pertinente.
Los tiempos de diagnóstico físico no se prometen sin acceso a la medición externa.

## Reglas de planificación

- Los incidentes de planta P0/P1 tienen prioridad sobre el calendario de funcionalidades.
- Implementación, validación, activación y observación son etapas distintas.
- No superponer cambios de actuadores de distintas specs.
- No comprimir soak o gates para alcanzar una fecha estimada.
- Reservar una iteración de corrección si aparecen fallas; registrar la reapertura.
- Mantener las restricciones de ventana operativa y excepciones de emergencia ya
  establecidas por el proyecto. Un documento no concede autorización de despliegue.

## Evidencia y antecedentes

- [Corte documentado](../operations/PRODUCTION_BASELINE.md).
- [Informe 096](../audit/STABILIZATION_REPORT_20261116_RESTART_SAFETY.md).
- [Plan temporal anterior](../archive/documentation-20261116/docs/speckit/DELIVERY_PLAN.md), con hitos y reaperturas históricas preservados.
- [Programa y gates](SPEC_PROGRAM.md).
