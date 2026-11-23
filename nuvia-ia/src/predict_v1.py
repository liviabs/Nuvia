"""
Interface de inferência do Nuvia - Random Forest v1.

Contrato esperado pelo backend:
    from src.predict_v1 import predict
    resultado = predict({...})
    # {"irrigar": bool, "prob": float, "minutos": float}

A função aceita um dicionário com os atributos usados no treinamento.
A duração é provisória e fixa (30 min no cenário atual); o modelo v2 fará
a previsão de duração de forma específica.
"""
from pathlib import Path
import joblib
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = ROOT / "models" / "random_forest_v1.joblib"
_ARTIFACT = None


def _load_artifact():
    global _ARTIFACT
    if _ARTIFACT is None:
        if not MODEL_PATH.exists():
            raise FileNotFoundError(
                "Modelo não encontrado. Execute: py src/treinar_modelo_v1.py"
            )
        _ARTIFACT = joblib.load(MODEL_PATH)
    return _ARTIFACT


def predict(features: dict) -> dict:
    """Retorna decisão de irrigação, probabilidade e minutos estimados."""
    artifact = _load_artifact()
    names = artifact["feature_names"]
    missing = [name for name in names if name not in features]
    if missing:
        raise ValueError(f"Atributos ausentes para predict(): {missing}")

    row = pd.DataFrame([{name: features[name] for name in names}], columns=names)
    model = artifact["model"]
    probabilities = model.predict_proba(row)[0]
    positive_index = list(model.named_steps["rf"].classes_).index(1)
    probability = float(probabilities[positive_index])
    irrigate = probability >= float(artifact["threshold"])
    minutes = float(artifact["minutes_when_irrigating"]) if irrigate else 0.0
    return {
        "irrigar": bool(irrigate),
        "prob": round(probability, 6),
        "minutos": round(minutes, 2),
    }


if __name__ == "__main__":
    # Exemplo simples para validar o contrato após treinar o modelo.
    artifact = _load_artifact()
    example = {name: 0.0 for name in artifact["feature_names"]}
    example.update({
        "solo_pct_antes": 15.0,
        "temp_c": 27.0,
        "umid_ar_pct": 55.0,
        "horas_desde_ultima_irrigacao": 12,
        "previsao_chuva_6h_leve_mm": 0.0,
    })
    print("Exemplo predict():", predict(example))
