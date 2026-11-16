"""Quanto o DHT11 (menos preciso que o DHT22) muda as decisões do modelo? Simula os 90 dias em malha fechada.

  python -m scripts.avaliar_dht11 --cenario ideal            # temp/umidade do ar exatas (como no treino)
  python -m scripts.avaliar_dht11 --cenario dht11 --seed 1   # DHT11: erro uniforme ±2 °C e ±5 %UR, passo de 1, faixa 0–50 °C / 20–90 %UR
  python -m scripts.avaliar_dht11 --cenario dht11-viesado    # DHT11 com viés fixo de +2 °C e -5 %UR (pior caso dentro da especificação)

Só o sensor do AR é degradado: o solo, o clima (radiação/chuva) e a previsão continuam iguais. Imprime uma linha JSON.
"""
from __future__ import annotations
import argparse
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.sensor_ar import degradar_dht11  # noqa: E402


def simular(cenario: str, seed: int, dias: int) -> dict:
    import numpy as np
    import pandas as pd
    from app.clima import ClimaArquivo
    from app.config import Settings
    from app.db import Comando, criar_sessionmaker
    from app.servico import Servico
    from sqlalchemy import select

    tmp = tempfile.mkdtemp()
    s = Settings(db_url=f"sqlite:///{tmp}/a.db")
    Session = criar_sessionmaker(s.db_url)
    cmds: list[dict] = []

    def publicar(topico, payload, qos, retain):
        if topico.endswith("/comando") and payload.get("acao") == "ligar":
            cmds.append(payload)

    sv = Servico(s, Session, ClimaArquivo(s), publicar)  # modelo v2 real
    rng = np.random.default_rng(seed)
    df = pd.read_csv(s.clima_csv, parse_dates=["time"]).iloc[: dias * 24].reset_index(drop=True)
    taw = 1000 * (s.cc - s.pm) * s.zr
    dep = 0.5 * taw
    sv.on_status({"online": True, "modo_local": "normal"}, s.campo)
    horas_abaixo, solo_min, estresse = 0, 100.0, 0
    for _, row in df.iterrows():
        theta = float(np.clip(s.cc - dep / (1000 * s.zr), s.pm, s.cc))
        pct = theta * 100
        horas_abaixo += pct < s.limiar_solo_pct
        solo_min = min(solo_min, pct)
        t, u = float(row["temp_c"]), float(row["umid_ar_pct"])
        if cenario != "ideal":
            t, u = degradar_dht11(t, u, rng, vies=(cenario == "dht11-viesado"))
        ts = row["time"].strftime("%Y-%m-%dT%H:%M:%S-03:00")
        cmds.clear()
        sv.on_leitura({"v": 1, "campo": s.campo, "ts": ts, "origem": "virtual", "solo_pct": round(pct, 3),
                       "temp_c": t, "umid_ar_pct": u, "bomba": False, "sensor_ok": True})
        irrig = 0.0
        for c in cmds:
            irrig += min(dep, c["minutos"] * s.vazao_modelo_mm_min)
            sv.on_status({"v": 1, "ts": ts, "online": True, "ack": {"cmd_id": c["cmd_id"], "resultado": "executado",
                                                                    "minutos_executados": c["minutos"], "motivo": ""}}, s.campo)
        dep = min(taw, max(0.0, dep - irrig - float(row["chuva_mm"])) + float(row["etc_mm_h"]))
    with Session() as db:
        cs = db.scalars(select(Comando).where(Comando.acao == "ligar")).all()
    return {"cenario": cenario, "seed": seed, "dias": dias, "irrigacoes": len(cs),
            "minutos_bomba": round(sum(c.minutos for c in cs), 1), "horas_abaixo_do_gatilho": int(horas_abaixo),
            "umidade_minima_pct": round(solo_min, 2)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cenario", choices=["ideal", "dht11", "dht11-viesado"], default="ideal")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--dias", type=int, default=90)
    a = ap.parse_args()
    print(json.dumps(simular(a.cenario, a.seed, a.dias)))
