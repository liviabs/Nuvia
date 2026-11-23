# Entrega – Integrante A (Stefanne)

## Random Forest v2 – Regressão da duração da irrigação

A etapa v2 complementa o classificador Random Forest v1. A v1 continua decidindo se deve irrigar; quando a decisão é positiva, a v2 estima a duração em minutos. Quando a decisão é negativa, a função retorna zero minuto.

### Implementação
- Script de treinamento: `src/treinar_modelo_v2.py`.
- Interface para o backend: `src/predict_v2.py`, função `predict(features)`.
- Classificador usado pela função: `models/random_forest_v1.joblib`.
- Artefato de regressão: `models/random_forest_v2.joblib`.
- Relatório de métricas: `reports/metricas_random_forest_v2.json`.
- Comparação: `reports/comparacao_modelos_v2.csv`.
- Modelo reserva sem atributos de previsão de chuva: incluído no mesmo artefato `.joblib` da v2.

### Resultado da avaliação temporal
- Eventos positivos no treino: 117.
- Eventos positivos no teste: 26.
- Janela configurada para treino: 01/10/2023 a 31/12/2025.
- Janela configurada para teste: 01/01/2026 a 25/10/2026.
- Datas efetivas dos eventos positivos usados no treino: 10/11/2023 10:00 a 29/11/2025 17:00.
- Datas efetivas dos eventos positivos usados no teste: 16/02/2026 17:00 a 04/09/2026 16:00.
- MAE do modelo principal: **0,1024 minuto**.
- MAE do modelo reserva sem previsão: **0,1024 minuto**.
- MAE do baseline que prevê a mediana do treino: **3,0876 minutos**.

### Premissa importante
No CSV original, todos os 143 eventos positivos estavam limitados a 30 minutos. Por isso, não seria possível aprender durações variáveis diretamente desse alvo. Para a v2 foi definido um alvo simulado calculado por `min(deplecao_mm_antes / vazao_bomba_mm_por_min, tempo_max_bomba_min)`, usando vazão de 1,5 mm/min e mantendo o limite máximo de 30 minutos.

A vazão de 1,5 mm/min é uma premissa de simulação, não uma medição da bomba. Precisa ser aprovada pelo grupo e calibrada para o equipamento real. O MAE baixo decorre de um alvo sintético diretamente relacionado à depleção/umidade do solo; portanto, não representa precisão comprovada em campo. O teste também contém somente 26 eventos positivos.

### Integração
A Lívia pode usar `from src.predict_v2 import predict`. O retorno mantém as chaves `irrigar`, `prob` e `minutos`, para reduzir alterações no backend. Sem os dois campos de previsão de chuva, a regressão reserva é selecionada automaticamente. Os demais atributos do contrato são obrigatórios; a lista completa está em `ENTREGA_LIVIA_INTEGRACAO.md`.

### Como reproduzir
Na pasta `nuvia-ia`, executar:

```powershell
py -m pip install -r requirements.txt
py src/treinar_modelo_v1.py
py src/treinar_modelo_v2.py
py src/predict_v2.py
```
