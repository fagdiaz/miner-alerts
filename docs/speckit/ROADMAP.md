# Backlog y prioridades

> Tipo: planificación vigente · Revisión: 2026-12-10.

La feature activa se determina mediante [.specify/feature.json](../../.specify/feature.json).
La secuencia y los gates están en [SPEC_PROGRAM](SPEC_PROGRAM.md); las ventanas en
[DELIVERY_PLAN](DELIVERY_PLAN.md). Este backlog no sustituye una medición en vivo.

## Estado documentado

| Paquete | Estado al corte 10/12/2026 |
|---|---|
| 093 | Publicada como `0695385` |
| 094 | Publicada como `a8ce841`; respaldo automático de 03:00 verificado |
| 096 | Publicada como `3028a18`, desplegada y observada 660.1 s; D+1 pendiente |
| 097 | Publicada como `f9e907b`; gate técnico y entrega observada |
| 095 | Análisis local de 24 h/7/30 d; faltan series físicas y de pool |
| 098 | [Evidencia VNish en producción](../../specs/098-vnish-headroom-evidence/evidence.md) y [cruce histórico E2](../audit/E2_HISTORY_20261210_098.md); causa física indeterminada |

El [corte de producción](../operations/PRODUCTION_BASELINE.md) centraliza números,
techos y límites. La secuencia 096 antes de 095 responde al incidente de planta y
no altera la numeración histórica de las specs.

## Prioridades abiertas

| ID | Prioridad | Trabajo | Evidencia de cierre |
|---|---|---|---|
| OP-01 | P0 | Diagnosticar los chain breaks físicos de M26 y validar su contención a 2300 W | Registro de fuenteAC / PSU / conexiones y ventana sostenida; sin inferirAC desdeDC |
| OP-02 | P0 | Completar observación D+1 del arreglo 096 bajo calor diurno | Historial continuo, temperaturas, placas, intervenciones y TH efectivos |
| DATA-01 | P1 | Definir capacidad y retención de backups | Dry-run revisado y conservación de generaciones verificadas; sin borrado automático habilitado por esta edición |
| PERF-01 | P1 | 095: análisis local ejecutado; falta instrumentación y evidencia de pool | [Informe 24 h / 7 / 30 días](../audit/HASHRATE_HISTORY_20261210_095.md); AC/ambiente sincronizados y dificultad por worker pendientes |
| PERF-02 | P1 | 098: avanzar con 4028, uptime, eventos y [transiciones nativas](../audit/VNISH_TRANSITIONS_20261210_098.md); captura física opcional | Comparar períodos equivalentes por minero, par y flota; reportar causa indeterminada cuando corresponda; sin actuadores |
| PERF-03 | P2 | 099: piloto individual dentro de los techos vigentes, bloqueado hasta 095/098 y validación física | Mejora de TH efectivos sin degradación eléctrica/térmica, de estabilidad ni del equipo vecino |
| INFRA-01 | P2 | Revalidar el stack opcional de observabilidad | Dockerfile y publicación de puertos contrastados; no certificar stack por mera presencia de manifiestos |

Los incidentes P0/P1 interrumpen la expansión de funcionalidades. Mantener las
protecciones, la regulación nativa y la separación de diagnósticos y actuaciones.
Una entrega de Telegram con respuesta perdida todavía puede duplicar un aviso;
no se afirma una garantía exactamente-una-vez ni un outbox persistente.

Corte complementario del 10/12/2026: [auditoría de rendimiento](../audit/HASHRATE_AUDIT_20261210.md).
Prioridad: recuperar tiempo en tiers ya alcanzados por M23/M24, investigar M25/M26
y los reinicios correlacionados. No equivale a aprobación para elevar techos.

097, [gate técnico 8/8 y entrega observada](../audit/STABILIZATION_REPORT_20261210_097.md),
se publicó sin nueva recarga. 095 y 098 analizaron evidencia sin activar otro runtime.

## Reglas de actualización

Registrar hechos en evidencia y bitácora; actualizar aquí solo cambios de estado y
prioridad. No calcular un porcentaje global sumando tareas de paquetes heterogéneos,
ni considerar cerrado un riesgo físico por tests aprobados.

## Histórico preservado

El catálogo detallado de avances, propuestas y estados anteriores está en el
[roadmap anterior](../archive/documentation-20261116/docs/speckit/ROADMAP.md) y en
la [bitácora](../audit/DEVELOPMENT_LOG.md). No se eliminó contenido de esta última.

## Publicación confirmada

El16/11/2026 se publicó096 como `3028a18` en origin/codex/096-native-switcher-restart-safety, por autorización explícita. Permanecen la observación D+1 y el diagnóstico físico; publicar el código no los certifica.
