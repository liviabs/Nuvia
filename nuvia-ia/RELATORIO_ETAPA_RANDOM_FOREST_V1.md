# Entrega parcial – Integrante A (Stefanne)

## Random Forest v1
O primeiro classificador foi implementado, treinado e testado com divisão temporal:
- Treino: 01/10/2023 a 31/12/2025 (19.752 registros; 117 positivos).
- Teste: 01/01/2026 a 25/10/2026 (7.152 registros; 26 positivos).
- Comparação: Random Forest, baseline de classe majoritária e regra simples por umidade.
- Artefato: `models/random_forest_v1.joblib`.
- Métricas: `reports/metricas_random_forest_v1.json`.
- Tabela comparativa: `reports/comparacao_modelos_v1.csv`.
- Interface: `src/predict_v1.py`, função `predict(features: dict)`.

Atributos derivados após a decisão foram excluídos. Em particular, `tendencia_solo_6h` não entra no modelo porque a coluna atual foi calculada usando a umidade posterior à decisão.

## Resultado do teste atual
O Random Forest apresentou recall de 0,6923 e precisão de 0,1241 para a classe `irrigar`. Isso mostra que identificou 18 dos 26 casos positivos, mas também gerou 127 falsos positivos. O conjunto é muito desbalanceado (26 positivos em 7.152 registros de teste); portanto, acurácia sozinha não é uma boa medida.

## Limitação
A duração retornada pela v1 é provisória: 30 minutos quando a decisão é irrigar e 0 quando não é. A previsão de duração será implementada no modelo de regressão v2. A validação ainda é baseada em dados simulados, não em medições de campo.
