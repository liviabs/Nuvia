# Nuvia — Sistema Inteligente de Irrigação Automatizada

UFV · Campus Rio Paranaíba · SIN 323 – Inteligência Artificial (2026/2) · Orientadora: Larissa Ferreira Rodrigues Moreira

**Equipe:** Stefanne Vitória Pereira Dias (dados e modelo de IA) · Lívia Borges Silva (backend e comunicação) · Anne Teixeira Silva (interface, firmware e validação)

## Visão geral

A irrigação por calendário ou "a olho" pode aplicar água além da necessidade da cultura ou deixar o solo em estresse. O Nuvia lê a umidade do solo e
do ar, consulta a previsão de chuva e usa um **Random Forest** para decidir **quando e por quantos minutos irrigar**. A decisão passa por **regras de
segurança**, pode ser assumida pelo produtor (**modo manual** e **parada de emergência**) e é explicada em um **painel web** que mostra o motivo de cada decisão.

**Estado do projeto:** prova de conceito com (1) simulação de 90 dias sobre clima histórico real (Open-Meteo/ERA5) e (2) protótipo físico (ESP32, sensor de solo,
DHT11 e bomba) integrado ao backend e ao painel em teste funcional. **Não há validação agronômica em campo.**

## O papel da IA

| | |
|---|---|
| **Tarefa** | Random Forest v1 (classificação): irrigar ou não. Random Forest v2 (regressão): duração da irrigação, em minutos. |
| **Entradas** | Umidade do solo atual e defasagens (1, 3 e 6 h), tendência, chuva acumulada em 24 h, previsão de chuva, temperatura e umidade do ar, radiação, hora, dia do ano e tempo desde a última irrigação. |
| **Saídas** | Decisão (irrigar / não irrigar), minutos de bomba e o motivo em texto, que aparece no painel. |
| **Reserva** | Sem previsão de chuva, usa um modelo reserva; sem modelo ou clima, usa a regra de limiar. |
| **Dados e treino** | Clima horário Open-Meteo/ERA5 (01/10/2023 a 25/10/2026) alimenta um simulador de solo (feijão, solo franco-arenoso, FAO-56). Treino temporal 2023–2025, teste em 2026. |

## Como funciona

```
sensor de solo + DHT11 (ESP32) --leitura--> MQTT (Mosquitto) --> backend (FastAPI) --> modelos RF v1 + v2 (pasta ia/)
          bomba <--comando-- (limites de segurança no firmware) <-- segurança <-- previsão do tempo (Open-Meteo)
                                                        backend --> SQLite --> painel web (Streamlit)
```

## Resultados (simulação de 90 dias; água aplicada · horas de estresse)

| Janela | Cronograma fixo* | Limiar | Nuvia (RF) |
|---|---|---|---|
| J1 chuvosa | 448,5 mm · 0 h | 65,4 mm · 21 h | **36,2 mm** · 33 h |
| J2 transição | 448,5 mm · 0 h | 162,9 mm · 0 h | 164,0 mm · 2 h |
| J3 seca → chuva | 448,5 mm · 9 h | 228,2 mm · 69 h | **181,9 mm** · 37 h |

\*Cronograma fixo é uma hipótese de comparação: 13 min a cada 4 dias. As janelas J1–J3 estão no período de teste do modelo (2026).

- **Modelo (teste temporal):** RF v1, classe "irrigar": F1 0,21, recall 69,2 %, precisão 12,4 % (26 positivos). RF v2: MAE 0,10 min, R² 0,996 (26 eventos).
- O Nuvia aplicou **59 % a 92 % menos água** que o cronograma fixo. Frente ao limiar, o RF **não é consistentemente superior**: em J1 economizou água, mas teve 33 h de estresse (contra 21 h).
- Na integração, o modelo esperou chuva com o solo a 11,3 % (perto do ponto de murcha). Isso motivou o **veto de seca** (`docs/VETO_DE_SECA.md`).
- Cenários difíceis (previsão errada, seca prolongada, sensor falho ou travado, perda de conexão, sensor ruidoso): `validacao/resultados/tabela_cenarios.csv`.

## Segurança e uso responsável

- Limites no backend **e** no firmware: 30 min por ciclo, 6 h de intervalo mínimo e 60 min por dia.
- Modo manual, parada de emergência (inclusive botão físico no dispositivo) e dispositivo offline sem comando automático.
- Veto de seca (opcional): irriga se o solo estiver muito seco, mesmo que o modelo mande esperar.
- Sem dados pessoais. O broker MQTT público é aberto: quem souber o prefixo dos tópicos consegue ler e publicar; o repositório é privado e o prefixo deve ser trocado fora da demonstração.

## Limitações

- Solo e previsão de chuva são **simulados**; a regra de limiar replica o critério usado nos rótulos do modelo (validação circular). O teste no protótipo é funcional, não agronômico.
- Uma cultura (feijão) e um solo (franco-arenoso); sensores e vazão da bomba precisam de calibração.
- Falha silenciosa de sensor (travado sem aviso) não é detectada; previsão de chuva sempre errada pode fazer o modelo deixar de irrigar.
- Veto por nível (≤ 14 %) implementado; a versão por persistência (12 h) foi apenas simulada.

## Como rodar e reproduzir

- **Execução** (backend, painel, Wokwi e protótipo físico): [`COMO_RODAR.md`](COMO_RODAR.md) · **Contrato MQTT:** [`CONTRATO_MQTT.md`](CONTRATO_MQTT.md)
- **Validação de 90 dias:** `python -m validacao.nuvia_validacao` (≈ 15 min) e `python -m validacao.nuvia_validacao --veto`; figuras: `python -m validacao.gerar_figuras`
- **Testes:** `python -m pytest -q tests` (77 testes)

## Estrutura do repositório

| Pasta | Conteúdo |
|---|---|
| `ia/` | Simulador de solo (FAO-56), dados de clima, treino e modelos (Stefanne) |
| `app/`, `device/`, `mosquitto/`, `scripts/` | Backend FastAPI, MQTT, banco e dispositivo virtual (Lívia; detalhes abaixo) |
| `painel/`, `firmware/`, `validacao/` | Painel Streamlit, firmware do ESP32/Wokwi e validação de 90 dias (Anne; ver [`LEIA-ME_Anne.md`](LEIA-ME_Anne.md)) |
| `backend_wokwi/` | Scripts para subir o backend com o dispositivo (Wokwi ou ESP32) e com o veto de seca |
| `docs/` | Pôster, roteiro da demonstração, veto de seca, wireframe do painel e textos de apoio |

## Créditos e atribuição

Dados de clima: Open-Meteo/ERA5 (CC BY 4.0, uso não comercial); previsão alternativa: MET Norway. Referências: Allen et al. (FAO-56, 1998), Breiman (Random Forests, 2001),
Hersbach et al. (ERA5, 2020), Pedregosa et al. (scikit-learn, 2011).

---

## Backend e comunicação (Parte B) · Lívia

Recebe leituras (MQTT), busca clima/previsão, consulta o modelo da Stefanne, aplica as regras de segurança,
comanda a bomba e guarda tudo (SQLite). Entrega endpoints ao painel da Anne e CSVs para retreino.

```
dispositivo (virtual | Wokwi | ESP32) --leitura--> Mosquitto --> backend (FastAPI)
                                       <--comando--                 |-- clima (CSV | Open-Meteo/MET)
                                       --status/ack-->              |-- modelo v1+v2 (pasta ia/)
                                                                    |-- segurança -> SQLite -> /api/*
```

## Dois modos (`NUVIA_MODO`)

| | `virtual` (teste) | `hardware` (ESP32 real) |
|---|---|---|
| Dispositivo | `device/dispositivo_virtual.py` (malha fechada: o solo responde à bomba) | ESP32 / Wokwi, mesmo contrato |
| Tempo | simulado (`ts` da leitura) | real (NTP) |
| Clima e previsão | CSV da parte A (previsão ruidosa `leve`/`forte`), 100% offline | Open-Meteo → MET Norway → último cache |
| Vazão da bomba | 1,5 mm/min (a do modelo v2) | **medir** e definir `NUVIA_VAZAO_REAL_MM_MIN` |
| Broker | Mosquitto local sem senha | Mosquitto com senha + ACL (`mosquitto.hardware.conf`) |

O código do backend é o mesmo; só muda configuração. O ajuste de vazão é `minutos_reais = minutos_modelo × (1,5 / vazão_real)`.

Os scripts de `backend_wokwi/` usam `NUVIA_MODO=virtual` com broker público, por simplicidade na demonstração (um dispositivo por vez com o mesmo prefixo). Fora da demonstração, o modo `hardware` com Mosquitto local, senha e ACL é o recomendado.

## Como rodar

**Com Docker (um comando):** `docker compose --profile virtual up --build` → API em http://localhost:8000/docs

**Sem Docker:**
```bash
pip install -r requirements.txt
sudo apt install mosquitto && mosquitto -p 1883 &              # ou instalador do Windows
uvicorn app.main:criar_app --factory --port 8000
python -m device.dispositivo_virtual --seg-por-hora 0.25       # 90 dias em ~9 min
# cenários difíceis (horas simuladas): --falha-sensor 240:290 --offline 500:540
# começar perto de uma irrigação:      --inicio-hora 900 --umidade-inicial 0.65
```
Testes: `python -m pytest -q tests` (77 testes; o de integração com o modelo real leva ~1 min).

**Sem Docker, um comando (plano B):** `python -m scripts.iniciar --dispositivo` sobe Mosquitto (se estiver instalado) + API + dispositivo virtual.
`--demo` força clima do CSV (100% offline) e faz backup do banco antes; `--sem-broker` usa um broker que já existe.

**Banco (plano B):** `python -m scripts.banco backup` (rode antes da demo) · `restaurar` (volta o último backup) ·
`exemplo --dias 7` (recria o banco com dados de exemplo; o evento `dados_exemplo` marca que NÃO vêm do modelo v2).

**Hardware real:** (0) defina `NUVIA_API_TOKEN` (obrigatório: sem ele a API não sobe em `hardware`); (1) `mosquitto_passwd` para `backend` e `esp32` e `python -m scripts.gerar_acl` (gera o ACL para o `NUVIA_PREFIXO` escolhido; refaça se mudar o prefixo); (2) `NUVIA_MODO=hardware` e o compose
`docker-compose.hardware.yml`; (3) medir a vazão e definir `NUVIA_VAZAO_REAL_MM_MIN`; (4) rodar `python -m app.clima`
para pré-baixar a previsão; (5) o firmware calibra `solo_raw → solo_pct` (valor no ar e na água).

## Segurança (sempre depois da IA, `app/seguranca.py`)

- Emergência ativa bloqueia tudo (inclusive manual) e publica `parar` + `emergencia` retain.
- Tempo máximo por ciclo (30 min) e por dia (60 min); intervalo mínimo de 6 h (manual ignora só o intervalo).
- Sensor inválido/fora de faixa: sem decisão automática + evento `sensor_invalido`.
- Veto agronômico: solo ≥ capacidade de campo − 1 p.p. não irriga mesmo se o modelo pedir.
- **Veto de seca** (opcional, `NUVIA_VETO_SECA_PCT`; 0 = desligado): se o solo estiver nesse valor ou abaixo, irriga pela regra de limiar mesmo que o modelo mande esperar ou haja previsão de chuva. A decisão sai com `origem:"limiar"` e o motivo diz "VETO DE SECA". Ver `docs/VETO_DE_SECA.md`.
- Modelo ou clima indisponível → regra de limiar (`origem:"limiar"`); sem previsão → modelo reserva.
- Modo manual: IA decide e registra, mas não executa. Dispositivo offline: nenhum comando é enviado (vale também para a irrigação manual do painel).
- Leitura com sensor inválido não consome a hora: a próxima leitura boa da mesma hora ainda decide (a decisão `sensor_invalido` é registrada 1x por hora).
- **Sensor do ar = DHT11** (kit do grupo; no lugar do DHT22). `temp_c`/`umid_ar_pct` são atributos do modelo (~16 % da importância), mas o solo domina.
  O backend não muda de formato (mesmo JSON, °C e %UR); mudou a tolerância a falhas: leitura nula ou absurda do DHT11 reaproveita a última leitura válida
  de até 3 h (`NUVIA_AR_MAX_IDADE_H`); sem isso, a decisão cai na regra de limiar e o motivo diz quais atributos faltaram.
  O dispositivo virtual agora simula o DHT11 por padrão (`--sensor-ar dht11`: passo de 1, erro ±2 °C/±5 %UR, faixa 0–50 °C/20–90 %UR); `--sensor-ar ideal` volta aos valores exatos
  e `--falha-ar 100:130` simula o DHT11 falhando. Avaliação de impacto no modelo: `python -m scripts.avaliar_dht11 --cenario ideal|dht11|dht11-viesado` (~1 min cada).
- Relógio que volta (ex.: dispositivo virtual reiniciado com o banco antigo): a leitura mais de 2 h anterior à última decisão reinicia o marcador e gera o evento `relogio_voltou`. Dica de demo: `Remove-Item data\nuvia.db` (ou `python -m scripts.banco backup`) antes de reiniciar o dispositivo.
- A consulta de clima (rede) roda fora do lock: uma previsão lenta não atrasa emergência, manual nem modo.
- Cada decisão guarda `motivo` em texto, as features usadas e o bloqueio (se houve).

## Endpoints para a Anne

**Token:** `POST .../modo`, `POST .../manual/irrigar` e `POST .../emergencia` exigem o header `X-API-Key: <NUVIA_API_TOKEN>` quando o token está definido
(401 se faltar ou estiver errado). Os `GET` e a exportação CSV continuam abertos ao painel. Em modo `virtual` sem token tudo é aceito.
`GET /api/config` informa `api_exige_token`. O painel deve ler o token de variável de ambiente, nunca deixar no código nem no repositório (o Wokwi público expõe o código).

`GET /api/campos/{campo}/estado | leituras | decisoes | irrigacoes | eventos` ·
`POST .../modo {"modo":"auto|manual"}` · `POST .../manual/irrigar {"minutos":10}` · `POST .../emergencia {"ativa":true}` ·
`GET /api/config` · `GET /api/export/{leituras|decisoes|comandos|eventos}.csv` (para a Stefanne retreinar).

## Pontos para alinhar com a Stefanne

- **Vazão**: o YAML tem 0,5 mm/min no simulador e 1,5 na regressão v2. Qual vale para o hardware? O backend usa a da v2 como referência.
- **Lags**: no treino, `solo_pct_lag_kh` é a umidade *depois* da hora t−k, ou seja, o valor *antes* da hora t−k+1
  (`lag_1h` = umidade atual). O backend reproduz isso (conferido contra o CSV dela, diferença < 1e-6). Se ela corrigir o treino, mudar `montar_features`.
- **Classe rara**: precisão 0,12 / recall 0,69 na v1; por isso o veto e os limites acima são obrigatórios.
- **MAE da v2 ≈ 0,10 min** é quase perfeito porque o alvo é uma função determinística da depleção; não prova qualidade em campo.
- **scikit-learn**: modelos salvos na 1.8.0; `requirements.txt` fixa essa versão.
- Previsão do treino é simulada sobre ERA5; a de produção é Open-Meteo/MET, com erro de natureza diferente. Declarar no pôster.

## Limitação conhecida: fallback MET Norway

A MET só traz previsão futura: sem radiação (o decisor cai na regra de limiar, não no modelo reserva) e sem chuva passada (`chuva_acum_24h_mm`
sai subestimada). Serve como segurança, não como substituta do Open-Meteo. Troque `NUVIA_USER_AGENT` (padrão tem placeholder) antes de usá-la.

## Plano B (resumo)

Docker não roda → instalar Mosquitto + Python (SQLite é arquivo). Broker público ruim → Mosquitto local + dispositivo virtual.
API de previsão cai → cache com idade (> 6 h = indisponível → modelo reserva/limiar). Modelo quebra → regra de limiar.
Sem internet no dia → tudo local, `NUVIA_CLIMA=arquivo`. Banco corrompe → copiar `data/nuvia.db` antes da demo.
Atribuição: Open-Meteo (CC BY 4.0, uso não comercial) e MET Norway.
