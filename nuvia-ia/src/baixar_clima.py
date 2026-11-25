"""
Baixa o histórico horário de clima (Open-Meteo, reanálise ERA5) e salva em CSV.

Uso (a partir da raiz do repositório):
    pip install requests pandas pyyaml
    python src/baixar_clima.py

Lê local, período e variáveis de config/config_cultura_solo.yaml.
Baixa ano a ano (evita respostas muito grandes) e tenta de novo se falhar.
Depois de gerado, o CSV deve ser versionado no repositório: a demonstração
final não pode depender da internet.

Fonte: Open-Meteo Historical Weather API (CC BY 4.0). Uso gratuito apenas
não comercial, com atribuição. Citar no pôster.
"""
import sys
import time
from datetime import date
from pathlib import Path

import pandas as pd
import requests
import yaml

RAIZ = Path(__file__).resolve().parents[1]
CONFIG = RAIZ / "config" / "config_cultura_solo.yaml"
URL = "https://archive-api.open-meteo.com/v1/archive"


def carregar_config():
    with open(CONFIG, encoding="utf-8") as f:
        return yaml.safe_load(f)["clima"]


def intervalos_por_ano(inicio: str, fim: str):
    ini, fim_ = date.fromisoformat(inicio), date.fromisoformat(fim)
    for ano in range(ini.year, fim_.year + 1):
        a = max(ini, date(ano, 1, 1))
        b = min(fim_, date(ano, 12, 31))
        yield a.isoformat(), b.isoformat()


def baixar_trecho(cfg, ini, fim, tentativas=4):
    params = {
        "latitude": cfg["latitude"],
        "longitude": cfg["longitude"],
        "start_date": ini,
        "end_date": fim,
        "hourly": ",".join(cfg["variaveis_horarias"]),
        "timezone": cfg["fuso"],
    }
    for t in range(1, tentativas + 1):
        try:
            r = requests.get(URL, params=params, timeout=60)
            if r.status_code == 200:
                h = r.json()["hourly"]
                return pd.DataFrame(h)
            print(f"  HTTP {r.status_code}: {r.text[:200]}")
        except requests.RequestException as e:
            print(f"  erro de rede: {e}")
        espera = 5 * t
        print(f"  tentativa {t}/{tentativas} falhou; aguardando {espera}s")
        time.sleep(espera)
    raise RuntimeError(f"Falha ao baixar {ini} a {fim}. Use o plano B (INMET / NASA POWER).")


def main():
    cfg = carregar_config()
    partes = []
    for ini, fim in intervalos_por_ano(cfg["inicio"], cfg["fim"]):
        print(f"Baixando {ini} -> {fim}")
        partes.append(baixar_trecho(cfg, ini, fim))
        time.sleep(1)  # gentileza com a API

    df = pd.concat(partes, ignore_index=True)
    df["time"] = pd.to_datetime(df["time"])
    df = df.drop_duplicates(subset="time").sort_values("time").reset_index(drop=True)

    # Verificações básicas de qualidade
    faltando = df.isna().sum()
    print("\nValores ausentes por coluna:\n", faltando.to_string())
    horas_esperadas = int((df["time"].max() - df["time"].min()).total_seconds() // 3600) + 1
    print(f"\nLinhas: {len(df)} (esperado ~{horas_esperadas})")
    print(f"Período: {df['time'].min()} -> {df['time'].max()}")

    saida = RAIZ / cfg["arquivo_saida"]
    saida.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(saida, index=False)
    print(f"\nSalvo em {saida}")
    print("Fonte: " + cfg["fonte"])


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"ERRO: {e}")
        sys.exit(1)
