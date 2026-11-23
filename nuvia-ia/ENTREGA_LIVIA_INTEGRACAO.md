# Entrega da Parte 1 — Stefanne (Dados e Modelo de IA)

Este pacote contém a interface de inferência para a integração do backend do Nuvia.

## 1. Arquivos que a Lívia deve usar

- `src/predict_v2.py`: função `predict(features)` que deve ser chamada pelo backend.
- `models/random_forest_v1.joblib`: classificador que decide se deve irrigar.
- `models/random_forest_v2.joblib`: regressão que estima a duração em minutos, incluindo a versão reserva sem previsão de chuva.
- `config/config_cultura_solo.yaml`: configuração da cultura, solo e premissas do simulador.
- `reports/metricas_random_forest_v1.json`: avaliação do classificador e comparação com baselines.
- `reports/metricas_random_forest_v2.json` e `reports/comparacao_modelos_v2.csv`: avaliação da regressão de duração.

## 2. Como chamar no backend

Na raiz da pasta `nuvia-ia`:

```python
from src.predict_v2 import predict

resultado = predict(dados_sensores_e_clima)
```

O dicionário deve conter estes atributos:

| Campo | Significado |
|---|---|
| `solo_pct_antes` | Umidade do solo no momento da decisão, em porcentagem |
| `temp_c` | Temperatura do ar, em °C |
| `umid_ar_pct` | Umidade relativa do ar, em % |
| `radiacao_w_m2` | Radiação solar, em W/m² |
| `chuva_mm` | Chuva observada na hora, em mm |
| `chuva_acum_24h_mm` | Chuva acumulada nas últimas 24 h, em mm |
| `solo_pct_lag_1h` | Umidade do solo de 1 h antes, em % |
| `solo_pct_lag_3h` | Umidade do solo de 3 h antes, em % |
| `solo_pct_lag_6h` | Umidade do solo de 6 h antes, em % |
| `hora` | Hora do dia, de 0 a 23 |
| `dia_ano` | Dia do ano, de 1 a 366 |
| `horas_desde_ultima_irrigacao` | Horas desde a última irrigação |

Os campos `previsao_chuva_6h_leve_mm` e `previsao_chuva_6h_leve_sim` são opcionais em conjunto:

- Se os dois forem enviados com valores válidos, a função usa a regressão principal.
- Se forem omitidos ou enviados como `None`, a função usa a regressão reserva sem previsão.

Atenção: os outros atributos listados são obrigatórios. A função gera `ValueError` se algum estiver ausente.

## 3. Formato do retorno

```json
{
  "irrigar": true,
  "prob": 0.860385,
  "minutos": 18.44
}
```

- `irrigar`: decisão booleana do classificador.
- `prob`: probabilidade estimada para a classe positiva (`irrigar`).
- `minutos`: duração estimada pela regressão; será `0.0` quando `irrigar` for `false`.

A função apenas retorna a recomendação. O backend deve aplicar as regras de segurança do projeto antes de enviar qualquer comando ao dispositivo/bomba.

## 4. Instalação e teste

Na pasta `nuvia-ia`, instalar dependências:

```powershell
py -m pip install -r requirements.txt
```

Teste rápido:

```powershell
py src/predict_v2.py
```

Para testar explicitamente a função, use o exemplo abaixo no interpretador Python iniciado dentro da pasta `nuvia-ia`:

```python
from src.predict_v2 import predict

dados = {
    "solo_pct_antes": 18.39575,
    "temp_c": 31.4,
    "umid_ar_pct": 30.0,
    "radiacao_w_m2": 884.0,
    "chuva_mm": 0.0,
    "chuva_acum_24h_mm": 0.0,
    "solo_pct_lag_1h": 18.39575,
    "solo_pct_lag_3h": 18.5355,
    "solo_pct_lag_6h": 18.57125,
    "hora": 10,
    "dia_ano": 316,
    "horas_desde_ultima_irrigacao": 48,
    "previsao_chuva_6h_leve_mm": 0.0,
    "previsao_chuva_6h_leve_sim": 0
}
print(predict(dados))
```

Resultado verificado neste pacote:

```text
{'irrigar': True, 'prob': 0.860385, 'minutos': 18.44}
```

Para verificar o caminho reserva, remova os dois campos de previsão antes de chamar `predict(dados)`. Neste mesmo exemplo, o resultado também foi `{'irrigar': True, 'prob': 0.860385, 'minutos': 18.44}`.

## 5. Resultados e limitações que devem acompanhar a entrega

- A v1 continua responsável por decidir **se** deve irrigar; a v2 estima **quantos minutos** quando a decisão é positiva.
- Na avaliação da v2, foram usados 117 eventos positivos no treino e 26 no teste. O MAE reportado foi 0,1024 minuto para o modelo principal e 0,1024 minuto para o modelo reserva. O baseline da mediana teve MAE de 3,0876 minutos.
- A v1 tem classe positiva rara. No teste, a precisão para `irrigar` foi 0,1241 e o recall foi 0,6923; por isso, não se deve avaliar o classificador apenas pela acurácia.
- Os dados são simulados. A duração v2 usa vazão hipotética de 1,5 mm/min para gerar rótulos variáveis; isso não é uma medição da bomba real.
- Os modelos ainda não foram validados em lavoura nem calibrados com o hardware. Não devem comandar uma bomba real sem calibração e validação das proteções do backend.

## 6. Como reproduzir o treinamento

Na pasta `nuvia-ia`:

```powershell
py src/treinar_modelo_v1.py
py src/treinar_modelo_v2.py
```

Os arquivos `.joblib` já estão incluídos no pacote; a Lívia não precisa treinar novamente para fazer a integração inicial.
