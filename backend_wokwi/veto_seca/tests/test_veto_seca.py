"""Testes do veto de seca (copiar para tests/ do Nuvia-main)."""
from app import decisao
from app.config import Settings

F = {"solo_pct_antes": 11.3, "temp_c": 28, "umid_ar_pct": 55, "radiacao_w_m2": 700, "chuva_mm": 0, "chuva_acum_24h_mm": 0,
     "solo_pct_lag_1h": 11.3, "solo_pct_lag_3h": 11.3, "solo_pct_lag_6h": 11.3, "hora": 11, "dia_ano": 328,
     "horas_desde_ultima_irrigacao": 1_000_000, "previsao_chuva_6h_leve_mm": 2.5, "previsao_chuva_6h_leve_sim": 1}


def modelo_espera(_f):  # modelo que sempre manda esperar
    return {"irrigar": False, "prob": 0.3, "minutos": 0.0}


def settings(veto):
    s = Settings()
    s.veto_seca_pct = veto
    return s


def test_veto_desligado_por_padrao_nao_muda_nada():
    r = decisao.decidir(F, settings(0.0), predict_fn=modelo_espera)
    assert not r.irrigar and r.origem == "modelo_v2"


def test_veto_irriga_mesmo_com_modelo_e_previsao_de_chuva():
    r = decisao.decidir(F, settings(14.0), predict_fn=modelo_espera)
    assert r.irrigar and r.minutos > 0 and r.origem == "limiar" and "VETO DE SECA" in r.motivo


def test_veto_nao_age_acima_do_limite():
    r = decisao.decidir(dict(F, solo_pct_antes=16.0), settings(14.0), predict_fn=modelo_espera)
    assert not r.irrigar


def test_veto_respeita_o_tempo_maximo_da_bomba():
    s = settings(14.0)
    r = decisao.decidir(F, s, predict_fn=modelo_espera)
    assert r.minutos <= s.tempo_max_bomba_min


def test_veto_nao_atrapalha_quando_o_modelo_ja_manda_irrigar():
    r = decisao.decidir(F, settings(14.0), predict_fn=lambda f: {"irrigar": True, "prob": 0.9, "minutos": 12.0})
    assert r.irrigar and r.origem == "modelo_v2" and r.minutos == 12.0
