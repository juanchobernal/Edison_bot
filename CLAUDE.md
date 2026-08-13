# CLAUDE.md

Contexto para Claude Code al trabajar en este repositorio.

## Qué es Edison_bot

**Pivote 2026-07-28:** Edison deja de ser un agente conversacional independiente y pasa a ser un **puppet físico sin voz propia**, movido por un brazo robótico. El usuario habla con Fredy directamente (como ya funciona hoy); Edison solo se mueve/anima en sincronía — no tiene mic, no tiene speaker, no corre agente propio de ElevenLabs. Se eliminó el pipeline de audio independiente (mic USB + BT speaker + `main_convai.py`-equivalente) que se había decidido el 2026-07-27.

Objetivo actual: brazo robótico usado para mover/manipular el cuerpo del puppet (análogo a cabeza+cuello+boca), sin componente de diálogo/voz propio.

**Mecanismo de movimiento — vigente:** no hay autonomía ni agente en Edison. Un **operador humano** mueve el puppet en vivo mientras repite/sigue el guion o la conversación que Fredy está teniendo (mismo patrón que el sistema de `{{guion}}` en modo parcero ya validado en Fredy — ver [[fredy_persona_modes]]). No hace falta STT, disparo por red, ni coreografía autónoma.

**Corrección de rumbo (2026-08-12):** la decisión del 2026-07-28 de usar un **Hiwonder LeRobot SO-ARM101** (brazo líder-seguidor con teleop vía Raspberry Pi) quedó **revertida — no se llegó a comprar**. El hardware que el usuario tiene físicamente en mano y confirma como definitivo es **Hiwonder xArm ESP32 + Hiwonder Wireless Glove**. Todo el diseño que dependía del SO-ARM101 (protocolo Feetech SCServo, teleop líder/seguidor por Pi, baterías LiPo 3S en 2 packs independientes, puente ESP32/ESP-NOW) queda obsoleto y se retira de este documento — ver historial de git si hace falta recuperarlo.

**Cómo se mueve el puppet ahora:** el operador se pone el **Wireless Glove** y hace gestos con la mano; el guante traduce esos gestos a posiciones de servo y se las manda **directo por Bluetooth al xArm ESP32** (sin ningún host/Pi en el loop de control en tiempo real — ver protocolo abajo). El operador sigue el guion/conversación de Fredy mientras puppetea, igual que en el diseño anterior, solo que ahora "mover el líder a mano" se reemplaza por "hacer gestos con el guante".

## Hardware elegido (confirmado 2026-08-12, ya en mano)

- **Brazo: Hiwonder xArm ESP32** — 6 servos bus, controla al puppet. Reemplaza definitivamente al SO-ARM101.
- **Control: Hiwonder Wireless Glove** — guante con 5 potenciómetros (uno por dedo), sensor MPU6050 (giro/acelerómetro para inclinación de muñeca), módulo Bluetooth (comunicación con el brazo), botones DEL (borrar historial de pareo BT) y K3 (cambiar modo de control), LEDs indicadores D1-D5, y puerto USB propio para programar/debuggear. Se alimenta con LiPo 7.4V (2S) directo al conector de potencia del guante.
- **Host (Mac, y eventualmente Pi si hace falta):** no participa en el control en tiempo real — el link guante↔brazo es Bluetooth directo. El Mac solo se usa para (a) flashear firmware personalizado al guante por su puerto USB, y (b) calibrar/programar el xArm ESP32 (posiciones centrales, límites, action groups) por su propio puerto USB.
- **Audio:** sigue fuera del alcance del proyecto. Edison no tiene mic ni speaker propios.

## Documentación del fabricante (dos carpetas en este repo)

- `xArm ESP32/` — doc oficial del brazo (Hiwonder). Lecciones clave ya leídas:
  - `1.Getting Ready/Lesson 6 Start xArm ESP32` — conexión física, terminal de tornillo de alimentación, botones.
  - `1.Getting Ready/Lesson 4 Deviation Adjustment` — driver USB (CP210x/CH340 según revisión), instalación, ajuste de desviación de servo.
  - `4.Advanced Lesson/6.The Middle Position of Servo` — cómo fijar la posición central de cada servo bus (clave para calibrar el puppet).
  - `4.Advanced Lesson/1.Python Editor Learning/Lesson 2 Underlying File Overview` — arquitectura de firmware (`boot.py`→`main.py`, `BusServo.py`, `USBDevice.py`, `RobotControl.py`).
  - `4.Advanced Lesson/5.Bus Servo Communication Protocol` — protocolo completo de los servos bus: header `0x55 0x55`, comando `SERVO_MOVE_TIME_WRITE`, checksum `~(ID+Length+Cmd+Params)` byte bajo.
- `Wireless Glove/` — doc oficial del guante (Hiwonder). Lecciones clave ya leídas:
  - `1. Tutorials/1. Wireless Glove Introduction and Wearing.pdf` — estructura física, colocación, pareo Bluetooth, modos de control (botón K3 + LEDs D1-D5).
  - `1. Tutorials/2. Wireless Glove Control Lesson/2.3 xArm-ESP32 Robotic Arm Control.pdf` — mapeo de gestos por defecto para el xArm ESP32 y diagrama de flujo del firmware.
  - Firmware fuente: `2. Software Tools/2. Source Code/lehand/lehand.ino` (corre en el propio guante, placa Arduino-compatible) — este es el archivo a editar para personalizar el mapeo de gestos.

## Protocolo de comunicación guante↔brazo (confirmado 2026-08-12)

- Es **Bluetooth directo punto a punto** entre el módulo BT del guante y el módulo BT del xArm ESP32 — no pasa por ningún host ni por internet.
- El firmware del guante (`lehand.ino`) lee los 5 potenciómetros + el MPU6050, mapea cada lectura a un pulso de servo (500–2500, vía la función `float_map`), y los envía con el objeto `LobotServoController lsc(Bth)` sobre un puerto serie por software (`SoftwareSerial Bth(11,12)`, 9600 baud) — usa el mismo protocolo bus servo Lobot (`0x55 0x55`) documentado en la carpeta `xArm ESP32/`.
- El guante tiene **5 modos de control**, elegidos con el botón K3 (LEDs D1-D5 indican el modo activo):

  | LEDs encendidos | Modo |
  |---|---|
  | 0 | Biorobot |
  | D1 | Mano robótica (derecha) |
  | D1-D2 | Tanque |
  | D1-D3 | Brazo — servo PWM |
  | D1-D4 | Mano robótica (izquierda) |
  | **D1-D5 (los 5)** | **Brazo — servo BUS ← modo correcto para el xArm ESP32** |

- **Mapeo de gestos por defecto (modo 5)**, a reemplazar por uno custom (ver Pendiente): índice extendido → Servo1, índice+medio → Servo2, medio+anular+meñique → Servo3, 4 dedos → Servo4, mano abierta → Servo5, puño → Servo6 (la inclinación izq/der de cada gesto da la dirección de giro del servo); el giro de muñeca controla el pan-tilt del brazo.
- **Pareo:** con el brazo encendido, encender el guante con puño cerrado y palma abajo (auto-calibración de potenciómetros), esperar a que los LEDs terminen de parpadear, presionar K3 hasta modo 5, presionar DEL para limpiar el historial BT — el guante se reconecta solo (LED "STA" fijo = conectado).
- El puerto USB del guante **no participa en el control en vivo** — solo sirve para flashear firmware.

## Cómo hablarle al xArm ESP32 desde el Mac (sin el software Windows)

El software oficial de calibración (`xArm-ESP32(V1.0)`) es **Windows-only**. Alternativa encontrada y validada (2026-08-12): `scripts/xarm_tool.py` en este repo.

**Hallazgo clave — el puerto USB NO habla el protocolo de servos directo:** el puerto `/dev/cu.usbserial-110` (CH340) es la **consola REPL de MicroPython** del ESP32, usada para desarrollo (el "Python Editor" de Hiwonder). El protocolo Lobot bus servo (`0x55 0x55`, documentado en `4.Advanced Lesson/5.Bus Servo Communication Protocol`) corre en un **UART interno** del ESP32 (pines `tx=26, rx=35, tx_en=25, rx_en=12`), no expuesto directo por USB — solo es accesible ejecutando código Python en la propia placa a través de la clase `BusServo` (ya cargada en el filesystem del ESP32 junto con `main.py`, `RobotControl.py`, `USBDevice.py`, `Buzzer.py`, `Key.py`, `Led.py`, `PWMServo.py`, `boot.py`, y 24 archivos `.rob` de grupos de acción — el "underlying program" de la Lesson 4 ya estaba flasheado de fábrica).

`main.py` normalmente hace de app: BLE esclavo (`Hiwonder_wifi_ble`, nombre `xArm-esp32`) + host USB para mouse/gamepad conectados directo al puerto del brazo (de ahí las lecciones "Mouse Control"/"PS2 Handle Control" — se conectan un mouse/joystick FÍSICO al brazo, no a la PC). Pero al conectarnos por USB con un cliente serie normal, la placa queda en **REPL crudo** (confirmado: mandar bytes del protocolo Lobot ahí solo hace eco de texto sin sentido — es el REPL interpretándolos como caracteres).

`scripts/xarm_tool.py` resuelve esto hablando el protocolo **raw REPL de MicroPython** (el mismo que usan `ampy`/`mpremote`/`pyboard.py`: Ctrl-A entra a modo raw, se manda código + Ctrl-D para ejecutar, la placa devuelve stdout/stderr delimitados por `0x04`) y ejecuta ahí mismo `from BusServo import BusServo; bs = BusServo(tx=26, rx=35, tx_en=25, rx_en=12)` seguido de llamadas a `bs.get_position(id)`, `bs.run(id, pos, ms)`, `bs.load(id)`/`bs.unload(id)`, etc. — reutilizando el driver que Hiwonder ya escribió en vez de reimplementar el protocolo de bajo nivel.

Requiere `pip3 install pyserial` (ya instalado). Uso:
```
python3 scripts/xarm_tool.py read-pos 1 2 3 4 5 6        # leer posición
python3 scripts/xarm_tool.py unload 1 2 3 4 5 6          # destorquear para posar el puppet a mano
python3 scripts/xarm_tool.py monitor                      # leer posiciones en vivo mientras se posa a mano
python3 scripts/xarm_tool.py sweep 1 2 3 4 5 6 --duration 20   # muestrear N segundos posando a mano, reporta min/max por servo
python3 scripts/xarm_tool.py move 3 500 1000              # mover servo 3 a posición 500 en 1s
python3 scripts/xarm_tool.py run-mult 299 854 870 488 490 502 1500   # mover los 6 a la vez (ver pose neutral abajo)
python3 scripts/xarm_tool.py load 1 2 3 4 5 6             # re-torquear
```
No tocar `main.py` mientras se usa esto (no hace falta reiniciarlo a propósito; si el ESP32 arranca con `main.py` corriendo, un Ctrl-C/Ctrl-A desde `xarm_tool.py` ya lo interrumpe y toma el REPL).

**Ojo con `sweep`/`monitor` y falsos negativos:** si un servo no registra movimiento durante el muestreo, no asumir que está mecánicamente roto/desacoplado sin antes confirmar con el usuario que efectivamente se movió esa articulación puntual durante la ventana de tiempo — en la sesión de calibración esto pasó varias veces simplemente porque no se llegó a mover ese eje en particular, no por una falla real.

## Calibración del xArm ESP32 (completada 2026-08-12)

Resultado guardado en `scripts/puppet_calibration.json`. Capturado a mano (torque destorqueado) con `xarm_tool.py unload` + `read-pos`/`sweep`, y validado re-cargando torque y mandando el brazo a la pose neutral con `run-mult` (confirmado visualmente por el usuario: coincide con la pose natural posada a mano).

| Servo | Neutral | Rango min-max | Notas |
|---|---|---|---|
| 1 (gripper/garra) | 299 | 269-636 | |
| 2 (muñeca) | 854 | 627-981 | |
| 3 (codo) | 870 | 803-888 | rango chico (85) — podría ser límite mecánico real o falta explorar más a fondo |
| 4 (hombro) | 488 | 462-588 | rango chico (126) — mismo caso que servo 3 |
| 5 (hombro/LX-225) | 490 | 264-723 | |
| 6 (base/giro) | 502 | 135-953 | |

Todos los servos están mecánicamente sanos (se descartó desacople en el 6 tras una falsa alarma inicial — fue simplemente que no se había rotado la base durante los primeros intentos de sweep).

## Hardware conectado al Mac (verificado 2026-08-12)

- El **xArm ESP32** (brazo) enumera como `/dev/cu.usbserial-110` (chip WCH CH340, vendor `0x1A86` product `0x7523`, driver nativo de macOS — sin instalación adicional). Confirmado desconectando el guante y viendo que el puerto seguía activo.
- El **Wireless Glove** enumera como `/dev/cu.usbserial-3` (confirmado — mismo chip CH340, también sin driver adicional). Aparecen como dos `IOUSBHostDevice` "USB Serial" distintos en `ioreg -p IOUSB`, cada uno con su propio `locationID`; el primer chequeo lo había pasado por alto porque el puerto no sigue el patrón `usbserial-<mismo número>` sino que cada CH340 saca un sufijo distinto según el puerto USB físico usado.

## Mapeo de DOF → funciones del puppet (confirmado a mano, 2026-08-12)

Identificado moviendo cada servo individualmente desde su neutral (`xarm_tool.py move`) y observando qué parte del puppet se mueve. Reemplaza la tabla abstracta anterior (que asumía "gripper=boca, base=pan, hombro/codo=tilt, muñeca=roll" sin verificar — quedó bien encaminada pero servo 3/4 resultaron redundantes entre sí, no un tilt independiente).

| Servo | Función confirmada |
|---|---|
| 1 (gripper) | **Boca** — abre/cierra |
| 2 (muñeca) | **Roll/lados** — inclina la cabeza hacia un hombro |
| 3 (codo) | **Tilt fino de cabeza** (arriba/abajo, rango chico ~85) — mismo efecto visible que servo 4 |
| 4 (hombro) | **Tilt fino de cabeza** (arriba/abajo, rango chico ~126) — mismo efecto visible que servo 3, probablemente ambos aportan al mismo movimiento por estar en cadena cinemática serie |
| 5 (hombro/LX-225) | **Tilt de tronco** — inclina todo el tronco adelante/atrás (el tilt "grande", rango 459) |
| 6 (base) | **Pan** — rota todo el cuerpo (tronco+cabeza juntos, no solo la cabeza) |

Nota: no hay un servo "idle" completamente libre — los 6 están asignados a una función visible. Para animación idle/personalidad estática, la opción es usar micro-movimientos de baja amplitud sobre servos 3/4 (el tilt fino) en vez de un eje dedicado.

## Mapeo de gestos del guante → puppet (diseñado e implementado, 2026-08-12)

Reemplaza el mapeo default (1 gesto discreto selecciona 1 servo a la vez) por control **simultáneo** de los 6 servos, pensado para puppeteo expresivo en vivo:

| Control físico del guante | Función | Servo(s) |
|---|---|---|
| Índice (doblar/extender) | Boca | 1 |
| Giroscopio — pitch (`radianY_last`, ya lo calculaba el firmware default) | Tilt de tronco + arrastra el nod fino de cabeza (escala menor) | 5 (principal) + 3, 4 (sutil, en sincro) |
| Giroscopio — roll (`radianX_last`, ya lo calculaba el firmware default) | Roll/lados | 2 |
| Giroscopio — yaw (**nuevo**: integración de `gz`, no existía en el firmware default — no hay magnetómetro así que es relativo y deriva con el tiempo) | Pan | 6 |
| Gesto de puño (índice+medio+anular doblados) | Recentra el yaw acumulado (corrige la deriva del pan) | — |
| Pulgar, medio, anular, meñique | Libres para gestos futuros | — |

**Implementado en `Wireless Glove/2. Software Tools/2.Source Code/lehand/lehand.ino`** (2026-08-12): nueva función `run_puppet()` (con las constantes de calibración de la tabla de arriba, un `clampPos()` que nunca deja mandar una posición fuera del rango seguro de cada servo, y una integración de yaw agregada a `update_mpu6050()`), enganchada en `run3(mode)` para que el modo 5 (LEDs D1-D5, bus servo — el que usa el xArm ESP32) llame a `run_puppet()` en vez de la lógica gesto-por-gesto original. El modo 3 (PWM) queda con el código default intacto (no lo usamos).

**Compilado y flasheado con éxito (2026-08-12):** se instaló `arduino-cli` (`brew install arduino-cli`) + core `arduino:avr`. La placa del guante es un **Arduino Nano (ATmega328P) con bootloader nuevo** — `arduino:avr:nano` (115200 baud) funcionó; `arduino:avr:nano:cpu=atmega328old` (57600 baud, bootloader viejo) falló con "not in sync: resp=0xe0". Comando de referencia:
```
arduino-cli compile --fqbn arduino:avr:nano "Wireless Glove/2. Software Tools/2.Source Code/lehand"
arduino-cli upload -p /dev/cu.usbserial-3 --fqbn arduino:avr:nano "Wireless Glove/2. Software Tools/2.Source Code/lehand"
```
Sketch: 16342 bytes (53% flash), 783 bytes RAM (38%). Avrdude confirmó `16342 bytes of flash written` sin errores.

**Prueba en vivo y ajustes (2026-08-12):** emparejado por Bluetooth exitoso (DEL + K3 a modo 5, LED "STA" fijo). Primera prueba encontró 3 problemas, ya corregidos y re-flasheados:
- **Boca invertida**: doblar el índice debía abrir la boca, no cerrarla — se invirtió el mapeo (`float_map(..., BOCA_MAX, BOCA_MIN)`).
- **Boca pedía mucho recorrido de dedo**: se angostó el rango de entrada mapeado de `500-2500` (todo el recorrido del potenciómetro) a `BOCA_INPUT_MIN/MAX = 1000-2000` (banda central), así con menos flexión llega a los extremos.
- **Tilt y Roll cruzados**: lo que el firmware original llama "eje Y" (`radianY_last`) resultó ser en la práctica el movimiento de inclinar la muñeca **de lado**, y "eje X" (`radianX_last`) el de **adelante/atrás** — al revés de lo asumido al diseñar. Se intercambiaron: Tilt (servo 5 + 3/4) ahora usa `radianX_last`, Roll (servo 2) usa `radianY_last`.
- **Vibración**: cada `moveServos()` se mandaba cada 50ms con `Time=60ms` (más que el intervalo), así que el servo nunca llegaba a destino antes de recibir un target nuevo — pelea constante de dirección. Se bajó `Time` a 50ms (igual al intervalo) y se agregó una zona muerta (`PUPPET_DEADBAND = 3`): no reenviar si ningún servo cambió más que eso desde el último envío, para no perseguir ruido del sensor con la mano quieta.

**Bug de seguridad encontrado y parchado en el ESP32 (2026-08-12):** durante la prueba, el brazo se puso a correr coreografías viejas (los archivos `.rob` de fábrica) por su cuenta, sin gesto del guante. Causa raíz: el protocolo que usa `LobotServoController` (el que habla el guante) **no tiene checksum** (confirmado leyendo `LobotServoController.cpp` — arma el paquete sin byte de checksum al final), y el parser BLE del ESP32 (`ble_handle()` en `main.py`) tampoco valida nada — ni rango de ID de servo, ni rango de posición, ni que el comando recibido tenga sentido. Un paquete BLE corrupto (típico en una reconexión) que por azar arme `0x55 0x55` puede disparar cualquier comando, incluyendo `0x06` (correr grupo de acciones) con un número de acción arbitrario.

**Parche aplicado** (directo en el filesystem del ESP32, no hay `arduino-cli` para MicroPython — se usó el REPL): en `ble_handle()`, se deshabilitaron los comandos `0x06`/`0x07`/`0x14`/`0x15` (grupos de acciones, stop, unload, lectura — el puppet no los necesita) dejando solo `0x03` (mover servos), y se agregó validación de rango antes de ejecutar cualquier movimiento: `servos_sum` entre 1-6, largo del paquete consistente con lo declarado, ID de servo entre 1-6, posición entre 0-1000. Verificado: la placa arranca sin traceback tras el parche (`main.py` re-subido, 11050 bytes).

**Cómo se hizo (para repetir si hace falta tocar `main.py` de nuevo):** el archivo en el ESP32 usa terminador de línea `\r` suelto (estilo Mac clásico, no `\n` ni `\r\n` — por eso se ve "todo pegado" si se mira con `head`/`cat` normal). Flujo: descargar con `ubinascii.hexlify()` vía REPL, reconstruir a bytes localmente, normalizar `\r`→`\n` para editar cómodo, editar, y volver a subir **en chunks de ~800 bytes** (`ubinascii.unhexlify()` por partes, escribiendo con `open('main.py','ab')`) — mandar el archivo completo de una sola vez en un solo `exec()` de raw-REPL da `MemoryError` (la placa no tiene RAM contigua para compilar un string de ~22KB). Backup del original pre-parche: `scripts/main_py_backup_esp32.py`. Versión parcheada (fuente de verdad local): `scripts/main_py_normalized.py`.

**Segundo bug encontrado y parchado — modos 0-4 del guante (2026-08-12):** al ciclar K3 desde el modo 0 hacia el 5 (necesario para llegar al modo del puppet), los modos intermedios (0=biorobot, 1/4=mano robótica PWM, 2=auto, 3=brazo PWM) seguían activos y mandaban sus propios comandos con escalas de otro producto (pulso PWM 1100-1950, no 0-1000 del bus servo). La mayoría los rechazaba el parche de rango del ESP32, pero el cálculo de "pan" de esos modos (`1500 + radianY_last*10`) a veces caía dentro del rango válido 0-1000 por casualidad, moviendo el servo 6 (pan) a una posición fuera de la normal cada vez que se emparejaba. **Fix**: en `loop()`, se deshabilitó el dispatch de `run()`/`run1()`/`run2()`/`run3(3)` para los modos 0-4 — ahora **solo el modo 5 manda algo a los servos**; mientras se cicla con K3 el brazo se queda quieto donde estaba. Sketch bajó a 13460 bytes (43% flash) tras esto (el compilador eliminó el código muerto de los otros modos).

**Tercer bug encontrado y parchado — deriva del yaw/Pan (2026-08-12):** con el fix de modos 0-4 puesto, en la siguiente prueba el servo 6 (Pan) empezó a moverse solo, lento, hacia la derecha, hasta pegar contra el límite calibrado y quedarse ahí — clásica deriva de integración de giroscopio (sin magnetómetro, ya lo sabíamos como riesgo, pero el sesgo residual resultó mayor al esperado). Causas: (a) el offset de calibración de `gz` se tomaba con **una sola lectura** al encender (`setup()`), ruidosa; (b) no había zona muerta, así que hasta con la mano quieta el ruido residual se integraba sin parar. **Fix**: en `setup()`, se promedian 200 muestras (~400ms) para calcular `gz_offset` en vez de una sola lectura — **el guante tiene que estar quieto durante el encendido para que esto calibre bien**; y en `update_mpu6050()`, se agregó una zona muerta (`YAW_GZ_DEADBAND = 20`, en unidades crudas del giroscopio) que ignora `gz1` si es menor a ese umbral antes de integrarlo al yaw.

Confirmado en prueba real: la deriva del Pan con el fix de arriba dejó de ser un problema visible.

**Cuarto ajuste — pose neutral no garantizada al entrar a modo 5 (2026-08-12):** `run_puppet()` nunca "fuerza" una pose neutral, solo refleja en vivo la lectura del sensor en ese instante — antes coincidía con la neutral calibrada solo si la mano estaba relajada por casualidad justo al llegar al modo 5. **Fix**: en el handler de K3 (en `loop()`, bloque que enciende los 5 LEDs), al entrar a modo 5 se manda explícitamente `lsc.moveServos(...)` con los 6 valores `*_NEUTRAL` (1000ms, transición suave) y se resetea `yaw_accum = 0`. Confirmado en prueba real: el brazo ahora sí arranca en la pose neutral al llegar al modo 5.

**Quinto ajuste — servo 5 fuera del tilt, servo 4 pasa a ser el driver principal (2026-08-12):** servo 5 generaba demasiado ruido/vibración al moverse como driver principal del tilt. Se sacó del cálculo (queda fijo en `TRONCO_NEUTRAL` todo el tiempo) y servo 4 (antes solo "nod fino" secundario) pasa a ser el driver principal (`TILT_B_PRIMARY_SENSITIVITY = 4.0`, mismo `radianX_last`). Servo 3 se mantiene como acompañamiento sutil, sin cambios. **Pendiente confirmar en prueba real** si la sensibilidad nueva de servo 4 (rango calibrado bastante más chico que el de servo 5, 126 contra 459) da un tilt visualmente satisfactorio o necesita más ajuste.

**Print de depuración temporal agregado** en `run_puppet()` (imprime `data[1]` y `boca_pos` por `Serial` cada 300ms) para medir el valor real del potenciómetro del índice con la mano en reposo, y así calibrar `BOCA_INPUT_MIN/MAX` con datos reales en vez de estimarlos — la boca quedaba abierta en reposo con la primera estimación (`1000-2000`), señal de que el valor de reposo del dedo cae más bajo de lo asumido. **Sacar este print una vez tomada la medición.**

Confirmado en prueba real: tilt en servo 4 funciona mejor (menos ruido) que en servo 5.

**Sexto ajuste — Pan más sensible (2026-08-12):** `PAN_SENSITIVITY` subido de 3.0 a 6.0 — menos giro de muñeca necesario para cubrir el rango completo de paneo.

**Séptimo ajuste — Pan limitado al 50% del rango (2026-08-12):** se agregaron `PAN_LIVE_MIN=318`/`PAN_LIVE_MAX=728` (50% del rango calibrado de la Tarea #2 a cada lado desde el neutral 502) y `run_puppet()` clampea contra estos en vez de los `PAN_MIN/MAX` completos (135-953, que quedan documentados pero sin usar directo). Confirmado en prueba real, funciona bien.

**Octavo ajuste — decaimiento del yaw hacia el centro (2026-08-12):** pese a la calibración de offset (200 muestras) y la zona muerta, el centro del Pan seguía perdiéndose con el uso (deriva de integración de giroscopio sin magnetómetro, inevitable a largo plazo por más que se calibre bien). **Fix**: se agregó `YAW_DECAY = 0.995`, aplicado cada ciclo (20ms) sobre `yaw_accum` en `update_mpu6050()` — un giro sostenido se mantiene unos segundos pero decae solo hacia el centro en vez de derivar para siempre (efecto "resorte", como un joystick que vuelve solo). Más cerca de 1.0 = tarda más en volver (más "flojo"); más lejos = vuelve más rápido. Pendiente confirmar en prueba real y afinar el valor. Se mantiene además el recentrado manual (gesto de puño) y el reseteo automático al entrar al modo 5.

**Noveno ajuste — Pan restringido a un solo lado (2026-08-13):** implementado `PAN_RIGHT_IS_MAX` (1 = derecha hacia `PAN_MAX`, 0 = derecha hacia `PAN_MIN`) — el clamp de `pan_pos` en `run_puppet()` usa `[PAN_NEUTRAL, PAN_LIVE_MAX]` o `[PAN_LIVE_MIN, PAN_NEUTRAL]` según el flag, así el yaw nunca cruza al lado contrario (antes se movía a ambos lados del neutral con `PAN_LIVE_MIN/MAX` completo). Primera prueba con `PAN_RIGHT_IS_MAX=1` giró hacia la izquierda — invertido a `0` y confirmado en prueba real.

**Décimo ajuste — Pan más sensible, otra vez (2026-08-13):** `PAN_SENSITIVITY` subido de 6.0 a 10.0 — con el rango ya limitado a un solo lado hacía falta más giro de muñeca para llegar al límite. Confirmado en prueba real.

**Undécimo ajuste — Boca: sensibilidad, dirección y apertura limitada (2026-08-13):** varios cambios encadenados, con dos idas y vueltas por asumir mal la dirección física:
- **Sensibilidad**: se midió `data[1]` en vivo (reposo ~2500, flexión completa ~500-560 — el sensor usa bien casi todo su rango 500-2500). La banda anterior `BOCA_INPUT_MIN/MAX = 1000-2000` estaba centrada en el medio de ese recorrido, dejando el primer 25% de flexión sin ningún efecto (la queja original: "reacciona solo al 50% de recorrido"). Se subió y angostó la banda a `1800-2400` (pegada al reposo) para que reaccione casi de inmediato.
- **Apertura limitada al 50%**: se agregó `BOCA_OPEN_LIVE = 453` (269 + 50% de 636-269) para no dejar que la boca abra del todo.
- **Dirección física — error y corrección**: se asumió que `BOCA_MIN(269)` era la posición **cerrada** solo por estar cerca de `BOCA_NEUTRAL(299)`, sin verificarlo nunca físicamente. Esto llevó a dos rondas de "invertir el sentido" que en realidad no tenían solución consistente (pedir simultáneamente "doblar cierra" Y "reposo cerrada" es matemáticamente imposible con un mapeo lineal continuo — son los dos extremos de la misma banda). Se resolvió verificando la verdad física con `xarm_tool.py move 1 269 1000` en el brazo directo (sin pasar por el guante): **269 es físicamente ABIERTA y 636 es CERRADA**, al revés de lo asumido. Con el dato correcto, el mapeo final quedó consistente en un solo intento: reposo (dato alto) → `BOCA_MAX`(cerrada), doblar (dato bajo) → `BOCA_MIN`(abierta, topada en `BOCA_OPEN_LIVE`). También se corrigió la pose que se manda al entrar a modo 5: usaba `BOCA_NEUTRAL`(299, cerca del extremo abierto) y ahora usa `BOCA_MAX`(cerrada real).
- **Se sacó** el print de depuración temporal (ya cumplió su propósito de medir `data[1]`).
- Confirmado en prueba real: reacciona rápido, abre al doblar, cierra en reposo, tope de apertura al 50%.

**Lección para próximas calibraciones de servos**: no asumir qué posición calibrada corresponde a qué estado físico a partir de la cercanía a `*_NEUTRAL` — verificar moviendo el servo directo con `xarm_tool.py move` y confirmando visualmente, como se hizo acá. Ahorra rondas de "invertí pero seguía mal".

**Duodécimo ajuste — Roll invertido (2026-08-13):** el servo 2 (Roll/lados, movimiento de muñeca hacia los lados, `radianY_last`) se inclinaba hacia el lado contrario al esperado. Fix: `roll_pos = clampPos(ROLL_NEUTRAL - radianY_last * ROLL_SENSITIVITY, ...)` (se le puso el signo negativo a `radianY_last`). Confirmado en prueba real.

**Falso positivo — "la boca se revirtió" (2026-08-13):** después del ajuste de Roll, se reportó que el comportamiento de la boca (reposo cerrada / doblar abre) había vuelto al estado roto. Se re-agregó el print de debug temporalmente y una captura de serie en vivo mostró que el firmware ya calculaba todo correctamente (reposo `data[1]≈2500` → `boca_pos=636` estable, exactamente lo esperado) — no había ninguna regresión en el código. La causa más probable: el guante no había vuelto a emparejarse por Bluetooth con el brazo tras el reflasheo anterior, mostrando una posición vieja. Se sacó el print de debug de nuevo y se confirmó en prueba real que todo funciona bien.

**Nota — batería del guante**: no hay forma de leer el nivel de batería por software. Revisado el esquemático (`Wireless Glove/3. Specification & Diagram/2. Schematic Diagram/Wireless Glove Controller Diagram.pdf`): el único LED de alimentación es un simple "power on" (R1+LED tras el regulador AMS1117), no hay ningún ADC conectado a VBAT. Working voltage según specs: 6-8.4V (LiPo 2S típico). Para confirmar carga real hay que medir con multímetro en el conector P1 (VBAT/GND) del guante.

**Decimotercer ajuste — Tilt pasa de servo 4 a servo 3 (2026-08-13):** el usuario pidió que el driver principal del tilt fuera el servo 3 en vez del 4. Se intercambiaron las sensibilidades: `TILT_A_PRIMARY_SENSITIVITY=4.0` ahora en servo 3 (antes era `TILT_B_PRIMARY_SENSITIVITY` en servo 4), y `TILT_B_SENSITIVITY=0.4` (acompañamiento sutil) pasa al servo 4. Primera prueba salió invertido — se le puso el signo negativo a `radianX_last` en ambos (`tiltA_pos`/`tiltB_pos`). Confirmado en prueba real. **Nota**: esto también resolvió el pendiente "movimiento hacia abajo/hombros" de sesiones anteriores — el usuario confirmó que ya quedó cubierto por este ajuste (no era un eje nuevo, era este mismo tilt).

**Decimocuarto ajuste — Pan aún más sensible (2026-08-13):** `PAN_SENSITIVITY` subido de 10.0 a 18.0 — seguía pidiendo un giro de muñeca demasiado extenso. Confirmado en prueba real.

**Git (2026-08-13):** se creó el repo remoto `https://github.com/juanchobernal/Edison_bot` (usuario `juanchobernal`, SSH ya autenticado). Se agregó como `origin` (`git@github.com:juanchobernal/Edison_bot.git`), se commitearon todos los cambios de esta sesión y se pusheó `master`. Verificado con `git ls-remote` que el HEAD remoto coincide con el local.

**Pendiente/no validado todavía (cierre de sesión 2026-08-13):**
1. **Boca**: ajustar la **velocidad** de movimiento (hoy `Time=50` fijo para los 6 servos en `run_puppet`, capaz la boca necesita su propio tiempo de movimiento) — no se tocó en esta sesión, solo sensibilidad/dirección/tope.
2. Confirmar el decaimiento del yaw (`YAW_DECAY=0.995`) en más prueba real, con el Pan ya restringido a un solo lado y en `PAN_SENSITIVITY=18.0`.
3. Considerar escribir los límites de ángulo calibrados directo en la memoria persistente de cada servo (`SERVO_ANGLE_LIMIT_WRITE`) como red de seguridad adicional a nivel hardware.
4. Confirmar carga de batería del guante con multímetro (ver nota arriba) si se sospecha comportamiento errático relacionado a bajo voltaje — no hay forma de leerla por software.
5. Revisar si hace falta retomar el diseño de alimentación portátil (LiPo) para el xArm ESP32 y el guante — el diseño anterior (2S para el ESP32, pre-pivote SO-ARM101) quedó fuera de este documento tras la corrección del 2026-08-12; reconfirmar requerimientos desde cero si aplica.
6. Opcional: re-explorar rango de servos 3 y 4 (rango chico calibrado, ~85-126, sin confirmar si es límite mecánico real o falta explorar más).

## Pendiente (próxima sesión)

Todo el trabajo de calibración inicial y diseño del mapeo de gestos (identificar puerto del guante, calibrar el xArm ESP32, mapear DOF→función, diseñar y flashear el mapeo custom en `lehand.ino`, emparejar y probar en vivo) está **hecho y confirmado en prueba real** — ver ajustes primero a decimocuarto arriba. El repo ya está en GitHub. Lo que queda es afinar el punteo de "Pendiente/no validado todavía" de arriba (velocidad de la boca, decay del yaw, red de seguridad de límites de servo, batería, alimentación portátil).
