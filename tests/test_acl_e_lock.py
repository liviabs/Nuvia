import threading
from datetime import datetime

import pytest

from scripts.gerar_acl import gerar_acl
from tests.test_servico import fabrica, leitura


def test_acl_usa_o_prefixo_escolhido():
    t = gerar_acl("nuvia-ufv-x7k2")
    assert "topic write nuvia-ufv-x7k2/+/comando" in t and "topic read nuvia-ufv-x7k2/+/leitura" in t
    assert "topic read nuvia/+" not in t  # nada sobrou do prefixo padrão


def test_acl_separa_permissoes_do_backend_e_do_esp32():
    linhas = gerar_acl("p").split("user esp32")
    backend, esp = linhas[0], linhas[1]
    assert "write p/+/comando" in backend and "write p/+/comando" not in esp
    assert "write p/+/leitura" in esp and "write p/+/leitura" not in backend


@pytest.mark.parametrize("ruim", ["", "a/b", "a#", "a+", "com espaço", "#", "/", "-x"])
def test_acl_recusa_prefixo_perigoso(ruim):
    with pytest.raises(ValueError):
        gerar_acl(ruim)


def test_emergencia_nao_espera_a_consulta_de_clima(tmp_path):
    """Clima lento (rede) não pode segurar o lock: a emergência tem que passar na hora."""
    entrou, liberar = threading.Event(), threading.Event()

    class ClimaLento:
        def obter(self, ts):
            entrou.set()
            liberar.wait(5)
            return {"radiacao_w_m2": 800.0, "chuva_mm": 0.0, "chuva_acum_24h_mm": 0.0,
                    "previsao_chuva_6h_mm": 0.0, "previsao_chuva_6h_sim": 0}

    s, sv, pub = fabrica(tmp_path, clima=ClimaLento())
    sv.on_status({"online": True}, "campo01")
    th = threading.Thread(target=sv.on_leitura, args=(leitura(10),))
    th.start()
    assert entrou.wait(2)                       # a leitura está esperando o clima
    em = threading.Thread(target=sv.set_emergencia, args=("campo01", True))
    em.start()
    em.join(2)
    assert not em.is_alive(), "emergência ficou presa esperando o clima (lock segurado durante a rede)"
    liberar.set()
    th.join(5)
    # com a emergência ativa, a decisão que estava em curso não pode ligar a bomba
    ligar = [p for _, p, _, _ in pub if p.get("acao") == "ligar"]
    assert ligar == []


def test_erro_do_clima_continua_virando_evento_e_limiar(tmp_path):
    class ClimaQuebrado:
        def obter(self, ts):
            raise TimeoutError("rede")

    s, sv, pub = fabrica(tmp_path, clima=ClimaQuebrado())
    sv.on_status({"online": True}, "campo01")
    sv.on_leitura(leitura(10, solo=15.0))
    from sqlalchemy import select
    from app.db import Evento
    with sv.Session() as db:
        assert db.scalars(select(Evento).where(Evento.tipo == "clima_erro")).first()
