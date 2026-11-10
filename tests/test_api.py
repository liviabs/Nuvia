from fastapi.testclient import TestClient

from app.config import Settings
from app.db import criar_sessionmaker
from app.main import criar_app
from app.servico import Servico
from tests.test_servico import ClimaFake, leitura


def cliente(tmp_path):
    s = Settings(db_url=f"sqlite:///{tmp_path/'api.db'}")
    pub = []
    Session = criar_sessionmaker(s.db_url)
    sv = Servico(s, Session, ClimaFake(), lambda t, p, q, r: pub.append(p),
                 predict_fn=lambda f: {"irrigar": True, "prob": 0.9, "minutos": 12.0})
    app = criar_app(s, sv, usar_mqtt=False)
    return TestClient(app), sv, pub


def test_endpoints_do_painel(tmp_path):
    c, sv, pub = cliente(tmp_path)
    sv.on_status({"online": True}, "campo01")
    sv.on_leitura(leitura(10))
    assert c.get("/api/saude").json()["ok"]
    est = c.get("/api/campos/campo01/estado").json()
    assert est["online"] and est["ultima_decisao"]["motivo"].startswith("Irrigar")
    assert len(c.get("/api/campos/campo01/leituras").json()) == 1
    assert len(c.get("/api/campos/campo01/irrigacoes").json()) == 1
    assert c.get("/api/config").json()["tempo_max_bomba_min"] == 30
    csv = c.get("/api/export/decisoes.csv").text
    assert "motivo" in csv.splitlines()[0] and "Irrigar" in csv


def test_controles_manuais(tmp_path):
    c, sv, pub = cliente(tmp_path)
    sv.on_status({"online": True}, "campo01")
    sv.on_leitura(leitura(10, solo=25.0))
    assert c.post("/api/campos/campo01/modo", json={"modo": "manual"}).json()["modo"] == "manual"
    r = c.post("/api/campos/campo01/manual/irrigar", json={"minutos": 500}).status_code
    assert r == 422  # > 120 recusado na validação
    assert c.post("/api/campos/campo01/manual/irrigar", json={"minutos": 100}).json()["minutos"] == 30
    assert c.post("/api/campos/campo01/emergencia", json={"ativa": True}).json()["emergencia"]
    assert c.get("/api/campos/campo01/estado").json()["emergencia"]
