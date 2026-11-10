"""Ferramentas do banco SQLite (plano B de "banco corrompe ou perde dados").

  python -m scripts.banco backup                 # copia data/nuvia.db -> data/backup/nuvia-AAAAMMDD-HHMMSS.db
  python -m scripts.banco restaurar [arquivo]    # restaura o backup mais recente (ou o arquivo dado)
  python -m scripts.banco exemplo [--dias 7]     # RECRIA o banco com dados de exemplo (faz backup antes)

Rode `backup` antes da demonstração. O banco é um arquivo único; com a API parada, copiar o arquivo basta.
"""
from __future__ import annotations
import argparse
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import get_settings  # noqa: E402


def _arquivo_db() -> Path:
    url = get_settings().db_url
    if not url.startswith("sqlite:///"):
        sys.exit("Só há suporte a SQLite aqui (NUVIA_DB não é sqlite).")
    return Path(url.removeprefix("sqlite:///"))


def backup() -> Path | None:
    db = _arquivo_db()
    if not db.exists():
        print("Nada para copiar: banco ainda não existe.")
        return None
    pasta = db.parent / "backup"
    pasta.mkdir(parents=True, exist_ok=True)
    dest = pasta / f"nuvia-{datetime.now():%Y%m%d-%H%M%S}.db"
    shutil.copy2(db, dest)
    print(f"Backup: {dest}")
    return dest


def restaurar(arquivo: str | None) -> None:
    db = _arquivo_db()
    if arquivo:
        origem = Path(arquivo)
    else:
        lista = sorted((db.parent / "backup").glob("nuvia-*.db"))
        if not lista:
            sys.exit("Nenhum backup encontrado em data/backup/.")
        origem = lista[-1]
    if not origem.exists():
        sys.exit(f"Arquivo não encontrado: {origem}")
    if db.exists():
        corrompido = db.with_suffix(".db.bak")
        shutil.move(db, corrompido)
        print(f"Banco atual guardado em {corrompido}")
    shutil.copy2(origem, db)
    print(f"Restaurado de {origem}")


def exemplo(dias: int) -> None:
    """Recria o banco passando leituras simuladas pelo Servico real (decisões, comandos e acks de verdade).

    O modelo é substituído por um decisor de teste (regra de limiar), para rodar em segundos e sem scikit-learn.
    Os dados NÃO são resultados do modelo da parte A: servem para o painel ter o que mostrar.
    """
    import numpy as np
    import pandas as pd

    from app.clima import ClimaArquivo
    from app.db import Evento, criar_sessionmaker
    from app.servico import Servico

    db = _arquivo_db()
    if db.exists():
        backup()
        db.unlink()
    s = get_settings()
    Session = criar_sessionmaker(s.db_url)
    cmds: list[dict] = []
    sv_ref: dict = {}

    def publicar(topico, payload, qos, retain):
        if topico.endswith("/comando") and payload.get("acao") == "ligar":
            cmds.append(payload)

    def decisor(f):  # mesma assinatura de predict()
        gatilho = f["solo_pct_antes"] <= s.limiar_solo_pct and (f["previsao_chuva_6h_leve_mm"] or 0) < s.chuva_relevante_mm
        deficit = max(0.0, (s.cc * 100 - f["solo_pct_antes"]) / 100 * 1000 * s.zr)
        return {"irrigar": bool(gatilho), "prob": 0.9 if gatilho else 0.1,
                "minutos": round(min(deficit / s.vazao_modelo_mm_min, s.tempo_max_bomba_min), 2)}

    sv = Servico(s, Session, ClimaArquivo(s), publicar, predict_fn=decisor)
    sv_ref["sv"] = sv
    df = pd.read_csv(s.clima_csv, parse_dates=["time"]).iloc[: dias * 24].reset_index(drop=True)
    taw = 1000 * (s.cc - s.pm) * s.zr
    dep = 0.6 * taw  # começa seco (abaixo do gatilho), para aparecerem irrigações
    sv.on_status({"online": True, "modo_local": "normal"}, s.campo)
    with Session() as d0:
        d0.add(Evento(campo=s.campo, ts=df.loc[0, "time"].to_pydatetime(), tipo="dados_exemplo",
                      detalhe="banco recriado por scripts/banco.py exemplo (decisor de teste, não é o modelo v2)"))
        d0.commit()
    for _, row in df.iterrows():
        theta = float(np.clip(s.cc - dep / (1000 * s.zr), s.pm, s.cc))
        ts = row["time"].strftime("%Y-%m-%dT%H:%M:%S-03:00")
        cmds.clear()
        sv.on_leitura({"v": 1, "campo": s.campo, "ts": ts, "origem": "exemplo", "solo_pct": round(theta * 100, 3),
                       "temp_c": float(row["temp_c"]), "umid_ar_pct": float(row["umid_ar_pct"]),
                       "bomba": False, "sensor_ok": True})
        irrig = 0.0
        for c in cmds:
            irrig += min(dep, c["minutos"] * s.vazao_modelo_mm_min)
            sv.on_status({"v": 1, "ts": ts, "online": True, "ack": {"cmd_id": c["cmd_id"], "resultado": "executado",
                                                                    "minutos_executados": c["minutos"], "motivo": ""}}, s.campo)
        dep = max(0.0, dep - irrig)
        dep = max(0.0, dep - float(row["chuva_mm"]))
        dep = min(taw, dep + float(row["etc_mm_h"]))
    print(f"Banco de exemplo criado em {db} ({dias} dias).")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("backup")
    r = sub.add_parser("restaurar")
    r.add_argument("arquivo", nargs="?")
    e = sub.add_parser("exemplo")
    e.add_argument("--dias", type=int, default=7)
    a = ap.parse_args()
    {"backup": lambda: backup(), "restaurar": lambda: restaurar(a.arquivo),
     "exemplo": lambda: exemplo(a.dias)}[a.cmd]()
