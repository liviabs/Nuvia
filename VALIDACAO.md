# Validação — Metodologia, cenários e resultados

A validação da Parte C compara estratégias de irrigação em um ambiente simulado de 90 dias, utilizando a mesma física de solo/cultura para todas as estratégias.

## 1. Execução

```bash
python -m validacao.nuvia_validacao
python -m validacao.nuvia_validacao --filtro "falha,TRAVA"
python -m validacao.gerar_figuras
```

Experimento adicional com veto de seca:

```bash
python -m validacao.nuvia_validacao --veto
```

A execução completa leva aproximadamente 15 minutos. Os resultados são gravados em `validacao/resultados/`. O experimento reportado utiliza o mecanismo de decisão do backend (`app.decisao`), o modelo v2 de Stefanne e as regras de segurança do backend; portanto, avalia o sistema integrado simulado, e não uma reprodução independente simplificada.

## 2. Desenho experimental

A configuração documentada considera:

- Cultura: feijão.
- Solo: franco-arenoso.
- Física do solo: mesmo modelo de reservatório hídrico FAO-56 usado na Parte A.
- Horizonte de simulação: 90 dias por cenário.
- Estratégias: cinco estratégias comparadas.
- Janelas climáticas: três janelas.
- Cenários: nove combinações documentadas.
- Reinicialização: o ciclo de cada janela começa no dia 1.

As janelas J1–J3 de 2026 constituem o período de teste não visto no treinamento. A janela de seca de 2024 aparece no período de treinamento e serve como referência mais otimista, não como teste independente.

## 3. Estratégias e critérios

A irrigação por calendário fixo foi configurada para 13 minutos (aproximadamente 20 mm) às 6h, a cada quatro dias. A configuração foi dimensionada para demanda de pico e pode gerar excesso de irrigação no início do ciclo.

Critérios registrados:

- **Estresse hídrico:** hora em que o déficit de água atinge ou ultrapassa RAW, com ETc ajustada.
- **Estresse severo:** déficit igual ou superior a 90% da água disponível.
- **Irrigação desnecessária:** evento em que mais de 50% da água aplicada é perdida por drenagem, ou quando ocorre chuva real de pelo menos 2 mm nas seis horas seguintes.
- **Vazão simulada:** 1,5 mm/min.
- **Conversão de lâmina:** 1 mm corresponde a 10 m³/ha.

Essas definições são critérios do experimento simulado, não medições de campo.

## 4. Resultados e observações registradas

Os experimentos identificaram situações importantes para a discussão:

- Em cenários de previsão ruim, o classificador Random Forest pode deixar de irrigar durante períodos longos; foi registrado um cenário de 90 dias sem irrigação, com 1.380 horas de estresse e 1.069 horas de estresse severo.
- Um sensor travado em um valor aparentemente adequado não é necessariamente identificado pelo sistema atual. Foram observadas janelas de 41 a 51 horas de estresse em um cenário de cinco dias.
- Em seca prolongada, o Random Forest atrasou irrigações em relação à regra por limiar; foi registrado um cenário com 29 horas de estresse para o RF e menor atraso na regra por limiar.
- Esses resultados são compatíveis com o recall inferior a 1 do classificador v1 e reforçam a necessidade de proteções independentes do modelo.

A Parte C propôs estudar um **veto de seca** no backend: se a umidade permanecer abaixo de um gatilho por um número configurado de horas consecutivas, uma regra de segurança adicional pode impedir que a previsão/modelo mantenha a bomba desligada indefinidamente. O patch experimental foi mantido desativado por padrão; consulte `docs/VETO_DE_SECA.md` e compare resultados com e sem `--veto`.

Também foi identificado que o detector de travamento do sensor (`DETECTAR_TRAVAMENTO` em `calibracao.h`) gera alerta, mas sua integração com um alerta visível no painel ainda deve ser conferida.

## 5. Limitações metodológicas

A limitação central é que o solo e a cultura são simulados. Além disso, o classificador foi treinado com rótulos gerados pelo mesmo simulador e por uma regra de limiar estreitamente relacionada ao critério de irrigação. Portanto:

- A validação demonstra o comportamento do sistema em cenários simulados e sua resposta a situações difíceis.
- Ela não demonstra que a IA é superior a um agrônomo ou a um sistema de irrigação comercial em campo.
- Os resultados dependem dos parâmetros do solo, da cultura, da vazão e das regras do simulador.
- A previsão de chuva simulada pode não representar os erros reais das fontes meteorológicas em produção.
- A vazão de 1,5 mm/min é hipótese experimental e precisa ser medida para o hardware real.

Essas limitações devem aparecer no relatório, pôster e apresentação do projeto.

## 6. Recomendações para trabalhos futuros

1. Calibrar sensores de umidade em amostras de solo e comparar a estimativa com medições de referência.
2. Medir a vazão real da bomba e recalibrar a conversão de minutos para lâmina aplicada.
3. Executar piloto controlado em ambiente real, com acompanhamento técnico.
4. Melhorar a detecção de sensor travado e expor o alerta no painel.
5. Avaliar o veto de seca com métricas de consumo de água, estresse e falsos acionamentos.
6. Reavaliar os modelos com dados reais e validação temporal independente.
