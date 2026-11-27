"""DHT11: degradação realista no dispositivo virtual e tolerância a falhas de leitura no backend."""
import numpy as np
import pytest
from sqlalchemy import select

from app.db import Decisao, Leitura
from app.sensor_ar import ERRO_T, ERRO_UR, degradar_dht11, plausivel_ar
from tests.test_servico import fabrica, leitura


def test_dht11_tem_passo_inteiro_erro_limitado_e_faixa():
    rng = np.random.default_rng(0)
    for _ in range(500):
        t, u = degradar_dht11(31.4, 52.0, rng)
        assert t == int(t) and u == int(u)
        assert abs(t - 31.4) <= ERRO_T + 0.5 and abs(u - 52.0) <= ERRO_UR + 0.5
    t, u = degradar_dht11(70.0, 5.0, rng)         # fora da faixa do sensor: satura
    assert t == 50.0 and u == 20.0


def test_dht11_viesado_e_deterministico():
    assert degradar_dht11(30.0, 60.0, None, vies=True) == (32.0, 55.0)


@pytest.mark.parametrize("t,u,ok", [(25, 50, True), (None, 50, False), (25, None, False), (85, 50, False),
                                    (25, 120, False), (-30, 50, False), (0, 0, True)])
def test_plausivel_ar(t, u, ok):
    assert plausivel_ar(t, u) is ok


def _features_da_ultima(sv):
    with sv.Session() as db:
        lt = db.scalars(select(Leitura).order_by(Leitura.id.desc())).first()
        return sv.montar_features(db, lt, None)


def test_dht11_nulo_reaproveita_ultima_leitura_valida(tmp_path):
    s, sv, pub = fabrica(tmp_path)
    sv.on_status({"online": True}, "campo01")
    sv.on_leitura(leitura(9, solo=25.0, temp_c=27.0, umid_ar_pct=55.0))
    sv.on_leitura(leitura(10, solo=25.0, temp_c=None, umid_ar_pct=None))   # DHT11 falhou
    f = _features_da_ultima(sv)
    assert (f["temp_c"], f["umid_ar_pct"], f["ar_idade_h"]) == (27.0, 55.0, 1.0)


def test_leitura_absurda_do_ar_tambem_e_substituida(tmp_path):
    s, sv, pub = fabrica(tmp_path)
    sv.on_status({"online": True}, "campo01")
    sv.on_leitura(leitura(9, solo=25.0, temp_c=27.0, umid_ar_pct=55.0))
    sv.on_leitura(leitura(10, solo=25.0, temp_c=255.0, umid_ar_pct=255.0))
    assert _features_da_ultima(sv)["temp_c"] == 27.0


def test_ar_muito_antigo_nao_e_reaproveitado_e_cai_no_limiar(tmp_path):
    s, sv, pub = fabrica(tmp_path)
    sv.on_status({"online": True}, "campo01")
    sv.on_leitura(leitura(2, solo=25.0, temp_c=27.0, umid_ar_pct=55.0))     # 5 h antes (limite: 3 h)
    sv.on_leitura(leitura(7, solo=15.0, temp_c=None, umid_ar_pct=None))
    f = _features_da_ultima(sv)
    assert f["temp_c"] is None and f["ar_idade_h"] is None
    with sv.Session() as db:
        d = db.scalars(select(Decisao).order_by(Decisao.id.desc())).first()
        assert d.origem == "limiar" and "temp_c" in d.motivo


def test_com_ar_reaproveitado_o_modelo_continua_decidindo(tmp_path):
    s, sv, pub = fabrica(tmp_path)
    sv.on_status({"online": True}, "campo01")
    sv.on_leitura(leitura(8, solo=25.0, temp_c=27.0, umid_ar_pct=55.0))
    sv.on_leitura(leitura(9, solo=15.0, temp_c=None, umid_ar_pct=None))
    with sv.Session() as db:
        d = db.scalars(select(Decisao).order_by(Decisao.id.desc())).first()
        assert d.origem.startswith("modelo")
    assert len(pub) == 1 and pub[0][1]["acao"] == "ligar"
