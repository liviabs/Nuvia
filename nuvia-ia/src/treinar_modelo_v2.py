"""Treina e avalia a regressão de duração da irrigação do Nuvia (v2).

A regressão é treinada apenas nos eventos em que o rótulo agronômico é irrigar.
O alvo é calculado a partir da depleção hídrica antes da decisão e da vazão
simulada configurada em regressao_duracao_v2. O tempo é limitado ao máximo de
segurança já definido para a bomba.

Execução na raiz nuvia-ia:
    py src/treinar_modelo_v2.py
"""
from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import yaml
from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "config_cultura_solo.yaml"
DATA_PATH = ROOT / "data" / "processed" / "dados_com_previsao_ruidosa.csv"
MODEL_DIR = ROOT / "models"
REPORT_DIR = ROOT / "reports"

FEATURES = [
    "solo_pct_antes", "temp_c", "umid_ar_pct", "radiacao_w_m2", "chuva_mm",
    "chuva_acum_24h_mm", "solo_pct_lag_1h", "solo_pct_lag_3h",
    "solo_pct_lag_6h", "hora", "dia_ano", "horas_desde_ultima_irrigacao",
    "previsao_chuva_6h_leve_mm", "previsao_chuva_6h_leve_sim",
]
FORECAST_FEATURES = {"previsao_chuva_6h_leve_mm", "previsao_chuva_6h_leve_sim"}
FEATURES_NO_FORECAST = [f for f in FEATURES if f not in FORECAST_FEATURES]


def load_config():
    with CONFIG_PATH.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def build_regressor(seed=42):
    return Pipeline([
        ("imputer", SimpleImputer(strategy="median")),
        ("rf", RandomForestRegressor(
            n_estimators=400,
            max_depth=8,
            min_samples_leaf=2,
            max_features=0.9,
            random_state=seed,
            n_jobs=-1,
        )),
    ])


def metrics(y_true, y_pred):
    return {
        "mae_minutos": round(float(mean_absolute_error(y_true, y_pred)), 4),
        "rmse_minutos": round(float(np.sqrt(mean_squared_error(y_true, y_pred))), 4),
        "r2": round(float(r2_score(y_true, y_pred)), 4) if len(y_true) > 1 else None,
        "duracao_media_real_min": round(float(np.mean(y_true)), 4),
        "duracao_media_prevista_min": round(float(np.mean(y_pred)), 4),
    }


def main():
    if not DATA_PATH.exists():
        raise FileNotFoundError("Dados não encontrados. Execute o simulador e gerar_previsao_ruidosa.py primeiro.")
    config = load_config()
    split = config["divisao_temporal"]
    train_end = pd.Timestamp(split["treino"][1]) + pd.Timedelta(days=1)
    test_start = pd.Timestamp(split["teste"][0])
    test_end = pd.Timestamp(split["teste"][1]) + pd.Timedelta(days=1)

    pump_rate = float(config["regressao_duracao_v2"]["vazao_bomba_mm_por_min"])
    max_minutes = float(config["simulador"]["tempo_max_bomba_min"])
    if pump_rate <= 0 or max_minutes <= 0:
        raise ValueError("A vazão e o tempo máximo da bomba devem ser positivos.")

    df = pd.read_csv(DATA_PATH, parse_dates=["time"])
    required = FEATURES + ["irrigar", "deplecao_mm_antes"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"Colunas ausentes no CSV: {missing}")

    # Alvo supervisionado: reposição da depleção medida antes da decisão,
    # convertida em minutos pela vazão simulada e limitada pelo tempo máximo.
    df["alvo_minutos_v2"] = (df["deplecao_mm_antes"].clip(lower=0) / pump_rate).clip(upper=max_minutes)
    events = df[df["irrigar"].astype(bool)].copy()
    train = events[events.time < train_end].copy()
    test = events[(events.time >= test_start) & (events.time < test_end)].copy()
    if len(train) < 10 or len(test) < 2:
        raise ValueError(f"Poucos eventos para treino/teste: treino={len(train)}, teste={len(test)}")

    models = {}
    predictions = {}
    metric_report = {}
    for name, feature_names in (("principal", FEATURES), ("reserva_sem_previsao", FEATURES_NO_FORECAST)):
        model = build_regressor()
        X_train = train[feature_names].replace([np.inf, -np.inf], np.nan)
        X_test = test[feature_names].replace([np.inf, -np.inf], np.nan)
        y_train = train["alvo_minutos_v2"].astype(float)
        y_test = test["alvo_minutos_v2"].astype(float)
        model.fit(X_train, y_train)
        pred = np.clip(model.predict(X_test), 0, max_minutes)
        models[name] = {"model": model, "feature_names": feature_names}
        predictions[name] = pred
        metric_report[name] = metrics(y_test, pred)

    # Baseline de referência: sempre prever a mediana do conjunto de treino.
    baseline = np.full(len(test), float(train["alvo_minutos_v2"].median()))
    metric_report["baseline_mediana"] = metrics(test["alvo_minutos_v2"].to_numpy(), baseline)

    artifact = {
        "version": "random_forest_regressor_v2",
        "models": models,
        "target": "alvo_minutos_v2",
        "max_minutes": max_minutes,
        "pump_rate_mm_per_min": pump_rate,
        "train_period": [str(train.time.min()), str(train.time.max())],
        "test_period": [str(test.time.min()), str(test.time.max())],
        "train_events": int(len(train)),
        "test_events": int(len(test)),
        "target_definition": "min(deplecao_mm_antes / vazao_bomba_mm_por_min, tempo_max_bomba_min)",
        "note": "Dados simulados; vazão deve ser calibrada para a bomba real.",
    }
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    model_path = MODEL_DIR / "random_forest_v2.joblib"
    joblib.dump(artifact, model_path)

    report = {
        "versao": "Random Forest Regressor v2",
        "alvo": artifact["target"],
        "definicao_alvo": artifact["target_definition"],
        "vazao_simulada_mm_por_min": pump_rate,
        "tempo_maximo_min": max_minutes,
        "quantidade_eventos_treino": int(len(train)),
        "quantidade_eventos_teste": int(len(test)),
        "periodo_treino": artifact["train_period"],
        "periodo_teste": artifact["test_period"],
        "metricas": metric_report,
        "observacoes": [
            "A regressão só é aplicada quando a decisão de irrigar é positiva.",
            "A versão reserva não utiliza os dois atributos de previsão de chuva.",
            "A avaliação usa divisão temporal; os eventos do teste não entram no treino.",
            "Os dados e a vazão são simulados; não constituem validação de campo.",
        ],
    }
    with (REPORT_DIR / "metricas_random_forest_v2.json").open("w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    comparison = pd.DataFrame([
        {"modelo": k, **v} for k, v in metric_report.items()
    ])
    comparison.to_csv(REPORT_DIR / "comparacao_modelos_v2.csv", index=False)

    print("Treinamento do modelo v2 concluído.")
    print(f"Eventos de irrigação: treino={len(train)} | teste={len(test)}")
    print(f"Alvo variável: {events.alvo_minutos_v2.min():.2f} a {events.alvo_minutos_v2.max():.2f} minutos")
    print("\nMétricas (teste temporal):")
    print(comparison.to_string(index=False))
    print(f"\nModelo salvo: {model_path}")
    print(f"Relatório salvo: {REPORT_DIR / 'metricas_random_forest_v2.json'}")


if __name__ == "__main__":
    main()
