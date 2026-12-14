# Plan 098 — Evidencia de por qué no sube el preset

> Tipo: plan y seguimiento · Fecha: 2026-12-10 · Fase en sombra, sin activación de código.

1. Auditar `app/vnish/client.py`, `telemetry.py`, `chains.py`, `presets.py`,
   `governor_cycle.py`, `fan_governor.py`, `thermal_guard.py` y consumidores
   Telegram. Verificar responsabilidades y precedencia antes de proponer cambios.
2. Reusar descubrimiento VNish de settings/status y API 4028 almacenada. Leer
   restricciones de la versión instalada (banda, ventana, ventilación, piso/techo,
   margen de potencia y flags). No agregar consultas al loop crítico. Si un campo
   no existe o la llamada falla, no tratarlo como falso ni aplicable.
3. Proyectar identidad, unidad e instante del sensor y de la señal. No renombrar el
   máximo agregado a chip sin validar. Contrastar TH/s, W de cadenas, frecuencia,
   placas y fase de autotune; no declarar preset ejecutado si solo hay inferencia.
4. Usar estados y EventStore existentes. Determinar por qué no hay snapshots
   recientes; persistir solo transiciones/contexto útil con retención y validación.
   Snapshot escalar bajo lock; SQL y red fuera de locks. No crear otra base ni
   afectar frecuencia de polling. Solo sanitizados, sin respuesta REST cruda.
5. Replay sombra: contrastar meta actual vs techo verificado y límites seguros;
   contemplar recuperación, contingencia, datos viejos y coautoría. Adjuntar
   contexto del par (compañero, carga/temperatura/AC si medidos) y de la flota
   (eventos simultáneos, otra rama), con edad y origen. Una restricción individual
   no se presenta como diagnóstico de rama. Si la evidencia
   apoya un cambio de meta, transferirlo como variable candidata a 099; no aplicarlo
   en esta spec. Mostrar razones en vistas existentes solo si agrega valor.
6. Con la telemetría disponible, comparar E2 contra controles de horario y
   carga similares, con E1 como referencia y límites explícitos de atribución.
   Separar reinicios, eventos de cadena y pérdida de respuesta. Para M23/M24,
   cruzar transiciones VNish, minutos por tier y producción efectiva. Sin
   acción en producción; correr QA y speckit-stabilize al implementar código.

La [evidencia](evidence.md) reúne lectura/replay, transiciones nativas y
validación del importador local. El [protocolo E2](../../docs/operations/ELEVATOR_2_MEASUREMENT.md)
queda opcional si aparece un archivo real. El [cruce histórico de E2](../../docs/audit/E2_HISTORY_20261210_098.md)
no depende de ese archivo. No cambiar perfiles ni usar los proxies para
autorizar una intervención de 099.
