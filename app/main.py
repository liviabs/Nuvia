"""API FastAPI (endpoints do painel da Anne) + ciclo de vida do MQTT/watchdog.

Subir:  uvicorn app.main:app --host 0.0.0.0 --port 8000
"""
from __future__ import annotations
import csv
import hmac
import io
import threading
import time
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select

from .clima import criar_clima
from .config import Settings, get_settings
from .db import Comando, Decisao, EstadoCampo, Evento, Leitura, criar_sessionmaker
from .mqtt import Mqtt
from .servico import Servico


def _row(o, cols):
    return {c: (getattr(o, c).isoformat() if hasattr(getattr(o, c), "isoformat") else getattr(o, c)) for c in cols}


COLS = {
    Leitura: ["id", "campo", "ts", "solo_pct", "solo_raw", "temp_c", "umid_ar_pct", "bomba", "sensor_ok", "origem"],
    Decisao: ["id", "campo", "ts", "origem", "irrigar_modelo", "prob", "minutos_modelo", "minutos_final", "executada", "bloqueio", "motivo"],
    Comando: ["id", "cmd_id", "campo", "ts", "acao", "minutos", "origem", "estado", "minutos_executados", "detalhe"],
    Evento: ["id", "campo", "ts", "tipo", "detalhe"],
}


class ManualIn(BaseModel):
    minutos: float = Field(gt=0, le=120)


class ModoIn(BaseModel):
    modo: str = Field(pattern="^(auto|manual)$")


class EmergenciaIn(BaseModel):
    ativa: bool


def criar_app(settings: Settings | None = None, servico: Servico | None = None, usar_mqtt: bool = True) -> FastAPI:
    s = settings or get_settings()
    if s.modo == "hardware" and not s.api_token:
        raise RuntimeError("NUVIA_API_TOKEN é obrigatório em modo hardware (protege manual, modo e emergência).")
    Session = criar_sessionmaker(s.db_url)

    def exigir_token(x_api_key: str | None = Header(default=None)) -> None:
        """Protege os endpoints que acionam a bomba/mudam o estado. Leitura (GET) continua aberta ao painel."""
        if not s.api_token:
            return  # modo virtual sem token configurado
        if x_api_key is None or not hmac.compare_digest(x_api_key.encode(), s.api_token.encode()):
            raise HTTPException(401, "token inválido ou ausente (header X-API-Key)")

    mq: Mqtt | None = None
    if servico is None:
        ref: dict = {}
        servico = Servico(s, Session, criar_clima(s), lambda t, p, q, r: ref["mq"].publicar(t, p, q, r))
        if usar_mqtt:
            mq = Mqtt(s, servico)
            ref["mq"] = mq
    parar = threading.Event()

    def _loop_watchdog():
        while not parar.wait(30):
            try:
                servico.watchdog()
            except Exception:
                pass

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if mq:
            mq.iniciar()
        threading.Thread(target=_loop_watchdog, daemon=True).start()
        yield
        parar.set()
        if mq:
            mq.parar()

    app = FastAPI(title="Nuvia backend", version="1.0", lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
    app.state.servico, app.state.settings, app.state.Session = servico, s, Session

    def listar(modelo, campo, limite, offset=0):
        with Session() as db:
            q = select(modelo).where(modelo.campo == campo).order_by(modelo.id.desc()).limit(limite).offset(offset)
            return [_row(o, COLS[modelo]) for o in db.scalars(q)]

    @app.get("/api/saude")
    def saude():
        return {"ok": True, "modo": s.modo, "clima": s.clima_fonte, "hora_servidor": time.time()}

    @app.get("/api/config")
    def config():
        """Parâmetros que o painel e o firmware devem usar (fonte: YAML da parte A)."""
        return {"campo": s.campo, "modo": s.modo, "prefixo_mqtt": s.prefixo, "limiar_solo_pct": round(s.limiar_solo_pct, 2),
                "tempo_max_bomba_min": s.tempo_max_bomba_min, "intervalo_min_h": s.intervalo_min_h,
                "max_min_dia": s.max_min_dia, "api_exige_token": bool(s.api_token), "cc_pct": s.cc * 100, "pm_pct": s.pm * 100,
                "vazao_modelo_mm_min": s.vazao_modelo_mm_min, "fator_vazao": s.fator_vazao}

    @app.get("/api/campos/{campo}/estado")
    def estado(campo: str):
        with Session() as db:
            est = db.get(EstadoCampo, campo)
            ult = db.scalars(select(Leitura).where(Leitura.campo == campo).order_by(Leitura.id.desc()).limit(1)).first()
            dec = db.scalars(select(Decisao).where(Decisao.campo == campo).order_by(Decisao.id.desc()).limit(1)).first()
            if not est and not ult:
                raise HTTPException(404, "campo sem dados")
            return {"campo": campo, "modo": est.modo if est else "auto", "emergencia": bool(est and est.emergencia),
                    "online": bool(est and est.online), "modo_local": est.modo_local if est else "desconhecido",
                    "ultima_leitura": _row(ult, COLS[Leitura]) if ult else None,
                    "ultima_decisao": _row(dec, COLS[Decisao]) if dec else None}

    @app.get("/api/campos/{campo}/leituras")
    def leituras(campo: str, limite: int = Query(168, le=5000), offset: int = 0):
        return listar(Leitura, campo, limite, offset)

    @app.get("/api/campos/{campo}/decisoes")
    def decisoes(campo: str, limite: int = Query(100, le=2000), offset: int = 0):
        return listar(Decisao, campo, limite, offset)

    @app.get("/api/campos/{campo}/irrigacoes")
    def irrigacoes(campo: str, limite: int = Query(100, le=2000)):
        with Session() as db:
            q = select(Comando).where(Comando.campo == campo, Comando.acao == "ligar").order_by(Comando.id.desc()).limit(limite)
            return [_row(o, COLS[Comando]) for o in db.scalars(q)]

    @app.get("/api/campos/{campo}/eventos")
    def eventos(campo: str, limite: int = Query(100, le=2000)):
        return listar(Evento, campo, limite)

    @app.post("/api/campos/{campo}/modo", dependencies=[Depends(exigir_token)])
    def modo(campo: str, b: ModoIn):
        servico.set_modo(campo, b.modo)
        return {"modo": b.modo}

    @app.post("/api/campos/{campo}/manual/irrigar", dependencies=[Depends(exigir_token)])
    def manual(campo: str, b: ManualIn):
        return servico.irrigar_manual(campo, b.minutos)

    @app.post("/api/campos/{campo}/emergencia", dependencies=[Depends(exigir_token)])
    def emergencia(campo: str, b: EmergenciaIn):
        servico.set_emergencia(campo, b.ativa)
        return {"emergencia": b.ativa}

    @app.get("/api/export/{tabela}.csv")
    def exportar(tabela: str, campo: str | None = None):
        mapa = {"leituras": Leitura, "decisoes": Decisao, "comandos": Comando, "eventos": Evento}
        if tabela not in mapa:
            raise HTTPException(404, "use leituras, decisoes, comandos ou eventos")
        m = mapa[tabela]
        cols = COLS[m] + (["features_json"] if m is Decisao else [])
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(cols)
        with Session() as db:
            q = select(m).order_by(m.id)
            if campo:
                q = q.where(m.campo == campo)
            for o in db.scalars(q):
                r = _row(o, COLS[m])
                linha = [r[c] for c in COLS[m]]
                if m is Decisao:
                    import json
                    linha.append(json.dumps(o.features or {}))
                w.writerow(linha)
        buf.seek(0)
        return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                                 headers={"Content-Disposition": f"attachment; filename={tabela}.csv"})

    return app


app = None  # criado sob demanda pelo uvicorn: uvicorn app.main:criar_app --factory
