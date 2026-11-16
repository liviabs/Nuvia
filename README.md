# Nuvia — Parte B (Backend e Comunicação) · Lívia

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
Testes: `python -m pytest -q tests` (69 testes; o de integração com o modelo real leva ~1 min).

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
