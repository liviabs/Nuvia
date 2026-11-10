"""ClimaAPI: Open-Meteo -> MET Norway -> cache (com idade) -> indisponível. Sem rede: o cliente HTTP é falso."""
import json
import time
from datetime import datetime, timedelta

import pytest

from app.clima import MET_NO, OPEN_METEO, ClimaAPI
from app.config import Settings

TS = datetime(2026, 3, 1, 10, 0)


class Resp:
    def __init__(self, dados, erro=False):
        self.dados, self.erro = dados, erro

    def raise_for_status(self):
        if self.erro:
            raise RuntimeError("HTTP 503")

    def json(self):
        return self.dados


class HttpFalso:
    """Registra chamadas; `falhar` = conjunto de URLs que dão erro."""
    def __init__(self, open_meteo=None, met=None, falhar=()):
        self.open_meteo, self.met, self.falhar, self.chamadas = open_meteo, met, set(falhar), []

    def get(self, url, params=None, headers=None, timeout=None):
        self.chamadas.append((url, params, headers))
        if url in self.falhar:
            raise RuntimeError("sem rede")
        return Resp(self.open_meteo if url == OPEN_METEO else self.met)


def _horas():
    ini = datetime(2026, 2, 27, 0, 0)
    return [ini + timedelta(hours=i) for i in range(96)]


def resposta_open_meteo():
    h = _horas()
    chuva = {datetime(2026, 3, 1, 2): 0.6, datetime(2026, 3, 1, 10): 0.4,
             datetime(2026, 3, 1, 11): 1.5, datetime(2026, 3, 1, 13): 1.0}
    return {"hourly": {"time": [x.strftime("%Y-%m-%dT%H:%M") for x in h],
                       "precipitation": [chuva.get(x, 0.0) for x in h],
                       "shortwave_radiation": [650.0 if x == TS else 0.0 for x in h]}}


def resposta_met():
    # horários em UTC: 13:00Z = 10:00 em São Paulo (UTC-3)
    ts = []
    for i in range(0, 30):
        t = datetime(2026, 3, 1, 13, 0) + timedelta(hours=i)
        p = 1.5 if i == 1 else 0.0  # 11:00 local
        ts.append({"time": t.strftime("%Y-%m-%dT%H:%M:%SZ"), "data": {"next_1_hours": {"details": {"precipitation_amount": p}}}})
    ts.append({"time": "2026-03-04T00:00:00Z", "data": {}})  # sem next_1_hours: deve ser ignorado
    return {"properties": {"timeseries": ts}}


def fabrica(tmp_path, http, **kw):
    s = Settings(db_url=f"sqlite:///{tmp_path/'x.db'}", cache_previsao=str(tmp_path / "cache.json"), **kw)
    return ClimaAPI(s, http=http), s


def test_open_meteo_calcula_atributos(tmp_path):
    api, _ = fabrica(tmp_path, HttpFalso(open_meteo=resposta_open_meteo()))
    c = api.obter(TS)
    assert c["fonte"] == "open-meteo"
    assert c["chuva_mm"] == pytest.approx(0.4)
    assert c["chuva_acum_24h_mm"] == pytest.approx(1.0)       # 02:00 (0,6) + 10:00 (0,4)
    assert c["previsao_chuva_6h_mm"] == pytest.approx(2.5)    # 11:00..16:00
    assert c["previsao_chuva_6h_sim"] == 1                    # >= 2,0 mm (chuva relevante)
    assert c["radiacao_w_m2"] == 650.0


def test_usa_cache_dentro_do_ttl(tmp_path):
    http = HttpFalso(open_meteo=resposta_open_meteo())
    api, _ = fabrica(tmp_path, http)
    api.obter(TS)
    api.obter(TS + timedelta(hours=1))
    assert len(http.chamadas) == 1  # a 2ª consulta veio do cache


def test_open_meteo_cai_e_met_norway_assume(tmp_path):
    http = HttpFalso(met=resposta_met(), falhar=[OPEN_METEO])
    api, s = fabrica(tmp_path, http, user_agent="nuvia-teste (contato: a@b.c)")
    c = api.obter(TS)
    assert c["fonte"] == "met.no"
    assert c["previsao_chuva_6h_mm"] == pytest.approx(1.5)
    assert c["radiacao_w_m2"] is None   # MET não traz radiação: o decisor cai na regra de limiar
    met = [x for x in http.chamadas if x[0] == MET_NO][0]
    assert met[2]["User-Agent"] == "nuvia-teste (contato: a@b.c)"  # exigência dos termos da MET


def test_user_agent_padrao_e_placeholder():
    """Alerta: o padrão tem 'preencher@email'. Trocar via NUVIA_USER_AGENT antes de usar a MET de verdade."""
    assert "preencher@email" in Settings(modo="virtual").user_agent


def test_sem_rede_usa_ultimo_cache_com_idade_valida(tmp_path):
    api, s = fabrica(tmp_path, HttpFalso(open_meteo=resposta_open_meteo()))
    api.obter(TS)
    api.http = HttpFalso(falhar=[OPEN_METEO, MET_NO])
    cache = json.loads(open(s.cache_previsao).read())
    cache["baixado_em"] = time.time() - 2 * 3600       # 2 h: vencido no TTL (60 min), válido (< 6 h)
    open(s.cache_previsao, "w").write(json.dumps(cache))
    c = api.obter(TS)
    assert c["previsao_chuva_6h_mm"] == pytest.approx(2.5)
    assert 1.9 < c["idade_h"] < 2.1


def test_cache_velho_demais_marca_previsao_indisponivel(tmp_path):
    api, s = fabrica(tmp_path, HttpFalso(open_meteo=resposta_open_meteo()))
    api.obter(TS)
    api.http = HttpFalso(falhar=[OPEN_METEO, MET_NO])
    cache = json.loads(open(s.cache_previsao).read())
    cache["baixado_em"] = time.time() - 7 * 3600       # > 6 h
    open(s.cache_previsao, "w").write(json.dumps(cache))
    c = api.obter(TS)
    assert c["previsao_chuva_6h_mm"] is None and c["previsao_chuva_6h_sim"] is None
    assert c["chuva_mm"] == pytest.approx(0.4)          # o resto continua disponível (modelo reserva)


def test_sem_rede_e_sem_cache_devolve_none(tmp_path):
    api, _ = fabrica(tmp_path, HttpFalso(falhar=[OPEN_METEO, MET_NO]))
    assert api.obter(TS) is None


def test_hora_fora_da_serie_devolve_none(tmp_path):
    api, _ = fabrica(tmp_path, HttpFalso(open_meteo=resposta_open_meteo()))
    assert api.obter(datetime(2026, 6, 1, 10, 0)) is None


def test_cache_corrompido_e_ignorado(tmp_path):
    http = HttpFalso(open_meteo=resposta_open_meteo())
    api, s = fabrica(tmp_path, http)
    open(s.cache_previsao, "w").write("{lixo")
    assert api.obter(TS)["fonte"] == "open-meteo"
