# 097 — Telegram orientado a intervención

Estado: diseño; riesgo HIGH (entrega y visibilidad operativa). Solicitud del operador: avisos críticos claros y un reporte único a las **22:00 UTC-3**.

## Contrato

- R1: los movimientos normales de potencia, enfriamiento dentro de la banda nativa 79–84, recuperaciones y confirmaciones de automatismos van al resumen; los eventos originales siguen en logs/EventStore.
- R2: una indisponibilidad sostenida genera un incidente por minero: OFFLINE tras 300s; LOW/HASHBOARD tras 600s continuos, compartiendo temporizador aunque cambie el estado. Recuperación exige 120s sanos para cerrar y evitar oscilaciones. Startup grace, mantenimiento y snooze se respetan; no cuentan como fallas.
- R3: fan defect, calor crítico, protección térmica de emergencia/fallida, reinicios correlacionados y errores desconocidos conservan salida inmediata. Incidentes persistentes se recuerdan como máximo cada 6h; eventos nuevos o escalaciones no dependen de un cupo diario. Ninguna alerta depende solo de comparar texto libre.
- R4: la alerta indica equipo, evidencia y duración, que la recuperación disponible no logró sostener el servicio y una acción humana concreta sin atribuir causas AC no medidas. No crea ni repite acciones de minería.
- R5: estado de incidentes y confirmaciones se persiste atómicamente fuera de state.json; reiniciar el monitor no reinicia la antigüedad ni provoca reenvío inmediato. Error de almacenamiento conserva alertas (fail-open) y queda en logs.
- R6: un reporte diario a las 22:00 argentinas, últimas 24h, distingue problemas actuales, revisiones por fallas repetidas, automatismos y producción. Datos ausentes se informan como desconocidos; no mostrar nominal supuesto de400TH/s.
- R7: entregado significa Bot API confirmado. Cola llena, fallo HTTP, respuesta inválida o fallo parcial no cierran el incidente ni el slot; reintento acotado sin duplicar cada tick. Comandos, botones y mensajes desconocidos conservan su contrato.
- R8: no modificar actuadores, estados de detección, reinicios, switcher79/84/300s, techos ni guardas. No enviar mensajes de prueba al chat.

## Aceptación y límites

Pruebas temporales deterministas, delivery multichunk/fallos, persistencia, comandos, sin datos, reporte accionable, regresión completa y sintaxis. Despliegue del monitor con lease de mantenimiento del watchdog, lectura de configuración y flota. La entrega real del reporte de22:00 y la reducción de volumen requieren observar esos intervalos; no certificarlas anticipadamente. La causa física de M26 y D+1 de096 siguen abiertas.
