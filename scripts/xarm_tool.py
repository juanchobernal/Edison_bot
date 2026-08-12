#!/usr/bin/env python3
"""
CLI para calibrar el xArm ESP32 directo desde Mac/Linux, sin el software
oficial de Hiwonder (que es Windows-only).

DESCUBRIMIENTO CLAVE (2026-08-12): el puerto USB del xArm ESP32 (CH340) es
la consola REPL de MicroPython -- NO habla el protocolo Lobot bus servo
directamente. Ese protocolo corre en un UART *interno* (tx=26, rx=35) entre
el ESP32 y la cadena de servos, y solo es accesible ejecutando codigo
Python en la propia placa a traves de la clase `BusServo` que ya viene
cargada en el filesystem del ESP32 (BusServo.py).

Este script se conecta al REPL en modo "raw" (el mismo protocolo que usan
ampy/mpremote/pyboard.py: Ctrl-A entra a raw REPL, se manda codigo + Ctrl-D
para ejecutar, la placa devuelve stdout y stderr delimitados por 0x04) y
ejecuta ahi mismo llamadas a `BusServo` -- reutilizando el driver que
Hiwonder ya escribio, en vez de reimplementar el protocolo de bajo nivel.

IMPORTANTE: no correr esto con el Python Editor de Hiwonder abierto al
mismo tiempo (pelean por el mismo puerto).

IDs de servo (de "Lesson 1 Bus Servo ID Setting"): No.1 = garra/gripper,
No.2..No.4 = brazo/codo/hombro, No.5 = LX-225 (base), No.6 = base/giro.

Ejemplos:
  python3 xarm_tool.py read-pos 1 2 3 4 5 6
  python3 xarm_tool.py unload 1 2 3 4 5 6      # destorquear para posar a mano
  python3 xarm_tool.py monitor                  # leer posiciones en vivo
  python3 xarm_tool.py move 3 500 1000          # servo 3 a posicion 500 en 1s
  python3 xarm_tool.py load 1 2 3 4 5 6         # re-torquear
"""

import argparse
import sys
import time

import serial

DEFAULT_PORT = "/dev/cu.usbserial-110"
DEFAULT_BAUD = 115200
ALL_IDS = [1, 2, 3, 4, 5, 6]

BUS_SERVO_INIT = (
    "from BusServo import BusServo\n"
    "bs = BusServo(tx=26, rx=35, tx_en=25, rx_en=12)\n"
)


class ReplError(RuntimeError):
    pass


class ESP32Repl:
    """Sesion de raw REPL de MicroPython (protocolo pyboard.py/ampy)."""

    def __init__(self, port, baud=DEFAULT_BAUD):
        self.ser = serial.Serial(port, baud, timeout=2)
        time.sleep(0.2)
        self._enter_raw_repl()

    def _read_until(self, marker, timeout=5):
        data = b""
        deadline = time.time() + timeout
        while time.time() < deadline:
            chunk = self.ser.read(1)
            if not chunk:
                continue
            data += chunk
            if data.endswith(marker):
                return data
        raise ReplError(f"timeout esperando {marker!r}; recibido: {data!r}")

    def _enter_raw_repl(self):
        self.ser.write(b"\r\x03\x03")  # Ctrl-C x2: interrumpe lo que este corriendo
        time.sleep(0.2)
        self.ser.reset_input_buffer()
        self.ser.write(b"\r\x01")  # Ctrl-A: entrar a raw REPL
        self._read_until(b"raw REPL; CTRL-B to exit\r\n>")

    def exit_raw_repl(self):
        self.ser.write(b"\r\x02")  # Ctrl-B: volver a REPL amigable
        time.sleep(0.1)
        self.ser.read(self.ser.in_waiting or 1)

    def exec(self, code, timeout=5):
        self.ser.write(code.encode("utf-8") + b"\x04")
        # tolerante: descarta cualquier byte sobrante (ej. un ">" de prompt)
        # que haya quedado del final de la ejecucion anterior.
        ack = self._read_until(b"OK", timeout=2)
        if not ack.endswith(b"OK"):
            raise ReplError(f"la placa no confirmo el envio de codigo (recibido {ack!r})")
        stdout = self._read_until(b"\x04", timeout=timeout)[:-1]
        stderr = self._read_until(b"\x04", timeout=timeout)[:-1]
        if stderr.strip():
            raise ReplError(stderr.decode(errors="replace"))
        return stdout.decode(errors="replace")

    def close(self):
        try:
            self.exit_raw_repl()
        finally:
            self.ser.close()


# ---- comandos de alto nivel -------------------------------------------------

def cmd_read_pos(repl, ids):
    out = repl.exec(BUS_SERVO_INIT + f"for i in {ids!r}:\n    print(i, bs.get_position(i))\n")
    for line in out.strip().splitlines():
        parts = line.split()
        if len(parts) == 2:
            print(f"servo {parts[0]}: posicion={parts[1]}")
        else:
            print(line)


def cmd_monitor(repl, ids, interval):
    repl.exec(BUS_SERVO_INIT)
    print("Ctrl-C para salir. Destorquea antes (comando 'unload') para posar a mano.")
    code = f"print([bs.get_position(i) for i in {ids!r}])\n"
    try:
        while True:
            out = repl.exec(code).strip()
            values = out.strip("[]").split(",") if out else []
            row = "  ".join(f"{id_}:{v.strip():>5}" for id_, v in zip(ids, values))
            print(row, end="\r")
            time.sleep(interval)
    except KeyboardInterrupt:
        print()


def cmd_move(repl, id_, pos, time_ms):
    if not (0 <= pos <= 1000):
        sys.exit("posicion fuera de rango (0-1000)")
    if not (0 <= time_ms <= 30000):
        sys.exit("tiempo fuera de rango (0-30000 ms)")
    repl.exec(BUS_SERVO_INIT + f"bs.run({id_}, {pos}, {time_ms})\n")
    print(f"servo {id_}: moviendo a {pos} en {time_ms}ms")


def cmd_stop(repl, ids):
    repl.exec(BUS_SERVO_INIT + f"for i in {ids!r}:\n    bs.stop(i)\n")
    print(f"servos {ids}: detenidos en posicion actual")


def cmd_load_unload(repl, ids, load):
    method = "load" if load else "unload"
    repl.exec(BUS_SERVO_INIT + f"for i in {ids!r}:\n    bs.{method}(i)\n")
    print(f"servos {ids}: {'torque ON' if load else 'torque OFF (podes posar a mano)'}")


def cmd_sweep(repl, ids, duration, interval):
    repl.exec(BUS_SERVO_INIT)
    code = f"print([bs.get_position(i) for i in {ids!r}])\n"
    samples = {id_: [] for id_ in ids}
    print(f"Muestreando {duration}s cada {interval}s -- mové el puppet lento por todo su rango cómodo AHORA.")
    start = time.time()
    n = 0
    while time.time() - start < duration:
        out = repl.exec(code).strip()
        values = out.strip("[]").split(",") if out else []
        for id_, v in zip(ids, values):
            v = v.strip()
            if v and v != "False":
                samples[id_].append(int(v))
        n += 1
        time.sleep(interval)
    print(f"{n} muestras tomadas. Rango observado:")
    print(f"{'servo':>6} {'min':>6} {'max':>6} {'rango':>7}")
    for id_ in ids:
        vals = samples[id_]
        if not vals:
            print(f"{id_:>6} sin datos")
            continue
        lo, hi = min(vals), max(vals)
        print(f"{id_:>6} {lo:>6} {hi:>6} {hi - lo:>7}")
    return {id_: (min(v), max(v)) for id_, v in samples.items() if v}


def cmd_run_mult(repl, positions, time_ms):
    if len(positions) != 6:
        sys.exit("hay que pasar exactamente 6 posiciones (una por servo, ID 1..6)")
    repl.exec(BUS_SERVO_INIT + f"bs.run_mult({tuple(positions)!r}, {time_ms})\n")
    print(f"moviendo los 6 servos a {positions} en {time_ms}ms")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--port", default=DEFAULT_PORT, help=f"puerto serie (default {DEFAULT_PORT})")
    p.add_argument("--baud", type=int, default=DEFAULT_BAUD)
    sub = p.add_subparsers(dest="action", required=True)

    sp = sub.add_parser("read-pos", help="leer posicion actual de uno o mas servos")
    sp.add_argument("ids", nargs="+", type=int)

    sp = sub.add_parser("monitor", help="leer posiciones en vivo (para posar a mano y anotar valores)")
    sp.add_argument("ids", nargs="*", type=int, default=ALL_IDS)
    sp.add_argument("--interval", type=float, default=0.3)

    sp = sub.add_parser("move", help="mover un servo a una posicion")
    sp.add_argument("id", type=int)
    sp.add_argument("pos", type=int, help="0-1000")
    sp.add_argument("time_ms", type=int, help="0-30000")

    sp = sub.add_parser("run-mult", help="mover los 6 servos a la vez")
    sp.add_argument("positions", nargs=6, type=int, help="posiciones para servo 1..6")
    sp.add_argument("time_ms", type=int)

    sp = sub.add_parser("stop", help="detener servo(s) en la posicion actual")
    sp.add_argument("ids", nargs="+", type=int)

    sp = sub.add_parser("unload", help="destorquear servo(s) para posar a mano")
    sp.add_argument("ids", nargs="*", type=int, default=ALL_IDS)

    sp = sub.add_parser("load", help="re-torquear servo(s)")
    sp.add_argument("ids", nargs="*", type=int, default=ALL_IDS)

    sp = sub.add_parser("sweep", help="muestrear posiciones durante N segundos y reportar min/max por servo")
    sp.add_argument("ids", nargs="*", type=int, default=ALL_IDS)
    sp.add_argument("--duration", type=float, default=20.0)
    sp.add_argument("--interval", type=float, default=0.25)

    args = p.parse_args()

    repl = ESP32Repl(args.port, args.baud)
    try:
        if args.action == "read-pos":
            cmd_read_pos(repl, args.ids)
        elif args.action == "monitor":
            cmd_monitor(repl, args.ids, args.interval)
        elif args.action == "move":
            cmd_move(repl, args.id, args.pos, args.time_ms)
        elif args.action == "run-mult":
            cmd_run_mult(repl, args.positions, args.time_ms)
        elif args.action == "stop":
            cmd_stop(repl, args.ids)
        elif args.action == "unload":
            cmd_load_unload(repl, args.ids, load=False)
        elif args.action == "load":
            cmd_load_unload(repl, args.ids, load=True)
        elif args.action == "sweep":
            cmd_sweep(repl, args.ids, args.duration, args.interval)
    finally:
        repl.close()


if __name__ == "__main__":
    main()
