"""Integração com o modelo REAL da parte A, em malha fechada e sem broker (solo simulado dentro do teste)."""
import warnings
from datetime import timedelta

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import select

from app.clima import ClimaArquivo
from app.config import Settings
from app.db import Comando, Decisao, criar_sessionmaker
from app.servico import Servico


def simular(tmp_path, horas, usar_modelo=True):
    warnings.filterwarnings("ignore")
    s = Settings(db_url=f"sqlite:///{tmp_path/'m.db'}", modo="virtual")
    pub = []
    kwargs = {} if usar_modelo else {"predict_fn": lambda f: (_ for _ in ()).throw(RuntimeError("sem modelo"))}
    sv = Servico(s, criar_sessionmaker(s.db_url), ClimaArquivo(s), lambda t, p, q, r: pub.append(p), **kwargs)
    sv.on_status({"online": True}, "campo01")
    df = pd.read_csv(s.clima_csv, parse_dates=["time"]).iloc[:horas]
    taw = s.taw_mm
    dep = 0.2 * taw
    for _, r in df.iterrows():
        theta = float(np.clip(s.cc - dep / (1000 * s.zr), s.pm, s.cc))
        pub.clear()
        sv.on_leitura({"campo": "campo01", "ts": r["time"].isoformat(), "solo_pct": theta * 100, "temp_c": r["temp_c"],
                       "umid_ar_pct": r["umid_ar_pct"], "sensor_ok": True, "origem": "virtual"})
        irrig = 0.0
        for c in pub:
            if c.get("acao") == "ligar":
                irrig = min(dep, c["minutos"] * s.vazao_modelo_mm_min)
        dep = max(0.0, dep - irrig)
        dep = min(taw, max(0.0, dep - r["chuva_mm"]) + r["etc_mm_h"])
    return s, sv, df


def test_modelo_real_nunca_passa_do_maximo_e_respeita_intervalo(tmp_path):
    s, sv, df = simular(tmp_path, 24 * 60)
    with sv.Session() as db:
        cmds = db.scalars(select(Comando).where(Comando.acao == "ligar").order_by(Comando.ts)).all()
        decs = db.scalars(select(Decisao)).all()
    assert len(decs) == 24 * 60
    assert all(c.minutos <= s.tempo_max_bomba_min for c in cmds)
    assert all((b.ts - a.ts) >= timedelta(hours=s.intervalo_min_h) for a, b in zip(cmds, cmds[1:]))
    assert all(d.motivo for d in decs)
    print("irrigações em 60 dias:", len(cmds), "origens:", {d.origem for d in decs})


def test_fallback_limiar_mantem_planta_sem_estresse(tmp_path):
    s, sv, df = simular(tmp_path, 24 * 60, usar_modelo=False)
    with sv.Session() as db:
        assert {d.origem for d in db.scalars(select(Decisao))} == {"limiar"}
        assert len(db.scalars(select(Comando).where(Comando.acao == "ligar")).all()) >= 1


def test_features_reproduzem_as_colunas_do_treino(tmp_path):
    """Compara as features montadas pelo backend com as colunas do CSV da parte A (mesma hora)."""
    s, sv, df = simular(tmp_path, 24 * 20)
    ref = pd.read_csv(s.clima_csv, parse_dates=["time"]).set_index("time")
    with sv.Session() as db:
        decs = db.scalars(select(Decisao).order_by(Decisao.ts).offset(48).limit(200)).all()
    for d in decs:
        f, linha = d.features, ref.loc[pd.Timestamp(d.ts)]
        for k in ("hora", "dia_ano", "chuva_mm", "chuva_acum_24h_mm", "radiacao_w_m2", "previsao_chuva_6h_leve_mm"):
            assert f[k] == pytest.approx(linha[k], abs=1e-6), k
