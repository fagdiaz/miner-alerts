# Programa de especificaciones

> Tipo: secuencia y gates · Revisión: 2026-12-14.

## Secuencia vigente

| Orden de ejecución | Paquete | Riesgo | Dependencias | Estado y salida |
|---|---|---|---|---|
| Publicada | 093: estabilidad, watchdog y mensajería | HIGH | Línea previa | `0695385`; conserva causas físicas abiertas cuando falta evidencia |
| Publicada | 094: respaldo verificable de EventStore | HIGH | 093 | `a8ce841`; copia, restore en staging y ejecución programada verificados |
| Publicada y observada | 096: seguridad de reinicios y cambios nativos | HIGH | 094 | Publicada como `3028a18`; [observación D+1 de 28,4 d cumplida](../audit/SPEC096_D1_OBSERVATION_20261214.md) |
| Publicada | 097: Telegram orientado a intervención | HIGH | 096 publicada | `f9e907b`; [gate técnico y entrega observada](../audit/STABILIZATION_REPORT_20261210_097.md); sin nueva recarga |
| Analizada, no activa | 095: rendimiento sostenible | MEDIUM en fase analítica | Gate técnico 097 y evidencia 093/094/096 | [Análisis local](../audit/HASHRATE_HISTORY_20261210_095.md); sin implementación. Medición física y producción de pool pendientes |
| Publicada y cerrada (observacional) | [098: diagnóstico VNish y margen](../../specs/098-vnish-headroom-evidence/spec.md) | MEDIUM | 097 publicada y 095 analizada | `115f461` + `4dd41d4`; [evidencia 3,8 d `tuning`/4028](../audit/VNISH_HEADROOM_EVIDENCE_20261214_098.md); causa física E2 indeterminada (`[B]`) |
| Publicada y desplegada (`DATA-01`) | [100: capacidad y retención dry-run de backups](../../specs/100-backup-retention-governance/spec.md) | MEDIUM | 094 y 098 publicadas | `3841f7a`; `MA-20261214-100-AUDIT-R2` `RATIFICADO`, dry-run real `31` copias (`5,28 GiB` liberables, `0` borrados) |
| Publicada y desplegada (`OP-03`) | [101: prevención, anti-spam y auto-reparación VNish](../../specs/101-vnish-settings-corruption-self-heal/spec.md) | HIGH | 100 publicada | `134f933`; `MA-20261214-101-AUDIT-R2` `RATIFICADO`, cargada en `MinerAlerts` (`PID 3248`) |
| Publicada (`INFRA-01`, `[I]`) | [102: endurecimiento stack observabilidad Docker](../../specs/102-observability-stack-hardening/spec.md) | LOW/MEDIUM | 101 publicada | `MA-20261214-102-AUDIT` `RATIFICADO`, `1771 + 75` PASS; despliegue Docker opcional |
| Bloqueada (externo) | [099: piloto de hashrate sostenible](../../specs/099-guarded-hashrate-pilot/spec.md) | HIGH | 095/098, margen físico verificado, autorización | Un equipo, una variable, dentro de techos vigentes; aceptación o rollback |

[feature.json](../../.specify/feature.json) selecciona la feature activa. Sus spec,
plan, tareas y evidencia se consultan en [specs/](../../specs). Un número mayor no
implica ejecución posterior si una corrección urgente se interpone.

## Estados y límites

- **Planificada:** artefactos de diseño; no demuestra implementación ni activación.
- **Implementada:** código existente, todavía sujeto a validación.
- **Validada:** comandos y pruebas registrados con versión identificable.
- **Desplegada:** proceso/configuración cargados y comprobados en el host.
- **Observada:** intervalo y condiciones medidos; declarar su duración.
- **Publicada:** commit y push confirmados dentro de autorización explícita.
- **Bloqueada externamente:** dependencia o medición ausente, con motivo trazable.

Estos estados pueden coexistir. Desplegada no significa publicada y observada
once minutos no significa D+1 ni reparación de la alimentación eléctrica.

## Gates compartidos

1. Mantener una sola spec en implementación y respetar el cierre secuencial de la anterior.
2. Analizar arquitectura, estados compartidos, hilos, locks y contratos antes de código.
3. Preservar QA, startup guard, cooldowns, ventanas y confirmaciones de actuadores.
4. Ejecutar validación proporcional al cambio y registrar comandos y límites reales.
5. Revisar estabilización y documentos antes de publicación manual; ningún defecto
   pendiente se transforma en aprobado para cumplir una fecha.
6. Mantener evidencia y bitácora, config/state fuera de Git y secretos fuera de reportes.
7. Reservar observación posterior; un cambio de código reinicia la ventana afectada.

## Restricciones de 095

Calcular rendimiento sobre tiempo total, incluyendo indisponibilidad. Separar watts
reportados por ASIC de consumo AC. No declarar rentabilidad máxima sin tarifa,
retribución de pool, costo eléctrico y cobertura temporal. Correlación entre mineros
no identifica por sí sola calle, elevador, PSU, cableado o placa.

## Programa histórico

El inventario extenso de paquetes 001–086 y los registros anteriores se preservan
en el [programa previo](../archive/documentation-20261116/docs/speckit/SPEC_PROGRAM.md).
Las fases de desacoplamiento 087–091 tienen su [plan histórico](../archive/historical_plans/MONOLITH_DECOUPLING_MASTER_PLAN.md).
La evidencia específica y la [bitácora](../audit/DEVELOPMENT_LOG.md) prevalecen sobre
porcentajes o declaraciones resumidas de esos documentos.
