import json
from types import SimpleNamespace

from app.config import Settings
from app.mqtt import Mqtt


class ServicoFalso:
    def __init__(self):
        self.leituras, self.status = [], []

    def on_leitura(self, p):
        self.leituras.append(p)

    def on_status(self, p, campo):
        self.status.append((p, campo))


def msg(topico, payload):
    corpo = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
    return SimpleNamespace(topic=topico, payload=corpo)


def test_leitura_chega_ao_servico_com_o_campo_do_topico():
    sv = ServicoFalso()
    Mqtt(Settings(), sv)._on_message(None, None, msg("nuvia/campo07/leitura", {"solo_pct": 18}))
    assert sv.leituras == [{"solo_pct": 18, "campo": "campo07"}]


def test_status_chega_ao_servico():
    sv = ServicoFalso()
    Mqtt(Settings(), sv)._on_message(None, None, msg("nuvia/campo01/status", {"online": True}))
    assert sv.status == [({"online": True}, "campo01")]


def test_mensagem_invalida_nao_derruba():
    sv = ServicoFalso()
    Mqtt(Settings(), sv)._on_message(None, None, msg("nuvia/campo01/leitura", b"isso nao e json"))
    assert sv.leituras == []
