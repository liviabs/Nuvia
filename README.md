# Nuvia — Sistema Inteligente de Irrigação Automatizada

**UFV · Campus Rio Paranaíba · SIN 323 – Inteligência Artificial · 2026/2**  
**Orientadora:** Larissa Ferreira Rodrigues Moreira

**Equipe:** Stefanne Vitória Pereira Dias (dados e modelo de IA) · Lívia Borges Silva (backend e comunicação) · Anne Teixeira Silva (interface, firmware e validação)

## Visão geral

O **Nuvia** é uma prova de conceito de irrigação inteligente que utiliza dados de umidade do solo e do ar, informações meteorológicas e modelos de aprendizado de máquina para apoiar decisões sobre **quando irrigar e por quanto tempo**.

O sistema combina modelos Random Forest com regras independentes de segurança. O produtor pode acompanhar as decisões em um painel web, selecionar o modo manual e acionar a parada de emergência.

**Estado do projeto:** simulação de 90 dias baseada em clima histórico real (Open-Meteo/ERA5) e protótipo físico com ESP32, sensor de umidade do solo, DHT11 e bomba, integrado ao backend e ao painel em testes funcionais. **Ainda não há validação agronômica em campo.**

## Como funciona

1. O dispositivo virtual ou físico coleta dados do solo e do ambiente.
2. As leituras são enviadas por MQTT ao backend.
3. O backend consulta as informações climáticas e os modelos de IA.
4. Regras de segurança validam a decisão antes de qualquer acionamento.
5. Leituras, decisões e eventos são armazenados em SQLite.
6. O painel Streamlit apresenta o estado do sistema, o histórico e os controles disponíveis.

```text
ESP32 / dispositivo virtual
          |
          | leitura e status (MQTT)
          v
      Mosquitto
          |
          v
     Backend FastAPI <---- clima e previsão
          |
          +----> Random Forest v1 e v2
          |
          +----> regras de segurança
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

## O papel da inteligência artificial

| Elemento | Descrição |
|---|---|
| **RF v1 — classificação** | Estima se a irrigação deve acontecer. |
| **RF v2 — regressão** | Estima a duração da irrigação em minutos. |
| **Entradas** | Umidade atual e defasagens, chuva acumulada, previsão de chuva, temperatura, umidade do ar, radiação, hora, dia do ano e tempo desde a última irrigação. |
| **Saídas** | Decisão, duração estimada e justificativa registrada pelo backend. |
| **Contingência** | Sem previsão, utiliza o modelo reserva quando aplicável; sem modelo ou dados climáticos suficientes, pode recorrer à regra de limiar. |

Os modelos foram treinados com dados gerados por um simulador de solo baseado no balanço hídrico FAO-56, considerando feijão em solo franco-arenoso. A divisão temporal utiliza dados de 2023 a 2025 para treino e 2026 para teste.

## Resultados da simulação

Resultados de três janelas de 90 dias no período de teste de 2026:

| Janela | Cronograma fixo* | Regra de limiar | Nuvia (RF) |
|---|---:|---:|---:|
| J1 chuvosa | 448,5 mm · 0 h | 65,4 mm · 21 h | **36,2 mm · 33 h** |
| J2 transição | 448,5 mm · 0 h | 162,9 mm · 0 h | 164,0 mm · 2 h |
| J3 seca → chuva | 448,5 mm · 9 h | 228,2 mm · 69 h | **181,9 mm · 37 h** |

\*Cronograma fixo: hipótese de comparação de 13 minutos a cada quatro dias. Os valores de estresse representam horas de estresse hídrico segundo os critérios do simulador.

- **RF v1:** F1 de 0,21, recall de 69,2% e precisão de 12,4% para a classe "irrigar" (26 positivos no teste).
- **RF v2:** MAE de aproximadamente 0,10 minuto e R² de 0,996 (26 eventos).
- Nas janelas avaliadas, o Nuvia aplicou de 59% a 92% menos água que o cronograma fixo.
- O RF não foi consistentemente superior à regra de limiar: na janela J1, por exemplo, economizou água, mas apresentou 33 horas de estresse, contra 21 horas da regra de limiar.
- Um cenário em que o modelo aguardou chuva com o solo a 11,3% motivou a implementação de um veto de seca.

Os resultados completos e os cenários difíceis estão em `validacao/resultados/` e são discutidos em `docs/VETO_DE_SECA.md`.

## Segurança e uso responsável

- Limites aplicados no backend e no firmware: 30 minutos por ciclo, intervalo mínimo de seis horas e 60 minutos por dia.
- Modo manual e parada de emergência, incluindo botão físico no dispositivo.
- Dispositivo offline não recebe comando automático.
- Veto de seca opcional, configurável por variável de ambiente.
- O broker MQTT público utilizado em demonstrações não oferece privacidade: quem conhecer o prefixo dos tópicos pode ler e publicar mensagens. Troque o prefixo e prefira broker local autenticado fora da demonstração.

## Limitações

- O solo e as previsões usadas nos experimentos são simulados; a regra de limiar tem relação direta com o critério usado na construção dos rótulos do modelo.
- A avaliação demonstra o comportamento do protótipo em cenários simulados e testes funcionais, não desempenho agronômico em campo.
- Foi considerada uma cultura (feijão) e um tipo de solo (franco-arenoso).
- Sensores e vazão da bomba precisam ser calibrados para a instalação real.
- Falhas silenciosas de sensor travado ainda podem não ser identificadas.
- Previsões de chuva muito incorretas podem fazer o modelo adiar a irrigação.
- O veto por nível (≤ 14%) está implementado; a versão por persistência de 12 horas foi avaliada apenas em simulação.

## Como executar e reproduzir

Consulte os guias específicos:

- `COMO_RODAR.md` — instalação, execução do backend, painel, dispositivo virtual e demonstração.
- `CONTRATO_MQTT.md` — tópicos, mensagens e contrato de comunicação.
- `LEIA-ME_Anne.md` — painel, firmware e validação desenvolvidos na Parte C.

Comandos principais, a partir da raiz do projeto:

```bash
# Subir o ambiente virtual com Docker
docker compose --profile virtual up --build

# Executar a validação de 90 dias
python -m validacao.nuvia_validacao

# Executar a validação com veto de seca
python -m validacao.nuvia_validacao --veto

# Gerar figuras dos resultados
python -m validacao.gerar_figuras

# Executar os testes
python -m pytest -q tests
```

A documentação interativa da API fica em `http://localhost:8000/docs` quando o backend está em execução. O conjunto de testes registrado na versão atual do projeto contém 77 testes.

## Estrutura do repositório

| Diretório/arquivo | Conteúdo |
|---|---|
| `ia/` | Simulador de solo, dados climáticos, treinamento e modelos de IA. |
| `app/` | Backend FastAPI, decisão, segurança e integração. |
| `device/` | Dispositivo virtual. |
| `mosquitto/` | Configurações do broker MQTT. |
| `scripts/` | Inicialização, banco de dados, ACL e ferramentas auxiliares. |
| `painel/` | Painel Streamlit. |
| `firmware/` | Firmware ESP32/Wokwi. |
| `validacao/` | Experimentos, cenários e resultados de validação. |
| `backend_wokwi/` | Scripts e ajustes para demonstração com Wokwi/ESP32 e veto de seca. |
| `docs/` | Documentação complementar, pôster, roteiro, wireframe e veto de seca. |

## Créditos e referências

Dados climáticos históricos: Open-Meteo/ERA5 (CC BY 4.0; observar as condições de uso da fonte). Previsão alternativa: MET Norway.

Referências principais: Allen et al. (FAO-56, 1998); Breiman (Random Forests, 2001); Hersbach et al. (ERA5, 2020); Pedregosa et al. (scikit-learn, 2011).
