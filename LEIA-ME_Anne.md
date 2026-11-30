# Nuvia — frente C (Anne): Interface, Firmware e Validação

Esta frente reúne o painel web, o firmware do ESP32 (Wokwi e protótipo físico) e o ambiente de validação de 90 dias. Ela usa o backend da Lívia e o modelo da Stefanne
(pasta `ia/`) sem reimplementá-los.

```
validacao/        # simulação de 90 dias: 5 estratégias, 3 janelas de clima, 9 cenários difíceis, estudo do veto (+ resultados/)
painel/           # painel Streamlit ligado à API do backend (app.py, assets/ com o logo)
firmware/         # ESP32 (Arduino) + Wokwi (diagram.json) + PlatformIO + teste da lógica de segurança
backend_wokwi/    # scripts para subir o backend com o dispositivo e o veto de seca
docs/             # wireframe, roteiro da demonstração, veto de seca, textos de apoio ao pôster
requirements-anne.txt
```
**Instalação:** `pip install -r requirements.txt` e `pip install -r requirements-anne.txt`. Passo a passo da demonstração em [`COMO_RODAR.md`](COMO_RODAR.md).

## Entregas e estado
| Item | Onde | Estado |
|---|---|---|
| Wireframe do painel | `docs/WIREFRAME_PAINEL.md` | feito |
| Firmware (Wokwi e ESP32 real) | `firmware/` | testado no Wokwi (conexão, leitura, ligar/parar, limite de 30 min, emergência, intervalo mínimo, sensor falho, botão físico, modo offline) e no **protótipo físico**, integrado ao backend e ao painel |
| Painel web (tempo real, histórico, bomba, irrigações, decisões com motivo) | `painel/app.py` | feito; testado contra a API real e em uso com o protótipo |
| Controles (modo manual, irrigação manual, parada de emergência) | `painel/app.py` | feito e testado ponta a ponta |
| Validação de 90 dias, cenários difíceis e tabela final | `validacao/` | executada; resultados em `validacao/resultados/` |
| Veto de seca | `app/config.py`, `app/decisao.py`, `docs/VETO_DE_SECA.md` | implementado (por nível, desligado por padrão) com testes; a versão por persistência foi apenas simulada |

## Como rodar
**Validação (≈ 15 min no total; o RF é a parte lenta, ~30 s por estação):**
```bash
python -m validacao.nuvia_validacao              # janelas + cenários -> validacao/resultados/*.csv
python -m validacao.nuvia_validacao --filtro "falha,TRAVA"   # refaz só alguns cenários
python -m validacao.nuvia_validacao --veto       # compara o RF com e sem o veto de seca
python -m validacao.gerar_figuras                # figuras PNG para o pôster
```
Ela usa o **decisor real do backend** (`app.decisao`), o **modelo v2** e as **regras de segurança**; o que é medido é o sistema, não uma cópia.

**Painel (com o backend no ar):** `python -m streamlit run painel/app.py` (`NUVIA_API`, `NUVIA_API_TOKEN` e `NUVIA_CAMPO` por variável de ambiente).

**Firmware:** no Wokwi, crie um projeto ESP32 e cole os arquivos de `firmware/nuvia_esp32/` + `diagram.json` + `libraries.txt`; no protótipo físico, veja `COMO_RODAR.md` (seção 5).
Use o **mesmo** prefixo e broker no firmware (`config.h`) e no backend (`NUVIA_PREFIXO`, `MQTT_HOST`). O dispositivo virtual publica no mesmo broker com `--host broker.hivemq.com --prefixo <prefixo>`.
Teste da lógica de segurança do firmware (roda no computador): `cd firmware && g++ -std=c++11 -I nuvia_esp32 teste_logica.cpp -o t && ./t`.

## Limitações conhecidas
1. O PubSubClient publica com **QoS 0**; o contrato pede QoS 1 para `leitura`. A assinatura é QoS 1.
2. O Wokwi só tem **DHT22**; o protótipo usa **DHT11** (`DHT_TIPO` em `config.h`).
3. O botão de emergência físico é **local** (vale mesmo sem rede) e avisa o backend por `modo_local:"emergencia"`; o contrato não tem um tópico dispositivo→backend específico para isso.
4. A validação é **simulada**: solo e previsão são simulados, e a regra de limiar replica o critério usado nos rótulos do modelo. O teste no protótipo é funcional, não agronômico.
5. Sensor, vazão da bomba e limite de tempo precisam de calibração com o hardware.

## Achados da validação
- **Previsão sempre errada:** o RF deixa de irrigar nos 90 dias (1380 h de estresse; 1069 severas). O veto de seca por nível (≤ 14 %) reduz para 494 h e elimina o estresse severo; a versão por persistência (12 h) levou o estresse a 0 h nas simulações (`docs/VETO_DE_SECA.md`).
- **Sensor travado sem aviso:** não é detectado e o backend não irriga (41–51 h de estresse em 5 dias). O firmware tem um detector opcional (`DETECTAR_TRAVAMENTO` em `calibracao.h`), mas a falha hoje só vira alerta.
- **Seca prolongada:** o RF atrasou irrigações (29 h de estresse contra 0 da regra de limiar), coerente com o recall abaixo de 1 da classe "irrigar".
- **Estação chuvosa:** o RF aprendeu a esperar a chuva da tarde (em novembro, às 11 h, choveu ≥ 2 mm nas 6 h seguintes em 32 % dos casos do treino) e esperou mesmo com o solo a 11,3 %. Isso motivou o veto de seca.

## Premissas da validação
- Mesma física de solo e cultura do YAML da Stefanne (balde FAO-56) para **todas** as estratégias; planta = feijão, solo franco-arenoso, ciclo recomeçando no dia 1 de cada janela.
- As janelas J1–J3 (2026) estão no **período de teste** do modelo. A "seca de 2024" está no treino e serve só como referência otimista.
- **Cronograma fixo** = 13 min (≈ 20 mm) às 6 h, a cada 4 dias, dimensionado para o pico de demanda. É uma hipótese de comparação.
- **Estresse** = hora em que o déficit de água ≥ RAW (limite FAO-56, ajustado pela ETc). **Estresse severo** = déficit ≥ 90 % da água disponível.
- **Irrigação desnecessária** = a que perde mais de 50 % da água por drenagem ou foi seguida de ≥ 2 mm de chuva real nas 6 h seguintes.
- Bomba: 1,5 mm/min (a do modelo v2). 1 mm = 10 m³/ha.
- **Limitação central:** o Random Forest foi treinado com rótulos gerados pelo mesmo simulador. A validação mostra que o sistema funciona e se comporta bem nos casos difíceis; **não** mostra que a IA supera um agrônomo no campo.

## Documentos relacionados
- `docs/VETO_DE_SECA.md`: regra, resultados simulados e como testar com o sensor físico.
- `docs/ROTEIRO_DEMONSTRACAO.md`: passo a passo da apresentação e estrutura do pitch.
- `docs/POSTER_RESULTADOS_E_DISCUSSAO.md`: texto de apoio que originou as seções de Resultados e Discussão do pôster.
- `docs/NUVIA_poster.pdf`: pôster final.