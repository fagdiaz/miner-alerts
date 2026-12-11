# Evidencia 095 — análisis histórico de solo lectura

> Fecha: 2026-12-10 · Análisis local ejecutado; no se activó otra implementación.

- [Informe, métricas y método](../../docs/audit/HASHRATE_HISTORY_20261210_095.md):
  ventanas 24 h, 7 y 30 días; minero, elevador y flota; trabajo efectivo, cobertura,
  tiempo degradado, episodios y térmica agrupada por carga de cadenas.
- SQLite de producción en modo de solo lectura, corte congelado; reproducción
  en respaldo verificado por SHA-256 hasta su propio corte. No se alteró config,
  servicio, firmware, actuadores ni telemetría de producción.
- Clasificación local comprobada con episodios de uno, dos y cuatro equipos;
  las etiquetas firmware/monitor no prueban causa AC. E2 concentra los episodios
  compartidos; E1 ofrece los primeros candidatos de rendimiento.
- Evidencia pendiente: serie sincronizada de temperatura ambiente/inlet,
  temperatura del elevador y AC; historial de dificultad/producción por worker
  para TH/s de pool. Cobertura de 30 días incompleta. La 098 hereda explicación
  de límites en sombra; 099 no se habilita.
- 097 superó gate técnico y se publicó como `f9e907b`. 095 es trabajo
  analítico y no cambia `feature.json`.
