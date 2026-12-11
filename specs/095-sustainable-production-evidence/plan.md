# Plan 095

1. Reconciliar históricos y atribución después de093/096; respaldar mediante094.
   Considerar las ventanas con80/85 (16/11 00:59–09:47) y el cambio de techos
   de096 como exposiciones diferentes; no mezclar sus resultados sin etiquetar.
2. Calcular rendimiento efectivo sobre tiempo total, evitando seleccionar solo muestras
   minando. Declarar sesgos, cobertura y datos faltantes.
3. Correlacionar con registros de un técnico cuando estén disponibles.
4. Proponer una política revisable con límites térmicos y eléctricos. Cualquier actuador
   futuro requiere análisis QA y revisión de autorización si amplía el alcance operativo.

## Método y entrega

- Partir del [corte exploratorio](../../docs/audit/HASHRATE_AUDIT_20261210.md).
  Reproducir en SQLite verificada en modo de solo lectura; no exportar datos privados.
  Usar ventanas fijas 24 h / 7 / 30 días, límites de continuidad y metadatos de
  política (config/firmware/cambios). Cuando los metadatos falten, marcar la
  cohorte W/frecuencia como inferida, no como preset ejecutado.
- Integrar TH locales sobre tiempo total, no promediar solo las muestras sanas.
  Publicar cobertura, rangos para datos faltantes donde sea posible, disponibilidad
  por estado, reinicios atribuidos/no atribuidos y trabajo aceptado por pool si
  existe con dificultad/ventana alineada. Comparar día/noche, inlet, equipo/grupo
  y tier, sin mezclar minutos en warmup con producción estable para inferir la
  meseta. El warmup sí cuenta en el balance completo.
- **Minero → elevador → flota.** Mapear pertenencia y cambios de conexión por
  fecha. Integrar trabajo y minutos degradados sobre la misma ventana; para cada
  par mostrar carga total y reparto, recuperación y eventos simultáneos. A escala
  flota contrastar episodios de ambas ramas y usar el otro elevador como
  referencia contemporánea, no como control perfecto. Indicar cobertura conjunta
  y no confundir un integrante ausente con un par sano.
- **Calor y tensión.** Alinear timestamps de ambiente, aire de entrada de cada
  minero, temperatura del elevador (si instrumentada), tensión y carga AC de
  entrada/salida, firmware y eventos. Registrar resolución, desfase, latencia
  de recolección y huecos. Comparar la misma rama a cargas similares en distinto
  rango térmico y, por separado, a temperaturas similares en distinta carga.
  Buscar si una variación AC precede la pérdida de trabajo o si la carga ya
  había cambiado por una falla; separar efecto local, compartido o desconocido.
  Sin medición capaz de capturar transitorios, no descartarlos por un promedio
  normal. No provocar perturbaciones para obtener datos.
- Validar sintéticos: hueco, duplicado, OFFLINE con tasa vieja, reinicio entre
  muestras, reset de shares, caída de uno/dos/cuatro, desfase de relojes y señal
  de rama incompleta. Entregar informe individual, por par y de flota con
  cobertura e impedimentos. Derivar observabilidad a 098 y no habilitar 099
  si falta línea base comparable o medición de seguridad.

Análisis histórico local ejecutado el 10/12: [evidencia](evidence.md). Medición
eléctrica, térmica ambiental y de pool pendientes de fuentes externas; no se activa 098.
