"""Interface de inferência do Nuvia - classificação v1 + duração v2.

Contrato compatível com o backend:
    from src.predict_v2 import predict
    resultado = predict(features)
    # {"irrigar": bool, "prob": float, "minutos": float}

Se a previsão de chuva estiver disponível, usa a regressão principal. Se os
atributos de previsão estiverem ausentes ou None, usa a regressão reserva sem
previsão. A classificação continua sendo feita pelo classificador v1; quando
atributos de previsão faltarem, o pipeline v1 aplica sua imputação por mediana.
"""
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CLASSIFIER_PATH = ROOT / "models" / "random_forest_v1.joblib"
REGRESSOR_PATH = ROOT / "models" / "random_forest_v2.joblib"
_CLASSIFIER = None
_REGRESSOR = None


def _load_models():
    global _CLASSIFIER, _REGRESSOR
    if _CLASSIFIER is None:
        if not CLASSIFIER_PATH.exists():
            raise FileNotFoundError("Modelo v1 não encontrado. Execute py src/treinar_modelo_v1.py")
        _CLASSIFIER = joblib.load(CLASSIFIER_PATH)
    if _REGRESSOR is None:
        if not REGRESSOR_PATH.exists():
            raise FileNotFoundError("Modelo v2 não encontrado. Execute py src/treinar_modelo_v2.py")
        _REGRESSOR = joblib.load(REGRESSOR_PATH)
    return _CLASSIFIER, _REGRESSOR


def predict(features: dict) -> dict:
    """Prevê a decisão e, se necessário, os minutos de irrigação.

    Args:
        features: dicionário com os atributos do contrato v1. Os dois campos
            de previsão podem ser omitidos/None para acionar a regressão reserva.

    Returns:
        Dicionário com irrigar (bool), prob (float) e minutos (float).
        Quando irrigar=False, minutos será 0.0.
    """
    classifier, regressor = _load_models()
    classifier_names = classifier["feature_names"]
    missing = [name for name in classifier_names if name not in features and name not in {
        "previsao_chuva_6h_leve_mm", "previsao_chuva_6h_leve_sim"
    }]
    if missing:
        raise ValueError(f"Atributos ausentes para predict(): {missing}")

    row_values = {name: features.get(name, np.nan) for name in classifier_names}
    for name in ("previsao_chuva_6h_leve_mm", "previsao_chuva_6h_leve_sim"):
        if row_values.get(name) is None:
            row_values[name] = np.nan
    row = pd.DataFrame([row_values], columns=classifier_names)
    classifier_model = classifier["model"]
    probabilities = classifier_model.predict_proba(row)[0]
    positive_index = list(classifier_model.named_steps["rf"].classes_).index(1)
    probability = float(probabilities[positive_index])
    irrigate = probability >= float(classifier["threshold"])

    minutes = 0.0
    if irrigate:
        forecast_fields = ("previsao_chuva_6h_leve_mm", "previsao_chuva_6h_leve_sim")
        forecast_available = all(
            name in features and features[name] is not None and pd.notna(features[name])
            for name in forecast_fields
        )
        model_key = "principal" if forecast_available else "reserva_sem_previsao"
        model_info = regressor["models"][model_key]
        regression_row = pd.DataFrame(
            [{name: features.get(name, np.nan) for name in model_info["feature_names"]}],
            columns=model_info["feature_names"],
        )
        estimate = float(model_info["model"].predict(regression_row)[0])
        minutes = float(np.clip(estimate, 0, regressor["max_minutes"]))

    return {
        "irrigar": bool(irrigate),
        "prob": round(probability, 6),
        "minutos": round(minutes, 2),
    }


if __name__ == "__main__":
    example = {
        "solo_pct_antes": 18.0, "temp_c": 27.0, "umid_ar_pct": 55.0,
        "radiacao_w_m2": 300.0, "chuva_mm": 0.0, "chuva_acum_24h_mm": 1.0,
        "solo_pct_lag_1h": 18.2, "solo_pct_lag_3h": 18.5,
        "solo_pct_lag_6h": 19.0, "hora": 14, "dia_ano": 120,
        "horas_desde_ultima_irrigacao": 10,
        "previsao_chuva_6h_leve_mm": 0.5, "previsao_chuva_6h_leve_sim": 0,
    }
    print("Exemplo predict():", predict(example))
