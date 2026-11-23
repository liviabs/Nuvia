# Random Forest v1 – Nuvia

## Executar
Na pasta raiz `nuvia-ia`, execute:

```powershell
py src/simulador_solo.py
py src/gerar_previsao_ruidosa.py
py src/treinar_modelo_v1.py
```

Se faltar biblioteca:

```powershell
py -m pip install pandas numpy pyyaml scikit-learn joblib
```

## O que o treinamento faz
- Treina um Random Forest para prever `alvo_irrigar`.
- Usa divisão temporal definida em `config/config_cultura_solo.yaml`: treino até 31/12/2025 e teste de 01/01/2026 a 25/10/2026.
- Compara o Random Forest com dois baselines: classe majoritária e regra simples de umidade.
- Salva o modelo em `models/random_forest_v1.joblib`.
- Salva métricas em `reports/metricas_random_forest_v1.json` e comparação em `reports/comparacao_modelos_v1.csv`.

## Prevenção de vazamento de dados
O modelo NÃO usa `chuva_observada_proximas_6h_mm`, `irrigar`, `alvo_irrigar`, `minutos`, `irrigacao_mm`, `bomba`, `solo_pct` após a decisão ou `tendencia_solo_6h` (calculada após a decisão) ou `previsao_chuva_6h_*_erro_abs_mm` como atributos. Usa apenas atributos disponíveis no instante da decisão e a previsão simulada de chuva.

## Contrato para integração
Depois do treinamento, o backend pode chamar:

```python
from src.predict_v1 import predict

resultado = predict({
    "solo_pct_antes": 18.0,
    "temp_c": 27.0,
    "umid_ar_pct": 55.0,
    "radiacao_w_m2": 300.0,
    "chuva_mm": 0.0,
    "chuva_acum_24h_mm": 1.0,
    "solo_pct_lag_1h": 18.2,
    "solo_pct_lag_3h": 18.5,
    "solo_pct_lag_6h": 19.0,
    "hora": 14,
    "dia_ano": 120,
    "horas_desde_ultima_irrigacao": 10,
    "previsao_chuva_6h_leve_mm": 0.5,
    "previsao_chuva_6h_leve_sim": 0,
})
# {"irrigar": bool, "prob": float, "minutos": float}
```

**Limitação da v1:** `minutos` é provisório e fixo (30 minutos quando decide irrigar, 0 caso contrário), pois a regressão da duração será desenvolvida no modelo v2. A probabilidade é a saída do classificador, não uma garantia de que a irrigação seja agronomicamente correta. Como a classe positiva é rara, devem ser analisados especialmente recall, precisão, F1 e falsos positivos/falsos negativos, não apenas acurácia.
