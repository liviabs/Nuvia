# Resultados e Discussão do pôster — rascunho com números reais

> Gerado de `validacao/resultados/*.csv`. **Todos os resultados são de simulação** (solo e previsão simulados, clima histórico real do Open-Meteo/ERA5). Diga isso no pôster.

## Figuras prontas (validacao/resultados/)
- `fig_curvas_J2.png` — umidade do solo ao longo de 90 dias por estratégia (a figura mais clara para o pôster).
- `fig_janelas.png` — água, horas de estresse e perda por drenagem nas 3 janelas.
- `fig_cenarios.png` — cenários difíceis.

## 1. Resultados — 3 janelas de 90 dias (clima real, previsão leve)
Mesmo clima, mesma planta e mesma bomba para todas as estratégias. Janelas J1–J3 são do período de teste do modelo.

**J1 chuvosa (jan-mar/26)** — chuva no período: 815 mm

| Estratégia            |   Água (mm) |   Irrigações |   Horas de estresse |   Irrig. desnecessárias |   Água perdida (mm) |
|:----------------------|------------:|-------------:|--------------------:|------------------------:|--------------------:|
| Sem irrigação         |         0   |            0 |                  41 |                       0 |                 0   |
| Cronograma fixo       |       448.5 |           23 |                   0 |                      19 |               349.3 |
| Limiar                |        65.4 |            2 |                  21 |                       1 |                 0   |
| Limiar + previsão     |        65.4 |            2 |                  21 |                       1 |                 0   |
| Random Forest (Nuvia) |        36.2 |            1 |                  33 |                       0 |                 0   |

**J2 transição (abr-jul/26)** — chuva no período: 100 mm

| Estratégia            |   Água (mm) |   Irrigações |   Horas de estresse |   Irrig. desnecessárias |   Água perdida (mm) |
|:----------------------|------------:|-------------:|--------------------:|------------------------:|--------------------:|
| Sem irrigação         |         0   |            0 |                1380 |                       0 |                 0   |
| Cronograma fixo       |       448.5 |           23 |                   0 |                      12 |               240.6 |
| Limiar                |       162.9 |            5 |                   0 |                       0 |                 0   |
| Limiar + previsão     |       163.1 |            5 |                   0 |                       0 |                 0   |
| Random Forest (Nuvia) |       164   |            5 |                   2 |                       0 |                 0.2 |

**J3 seca→chuva (jul-out/26)** — chuva no período: 199 mm

| Estratégia            |   Água (mm) |   Irrigações |   Horas de estresse |   Irrig. desnecessárias |   Água perdida (mm) |
|:----------------------|------------:|-------------:|--------------------:|------------------------:|--------------------:|
| Sem irrigação         |         0   |            0 |                1619 |                       0 |                 0   |
| Cronograma fixo       |       448.5 |           23 |                   9 |                      14 |               224   |
| Limiar                |       228.2 |            7 |                  69 |                       1 |                 0   |
| Limiar + previsão     |       228.1 |            7 |                  72 |                       0 |                 0   |
| Random Forest (Nuvia) |       181.9 |            6 |                  37 |                       0 |                 0.1 |

**Seca de 2024 (VISTA no treino)** — chuva no período: 0 mm

| Estratégia            |   Água (mm) |   Irrigações |   Horas de estresse |   Irrig. desnecessárias |   Água perdida (mm) |
|:----------------------|------------:|-------------:|--------------------:|------------------------:|--------------------:|
| Sem irrigação         |         0   |            0 |                1702 |                       0 |                 0   |
| Cronograma fixo       |       448.5 |           23 |                  17 |                       8 |               134.8 |
| Limiar                |       325.7 |           10 |                  32 |                       0 |                 0   |
| Limiar + previsão     |       325.7 |           10 |                  32 |                       0 |                 0   |
| Random Forest (Nuvia) |       325.8 |           11 |                   3 |                       0 |                 1   |

*"Sem irrigação" (referência): J1 41 h, J2 1380 h (1069 severas), J3 1619 h (686 severas) de estresse.*

### Leitura honesta dos números
- **Água:** as três estratégias com sensor usam **50–65 % menos água que o melhor cronograma fixo** nas janelas J2 (≈164 vs 448 mm) e J3 (≈182–228 vs 448 mm) e perdem quase nada por drenagem (o cronograma perde 224–349 mm). O cronograma fixo quase não tem estresse, **porque rega demais**: o ganho do sensor está na água, não no estresse.
- **O Random Forest não é claramente melhor que a regra de limiar.** Em J2 os dois são equivalentes (164 vs 163 mm; RF com 2 h de estresse contra 0). Em J3 o RF usou ~20 % menos água (182 vs 228 mm) com menos horas de estresse (37 vs 69–72). Em J1 (chuvosa) o RF usou menos água (36 vs 65 mm) mas teve mais estresse (33 vs 21 h).
- **A previsão de chuva praticamente não mudou nada** (limiar vs limiar + previsão: diferenças ≤ 0,2 mm em J2; 0 irrigações evitadas). Em janelas com chuva espaçada a previsão pouco muda a decisão.

## 2. Resultados — cenários difíceis (janela J2, 90 dias)
As falhas de sensor e conexão duram 120 h e começam 6 h antes da 2ª irrigação **de cada estratégia** (para que a falha caia onde a irrigação seria necessária).

| Cenário                           | Estratégia            |   Água (mm) |   Horas de estresse |   Horas de estresse severo |   Água perdida (mm) |
|:----------------------------------|:----------------------|------------:|--------------------:|---------------------------:|--------------------:|
| Base (previsão leve)              | Cronograma fixo       |         448 |                   0 |                          0 |                 241 |
| Base (previsão leve)              | Limiar                |         163 |                   0 |                          0 |                   0 |
| Base (previsão leve)              | Limiar + previsão     |         163 |                   0 |                          0 |                   0 |
| Base (previsão leve)              | Random Forest (Nuvia) |         164 |                   2 |                          0 |                   0 |
| Previsão com erro forte           | Cronograma fixo       |         448 |                   0 |                          0 |                 241 |
| Previsão com erro forte           | Limiar                |         163 |                   0 |                          0 |                   0 |
| Previsão com erro forte           | Limiar + previsão     |         163 |                   0 |                          0 |                   0 |
| Previsão com erro forte           | Random Forest (Nuvia) |         164 |                   2 |                          0 |                   0 |
| Previsão totalmente errada        | Cronograma fixo       |         448 |                   0 |                          0 |                 241 |
| Previsão totalmente errada        | Limiar                |         163 |                   0 |                          0 |                   0 |
| Previsão totalmente errada        | Limiar + previsão     |          90 |                1003 |                        417 |                   0 |
| Previsão totalmente errada        | Random Forest (Nuvia) |           0 |                1380 |                       1069 |                   0 |
| Previsão indisponível             | Cronograma fixo       |         448 |                   0 |                          0 |                 241 |
| Previsão indisponível             | Limiar                |         163 |                   0 |                          0 |                   0 |
| Previsão indisponível             | Limiar + previsão     |         163 |                   0 |                          0 |                   0 |
| Previsão indisponível             | Random Forest (Nuvia) |         164 |                   2 |                          0 |                   0 |
| Seca prolongada                   | Cronograma fixo       |         448 |                   0 |                          0 |                 190 |
| Seca prolongada                   | Limiar                |         261 |                   0 |                          0 |                   0 |
| Seca prolongada                   | Limiar + previsão     |         262 |                   0 |                          0 |                   0 |
| Seca prolongada                   | Random Forest (Nuvia) |         262 |                  29 |                          0 |                   0 |
| Sensor de solo falha (5 dias)     | Cronograma fixo       |         448 |                   0 |                          0 |                 241 |
| Sensor de solo falha (5 dias)     | Limiar                |         170 |                  41 |                          0 |                   0 |
| Sensor de solo falha (5 dias)     | Limiar + previsão     |         170 |                  42 |                          0 |                   0 |
| Sensor de solo falha (5 dias)     | Random Forest (Nuvia) |         177 |                  49 |                          0 |                   0 |
| Sensor TRAVA e não avisa (5 dias) | Cronograma fixo       |         448 |                   0 |                          0 |                 241 |
| Sensor TRAVA e não avisa (5 dias) | Limiar                |         170 |                  41 |                          0 |                   0 |
| Sensor TRAVA e não avisa (5 dias) | Limiar + previsão     |         170 |                  42 |                          0 |                   0 |
| Sensor TRAVA e não avisa (5 dias) | Random Forest (Nuvia) |         175 |                  51 |                          0 |                   0 |
| Perda de conexão (5 dias)         | Cronograma fixo       |         448 |                   0 |                          0 |                 241 |
| Perda de conexão (5 dias)         | Limiar                |         163 |                   0 |                          0 |                   0 |
| Perda de conexão (5 dias)         | Limiar + previsão     |         163 |                   0 |                          0 |                   0 |
| Perda de conexão (5 dias)         | Random Forest (Nuvia) |         164 |                   2 |                          0 |                   0 |
| Sensor de solo ruidoso (σ=1 pp)   | Cronograma fixo       |         448 |                   0 |                          0 |                 241 |
| Sensor de solo ruidoso (σ=1 pp)   | Limiar                |         290 |                   0 |                          0 |                 109 |
| Sensor de solo ruidoso (σ=1 pp)   | Limiar + previsão     |         294 |                   0 |                          0 |                 110 |
| Sensor de solo ruidoso (σ=1 pp)   | Random Forest (Nuvia) |         186 |                  36 |                          0 |                  18 |

### O que dizer sobre cada cenário
- **Previsão com erro forte / indisponível:** sem efeito mensurável; o modelo reserva (sem previsão) mantém o mesmo desempenho do modelo principal.
- **Previsão totalmente errada (pior caso):** é o **risco principal**. Se a previsão avisa chuva o tempo todo, o RF deixa de irrigar (0 mm; 1380 h de estresse) e a regra "limiar + previsão" também sofre. A regra de limiar pura não é afetada. *Mitigação sugerida:* "veto de seca" (irrigar se o solo ficar abaixo do gatilho por X horas, ignorando a previsão).
- **Seca prolongada (sem chuva):** nenhuma estratégia tem estresse severo; o RF tem 29 h de estresse leve contra 0 da regra de limiar (irrigações um pouco tardias).
- **Sensor falha (detectada) e sensor trava (não detectada):** ≈ 41–51 h de estresse (~2 dias) para todas as estratégias, nenhuma severa; o sistema não irriga sem leitura válida, e a falha silenciosa é pior por não gerar alerta. O firmware tem um detector de travamento opcional.
- **Perda de conexão:** sem impacto mensurável: o dispositivo cai para a regra local de limiar com os mesmos limites de segurança.
- **Sensor ruidoso (σ = 1 ponto percentual, média de 5 sementes):** a regra de limiar passa a irrigar cedo demais e **perde 109 mm** por drenagem (290 mm usados); o RF usa 185 mm e perde 18 mm, mas com 36 h de estresse. É o cenário em que o RF mostra vantagem de água, com custo de estresse.

## 3. Discussão (limitações, riscos e uso responsável)
1. **Validação simulada e circular.** O solo é um simulador (balde FAO-56); o RF foi treinado com rótulos gerados por ele, e a regra de limiar replica o critério dos rótulos. O resultado mostra consistência do sistema, não eficácia em campo. Próximo passo: recalibrar com dados reais do hardware (exportação CSV do backend).
2. **Previsão simulada.** O erro da previsão é sintético (leve/forte); não usamos previsões históricas reais.
3. **Uma cultura, um solo** (feijão, franco-arenoso); não generaliza sem recalibração.
4. **Janelas curtas.** 3 janelas de 90 dias não cobrem a variabilidade interanual; diferenças pequenas (poucas horas de estresse) não são conclusivas.
5. **Falhas de sensor** são o ponto mais frágil: sem leitura válida o sistema não irriga. Em campo, redundância de sensores e alertas são necessários.
6. **Segurança e supervisão humana:** limites de bomba (30 min por ciclo, 6 h de intervalo, 60 min/dia) aplicados no backend **e** no firmware; modo manual; parada de emergência (inclusive botão físico). A IA recomenda, mas o produtor pode assumir o controle.
7. **Privacidade e dados:** o sistema não coleta dados pessoais; broker público do Wokwi é aberto, por isso usamos prefixo exclusivo e nada sensível.
8. **Atribuição:** dados de clima do Open-Meteo (CC BY 4.0, uso não comercial).
