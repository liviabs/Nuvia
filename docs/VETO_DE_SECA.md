# Veto de seca — o que é, quanto ajuda e como incluir no projeto

## Por que ele existe
Na integração com o Wokwi, em novembro, o solo chegou a **11,3 %** (o ponto de murcha é 11 %) e o modelo respondeu "não irrigar" (probabilidade 0,19).
Testando o modelo da Stefanne isoladamente, a probabilidade quase não muda entre 10 % e 15,5 % de umidade e depende da hora e da época do ano: nos dados de
treino, em novembro às 11 h choveu ≥ 2 mm nas 6 h seguintes em 32 % dos casos (em maio–julho, 1 %). O modelo **aprendeu a esperar a chuva da estação chuvosa**.
Nada no sistema impede, porém, que ele espere com a planta perto de murchar. O veto de seca é essa proteção: **uma regra simples, acima do modelo e da previsão**.

## A regra
Se a decisão normal for "não irrigar" **e** a condição do veto for verdadeira, irriga pela regra de limiar (repor até a capacidade de campo), **ignorando a previsão de chuva**.
Os limites de segurança (30 min por ciclo, 6 h de intervalo, 60 min/dia) continuam valendo depois.

Duas versões foram simuladas:
- **Por nível:** solo ≤ 14 % (≈ 3 pontos percentuais acima do ponto de murcha). Simples, sem histórico. **É a que está implementada no backend (patch em `backend_wokwi/veto_seca/`).**
- **Por persistência:** solo no gatilho (17,6 %) ou abaixo por **12 horas seguidas**. Dá ao modelo o primeiro direito de decidir, mas não deixa a espera virar estresse. *Só simulada;* implementar exige consultar o histórico de leituras no banco.

## Resultados (simulação de 90 dias, mesmo clima e planta para todas as estratégias)
Janelas J1–J3 são do período de teste do modelo; cenários na janela J2. Sensor ruidoso é média de 3 sementes.

| Caso                            | Estratégia                    |   Água (mm) |   Horas de estresse |   Horas de estresse severo |   Irrig. por veto |
|:--------------------------------|:------------------------------|------------:|--------------------:|---------------------------:|------------------:|
| J1 chuvosa (jan-mar/26)         | Limiar                        |          65 |                  21 |                          0 |                 0 |
| J1 chuvosa (jan-mar/26)         | Random Forest (Nuvia)         |          36 |                  33 |                          0 |                 0 |
| J1 chuvosa (jan-mar/26)         | RF + veto (nível 14%)         |          36 |                  33 |                          0 |                 0 |
| J1 chuvosa (jan-mar/26)         | RF + veto (persistência 12 h) |          33 |                  27 |                          0 |                 1 |
| J2 transição (abr-jul/26)       | Limiar                        |         163 |                   0 |                          0 |                 0 |
| J2 transição (abr-jul/26)       | Random Forest (Nuvia)         |         164 |                   2 |                          0 |                 0 |
| J2 transição (abr-jul/26)       | RF + veto (nível 14%)         |         164 |                   2 |                          0 |                 0 |
| J2 transição (abr-jul/26)       | RF + veto (persistência 12 h) |         156 |                   0 |                          0 |                 3 |
| J3 seca→chuva (jul-out/26)      | Limiar                        |         228 |                  69 |                          0 |                 0 |
| J3 seca→chuva (jul-out/26)      | Random Forest (Nuvia)         |         182 |                  37 |                          0 |                 0 |
| J3 seca→chuva (jul-out/26)      | RF + veto (nível 14%)         |         182 |                  37 |                          0 |                 0 |
| J3 seca→chuva (jul-out/26)      | RF + veto (persistência 12 h) |         179 |                  39 |                          0 |                 2 |
| Previsão totalmente errada      | Limiar                        |         163 |                   0 |                          0 |                 0 |
| Previsão totalmente errada      | Random Forest (Nuvia)         |           0 |                1380 |                       1069 |                 0 |
| Previsão totalmente errada      | RF + veto (nível 14%)         |         135 |                 494 |                          0 |                 3 |
| Previsão totalmente errada      | RF + veto (persistência 12 h) |         170 |                   0 |                          0 |                 5 |
| Seca prolongada                 | Limiar                        |         261 |                   0 |                          0 |                 0 |
| Seca prolongada                 | Random Forest (Nuvia)         |         262 |                  29 |                          0 |                 0 |
| Seca prolongada                 | RF + veto (nível 14%)         |         262 |                  29 |                          0 |                 0 |
| Seca prolongada                 | RF + veto (persistência 12 h) |         247 |                   0 |                          0 |                 2 |
| Sensor de solo ruidoso (σ=1 pp) | Limiar                        |         300 |                   0 |                          0 |                 0 |
| Sensor de solo ruidoso (σ=1 pp) | Random Forest (Nuvia)         |         186 |                  18 |                          0 |                 0 |
| Sensor de solo ruidoso (σ=1 pp) | RF + veto (nível 14%)         |         186 |                  18 |                          0 |                 0 |
| Sensor de solo ruidoso (σ=1 pp) | RF + veto (persistência 12 h) |         187 |                  18 |                          0 |                 0 |

![fig](../validacao/resultados/fig_veto.png)

### Leitura honesta
- **Veto por nível (14 %):** nas situações realistas **nunca foi acionado**, porque o RF já irriga antes de o solo chegar a 14 %. Resultado idêntico ao do RF. É uma **rede de segurança**, não uma melhoria de desempenho. No pior caso (previsão sempre errada) reduz o estresse de 1380 h para 494 h e **elimina o estresse severo** (1069 h → 0), mas não resolve.
- **Veto por persistência (12 h):** é o que **realmente funciona**. Com previsão sempre errada leva o estresse a **0 h** (169,6 mm de água, praticamente igual aos 162,9 mm da regra de limiar). Na seca prolongada leva de 29 h para **0 h** usando **menos água** (246,8 contra 261,7 mm). Na janela de transição J2, de 2 h para 0 h.
- **Custo:** praticamente nenhum em água. A exceção é J3, onde o estresse subiu de 37 para 39 h (+2 h). Sensor ruidoso: sem mudança relevante.
- **Sensibilidade (janela chuvosa J1):** com persistência de 6 h o sistema irriga mais (64,8 mm contra 32,7 mm); com 24 h o veto não chega a agir. O limite de 12 h é uma escolha, não uma verdade: **não foi otimizado**.

| Estratégia                    |   Água (mm) |   Irrigações |   Horas de estresse |   Irrig. por veto |
|:------------------------------|------------:|-------------:|--------------------:|------------------:|
| Random Forest (Nuvia)         |        36.2 |            1 |                  33 |                 0 |
| RF + veto (nível 14%)         |        36.2 |            1 |                  33 |                 0 |
| RF + veto (persistência 12 h) |        32.7 |            1 |                  27 |                 1 |
| RF + veto (nível 12.5%)       |        36.2 |            1 |                  33 |                 0 |
| RF + veto (nível 15.5%)       |        36.2 |            1 |                  33 |                 0 |
| RF + veto (persistência 6 h)  |        64.8 |            2 |                  26 |                 1 |
| RF + veto (persistência 24 h) |        36.2 |            1 |                  33 |                 0 |

## Para o pôster (Discussão)
> Na integração com o hardware simulado observamos que o modelo de IA esperava a chuva mesmo com o solo próximo do ponto de murcha, comportamento coerente com o seu treino
> (em novembro chove à tarde com frequência), mas arriscado para a cultura. Propusemos um "veto de seca", regra de segurança independente da IA. Em simulação, a versão por
> persistência (12 h abaixo do gatilho) eliminou o estresse no cenário de previsão sempre errada e na seca prolongada sem aumentar o consumo de água; a versão por nível,
> implementada no backend, atua como último recurso. A IA continua decidindo na maior parte do tempo; o veto limita o pior caso.

## Limitações
- Tudo é simulado; o veto foi escolhido **depois** de ver o problema, então há viés de seleção. Os valores (14 %, 12 h) não foram otimizados nem validados em campo.
- O "pior caso" de previsão sempre errada é extremo de propósito (teste de robustez), não uma estimativa realista.
- Em janelas muito chuvosas o veto pode irrigar quando a chuva estava a caminho (água desperdiçada); em J3 o efeito foi ligeiramente negativo.
- Não simulamos o veto por nível + persistência combinados.

## Como ativar no backend (veto por nível)
1. Neste pacote o veto **já está aplicado** em `app/config.py` e `app/decisao.py` (cópias de referência em `backend_wokwi/veto_seca/`; se a Lívia mexer nesses arquivos, aplique só o `veto_seca.patch`). **Combine com a Lívia:** são arquivos dela. A mudança é pequena e vem **desligada** por padrão.
2. Copie `backend_wokwi/veto_seca/tests/test_veto_seca.py` para `tests/` e rode `python -m pytest -q tests`. (Os 72 testes existentes e os 5 novos passaram aqui.)
3. Suba com `NUVIA_VETO_SECA_PCT=14` (o script `iniciar_wokwi_veto.ps1` já faz isso).
4. No painel, a decisão aparece destacada como **"Veto de seca"**. No MQTT ela sai com `origem:"limiar"`, que já está no contrato, e o texto do motivo diz "VETO DE SECA".
