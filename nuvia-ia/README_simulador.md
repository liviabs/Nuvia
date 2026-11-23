# Simulador de solo — Nuvia (Integrante A: Stefanne)

## Como executar

Na pasta raiz `nuvia-ia`:

```bash
pip install pandas numpy pyyaml
python src/simulador_solo.py
```

O script usa `config/config_cultura_solo.yaml` e `data/raw/clima_horario.csv`.

## Arquivos gerados

- `data/processed/dados_simulados.csv`: simulação horária de todo o histórico climático.
- `data/processed/dados_simulados_90_dias.csv`: primeiro ciclo de 90 dias (2.160 horas), para a validação da Anne.

## Modelo do solo

É utilizado um modelo simplificado de reservatório na zona radicular:

- `TAW = 1000 × (capacidade_de_campo − ponto_de_murcha) × profundidade_da_raiz`.
- `RAW = p × TAW`, com ajuste de `p` pela ETc diária aproximada quando habilitado na configuração.
- `ETc = ET0 × Kc`.
- A chuva reduz a depleção; a evapotranspiração aumenta a depleção; a irrigação reduz a depleção.
- A umidade volumétrica é limitada entre o ponto de murcha e a capacidade de campo.

Com os parâmetros atuais, `TAW = 72 mm`. A vazão de 0,5 mm/min é uma premissa do simulador aprovada pelo grupo, mas deverá ser recalibrada no hardware conforme área irrigada e emissor.

## Rótulos e previsão

A coluna `alvo_irrigar` é um rótulo supervisionado. Ele é positivo quando a depleção alcança o RAW, respeitando o intervalo mínimo entre irrigações e quando a chuva realmente observada nas seis horas seguintes fica abaixo do limite configurado. A chuva futura observada é usada apenas para construir o rótulo-oráculo; não deve ser usada como atributo de entrada do modelo. A previsão ruidosa será criada separadamente para representar a previsão disponível no momento da decisão.

## Umidade em porcentagem e integração

`solo_pct` é a umidade volumétrica estimada pelo simulador multiplicada por 100 (por exemplo, 0,174 m³/m³ = 17,4%). Não é a leitura bruta do sensor. Na integração com ESP32, a equipe deverá calibrar `solo_raw` para produzir uma estimativa comparável. O campo `solo_pct` foi incluído para atender ao contrato de leitura acordado com Anne e Lívia.

## Limitação importante para a etapa de IA

Neste primeiro resultado, a classe `irrigar` é rara (143 de 26.904 horas). O treinamento deverá usar divisão temporal e tratar o desbalanceamento, por exemplo com `class_weight="balanced"`, além de reportar recall e F1 da classe positiva. Não se deve alterar os rótulos apenas para aumentar artificialmente a quantidade de positivos.

## Fonte dos dados climáticos

Open-Meteo Historical Weather API (reanálise ERA5), com atribuição CC BY 4.0, conforme indicado na configuração do projeto.

## Previsão ruidosa de chuva (etapa seguinte)

Depois de gerar a simulação do solo, execute:

```powershell
py src/gerar_previsao_ruidosa.py
```

O script cria dois cenários de previsão para a chuva acumulada nas próximas 6 horas:

- `leve`: erro multiplicativo menor na quantidade prevista;
- `forte`: erro multiplicativo maior na quantidade prevista.

Nos dois cenários também são simulados falsos alarmes e chuvas não previstas. A semente aleatória (`semente: 42`) deixa os resultados reproduzíveis. São gerados `dados_com_previsao_ruidosa.csv` e `dados_com_previsao_ruidosa_90_dias.csv` em `data/processed`.

**Importante para o treinamento:** use `previsao_chuva_6h_leve_mm` ou `previsao_chuva_6h_forte_mm` como atributo, conforme o experimento. Não use `chuva_observada_proximas_6h_mm` nem as colunas `*_erro_abs_mm` como atributos, pois elas dependem do futuro e causariam vazamento de dados.
