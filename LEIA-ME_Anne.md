# Nuvia — frente C (Anne): Interface, Firmware e Validação

Esta pasta **soma** ao repositório `Nuvia-main` (Lívia + cópia do `ia/` da Stefanne). Nada do trabalho delas foi alterado.

```
Nuvia_Anne/
├── validacao/        # simulação de 90 dias: 5 estratégias, 3 janelas de clima, 9 cenários  (+ resultados/ prontos)
├── painel/app.py     # painel Streamlit ligado à API da Lívia
├── firmware/         # ESP32 (Arduino) + Wokwi (diagram.json) + PlatformIO + teste da lógica de segurança
├── docs/             # wireframe, texto de Resultados/Discussão do pôster
└── requirements-anne.txt
```
**Instalação:** este pacote já está integrado ao backend da Lívia. Rode `pip install -r requirements.txt` e `pip install -r requirements-anne.txt`. Passo a passo da demonstração em `COMO_RODAR.md`.

## O que foi feito × tarefas do cronograma
| Tarefa (Nuvia_divisao.pdf) | Onde | Estado |
|---|---|---|
| Wireframe do painel | `docs/WIREFRAME_PAINEL.md` | feito |
| Firmware no Wokwi (básico) e completo | `firmware/` | **testado no Wokwi** (compila, conecta ao broker, leitura, ligar/parar a bomba, limite de 30 min, emergência e recusa). Também testados (pela Anne): intervalo mínimo, sensor falho, botão de emergência físico e modo offline com regra local. Falta: integração com o backend |
| Painel web (tempo real, histórico, bomba, irrigações) | `painel/app.py` | feito e **testado contra a API real** da Lívia |
| Justificativa e controles (manual, emergência) | `painel/app.py` | feito e testado ponta a ponta |
| Esqueleto da validação + cenários difíceis + tabela final | `validacao/` | feito e **executado**; resultados em `validacao/resultados/` |

## Como rodar
**Validação (≈ 15 min no total; o RF é a parte lenta, ~30 s por estação):**
```bash
python -m validacao.nuvia_validacao              # janelas + cenários -> validacao/resultados/*.csv
python -m validacao.nuvia_validacao --filtro "falha,TRAVA"   # refaz só alguns cenários
python -m validacao.gerar_figuras                # figuras PNG para o pôster
```
Ela usa o **decisor real da Lívia** (`app.decisao`), o **modelo v2 da Stefanne** e as **regras de segurança do backend**; então o que é medido é o sistema, não uma cópia.

**Painel (com o backend no ar):**
```bash
docker compose --profile virtual up        # ou o que o README da Lívia indicar
streamlit run painel/app.py                # NUVIA_API, NUVIA_API_TOKEN, NUVIA_CAMPO por variável de ambiente
```
**Firmware:** no Wokwi, crie um projeto ESP32, cole os arquivos de `firmware/nuvia_esp32/` + `diagram.json` + `libraries.txt`.
**Antes:** troque `PREFIXO` em `config.h` por algo único (broker público!) e use o **mesmo** prefixo e broker no backend
(`NUVIA_PREFIXO`, `MQTT_HOST`). Para o dispositivo virtual publicar no mesmo broker use `--host broker.hivemq.com --prefixo <o seu>`.
Teste da lógica de segurança (roda no computador): `cd firmware && g++ -std=c++11 -I nuvia_esp32 teste_logica.cpp -o t && ./t`.

## O que eu NÃO consegui verificar (faça antes de apresentar)
1. **Firmware:** testado no Wokwi (conexão, leitura, ligar/parar, limite de 30 min, emergência, intervalo mínimo, sensor falho, botão físico e modo offline). Falta só a integração com o backend da Lívia. **Grave um vídeo curto e tire capturas** (plano B).
2. O painel foi testado com o Streamlit em modo de teste (sem navegador): **abra no navegador e veja o visual**.
3. O PubSubClient publica só com **QoS 0** (o contrato pede QoS 1 para `leitura`); a assinatura é QoS 1. Sem impacto na demonstração; citar como limitação.
4. O Wokwi só tem **DHT22**; o kit real usa **DHT11** (basta trocar `DHT_TIPO` em `config.h`).
5. O botão de emergência físico é **local** (vale mesmo sem rede) e avisa o backend por `modo_local:"emergencia"`; o contrato não tem um tópico dispositivo→backend específico para isso. Combine com a Lívia se quiser que apareça como evento no painel.

## Pontos para combinar com as colegas (achados da validação)
- **Lívia/Stefanne — proteção contra previsão errada.** Com previsão sempre errada o RF deixa de irrigar nos 90 dias (1380 h de estresse; 1069 severas).
  Sugestão: se o solo ficar abaixo do gatilho por X horas seguidas, irrigar mesmo com previsão de chuva ("veto de seca"). Não implementei porque é no backend/IA.
- **Lívia — falha silenciosa de sensor.** Sensor travado num valor "ok" não é detectado e o backend não irriga (41–51 h de estresse em 5 dias). O firmware tem detector
  (`DETECTAR_TRAVAMENTO` em `calibracao.h`), mas hoje a falha só vira alerta; considere um alerta no painel quando o sensor ficar "chapado".
- **Stefanne — recall do RF.** Na seca prolongada o RF atrasou irrigações (29 h de estresse vs 0 da regra de limiar), coerente com um recall < 1 da classe "irrigar".

## Ambiente de validação: suposições que você precisa saber explicar à banca
- Mesma física de solo/cultura do YAML da Stefanne (balde FAO-56) para **todas** as estratégias; planta = feijão, solo franco-arenoso, ciclo recomeçando no dia 1 de cada janela.
- Janelas J1–J3 (2026) estão no **período de teste** do modelo (não vistas no treino). A "seca de 2024" está no treino: serve só como referência otimista.
- **Cronograma fixo** = 13 min (≈ 20 mm) às 6 h a cada 4 dias, dimensionado para o pico de demanda. É um calendário razoável, não um espantalho; ainda assim rega demais no início do ciclo.
- **Estresse** = hora em que o déficit de água ≥ RAW (limite FAO-56, ajustado pela ETc). **Estresse severo** = déficit ≥ 90 % da água disponível.
- **Irrigação desnecessária** = a que perde > 50 % da água por drenagem **ou** foi seguida de ≥ 2 mm de chuva real nas 6 h seguintes.
- Bomba: 1,5 mm/min (mesma do modelo). 1 mm = 10 m³/ha.
- **Limitação central: o solo é simulado.** O Random Forest foi treinado com rótulos gerados pelo mesmo simulador, e a regra de limiar é praticamente o critério usado nos rótulos.
  Logo a validação mostra que o sistema funciona e se comporta bem nos casos difíceis, **não** que a IA superaria um agrônomo no campo.

## Adições posteriores
- `backend_wokwi/`: ajustes do lado da Lívia para integrar com o Wokwi (mesmo broker e prefixo) e **veto de seca** (patch pequeno, desligado por padrão, com testes).
- `docs/VETO_DE_SECA.md`: regra, resultados simulados e texto para a Discussão do pôster. `validacao/resultados/fig_veto.png`.
- `docs/ROTEIRO_DEMONSTRACAO.md`: passo a passo da apresentação.
- Rodar o experimento do veto: `python -m validacao.nuvia_validacao --veto` (≈ 15 min).
