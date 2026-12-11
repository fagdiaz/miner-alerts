# Medición del elevador 2

> Tipo: protocolo operativo de solo observación · 10/12/2026 · E2 = M25/M26 según el mapa local.

## Qué medir

1. **Entrada y salida AC de E2 al mismo tiempo.** Un electricista habilitado
   verifica el mapa físico y selecciona el analizador y puntos seguros de
   medición. Registrar Vrms, Irms, potencia activa en W, factor de potencia,
   energía en Wh y mínimos/máximos por intervalo. Si ya hay medidor de red
   o UPS, extraer primero sus registros en modo lectura y verificar que
   cubran ambos lados y la resolución necesaria. Si es viable, usar E1
   como referencia simultánea. No abrir equipos ni provocar caídas de
   tensión, transferencias o cambios de carga para obtener un dato.
2. **Eventos AC y tendencias por separado.** Guardar tendencias con
   intervalos de 1 a 5 s (más lentos se marcan como tal) y conservar del
   propio analizador el inicio, fin, residual mínimo en Vrms, nominal de
   referencia y forma de onda si está disponible. Una media de un minuto
   no detecta un hueco breve. Preferir captura de huecos/interrupciones
   RMS de un ciclo actualizada cada medio ciclo con registro local que
   sobreviva al incidente, no dependiente de los mineros, red LAN ni
   servicio. Referencias: [Fluke, calidad de energía](https://www.fluke.com/en-gb/learn/blog/power-quality/what-does-the-iec-61000-4-30-class-a-standard-mean-to-me)
   y [Schneider, registro de eventos y formas de onda](https://download.se.com/files?p_Doc_Ref=7EN02-0336&p_File_name=PowerLogic+PM8000+series+-+User+manual+-+7EN02-0336-12.pdf&p_enDocType=User+guide#page=197).
3. **Temperatura cada 15 a 30 s.** Aire ambiente de la sala lejos de las
   descargas, aire de entrada a cada minero de E2 y temperatura del
   elevador/gabinete en un punto seguro aprobado. Documentar ubicación y
   tipo (superficie o aire de gabinete); una superficie no mide los
   bobinados. No reemplazar estas lecturas con chip o PCB. Mantener
   separados los canales de M25 y M26 para detectar recirculación local.

## Cómo registrar y cruzar

Conservar exportación original del instrumento fuera de Git y una copia
normalizada de solo lectura. Usar UTC ISO 8601 con zona explícita, sincronizar
los relojes al inicio y al final y registrar el error conocido (objetivo
≤1 s para alinear con la planta; no confundirlo con la precisión interna
del analizador). Anotar intervalo nominal, cortes y cambios de ubicación,
sin guardar cuentas ni secretos. Contrato CSV del importador local (no es
una API desplegada):

```csv
source_id,electrical_group,point,start_utc,end_utc,quantity,value,unit,sample_interval_s,clock_error_ms,quality
```

Puntos: `e2_upstream`, `e2_downstream`, `e2_cabinet_air`,
`e2_case_surface`, `ambient_reference`, `m25_inlet`, `m26_inlet` y
`e1_reference` si se mide. Cantidades: `voltage_rms_min`,
`voltage_rms_max`, `current_rms`, `active_power`, `power_factor`,
`energy`, `temperature`. Usar respectivamente `V`, `V`, `A`, `W`,
`1`, `Wh` y `degC`; grupo `elevator_2` incluso para el canal de
referencia E1 de la captura E2. El importador recibe CSV UTF-8 (BOM opcional),
con separador coma, punto decimal y una sola serie por punto/magnitud sin
intervalos superpuestos. Para eventos nativos guardar un archivo separado:

```csv
source_id,point,start_utc,end_utc,event_type,residual_vrms,nominal_vrms,waveform_ref,clock_error_ms,quality
```

Tipos: `sag`, `interruption`, `swell`, `other`. `end_utc` permite calcular duración.
La referencia a forma de onda es local; la calidad distingue `ok`,
`missing`, `invalid` y `clock_unsynced`. No usar cero para datos faltantes.

- Unir por series e intervalos, no por coincidencia exacta de segundos.
  Comparar −10/+5 min alrededor de cada evento, con trazas AC nativas y
  hora de origen de firmware/uptime cuando exista. Para decisiones de 4028
  usar la incertidumbre de su cadencia (≈30 s) y ampliar por desfase
  documentado. Separar hora de origen y de detección.
- Hueco alineado en ambos lados: candidato aguas arriba de E2. E1, si
  existe, ayuda a evaluar si el evento también afectó otra rama. Solo
  salida E2 con entrada estable medida: candidato local al elevador,
  protección o salida, no prueba de que un componente esté averiado.
  Si faltan eventos nativos, referencias o tiempo confiable, no atribuir.
- Primer control a 24–48 h: cobertura día/noche, tiempos y resolución
  comprobados. Si no ocurre un incidente, conservar la captura al menos
  siete días y dejar la atribución abierta. Comparar episodios con períodos
  sanos de carga y ambiente similares; registrar cobertura y ausencias.
  No habilitar un cambio de perfiles inferido automáticamente. Si después
  hace falta integrar datos, usar importación saneada hacia EventStore con
  retención explícita, no otra base de producción por defecto.

## Primera ejecución offline

Colocar los CSV fuera de Git, por ejemplo en `exports/e2/`. Usar
`data/miner_alerts.db` o un backup verificado con la misma ventana horaria.
Desde la raíz, en PowerShell:

```powershell
& ".\.venv\Scripts\python.exe" tools\elevator_capture_audit.py --samples exports\e2\samples.csv --events exports\e2\events.csv --db data\miner_alerts.db
```

Lee solamente; emite JSON por stdout (se puede redirigir fuera de Git).
`--events` es opcional; el informe distingue archivo no provisto de
archivo provisto sin filas. El reporte conserva cobertura por canal,
huellas de archivos, reinicios agrupados, 4028, transiciones de estado y
códigos VNish; también muestra huecos de salida sin reinicio detectado.
Por defecto, sin piso upstream de referencia, no clasifica como local un
hueco solo aguas abajo. Usar `--upstream-floor-v` únicamente con un valor
establecido de forma independiente para esta medición; no es un límite
de seguridad ni controla hardware.
