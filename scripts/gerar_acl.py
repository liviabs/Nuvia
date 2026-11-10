"""Gera mosquitto/acl para o prefixo de tópicos escolhido (o ACL antigo era fixo em `nuvia/`).

  python -m scripts.gerar_acl                       # usa NUVIA_PREFIXO (padrão: nuvia)
  python -m scripts.gerar_acl --prefixo nuvia-ufv-sin323-x7k2

Rode antes de subir o broker em modo hardware sempre que mudar NUVIA_PREFIXO.
"""
from __future__ import annotations
import argparse
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PREFIXO_VALIDO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")  # sem '/', '+', '#' ou espaços


def gerar_acl(prefixo: str) -> str:
    if not PREFIXO_VALIDO.match(prefixo):
        raise ValueError("prefixo inválido: use letras, números, '-' ou '_' (sem '/', '+', '#' nem espaços)")
    return f"""# Gerado por scripts/gerar_acl.py para o prefixo '{prefixo}'. Não edite à mão: rode o script de novo.
# backend: lê leituras/status, escreve comandos/emergência
user backend
topic read {prefixo}/+/leitura
topic read {prefixo}/+/status
topic write {prefixo}/+/comando
topic write {prefixo}/+/emergencia

# esp32: escreve leitura/status, lê comandos/emergência
user esp32
topic write {prefixo}/+/leitura
topic write {prefixo}/+/status
topic read {prefixo}/+/comando
topic read {prefixo}/+/emergencia
"""


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--prefixo", default=os.environ.get("NUVIA_PREFIXO", "nuvia"))
    ap.add_argument("--saida", default=str(ROOT / "mosquitto" / "acl"))
    a = ap.parse_args()
    try:
        texto = gerar_acl(a.prefixo)
    except ValueError as e:
        sys.exit(str(e))
    Path(a.saida).write_text(texto, encoding="utf-8")
    print(f"ACL gravado em {a.saida} para o prefixo '{a.prefixo}'")
