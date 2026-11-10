"""Sobe o Nuvia SEM Docker (plano B): Mosquitto local + API (+ dispositivo virtual). Funciona em Windows/Linux/macOS.

  python -m scripts.iniciar                  # broker (se achar o mosquitto) + API
  python -m scripts.iniciar --dispositivo    # também o dispositivo virtual (90 dias em ~9 min com --seg-por-hora 0.25)
  python -m scripts.iniciar --demo           # demo 100% local: clima do CSV, backup do banco antes
  python -m scripts.iniciar --sem-broker     # broker já rodando em outro lugar (use MQTT_HOST / MQTT_PORT)

Ctrl+C encerra tudo. Variáveis de ambiente (NUVIA_MODO, MQTT_HOST, NUVIA_PREFIXO...) continuam valendo.
"""
from __future__ import annotations
import argparse
import importlib
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEPS = {"fastapi": "fastapi", "uvicorn": "uvicorn", "paho.mqtt.client": "paho-mqtt", "sqlalchemy": "SQLAlchemy",
        "yaml": "PyYAML", "httpx": "httpx", "numpy": "numpy", "pandas": "pandas", "sklearn": "scikit-learn==1.8.0",
        "joblib": "joblib"}


def checar_dependencias() -> None:
    faltam = []
    for mod, pacote in DEPS.items():
        try:
            importlib.import_module(mod)
        except ImportError:
            faltam.append(pacote)
    if faltam:
        sys.exit("Faltam pacotes: " + ", ".join(faltam) + "\nInstale com: pip install -r requirements.txt")


def porta_aberta(host: str, porta: int) -> bool:
    try:
        with socket.create_connection((host, porta), timeout=0.5):
            return True
    except OSError:
        return False


def achar_mosquitto() -> str | None:
    exe = shutil.which("mosquitto")
    if exe:
        return exe
    for c in (r"C:\Program Files\mosquitto\mosquitto.exe", r"C:\Program Files (x86)\mosquitto\mosquitto.exe",
              "/usr/sbin/mosquitto", "/opt/homebrew/sbin/mosquitto", "/usr/local/sbin/mosquitto"):
        if Path(c).exists():
            return c
    return None


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sem-broker", action="store_true", help="não inicia o Mosquitto")
    ap.add_argument("--dispositivo", action="store_true", help="inicia o dispositivo virtual")
    ap.add_argument("--seg-por-hora", default="0.25", help="velocidade do dispositivo virtual")
    ap.add_argument("--demo", action="store_true", help="demo local: clima do CSV e backup do banco antes")
    ap.add_argument("--porta", type=int, default=8000)
    a = ap.parse_args()

    checar_dependencias()
    (ROOT / "data").mkdir(exist_ok=True)
    env = os.environ.copy()
    host, porta_mqtt = env.get("MQTT_HOST", "localhost"), int(env.get("MQTT_PORT", "1883"))
    if a.demo:
        env["NUVIA_CLIMA"] = "arquivo"
        subprocess.run([sys.executable, "-m", "scripts.banco", "backup"], cwd=ROOT, env=env)

    procs: list[subprocess.Popen] = []
    try:
        if not a.sem_broker:
            if porta_aberta(host, porta_mqtt):
                print(f"[nuvia] broker já responde em {host}:{porta_mqtt}; não vou iniciar outro.")
            else:
                exe = achar_mosquitto()
                if not exe:
                    sys.exit("Mosquitto não encontrado. Instale (mosquitto.org/download) ou use --sem-broker com um broker existente.")
                print(f"[nuvia] iniciando Mosquitto: {exe}")
                procs.append(subprocess.Popen([exe, "-p", str(porta_mqtt)], cwd=ROOT))
                for _ in range(20):
                    if porta_aberta("localhost", porta_mqtt):
                        break
                    time.sleep(0.25)
                else:
                    sys.exit("Mosquitto não abriu a porta a tempo.")
        print(f"[nuvia] API em http://localhost:{a.porta}/docs")
        procs.append(subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:criar_app", "--factory",
                                       "--host", "0.0.0.0", "--port", str(a.porta)], cwd=ROOT, env=env))
        if a.dispositivo:
            time.sleep(2)  # dá tempo da API assinar os tópicos
            print("[nuvia] iniciando dispositivo virtual")
            procs.append(subprocess.Popen([sys.executable, "-m", "device.dispositivo_virtual", "--host", host,
                                           "--port", str(porta_mqtt), "--seg-por-hora", a.seg_por_hora], cwd=ROOT, env=env))
        api = procs[-2] if a.dispositivo else procs[-1]
        dispositivo = procs[-1] if a.dispositivo else None
        while api.poll() is None:
            time.sleep(1)
            if dispositivo is not None and dispositivo.poll() is not None:
                print("[nuvia] dispositivo virtual terminou; API continua (Ctrl+C para sair).")
                dispositivo = None
        print("[nuvia] a API parou.")
    except KeyboardInterrupt:
        pass
    finally:
        for p in reversed(procs):
            if p.poll() is None:
                p.terminate()
        for p in procs:
            try:
                p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
        print("[nuvia] encerrado.")


if __name__ == "__main__":
    main()
