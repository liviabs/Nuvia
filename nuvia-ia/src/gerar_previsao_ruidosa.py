"""Gera previsões imperfeitas de chuva para as próximas 6 horas.

A chuva observada futura é usada somente para simular/avaliar a previsão,
 nunca como atributo direto do modelo. As colunas geradas representam aquilo
que estaria disponível no instante da decisão.

Execução (na raiz nuvia-ia):
    py src/gerar_previsao_ruidosa.py
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "config_cultura_solo.yaml"
INPUT_PATH = ROOT / "data" / "processed" / "dados_simulados.csv"
OUTPUT_DIR = ROOT / "data" / "processed"


def load_config():
    with CONFIG_PATH.open("r", encoding="utf-8") as file:
        return yaml.safe_load(file)


def gerar_nivel(df: pd.DataFrame, observado: np.ndarray, nome: str,
                erro_relativo: float, p_nao_prevista: float,
                p_falso_alarme: float, limite_chuva: float,
                rng: np.random.Generator) -> pd.DataFrame:
    """Cria uma previsão com falhas de detecção e erro na quantidade."""
    previsto = np.zeros(len(observado), dtype=float)
    evento_real = observado >= limite_chuva

    for i, chuva_real in enumerate(observado):
        if evento_real[i]:
            # Em alguns casos a previsão não detecta uma chuva que ocorrerá.
            if rng.random() < p_nao_prevista:
                previsto[i] = 0.0
            else:
                # Erro multiplicativo, sempre não negativo.
                fator = rng.normal(loc=1.0, scale=erro_relativo)
                previsto[i] = max(0.0, chuva_real * fator)
        else:
            # Falso alarme: prevê chuva mesmo sem evento relevante observado.
            if rng.random() < p_falso_alarme:
                previsto[i] = rng.uniform(limite_chuva, max(limite_chuva + 0.1, 3.0))

    prefixo = f"previsao_chuva_6h_{nome}"
    saida = pd.DataFrame(index=df.index)
    saida[f"{prefixo}_mm"] = previsto
    saida[f"{prefixo}_sim"] = (previsto >= limite_chuva).astype(int)
    saida[f"{prefixo}_erro_abs_mm"] = np.abs(previsto - observado)
    return saida


def main():
    parser = argparse.ArgumentParser(description="Gera previsões ruidosas de chuva para o Nuvia.")
    parser.add_argument("--entrada", default=str(INPUT_PATH), help="CSV produzido pelo simulador.")
    parser.add_argument("--saida", default=str(OUTPUT_DIR), help="Pasta dos arquivos gerados.")
    args = parser.parse_args()

    config = load_config()
    params = config["previsao_ruidosa"]
    labels = config["rotulos"]
    seed = int(params.get("semente", 42))
    limite = float(labels["chuva_relevante_proximas_6h_mm"])
    p_miss = float(params.get("prob_chuva_nao_prevista", 0.12))
    p_false = float(params.get("prob_falso_alarme", 0.12))

    if not (0 <= p_miss <= 1 and 0 <= p_false <= 1):
        raise ValueError("As probabilidades de falha devem estar entre 0 e 1.")

    entrada = Path(args.entrada)
    if not entrada.exists():
        raise FileNotFoundError(f"Arquivo não encontrado: {entrada}. Execute primeiro py src/simulador_solo.py")

    df = pd.read_csv(entrada, parse_dates=["time"])
    if "chuva_observada_proximas_6h_mm" not in df.columns:
        raise ValueError("O CSV precisa conter chuva_observada_proximas_6h_mm. Gere-o com simulador_solo.py.")

    observado = pd.to_numeric(df["chuva_observada_proximas_6h_mm"], errors="coerce").fillna(0).clip(lower=0).to_numpy()
    saidas = []
    for nivel, chave_erro in (("leve", "erro_relativo_leve"), ("forte", "erro_relativo_forte")):
        erro = float(params[chave_erro])
        rng = np.random.default_rng(seed + (0 if nivel == "leve" else 1))
        saidas.append(gerar_nivel(df, observado, nivel, erro, p_miss, p_false, limite, rng))

    resultado = pd.concat([df, *saidas], axis=1)
    output_dir = Path(args.saida)
    output_dir.mkdir(parents=True, exist_ok=True)
    full_path = output_dir / "dados_com_previsao_ruidosa.csv"
    resultado.to_csv(full_path, index=False, float_format="%.6f")

    ciclo = resultado.iloc[: 90 * 24].copy()
    cycle_path = output_dir / "dados_com_previsao_ruidosa_90_dias.csv"
    ciclo.to_csv(cycle_path, index=False, float_format="%.6f")

    print("Previsões ruidosas geradas com sucesso.")
    print(f"Registros: {len(resultado):,}")
    print(f"Semente aleatória: {seed} (resultados reproduzíveis)")
    print(f"Chuva real relevante (>= {limite:.2f} mm/6h): {int((observado >= limite).sum()):,}")
    for nivel in ("leve", "forte"):
        col = f"previsao_chuva_6h_{nivel}_sim"
        print(f"Previsões de chuva ({nivel}): {int(resultado[col].sum()):,}")
    print(f"Arquivo completo: {full_path}")
    print(f"Janela de 90 dias: {cycle_path}")
    print("Atenção: chuva_observada_proximas_6h_mm é referência para avaliação/rótulo, não entrada do modelo.")


if __name__ == "__main__":
    main()
