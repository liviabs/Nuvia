from datetime import datetime, timedelta

import pytest
from sqlalchemy import select

from app.config import Settings
from app.db import Comando, Decisao, Evento, criar_sessionmaker
from app.servico import Servico


class ClimaFake:
    def __init__(self, **kw):
        self.d = {"radiacao_w_m2": 800.0, "chuva_mm": 0.0, "chuva_acum_24h_mm": 0.0,
                  "previsao_chuva_6h_mm": 0.0, "previsao_chuva_6h_sim": 0, "idade_h": 0.0, "fonte": "fake"}
        self.d.update(kw)

    def obter(self, ts):
        return self.d


def fabrica(tmp_path, clima=None, predict=None):
    s = Settings(db_url=f"sqlite:///{tmp_path/'t.db'}", modo="virtual")
    pub = []
    sv = Servico(s, criar_sessionmaker(s.db_url), clima or ClimaFake(), lambda t, p, q, r: pub.append((t, p, q, r)),
                 predict_fn=predict or (lambda f: {"irrigar": True, "prob": 0.9, "minutos": 18.0}))
    return s, sv, pub


def leitura(h, solo=17.0, dia=1, **kw):
    t = datetime(2026, 3, dia, h, 0)
    p = {"campo": "campo01", "ts": t.isoformat(), "solo_pct": solo, "temp_c": 30, "umid_ar_pct": 40, "sensor_ok": True, "origem": "virtual"}
    p.update(kw)
    return p


def test_irriga_com_motivo_e_publica_comando(tmp_path):
    s, sv, pub = fabrica(tmp_path)
    sv.on_status({"online": True}, "campo01")
    sv.on_leitura(leitura(10))
    assert len(pub) == 1 and pub[0][0] == "nuvia/campo01/comando"
    assert pub[0][1]["acao"] == "ligar" and pub[0][1]["minutos"] == 18.0
    with sv.Session() as db:
        d = db.scalars(select(Decisao)).one()
        assert d.executada and "Irrigar" in d.motivo and "umidade" in d.motivo


def test_modelo_pede_mais_que_o_maximo_e_e_limitado(tmp_path):
    s, sv, pub = fabrica(tmp_path, predict=lambda f: {"irrigar": True, "prob": 0.9, "minutos": 999.0})
    sv.on_status({"online": True}, "campo01")
    sv.on_leitura(leitura(10))
    assert pub[0][1]["minutos"] <= s.tempo_max_bomba_min


def test_intervalo_minimo_entre_irrigacoes(tmp_path):
    s, sv, pub = fabrica(tmp_path)
    sv.on_status({"online": True}, "campo01")
    sv.on_leitura(leitura(10))
    sv.on_leitura(leitura(13))           # 3 h depois (< 6 h)
    assert len(pub) == 1
    sv.on_leitura(leitura(17))           # 7 h depois
    assert len(pub) == 2


def test_uma_decisao_por_hora(tmp_path):
    s, sv, pub = fabrica(tmp_path)
    sv.on_status({"online": True}, "campo01")
    sv.on_leitura(leitura(10))
    sv.on_leitura(dict(leitura(10), ts=datetime(2026, 3, 1, 10, 30).isoformat()))
    with sv.Session() as db:
        assert len(db.scalars(select(Decisao)).all()) == 1


def test_modo_manual_nao_executa_ia(tmp_path):
    s, sv, pub = fabrica(tmp_path)
    sv.on_status({"online": True}, "campo01")
    sv.set_modo("campo01", "manual")
    sv.on_leitura(leitura(10))
    assert pub == []
    with sv.Session() as db:
        assert db.scalars(select(Decisao)).one().bloqueio == "modo_manual"


def test_emergencia_bloqueia_e_publica_parada(tmp_path):
    s, sv, pub = fabrica(tmp_path)
    sv.on_status({"online": True}, "campo01")
    sv.on_leitura(leitura(10, solo=25.0))      # sem irrigar (modelo diz sim, mas vamos testar a emergência depois)
    pub.clear()
    sv.set_emergencia("campo01", True)
    assert any(p[1].get("acao") == "parar" for p in pub)
    assert any(p[0].endswith("/emergencia") and p[3] is True for p in pub)
    pub.clear()
    sv.on_leitura(leitura(20, solo=17.0))
    assert all(p[1].get("acao") != "ligar" for p in pub)
    assert sv.irrigar_manual("campo01", 10)["bloqueio"] == "emergencia_ativa"


def test_sensor_invalido_nao_irriga_e_registra_evento(tmp_path):
    s, sv, pub = fabrica(tmp_path)
    sv.on_status({"online": True}, "campo01")
    sv.on_leitura(leitura(10, solo=None, sensor_ok=False))
    assert pub == []
    with sv.Session() as db:
        assert db.scalars(select(Evento).where(Evento.tipo == "sensor_invalido")).first()


def test_sem_clima_cai_na_regra_de_limiar(tmp_path):
    class SemClima:
        def obter(self, ts):
            return None
    s, sv, pub = fabrica(tmp_path, clima=SemClima())
    sv.on_status({"online": True}, "campo01")
    sv.on_leitura(leitura(10, solo=15.0))
    with sv.Session() as db:
        d = db.scalars(select(Decisao)).one()
        assert d.origem == "limiar" and d.executada


def test_erro_no_modelo_cai_na_regra_de_limiar(tmp_path):
    def quebra(f):
        raise RuntimeError("x")
    s, sv, pub = fabrica(tmp_path, predict=quebra)
    sv.on_status({"online": True}, "campo01")
    sv.on_leitura(leitura(10, solo=15.0))
    with sv.Session() as db:
        assert db.scalars(select(Decisao)).one().origem == "limiar"


def test_sem_previsao_usa_modelo_reserva(tmp_path):
    s, sv, pub = fabrica(tmp_path, clima=ClimaFake(previsao_chuva_6h_mm=None, previsao_chuva_6h_sim=None))
    sv.on_status({"online": True}, "campo01")
    sv.on_leitura(leitura(10))
    with sv.Session() as db:
        assert db.scalars(select(Decisao)).one().origem == "modelo_reserva"


def test_dispositivo_offline_nao_recebe_comando(tmp_path):
    s, sv, pub = fabrica(tmp_path)
    sv.on_status({"online": False}, "campo01")
    # a leitura chegando marca online de novo; simulamos watchdog expirando
    sv.on_leitura(leitura(8, solo=25.0))
    sv.s.leitura_timeout_s = -1
    sv.watchdog("campo01")
    with sv.Session() as db:
        assert db.scalars(select(Evento).where(Evento.tipo == "dispositivo_offline")).first()


def test_ack_recusado_libera_bomba_e_registra(tmp_path):
    s, sv, pub = fabrica(tmp_path)
    sv.on_status({"online": True}, "campo01")
    sv.on_leitura(leitura(10))
    cmd_id = pub[0][1]["cmd_id"]
    sv.on_status({"ack": {"cmd_id": cmd_id, "resultado": "recusado", "motivo": "x"}}, "campo01")
    with sv.Session() as db:
        assert db.scalars(select(Comando)).one().estado == "recusado"


def test_veto_solo_umido(tmp_path):
    s, sv, pub = fabrica(tmp_path)
    sv.on_status({"online": True}, "campo01")
    sv.on_leitura(leitura(10, solo=22.8))
    assert pub == []


def test_fator_de_vazao_ajusta_minutos(tmp_path):
    s = Settings(db_url=f"sqlite:///{tmp_path/'t.db'}", modo="hardware", vazao_real_mm_min="0.75")  # metade da do modelo (1.5)
    pub = []
    sv = Servico(s, criar_sessionmaker(s.db_url), ClimaFake(), lambda t, p, q, r: pub.append(p),
                 predict_fn=lambda f: {"irrigar": True, "prob": 0.9, "minutos": 10.0})
    sv.on_status({"online": True}, "campo01")
    sv.on_leitura(leitura(10))
    assert pub[0]["minutos"] == 20.0


def test_leitura_ruim_nao_consome_a_hora(tmp_path):
    """Sensor falhando às 10:00 não impede a leitura boa das 10:10 de decidir."""
    s, sv, pub = fabrica(tmp_path)
    sv.on_status({"online": True}, "campo01")
    ruim = leitura(10, solo=None, sensor_ok=False)
    sv.on_leitura(ruim)
    ruim2 = dict(ruim, ts=datetime(2026, 3, 1, 10, 5).isoformat())
    sv.on_leitura(ruim2)  # segunda leitura ruim na mesma hora: sem decisão duplicada
    boa = dict(leitura(10, solo=17.0), ts=datetime(2026, 3, 1, 10, 10).isoformat())
    sv.on_leitura(boa)
    assert len(pub) == 1 and pub[0][1]["acao"] == "ligar"
    with sv.Session() as db:
        inval = db.scalars(select(Decisao).where(Decisao.bloqueio == "sensor_invalido")).all()
        assert len(inval) == 1
        assert db.scalars(select(Decisao).where(Decisao.executada == True)).one()  # noqa: E712


def test_manual_com_dispositivo_offline_nao_envia(tmp_path):
    s, sv, pub = fabrica(tmp_path)
    sv.on_status({"online": True}, "campo01")
    sv.on_leitura(leitura(8, solo=25.0))
    sv.on_status({"online": False}, "campo01")  # LWT
    r = sv.irrigar_manual("campo01", 10)
    assert r == {"enviado": False, "bloqueio": "dispositivo_offline"}
    assert pub == []
    sv.on_status({"online": True}, "campo01")
    assert sv.irrigar_manual("campo01", 10)["enviado"] is True


def test_cria_pasta_do_banco_se_nao_existir(tmp_path):
    destino = tmp_path / "nao" / "existe" / "nuvia.db"
    criar_sessionmaker(f"sqlite:///{destino}")
    assert destino.exists()


def test_relogio_que_volta_nao_deixa_o_backend_mudo(tmp_path):
    """Dispositivo virtual reiniciado com banco antigo: leituras de uma data anterior à última decisão."""
    s, sv, pub = fabrica(tmp_path)
    sv.on_status({"online": True}, "campo01")
    sv.on_leitura(dict(leitura(10, solo=25.0), ts=datetime(2026, 3, 5, 10, 0).isoformat()))  # decide (não irriga)
    assert pub == []
    sv.on_leitura(leitura(10, solo=17.0))  # 1/mar: 4 dias antes
    assert len(pub) == 1 and pub[0][1]["acao"] == "ligar"
    with sv.Session() as db:
        ev = db.scalars(select(Evento).where(Evento.tipo == "relogio_voltou")).all()
        assert len(ev) == 1


def test_pequeno_atraso_nao_e_relogio_voltando(tmp_path):
    s, sv, pub = fabrica(tmp_path)
    sv.on_status({"online": True}, "campo01")
    sv.on_leitura(dict(leitura(10, solo=25.0), ts=datetime(2026, 3, 1, 10, 30).isoformat()))
    sv.on_leitura(dict(leitura(10, solo=25.0), ts=datetime(2026, 3, 1, 10, 5).isoformat()))  # fora de ordem, <2 h
    with sv.Session() as db:
        assert db.scalars(select(Evento).where(Evento.tipo == "relogio_voltou")).first() is None
