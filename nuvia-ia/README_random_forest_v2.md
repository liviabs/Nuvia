# Random Forest v2 – Regressão da duração da irrigação

## O que mudou
A v1 continua responsável por decidir **se** deve irrigar. A v2 acrescenta uma regressão que estima **quantos minutos** a bomba deve funcionar quando a decisão for positiva. Quando não deve irrigar, a função retorna `minutos: 0.0`.

## Atenção à premissa da simulação
No conjunto original, todos os 143 eventos positivos tinham exatamente 30 minutos. Isso ocorria porque a vazão antiga (0,5 mm/min) e o limite de 30 minutos saturavam todos os exemplos. Uma regressão treinada nesses rótulos só aprenderia a retornar 30.

Para gerar um alvo variável, foi adicionada em `config/config_cultura_solo.yaml` a premissa `regressao_duracao_v2.vazao_bomba_mm_por_min: 1.5`. O alvo é:

`minutos = min(deplecao_mm_antes / vazao_bomba_mm_por_min, tempo_max_bomba_min)`

Essa vazão é uma **hipótese de simulação**, não uma medição da bomba real. Deve ser aprovada pelo grupo e recalibrada quando houver dados do hardware. O tempo máximo de 30 minutos permanece como limite de segurança.

## Treinar
Na pasta `nuvia-ia`:

```powershell
py -m pip install pandas numpy pyyaml scikit-learn joblib
py src/treinar_modelo_v2.py
```

O treinamento usa os eventos `irrigar=True`, com divisão temporal igual à v1: treino até 31/12/2025 e teste de 01/01/2026 a 25/10/2026. A métrica principal é MAE em minutos. Também treina uma regressão reserva sem os atributos de previsão de chuva.

Arquivos gerados:
- `models/random_forest_v2.joblib`
- `reports/metricas_random_forest_v2.json`
- `reports/comparacao_modelos_v2.csv`

## Integração com o backend
A função mantém o formato de retorno da v1:

```python
from src.predict_v2 import predict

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
# {"irrigar": True/False, "prob": 0.0, "minutos": 0.0}
```

Se os dois atributos de previsão forem omitidos ou `None`, a regressão de duração reserva é usada. A classificação continua usando o classificador v1; atributos de previsão ausentes são imputados pela mediana aprendida no treinamento v1. A Lívia pode substituir a importação `src.predict_v1` por `src.predict_v2` mantendo o mesmo formato de resposta.

## Limitações
- A validação é temporal, mas usa dados simulados; não é validação em lavoura.
- Há poucos eventos positivos (117 no treino e 26 no teste), então o MAE deve ser interpretado com cautela.
- A vazão simulada precisa corresponder à bomba configurada no backend/dispositivo. Não usar em hardware real sem calibração e limites de segurança.
