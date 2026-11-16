"""Banco SQLite (SQLAlchemy 2.0): leituras, decisões (com motivo), comandos, eventos e estado."""
from __future__ import annotations
from datetime import datetime
from pathlib import Path
from sqlalchemy import JSON, Boolean, DateTime, Float, Integer, String, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


class Base(DeclarativeBase):
    pass


class Leitura(Base):
    __tablename__ = "leituras"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    campo: Mapped[str] = mapped_column(String(40), index=True)
    ts: Mapped[datetime] = mapped_column(DateTime, index=True)       # hora local (naive) da leitura
    recebido_em: Mapped[datetime] = mapped_column(DateTime)           # relógio real do servidor (UTC)
    solo_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    solo_raw: Mapped[float | None] = mapped_column(Float, nullable=True)
    temp_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    umid_ar_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    bomba: Mapped[bool] = mapped_column(Boolean, default=False)
    sensor_ok: Mapped[bool] = mapped_column(Boolean, default=True)
    origem: Mapped[str] = mapped_column(String(20), default="virtual")


class Decisao(Base):
    __tablename__ = "decisoes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    campo: Mapped[str] = mapped_column(String(40), index=True)
    ts: Mapped[datetime] = mapped_column(DateTime, index=True)
    origem: Mapped[str] = mapped_column(String(30))     # modelo_v2 | modelo_reserva | limiar | manual | seguranca
    irrigar_modelo: Mapped[bool] = mapped_column(Boolean)
    prob: Mapped[float | None] = mapped_column(Float, nullable=True)
    minutos_modelo: Mapped[float] = mapped_column(Float, default=0.0)
    minutos_final: Mapped[float] = mapped_column(Float, default=0.0)
    executada: Mapped[bool] = mapped_column(Boolean, default=False)
    bloqueio: Mapped[str | None] = mapped_column(String(60), nullable=True)
    motivo: Mapped[str] = mapped_column(Text)
    features: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class Comando(Base):
    __tablename__ = "comandos"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cmd_id: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    campo: Mapped[str] = mapped_column(String(40), index=True)
    ts: Mapped[datetime] = mapped_column(DateTime, index=True)
    acao: Mapped[str] = mapped_column(String(30))
    minutos: Mapped[float] = mapped_column(Float, default=0.0)
    origem: Mapped[str] = mapped_column(String(30))
    estado: Mapped[str] = mapped_column(String(20), default="enviado")  # enviado | executado | recusado | expirado
    minutos_executados: Mapped[float | None] = mapped_column(Float, nullable=True)
    detalhe: Mapped[str | None] = mapped_column(Text, nullable=True)


class Evento(Base):
    __tablename__ = "eventos"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    campo: Mapped[str] = mapped_column(String(40), index=True)
    ts: Mapped[datetime] = mapped_column(DateTime, index=True)
    tipo: Mapped[str] = mapped_column(String(40), index=True)
    detalhe: Mapped[str] = mapped_column(Text, default="")


class EstadoCampo(Base):
    __tablename__ = "estado_campo"
    campo: Mapped[str] = mapped_column(String(40), primary_key=True)
    modo: Mapped[str] = mapped_column(String(10), default="auto")           # auto | manual
    emergencia: Mapped[bool] = mapped_column(Boolean, default=False)
    online: Mapped[bool] = mapped_column(Boolean, default=False)
    modo_local: Mapped[str] = mapped_column(String(30), default="desconhecido")
    ultima_decisao_ts: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    bomba_ligada_ate: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)  # em tempo da leitura


def criar_sessionmaker(url: str):
    if url.startswith("sqlite:///") and ":memory:" not in url:
        # garante a pasta do arquivo (data/ some em clone novo do git: pasta vazia não é versionada)
        Path(url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(url, connect_args={"check_same_thread": False} if url.startswith("sqlite") else {})
    Base.metadata.create_all(engine)
    return sessionmaker(engine, expire_on_commit=False)
