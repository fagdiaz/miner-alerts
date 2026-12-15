# Auditoría y evidencia

> Tipo: índice · Revisión: 2026-12-14.

## Historial y gobierno documental

- [Bitácora completa](DEVELOPMENT_LOG.md), preservada sin cambios de contenido.
- [Índice cronológico](DEVELOPMENT_LOG_INDEX.md).
- [Estado y autoridad de documentos](DOCUMENTATION_STATUS.md).
- [Inventario previo](DOCUMENTATION_INVENTORY_20261116.md) y [CSV](DOCUMENTATION_INVENTORY_20261116.csv).
- [Normalización y prueba de preservación](DOCUMENTATION_NORMALIZATION_20261116.md).

## Informes y cortes

Cada informe describe su propia ventana. Una corrección posterior no borra el resultado anterior; el [corte resumido](../operations/PRODUCTION_BASELINE.md) identifica el último estado documentado, sin sustituir lecturas en vivo.

| Informe | Uso |
|---|---|
| [SPEC096_D1_OBSERVATION_20261214](SPEC096_D1_OBSERVATION_20261214.md) | Observación D+1 continua (28,4 días) de Spec 096 bajo calor diurno (`OP-02`) |
| [VNISH_HEADROOM_EVIDENCE_20261214_098](VNISH_HEADROOM_EVIDENCE_20261214_098.md) | Evidencia 3,8 días de eventos `tuning` VNish y permanencia por tier DC (cierre Spec 098) |
| [OBSERVABILITY_STACK_AUDIT_20261214](OBSERVABILITY_STACK_AUDIT_20261214.md) | Auditoría estática `[I]` de Dockerfiles, compose y credenciales del stack de observabilidad (`INFRA-01`) |
| [HASHRATE_HISTORY_20261210_095](HASHRATE_HISTORY_20261210_095.md) | Análisis histórico por minero, elevador y flota; cobertura y datos faltantes |
| [HASHRATE_SHADOW_20261210_098](HASHRATE_SHADOW_20261210_098.md) | Diagnóstico M23/M24, replay de meta/techo y protocolo de medición E2 |
| [E2_HISTORY_20261210_098](E2_HISTORY_20261210_098.md) | Reinicios E2 comparados con períodos de horario y carga similares, sin instrumentación física |
| [VNISH_TRANSITIONS_20261210_098](VNISH_TRANSITIONS_20261210_098.md) | Cambios de preset nativos M23/M24 contrastados con potencia y hashrate |
| [STABILIZATION_REPORT_20261210_098](STABILIZATION_REPORT_20261210_098.md) | Gate de entrega offline y salud de servicio/flota, sin recarga |
| [STABILIZATION_REPORT_20261210_097](STABILIZATION_REPORT_20261210_097.md) | Gate técnico y entrega observada; 097 publicada como `f9e907b` |
| [HASHRATE_AUDIT_20261210](HASHRATE_AUDIT_20261210.md) | Corte local de producción efectiva, temperatura, configuración y candidatos; sin cambios de planta |
| [STABILIZATION_REPORT_20261116_RESTART_SAFETY](STABILIZATION_REPORT_20261116_RESTART_SAFETY.md) | Evidencia o análisis fechado; revisar límites del documento |
| [STABILIZATION_REPORT_20261115_MESSAGING](STABILIZATION_REPORT_20261115_MESSAGING.md) | Evidencia o análisis fechado; revisar límites del documento |
| [STABILIZATION_REPORT_20261115_BACKUP](STABILIZATION_REPORT_20261115_BACKUP.md) | Evidencia o análisis fechado; revisar límites del documento |
| [STABILIZATION_REPORT_20261114_POWERUP](STABILIZATION_REPORT_20261114_POWERUP.md) | Evidencia o análisis fechado; revisar límites del documento |
| [STABILIZATION_REPORT_20261114_NIGHT](STABILIZATION_REPORT_20261114_NIGHT.md) | Evidencia o análisis fechado; revisar límites del documento |
| [STABILIZATION_REPORT_20261112_HEAT](STABILIZATION_REPORT_20261112_HEAT.md) | Evidencia o análisis fechado; revisar límites del documento |
| [PRODUCTION_STABILITY_20261114](PRODUCTION_STABILITY_20261114.md) | Evidencia o análisis fechado; revisar límites del documento |
| [POWERUP_POLICY_20261116](POWERUP_POLICY_20261116.md) | Evidencia o análisis fechado; revisar límites del documento |
| [POST_OUTAGE_AUDIT_REPORT](POST_OUTAGE_AUDIT_REPORT.md) | Evidencia o análisis fechado; revisar límites del documento |
| [OPERATIONAL_CHECK_20261115](OPERATIONAL_CHECK_20261115.md) | Evidencia o análisis fechado; revisar límites del documento |
| [DIRECTIVES_HARMONIZATION_AUDIT](DIRECTIVES_HARMONIZATION_AUDIT.md) | Evidencia o análisis fechado; revisar límites del documento |

## Procedimientos vigentes

El manual de respaldo está en [operación](../operations/BACKUP_AND_RESTORE.md). La antigua ruta BACKUP_RUNBOOK.md se conserva como referencia de compatibilidad. No mezclar un procedimiento permanente con una prueba de ejecución.
