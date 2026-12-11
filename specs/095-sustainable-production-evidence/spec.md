# Spec 095 — Rendimiento sostenible basado en evidencia

Estado: análisis local ejecutado y documentado el 10/12, sin implementación ni
activación. [Evidencia](evidence.md). Correlación física bloqueada por datos;
097 validada, observada y publicada como `f9e907b`.

Comparar TH efectivos, disponibilidad y J/TH por minero, tier, clima y grupo eléctrico.
Separar intervenciones, chain breaks y reinicios del firmware de fallas AC medidas.
No atribuir una falla eléctrica solo por coincidencia ni declarar máximo lucro sin
tarifa, consumo AC y retribución real de la pool. Preservar los límites actuales de
2500/2500/2500/2300 W (contención operativa096) hasta justificar otra política con evidencia y revisión de seguridad.

Datos necesarios: registro técnico de tensión y corriente a la entrada y salida de
los elevadores, temperaturas ambientales y de elevadores, y costo de energía.
La primera fase es analítica de solo lectura. No provoca caídas ni agrega actuadores.

## Escenarios y requisitos

- **P1 — Producción real.** Dados dos perfiles con el mismo pico pero diferentes
  reinicios, el operador ve el trabajo de la ventana completa, sin excluir las
  pérdidas durante autotune, OFFLINE o estados degradados.
- **P1 — Evidencia incompleta.** Ante huecos, contadores reiniciados o datos
  AC/pool ausentes, el informe muestra cobertura y no inventa consumo, disponibilidad
  ni causalidad. Un reinicio correlacionado no identifica una falla de red.
- **P2 — Candidatos por minero.** Dadas exposiciones comparables, el informe separa
  chip, PCB y entrada; distingue preset configurado, techo y ejecución, y ordena
  oportunidades dentro del techo actual. Declara qué falta para recomendar un piloto.
- **P1 — Comparación en tres escalas.** El operador puede distinguir una caída aislada,
  una caída de ambos integrantes de un elevador y una caída sincronizada entre elevadores.
  El informe muestra producción y cobertura por minero, por par y para la flota, sin
  convertir simultaneidad en diagnóstico eléctrico.
- **P1 — Sensibilidad bajo calor o carga.** El operador puede contrastar el mismo
  elevador en condiciones comparables de temperatura de entrada, temperatura del
  elevador si se mide, carga total y tensión AC. Sin mediciones sincronizadas
  o exposiciones comparables, la conclusión queda como indeterminada.

Aceptación: exposición normalizada, ventanas y sesgos explícitos, atribución fiable,
consumo AC separado de watts del ASIC y comparación reproducible con incertidumbre.
Publicar cobertura por minero para 24 h, 7 y 30 días (o marcar insuficiente),
trabajo local y aceptado por separado y al menos una comparación reproducible
por tier con tamaño y exposición publicada. Los candidatos sin atribución de
actuador pasan a 098, no a ajustes de configuración directos.
