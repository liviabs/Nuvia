"""
Treina e avalia o Random Forest v1 do Nuvia.

O modelo prevê a decisão binária de irrigação (irrigar/não irrigar).
A divisão é temporal: treino até 2025-12-31 e teste a partir de 2026-01-01.
Não utiliza chuva futura observada, rótulos, duração real, bomba ou variáveis
calculadas depois da decisão como atributos.

Execução na raiz nuvia-ia:
    py src/treinar_modelo_v1.py
"""
from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import yaml
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    accuracy_score, balanced_accuracy_score, classification_report,
    confusion_matrix, f1_score, precision_score, recall_score,
)
from sklearn.pipeline import Pipeline
from sklearn.tree import DecisionTreeClassifier

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "config_cultura_solo.yaml"
DATA_PATH = ROOT / "data" / "processed" / "dados_com_previsao_ruidosa.csv"
MODEL_DIR = ROOT / "models"
REPORT_DIR = ROOT / "reports"

FEATURE_NAMES = [
    "solo_pct_antes",
    "temp_c",
    "umid_ar_pct",
    "radiacao_w_m2",
    "chuva_mm",
    "chuva_acum_24h_mm",
    "solo_pct_lag_1h",
    "solo_pct_lag_3h",
    "solo_pct_lag_6h",
    "hora",
    "dia_ano",
    "horas_desde_ultima_irrigacao",
    "previsao_chuva_6h_leve_mm",
    "previsao_chuva_6h_leve_sim",
]
TARGET = "alvo_irrigar"


def load_config():
    with CONFIG_PATH.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def build_pipeline():
    return Pipeline([
        ("imputer", SimpleImputer(strategy="median")),
        ("rf", RandomForestClassifier(
            n_estimators=400,
            max_depth=12,
            min_samples_leaf=3,
            class_weight="balanced",
            random_state=42,
            n_jobs=-1,
        )),
    ])


def evaluate(name, y_true, y_pred):
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    return {
        "modelo": name,
        "acuracia": round(float(accuracy_score(y_true, y_pred)), 4),
        "acuracia_balanceada": round(float(balanced_accuracy_score(y_true, y_pred)), 4),
        "precisao_irrigar": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall_irrigar": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1_irrigar": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "verdadeiros_negativos": int(tn),
        "falsos_positivos": int(fp),
        "falsos_negativos": int(fn),
        "verdadeiros_positivos": int(tp),
    }


def main():
    if not DATA_PATH.exists():
        raise FileNotFoundError(
            f"Não encontrei {DATA_PATH}. Execute antes: "
            "py src/simulador_solo.py e py src/gerar_previsao_ruidosa.py"
        )

    config = load_config()
    split = config["divisao_temporal"]
    train_end = pd.Timestamp(split["treino"][1]) + pd.Timedelta(days=1)
    test_start = pd.Timestamp(split["teste"][0])
    test_end = pd.Timestamp(split["teste"][1]) + pd.Timedelta(days=1)

    df = pd.read_csv(DATA_PATH, parse_dates=["time"])
    missing = [c for c in FEATURE_NAMES + [TARGET] if c not in df.columns]
    if missing:
        raise ValueError(f"Colunas ausentes no CSV: {missing}")

    # Não permite linhas sem rótulo nem valores infinitos nos atributos.
    df = df.dropna(subset=[TARGET]).copy()
    df[TARGET] = df[TARGET].astype(int)
    train = df[df["time"] < train_end].copy()
    test = df[(df["time"] >= test_start) & (df["time"] < test_end)].copy()
    if train.empty or test.empty:
        raise ValueError("A divisão temporal de treino/teste ficou vazia.")
    if train[TARGET].nunique() < 2:
        raise ValueError("O conjunto de treino precisa conter as duas classes.")

    X_train = train[FEATURE_NAMES].replace([np.inf, -np.inf], np.nan)
    y_train = train[TARGET]
    X_test = test[FEATURE_NAMES].replace([np.inf, -np.inf], np.nan)
    y_test = test[TARGET]

    rf = build_pipeline()
    rf.fit(X_train, y_train)
    pred_rf = rf.predict(X_test)

    # Baseline 1: sempre escolhe a classe majoritária no treino.
    dummy = DummyClassifier(strategy="most_frequent")
    dummy.fit(X_train, y_train)
    pred_dummy = dummy.predict(X_test)

    # Baseline 2: regra simples baseada apenas na umidade atual do solo.
    # O limiar é derivado dos parâmetros de capacidade de campo, ponto de
    # murcha, profundidade de raiz e fração p definidos na configuração.
    soil = config["solo"]
    culture = config["cultura"]
    fc = float(soil["capacidade_campo"]["valor"])
    p = float(culture["fracao_deplecao_p"]["valor"])
    root = float(culture["profundidade_raiz_m"]["valor"])
    taw = 1000.0 * (fc - float(soil["ponto_murcha"]["valor"])) * root
    raw = p * taw
    threshold_pct = 100.0 * (fc - raw / (1000.0 * root))
    pred_rule = (X_test["solo_pct_antes"].fillna(-np.inf) <= threshold_pct).astype(int)

    metrics = [
        evaluate("Random Forest v1", y_test, pred_rf),
        evaluate("Baseline: classe majoritária", y_test, pred_dummy),
        evaluate("Baseline: regra de umidade", y_test, pred_rule),
    ]

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    artifact = {
        "model": rf,
        "feature_names": FEATURE_NAMES,
        "target": TARGET,
        "threshold": 0.50,
        "minutes_when_irrigating": float(config["simulador"]["tempo_max_bomba_min"]),
        "version": "random_forest_v1",
        "train_period": [str(train["time"].min()), str(train["time"].max())],
        "test_period": [str(test["time"].min()), str(test["time"].max())],
        "class_counts_train": {str(k): int(v) for k, v in y_train.value_counts().sort_index().items()},
        "class_counts_test": {str(k): int(v) for k, v in y_test.value_counts().sort_index().items()},
        "forecast_scenario": "leve",
        "note": "minutos é provisório e fixo; regressão da duração será implementada no modelo v2.",
    }
    joblib.dump(artifact, MODEL_DIR / "random_forest_v1.joblib")

    report = {
        "divisao_temporal": {
            "treino_inicio": str(train["time"].min()),
            "treino_fim": str(train["time"].max()),
            "teste_inicio": str(test["time"].min()),
            "teste_fim": str(test["time"].max()),
        },
        "atributos": FEATURE_NAMES,
        "rotulo": TARGET,
        "limiar_baseline_umidade_pct": round(threshold_pct, 4),
        "quantidade_treino": int(len(train)),
        "quantidade_teste": int(len(test)),
        "classes_treino": artifact["class_counts_train"],
        "classes_teste": artifact["class_counts_test"],
        "metricas": metrics,
        "relatorio_classificacao_random_forest": classification_report(
            y_test, pred_rf, labels=[0, 1], target_names=["nao_irrigar", "irrigar"],
            zero_division=0, output_dict=True
        ),
        "observacao": (
            "Acurácia isolada pode ser enganosa devido ao desbalanceamento. "
            "Observe principalmente precisão, recall, F1 da classe irrigar e matriz de confusão. "
            "O teste é temporal e não foi usado no treinamento."
        ),
    }
    with (REPORT_DIR / "metricas_random_forest_v1.json").open("w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    pd.DataFrame(metrics).to_csv(REPORT_DIR / "comparacao_modelos_v1.csv", index=False)

    print("Treinamento e avaliação concluídos.")
    print(f"Treino: {len(train):,} registros | {train['time'].min()} até {train['time'].max()}")
    print(f"Teste:  {len(test):,} registros | {test['time'].min()} até {test['time'].max()}")
    print(f"Positivos no treino: {int(y_train.sum())} de {len(y_train)}")
    print(f"Positivos no teste:  {int(y_test.sum())} de {len(y_test)}")
    print(f"Limiar do baseline de umidade: {threshold_pct:.2f}%")
    print("\\nComparação:")
    print(pd.DataFrame(metrics).to_string(index=False))
    print(f"\\nModelo salvo em: {MODEL_DIR / 'random_forest_v1.joblib'}")
    print(f"Métricas salvas em: {REPORT_DIR / 'metricas_random_forest_v1.json'}")
    print(f"Comparação salva em: {REPORT_DIR / 'comparacao_modelos_v1.csv'}")


if __name__ == "__main__":
    main()
