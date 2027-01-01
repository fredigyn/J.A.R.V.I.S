# -*- coding: utf-8 -*-
"""Leitor isolado de temperatura da CPU para o Jarvis-leve."""
import hmac
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import segredos

TOKEN = segredos.token_sensor_cpu()
HOST, PORT = "127.0.0.1", 8125
STATE = {"tempCpu": None, "updated": 0.0}
LOCK = threading.Lock()


def log(msg):
    try:
        p = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Jarvis-leve"
        p.mkdir(parents=True, exist_ok=True)
        with (p / "cpu-sensor.log").open("a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S") + " " + str(msg) + "\n")
    except Exception:
        pass


def sensor_loop():
    try:
        import pythonnet
        pythonnet.load("netfx")
        import clr
        dll = Path(__file__).resolve().parent / "tools" / "LibreHardwareMonitor" / "LibreHardwareMonitorLib.dll"
        clr.AddReference(str(dll))
        from LibreHardwareMonitor.Hardware import Computer, HardwareType, SensorType
        pc = Computer()
        pc.IsCpuEnabled = True
        pc.Open()
        log("LibreHardwareMonitor iniciado")
    except Exception as exc:
        log("Falha ao iniciar sensores: " + repr(exc))
        return

    while True:
        try:
            readings = []
            def visit(hw):
                hw.Update()
                for sensor in hw.Sensors:
                    if sensor.SensorType == SensorType.Temperature and sensor.Value is not None:
                        name = str(sensor.Name).lower()
                        value = float(sensor.Value)
                        if -10 <= value <= 120:
                            readings.append((name, value))
                for child in hw.SubHardware:
                    visit(child)
            for hw in pc.Hardware:
                if hw.HardwareType == HardwareType.Cpu:
                    visit(hw)
            preferred = ["cpu package", "core average", "core max"]
            value = next((v for key in preferred for name, v in readings if key in name), None)
            if value is None:
                cores = [v for name, v in readings if "core" in name]
                value = sum(cores) / len(cores) if cores else None
            with LOCK:
                STATE["tempCpu"] = value
                STATE["updated"] = time.time()
        except Exception as exc:
            log("Falha na leitura: " + repr(exc))
        time.sleep(2.0)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        cabeca = (self.headers.get("X-Jarvis-Token") or "").encode("utf-8", "ignore")
        if self.path != "/temp" or not hmac.compare_digest(cabeca, TOKEN.encode("utf-8")):
            self.send_error(404)
            return
        with LOCK:
            payload = json.dumps({"tempCpu": STATE["tempCpu"], "updated": STATE["updated"]}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    threading.Thread(target=sensor_loop, name="cpu-sensors", daemon=True).start()
    try:
        ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
    except Exception as exc:
        log("Servidor encerrado: " + repr(exc))
