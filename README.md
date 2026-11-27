# Nuvia — Sistema Inteligente de Irrigação

O **Nuvia** é um sistema acadêmico de irrigação inteligente que combina dados de umidade do solo, informações climáticas e modelos de aprendizado de máquina para apoiar decisões de irrigação. O sistema foi desenvolvido em três frentes integradas: dados e IA, backend e comunicação, e interface, firmware e validação.

> **Status:** protótipo acadêmico. Os resultados atuais são baseados em simulação. A aplicação em uma lavoura real depende de calibração dos sensores, medição da vazão da bomba e validação em campo.

## Objetivo

Reduzir decisões inadequadas de irrigação diante de variações climáticas e chuvas imprevisíveis, utilizando leituras de sensores e previsões meteorológicas para decidir quando irrigar e estimar a duração da irrigação.

## Como o sistema funciona

1. Um dispositivo virtual ou físico coleta dados do solo e do ambiente.
2. As leituras são enviadas por MQTT ao backend.
3. O backend consulta os dados climáticos e o modelo de IA.
4. Regras de segurança verificam se a irrigação pode ser executada.
5. A decisão, as leituras e os eventos são armazenados em SQLite.
6. O painel apresenta o estado do sistema e permite operações autorizadas.

```text
Dispositivo virtual / Wokwi / ESP32
              |
              | MQTT
              v
         Mosquitto
              |
              v
      Backend FastAPI
       |      |      |
       |      |      +--> Regras de segurança
       |      +---------> Clima e previsão
       +----------------> Modelos de IA
              |
              v
           SQLite
              |
              v
       API REST / CSV
              |
              v
       Painel Streamlit
```

## Partes do projeto

| Parte | Responsável | Responsabilidade |
|---|---|---|
| A — Dados e IA | Stefanne | Simulação do solo, preparação dos dados, treinamento e disponibilização dos modelos v1 e v2. |
| B — Backend e comunicação | Lívia | API, MQTT, integração com clima e IA, regras de segurança, controle da bomba e persistência. |
| C — Interface e validação | Anne | Painel Streamlit, firmware ESP32/Wokwi, cenários de validação e análise dos resultados. |

## Tecnologias

- **Python:** simulação, modelos, backend, validação e painel.
- **scikit-learn / joblib:** treinamento e armazenamento dos modelos.
- **FastAPI:** API do backend.
- **MQTT / Mosquitto:** comunicação entre dispositivo e backend.
- **SQLite:** armazenamento local.
- **Streamlit:** painel de acompanhamento.
- **ESP32 / Arduino / Wokwi:** firmware e simulação do dispositivo.
- **Docker Compose:** execução integrada do ambiente.

## Estrutura da documentação

- [`COMO_RODAR.md`](COMO_RODAR.md) — instalação, execução e demonstração.
- [`docs/IA.md`](docs/IA.md) — simulador, dados, modelos e contrato de predição.
- [`docs/BACKEND.md`](docs/BACKEND.md) — arquitetura do backend, MQTT, API, segurança e banco.
- [`docs/PAINEL_E_FIRMWARE.md`](docs/PAINEL_E_FIRMWARE.md) — painel, ESP32, Wokwi e integração.
- [`docs/VALIDACAO.md`](docs/VALIDACAO.md) — metodologia, cenários, métricas, resultados e limitações.

## Execução rápida — modo virtual

Na raiz do repositório, com Docker e Docker Compose instalados:

```bash
docker compose --profile virtual up --build
```

Depois, acesse a documentação interativa da API:

- http://localhost:8000/docs

Para iniciar o painel, em outro terminal:

```bash
pip install -r requirements-anne.txt
streamlit run painel/app.py
```

> Os caminhos e nomes dos arquivos podem variar conforme a organização final do repositório. Consulte `COMO_RODAR.md` e os arquivos de configuração antes de executar.

## Modos de operação

- **Virtual:** utiliza dispositivo virtual, tempo simulado e dados climáticos locais. É o modo recomendado para testes reproduzíveis e demonstrações sem hardware.
- **Hardware:** utiliza ESP32/Wokwi com o mesmo contrato de comunicação, relógio real e fontes meteorológicas externas. Exige configuração de segurança, calibração dos sensores e medição da vazão real da bomba.

A seleção do modo é feita pela variável `NUVIA_MODO`.

## Segurança e limitações importantes

- O modelo não comanda a bomba diretamente: o backend aplica regras de segurança antes de publicar qualquer comando.
- Há limites de duração por ciclo e por dia, intervalo mínimo entre irrigações, bloqueio por emergência e tratamento de leituras inválidas.
- Os modelos foram treinados com dados simulados; ainda não representam validação agronômica em campo.
- A vazão de 1,5 mm/min usada pelo modelo v2 é uma hipótese de simulação, não uma medição da bomba física.
- A integração do firmware Wokwi com o backend ainda possui pontos pendentes descritos em [`docs/PAINEL_E_FIRMWARE.md`](docs/PAINEL_E_FIRMWARE.md).

## Créditos e fontes de dados

Os dados climáticos históricos utilizados na simulação foram obtidos da API Historical Weather do Open-Meteo, com base em reanálise ERA5 e licença CC BY 4.0. O backend também prevê uso de Open-Meteo e MET Norway para dados meteorológicos em operação conectada. Consulte a documentação de cada fonte e mantenha as atribuições exigidas.

## Documentação

Comece por [`COMO_RODAR.md`](COMO_RODAR.md) para executar o projeto. Para entender a implementação, consulte os documentos específicos listados acima.
