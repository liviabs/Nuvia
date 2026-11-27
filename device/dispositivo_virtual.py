"""Dispositivo virtual (equivalente a um ESP32) — MODO VIRTUAL.

Malha fechada: simula o solo (balanço hídrico da parte A) com o clima do CSV, publica leituras no MQTT e
OBEDECE aos comandos do backend (a umidade sobe quando a bomba liga). Usa o mesmo contrato MQTT/JSON do
firmware do Wokwi e do ESP32 real: para trocar de dispositivo, nada muda no backend.

Exemplos:
  python -m device.dispositivo_virtual                       # 90 dias, 0,5 s por hora simulada
  python -m device.dispositivo_virtual --seg-por-hora 0.05   # mais rápido
  python -m device.dispositivo_virtual --falha-sensor 240:290 --offline 500:540   # cenários difíceis
"""
from __future__ import annotations
import argparse
import json
import sys
import queue
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import paho.mqtt.client as mqtt
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.sensor_ar import degradar_dht11  # noqa: E402


def faixa(txt: str | None):
    if not txt:
        return None
    a, b = txt.split(":")
    return int(a), int(b)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="localhost")
    ap.add_argument("--port", type=int, default=1883)
    ap.add_argument("--user", default="")
    ap.add_argument("--senha", default="")
    ap.add_argument("--prefixo", default="nuvia")
    ap.add_argument("--campo", default="campo01")
    ap.add_argument("--csv", default=str(ROOT / "ia" / "data" / "clima_90_dias.csv"))
    ap.add_argument("--yaml", default=str(ROOT / "ia" / "config" / "config_cultura_solo.yaml"))
    ap.add_argument("--horas", type=int, default=2160)
    ap.add_argument("--inicio-hora", type=int, default=0, help="índice da hora inicial no CSV")
    ap.add_argument("--seg-por-hora", type=float, default=0.5, help="segundos reais por hora simulada")
    ap.add_argument("--sensor-ar", choices=["dht11", "ideal"], default="dht11",
                    help="dht11: aplica erro, passo de 1 e limites do DHT11 do kit; ideal: valores exatos do CSV")
    ap.add_argument("--falha-ar", help="faixa de horas simuladas em que o DHT11 falha (envia null), ex.: 100:130")
    ap.add_argument("--espera-inicial", type=float, default=4.0,
                    help="segundos antes da 1ª leitura, para o backend já ter assinado os tópicos (0 desliga)")
    ap.add_argument("--espera-cmd", type=float, default=None, help="segundos esperando o comando após cada leitura")
    ap.add_argument("--vazao-mm-min", type=float, default=None, help="vazão da bomba virtual (padrão: a do modelo v2)")
    ap.add_argument("--umidade-inicial", type=float, default=None, help="fração de água disponível no início (padrão: YAML)")
    ap.add_argument("--falha-sensor", default=None, help="faixa de horas 'ini:fim' com sensor falhando")
    ap.add_argument("--offline", default=None, help="faixa de horas 'ini:fim' sem conexão (vale a regra local)")
    a = ap.parse_args()

    y = yaml.safe_load(open(a.yaml, encoding="utf-8"))
    cc, pm = y["solo"]["capacidade_campo"]["valor"], y["solo"]["ponto_murcha"]["valor"]
    zr, p = y["cultura"]["profundidade_raiz_m"]["valor"], y["cultura"]["fracao_deplecao_p"]["valor"]
    taw = 1000 * (cc - pm) * zr
    limiar_pct = 100 * (cc - p * taw / (1000 * zr))
    tmax = float(y["simulador"]["tempo_max_bomba_min"])
    intervalo = float(y["simulador"]["intervalo_min_irrigacao_h"])
    vazao = a.vazao_mm_min or float(y["regressao_duracao_v2"]["vazao_bomba_mm_por_min"])
    espera = a.espera_cmd if a.espera_cmd is not None else min(0.4, a.seg_por_hora * 0.6)

    df = pd.read_csv(a.csv, parse_dates=["time"]).iloc[a.inicio_hora:a.inicio_hora + a.horas].reset_index(drop=True)
    t_leitura = f"{a.prefixo}/{a.campo}/leitura"
    t_status = f"{a.prefixo}/{a.campo}/status"
    t_cmd = f"{a.prefixo}/{a.campo}/comando"
    t_emerg = f"{a.prefixo}/{a.campo}/emergencia"
    fila: queue.Queue = queue.Queue()
    estado = {"emergencia": False}

    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"nuvia-virtual-{a.campo}")
    if a.user:
        c.username_pw_set(a.user, a.senha)
    c.will_set(t_status, json.dumps({"v": 1, "online": False}), qos=1, retain=True)

    def on_connect(cl, ud, fl, rc, pr=None):
        cl.subscribe([(t_cmd, 1), (t_emerg, 1)])
        cl.publish(t_status, json.dumps({"v": 1, "online": True, "fw": "virtual-1.0", "modo_local": "normal"}), qos=1, retain=True)

    def on_message(cl, ud, m):
        try:
            d = json.loads(m.payload)
        except Exception:
            return
        if m.topic == t_emerg:
            estado["emergencia"] = bool(d.get("ativa"))
        else:
            fila.put(d)

    c.on_connect, c.on_message = on_connect, on_message
    c.connect(a.host, a.port, keepalive=30)
    c.loop_start()

    def ack(cmd_id, resultado, minutos=0.0, motivo="", ts=None):
        c.publish(t_status, json.dumps({"v": 1, "ts": ts, "online": True, "ack": {
            "cmd_id": cmd_id, "resultado": resultado, "minutos_executados": minutos, "motivo": motivo}}), qos=1)

    frac0 = a.umidade_inicial if a.umidade_inicial is not None else y["simulador"]["umidade_inicial_fracao_agua_disponivel"]
    dep = (1 - frac0) * taw
    ultima_irrig = -10**6
    sf, off, far = faixa(a.falha_sensor), faixa(a.offline), faixa(a.falha_ar)
    rng_ar = np.random.default_rng(0)
    print(f"[virtual] {len(df)} h simuladas, limiar local {limiar_pct:.1f}%, vazão {vazao} mm/min")

    time.sleep(a.espera_inicial)
    for i, row in df.iterrows():
        theta = float(np.clip(cc - dep / (1000 * zr), pm, cc))
        ts = row["time"].strftime("%Y-%m-%dT%H:%M:%S-03:00")
        sensor_falhando = bool(sf and sf[0] <= i < sf[1])
        offline = bool(off and off[0] <= i < off[1])
        irrig_mm = 0.0
        t0 = time.time()
        if offline:
            # firmware sem conexão: regra de limiar local + limites de segurança locais
            if theta * 100 <= limiar_pct and (i - ultima_irrig) >= intervalo and not estado["emergencia"]:
                minutos = min(max(0.0, (cc - theta) * 1000 * zr) / vazao, tmax)
                irrig_mm, ultima_irrig = min(dep, minutos * vazao), i
                print(f"[virtual] h{i} OFFLINE regra local: {minutos:.1f} min")
        else:
            temp_ar, umid_ar = float(row["temp_c"]), float(row["umid_ar_pct"])
            if a.sensor_ar == "dht11":
                temp_ar, umid_ar = degradar_dht11(temp_ar, umid_ar, rng_ar)
            if far and far[0] <= i < far[1]:
                temp_ar = umid_ar = None  # leitura do DHT11 falhou (NaN): firmware envia null
            leitura = {"v": 1, "campo": a.campo, "ts": ts, "origem": "virtual",
                       "solo_pct": None if sensor_falhando else round(theta * 100, 3),
                       "temp_c": temp_ar, "umid_ar_pct": umid_ar,
                       "bomba": False, "sensor_ok": not sensor_falhando}
            c.publish(t_leitura, json.dumps(leitura), qos=1)
            time.sleep(espera)
            while not fila.empty():
                cmd = fila.get()
                exp = cmd.get("expira_em")
                if exp and datetime.fromisoformat(exp) < datetime.now(timezone.utc):
                    ack(cmd["cmd_id"], "expirado", ts=ts)
                elif cmd.get("acao") == "parar" or estado["emergencia"]:
                    ack(cmd["cmd_id"], "executado" if cmd.get("acao") == "parar" else "recusado", 0.0, "emergência", ts)
                elif cmd.get("acao") == "ligar":
                    minutos = min(float(cmd.get("minutos", 0)), tmax)  # limite local do firmware
                    irrig_mm = min(dep, minutos * vazao)
                    ultima_irrig = i
                    ack(cmd["cmd_id"], "executado", minutos, "", ts)
        dep = max(0.0, dep - irrig_mm)
        dep = max(0.0, dep - float(row["chuva_mm"]))
        dep = min(taw, dep + float(row["etc_mm_h"]))
        resto = a.seg_por_hora - (time.time() - t0)
        if resto > 0:
            time.sleep(resto)
    print("[virtual] fim da simulação")
    c.publish(t_status, json.dumps({"v": 1, "online": False}), qos=1, retain=True)
    time.sleep(0.3)
    c.loop_stop()


if __name__ == "__main__":
    main()
