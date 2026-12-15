# Backlog y prioridades

> Tipo: planificación vigente · Revisión: 2026-12-14.

La feature activa se determina mediante [.specify/feature.json](../../.specify/feature.json).
La secuencia y los gates están en [SPEC_PROGRAM](SPEC_PROGRAM.md); las ventanas en
[DELIVERY_PLAN](DELIVERY_PLAN.md). Este backlog no sustituye una medición en vivo.

## Estado documentado

| Paquete | Estado al corte 14/12/2026 |
|---|---|
| 093 | Publicada como `0695385` |
| 094 | Publicada como `a8ce841`; respaldo automático de 03:00 verificado (`14,29 GB` acumulados al 14/12) |
| 096 | Publicada como `3028a18`; [observación D+1 de 28,4 días cumplida](../audit/SPEC096_D1_OBSERVATION_20261214.md) (`OP-02` `[V]`) |
| 097 | Publicada como `f9e907b`; gate técnico y entrega observada |
| 095 | Análisis local de 24 h/7/30 d; faltan series físicas y de pool |
| 098 | Publicada (`115f461` + `4dd41d4`) y cerrada en alcance observacional: [evidencia 3,8 d `tuning`/4028](../audit/VNISH_HEADROOM_EVIDENCE_20261214_098.md); causa física E2 sigue indeterminada (`[B]`) |
| 100 | Implementada, validada (`1746 + 75` PASS), auditada (`MA-20261214-100-AUDIT-R2` `RATIFICADO`) y dry-run en vivo verificado (`31` copias / `14,29 GiB` / `13` liberables = `5,28 GiB`, `0` borrados); publicación Git manual pendiente |
| Gobernanza | Constitución `v2.0.0`, marco CLI `Gemini-Only` y 6 skills publicadas como `6834fb3` |

El [corte de producción](../operations/PRODUCTION_BASELINE.md) centraliza números,
techos y límites. La secuencia 096 antes de 095 responde al incidente de planta y
no altera la numeración histórica de las specs.

## Prioridades abiertas

| ID | Prioridad | Trabajo | Evidencia de cierre |
|---|---|---|---|
| OP-01 | P0 | Diagnosticar los chain breaks físicos de M26 / E2 y validar su contención a 2300 W (`[B]` físico; 28,4 d confirman persistencia en E2) | Registro de fuente AC / PSU / conexiones y ventana sostenida; sin inferir AC desde DC |
| OP-02 | P0 | ~~Completar observación D+1 del arreglo 096 bajo calor diurno~~ **CERRADO (`[V]`)** | [Observación continua 28,4 d](../audit/SPEC096_D1_OBSERVATION_20261214.md): `0` reboots L2, `343,72 TH/s` efectivos, E1 estable |
| OP-03 | P1 | ~~Revisar corrupción `/config/cgminer.conf` en `S19JPRO-24`~~ **RESUELTO y DESPLEGADO (`[V]`):** M24 reparado (`HTTP 200`, ViaBTC activo) + Spec 101 cargada en `MinerAlerts` (`PID 3248`) | [Evidencia 101](../../specs/101-vnish-settings-corruption-self-heal/evidence.md); pendiente solo Git manual |
| DATA-01 | P1 | **Spec 100 implementada y validada (`[I]` + dry-run `[V]`):** capacidad y retención dry-run de backups (`14,29 GiB` / `13` liberables = `5,28 GiB`, sin borrado automático) | [Evidencia 100](../../specs/100-backup-retention-governance/evidence.md); pendiente publicación Git manual y decisión de operador si aplica limpieza manual |
| PERF-01 | P1 | 095: análisis local ejecutado; falta instrumentación y evidencia de pool (`[B]` externo) | [Informe 24 h / 7 / 30 días](../audit/HASHRATE_HISTORY_20261210_095.md); AC/ambiente sincronizados y dificultad por worker pendientes |
| PERF-02 | P1 | ~~098: avanzar con 4028, uptime, eventos y transiciones nativas~~ **CERRADO en alcance observacional (`[V]`)** | `4dd41d4` + [evidencia 3,8 d `tuning`/4028](../audit/VNISH_HEADROOM_EVIDENCE_20261214_098.md); captura física opcional `[B]` |
| PERF-03 | P2 | 099: piloto individual dentro de los techos vigentes, **bloqueado** hasta validación física y aprobación manual | Mejora de TH efectivos sin degradación eléctrica/térmica, de estabilidad ni del equipo vecino |
| INFRA-01 | P2 | Revalidar el stack opcional de observabilidad (**auditado estáticamente `[I]`**; 5 P1 abiertos en Dockerfiles/compose) | [Auditoría estática 14/12](../audit/OBSERVABILITY_STACK_AUDIT_20261214.md); corregir rutas post-091 y exposición Grafana antes de usar |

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
