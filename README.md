# 🌱 Nuvia — Sistema Inteligente de Irrigação Automatizada

O **Nuvia** é um sistema de irrigação inteligente que utiliza sensores, dados climáticos e Inteligência Artificial para auxiliar na tomada de decisões sobre a irrigação do solo.

O projeto integra um simulador de condições do solo, modelos de Machine Learning, um backend responsável pelo processamento das informações e pela aplicação das regras de segurança, além da comunicação com dispositivos físicos ou virtuais.

O sistema foi desenvolvido em duas partes principais:

- **Parte A — Dados e Inteligência Artificial (Stefanne):** simulação do solo, preparação dos dados, treinamento e disponibilização dos modelos de Machine Learning.
- **Parte B — Backend e Comunicação (Lívia):** recebimento das leituras, integração com clima e modelos de IA, gerenciamento das decisões, aplicação das regras de segurança, comunicação com os dispositivos e armazenamento dos dados.

---

## 1. Arquitetura do projeto

O Nuvia utiliza uma arquitetura modular, na qual o dispositivo coleta informações do ambiente, o backend processa os dados e consulta os modelos de IA para gerar recomendações de irrigação.

```text
                    NUVIA — ARQUITETURA

       ┌──────────────────────────────┐
       │       DISPOSITIVO            │
       │   Virtual / Wokwi / ESP32    │
       │                              │
       │  Sensor de umidade do solo   │
       │  Sensor DHT11                │
       └──────────────┬───────────────┘
                      │ Leituras MQTT
                      ▼
       ┌──────────────────────────────┐
       │          MOSQUITTO           │
       │        Broker MQTT           │
       └──────────────┬───────────────┘
                      ▼
       ┌──────────────────────────────┐
       │           BACKEND            │
       │           FastAPI            │
       │                              │
       │  ┌────────────────────────┐  │
       │  │ Processamento dos dados│  │
       │  └────────────────────────┘  │
       │              │               │
       │  ┌───────────▼────────────┐  │
       │  │ Integração climática   │  │
       │  │ CSV / Open-Meteo / MET │  │
       │  └────────────────────────┘  │
       │              │               │
       │  ┌───────────▼────────────┐  │
       │  │ Modelos de IA         │  │
       │  │ Random Forest v1 + v2  │  │
       │  └────────────────────────┘  │
       │              │               │
       │  ┌───────────▼────────────┐  │
       │  │ Regras de segurança    │  │
       │  └────────────────────────┘  │
       │              │               │
       │  ┌───────────▼────────────┐  │
       │  │ SQLite                 │  │
       │  └────────────────────────┘  │
       └──────────────┬───────────────┘
                      │
              Comandos MQTT
                      ▼
       ┌──────────────────────────────┐
       │       BOMBA DE IRRIGAÇÃO     │
       └──────────────────────────────┘

                 API REST / CSV
                      │
                      ▼
              PAINEL DE MONITORAMENTO
```

### Fluxo de funcionamento

1. O dispositivo realiza a leitura dos sensores.
2. As informações são enviadas ao backend por meio do protocolo MQTT.
3. O backend obtém os dados climáticos e as previsões disponíveis.
4. Os dados são organizados no formato esperado pelo modelo de IA.
5. O classificador v1 decide se a irrigação é necessária.
6. Caso a decisão seja positiva, a regressão v2 estima a duração da irrigação.
7. O módulo de segurança verifica se a execução é permitida.
8. Se todas as condições forem atendidas, o backend envia o comando ao dispositivo.
9. As leituras, decisões, comandos e eventos são armazenados no banco SQLite.
10. O painel acessa as informações por meio da API REST.

---

## 2. Estrutura das partes do projeto

### Parte A — Simulador, dados e Inteligência Artificial

Responsável pela geração dos dados utilizados no treinamento e pela disponibilização dos modelos de Machine Learning.

**Simulador de solo**

O simulador utiliza um modelo simplificado de reservatório na zona radicular para representar as condições de umidade do solo ao longo do tempo.

São considerados:
- Capacidade de campo e ponto de murcha.
- Profundidade da raiz.
- Evapotranspiração.
- Precipitação.
- Irrigação.
- Depleção de água no solo.

O modelo utiliza as seguintes relações:

- `TAW = 1000 × (capacidade_de_campo − ponto_de_murcha) × profundidade_da_raiz`
- `RAW = p × TAW`
- `ETc = ET0 × Kc`

Com os parâmetros atuais, o TAW é de 72 mm.

A umidade volumétrica estimada pelo simulador é representada pela coluna `solo_pct`, expressa em porcentagem.

**Dados climáticos**

A fonte utilizada é a Open-Meteo Historical Weather API, baseada na reanálise ERA5, com atribuição CC BY 4.0.

**Previsão de chuva simulada**

São gerados dois cenários de previsão para as próximas seis horas:
- `leve`: menor erro multiplicativo na quantidade prevista.
- `forte`: maior erro multiplicativo na quantidade prevista.

Também são simulados falsos alarmes e chuvas não previstas. A semente aleatória 42 garante a reprodutibilidade dos resultados.

**Modelos de Machine Learning**

O projeto utiliza dois modelos Random Forest complementares:

| Modelo | Responsabilidade |
|---|---|
| Random Forest v1 | Classificação: decide se deve irrigar. |
| Random Forest v2 | Regressão: estima quantos minutos a irrigação deve durar. |

A v1 continua responsável pela decisão de irrigar. A v2 só estima a duração quando a classificação indica uma decisão positiva.

Quando não há previsão de chuva disponível, a função utiliza uma regressão reserva, treinada sem os atributos de previsão.

**Arquivos principais da IA**

| Arquivo | Descrição |
|---|---|
| `src/simulador_solo.py` | Simulação da umidade do solo. |
| `src/gerar_previsao_ruidosa.py` | Geração de previsões simuladas de chuva. |
| `src/treinar_modelo_v1.py` | Treinamento do classificador. |
| `src/treinar_modelo_v2.py` | Treinamento da regressão. |
| `src/predict_v2.py` | Interface de inferência utilizada pelo backend. |
| `models/random_forest_v1.joblib` | Modelo de classificação. |
| `models/random_forest_v2.joblib` | Modelo de regressão. |
| `config/config_cultura_solo.yaml` | Parâmetros da cultura e do solo. |
| `reports/` | Métricas e comparações dos modelos. |

### Parte B — Backend e comunicação

Responsável pela integração entre os dispositivos, os modelos de IA, os serviços climáticos e o painel de monitoramento.

**Tecnologias utilizadas**

- Python
- FastAPI
- MQTT
- Mosquitto
- SQLite
- Docker
- Open-Meteo
- MET Norway

**Principais responsabilidades**

- Receber leituras dos dispositivos via MQTT.
- Consultar dados climáticos e previsões meteorológicas.
- Preparar os atributos de entrada dos modelos de IA.
- Executar a inferência dos modelos v1 e v2.
- Aplicar regras de segurança antes de qualquer acionamento.
- Enviar comandos de irrigação aos dispositivos.
- Gerenciar os modos automático e manual.
- Registrar leituras, decisões, comandos e eventos no SQLite.
- Disponibilizar endpoints REST e exportações CSV para o painel e para o retreinamento dos modelos.

---

## 3. Modos de execução

O sistema possui dois modos principais, definidos pela variável de ambiente `NUVIA_MODO`.

| Característica | `virtual` | `hardware` |
|---|---|---|
| Dispositivo | Simulador virtual | ESP32 / Wokwi |
| Relógio | Simulado | Tempo real (NTP) |
| Clima | CSV da Parte A | Open-Meteo / MET Norway / cache |
| Broker | Mosquitto local sem senha | Mosquitto com autenticação e ACL |
| Vazão | 1,5 mm/min (referência da v2) | Deve ser medida e configurada |
| Finalidade | Testes e demonstrações | Operação com hardware real |

O código do backend é o mesmo nos dois modos. As diferenças são controladas pelas configurações de execução.

**Importante:** a vazão de 1,5 mm/min utilizada pelo modelo v2 é uma hipótese de simulação. No hardware real, é necessário medir a vazão da bomba e configurar `NUVIA_VAZAO_REAL_MM_MIN`.

O ajuste aplicado pelo backend é:

`minutos_reais = minutos_modelo × (1,5 / vazão_real)`

---

## 4. Instalação e execução

### 4.1. Execução com Docker

Na raiz do projeto, execute:

```bash
docker compose --profile virtual up --build
```

Após a inicialização, a documentação interativa da API estará disponível em:

http://localhost:8000/docs

### 4.2. Execução sem Docker

É necessário ter Python instalado e, para a comunicação MQTT, o Mosquitto.

**1. Instale as dependências do backend:**

```bash
pip install -r requirements.txt
```

**2. Instale e inicie o Mosquitto.**

No Ubuntu:

```bash
sudo apt install mosquitto
mosquitto -p 1883
```

No Windows, utilize o instalador oficial do Mosquitto.

**3. Inicie a API:**

```bash
uvicorn app.main:criar_app --factory --port 8000
```

**4. Inicie o dispositivo virtual:**

```bash
python -m device.dispositivo_virtual --seg-por-hora 0.25
```

Essa configuração simula 90 dias em aproximadamente nove minutos.

É possível configurar cenários específicos:

```bash
# Simular falha no sensor
--falha-sensor 240:290

# Simular dispositivo offline
--offline 500:540

# Iniciar próximo de uma irrigação
--inicio-hora 900 --umidade-inicial 0.65
```

**Alternativa — inicialização simplificada:**

```bash
python -m scripts.iniciar --dispositivo
```

Essa opção inicia o Mosquitto (se instalado), a API e o dispositivo virtual.

Parâmetros adicionais:

- `--demo`: força o uso do clima do CSV, funcionando offline, e realiza backup do banco antes da demonstração.
- `--sem-broker`: utiliza um broker que já esteja em execução.

---

## 5. Integração entre backend e Inteligência Artificial

A integração ocorre por meio da função `predict()`, disponibilizada no arquivo `nuvia-ia/src/predict_v2.py`.

O backend deve importar a função:

```python
from src.predict_v2 import predict

resultado = predict(dados_sensores_e_clima)
```

### 5.1. Atributos de entrada

O dicionário enviado ao modelo deve conter os seguintes atributos:

| Atributo | Significado |
|---|---|
| `solo_pct_antes` | Umidade do solo no momento da decisão (%) |
| `temp_c` | Temperatura do ar (°C) |
| `umid_ar_pct` | Umidade relativa do ar (%) |
| `radiacao_w_m2` | Radiação solar (W/m²) |
| `chuva_mm` | Chuva observada na hora (mm) |
| `chuva_acum_24h_mm` | Chuva acumulada nas últimas 24 horas (mm) |
| `solo_pct_lag_1h` | Umidade do solo de uma hora antes (%) |
| `solo_pct_lag_3h` | Umidade do solo de três horas antes (%) |
| `solo_pct_lag_6h` | Umidade do solo de seis horas antes (%) |
| `hora` | Hora do dia (0 a 23) |
| `dia_ano` | Dia do ano (1 a 366) |
| `horas_desde_ultima_irrigacao` | Horas desde a última irrigação |

Os seguintes atributos são opcionais em conjunto:

- `previsao_chuva_6h_leve_mm`
- `previsao_chuva_6h_leve_sim`

Se ambos forem enviados com valores válidos, a regressão principal será utilizada. Se forem omitidos ou enviados como `None`, será utilizada a regressão reserva, sem previsão de chuva.

Os demais atributos são obrigatórios. Caso algum esteja ausente, a função gera `ValueError`.

### 5.2. Formato do retorno

A função retorna um dicionário no seguinte formato:

```json
{
    "irrigar": true,
    "prob": 0.860385,
    "minutos": 18.44
}
```

| Campo | Descrição |
|---|---|
| `irrigar` | Decisão booleana do classificador. |
| `prob` | Probabilidade estimada para a classe positiva (irrigar). |
| `minutos` | Duração estimada pela regressão, em minutos. |

Quando `irrigar` for `false`, o campo `minutos` será `0.0`.

**Atenção:** o modelo apenas fornece uma recomendação. A decisão de executar a irrigação depende obrigatoriamente da aprovação do módulo de segurança do backend.

---

## 6. Segurança e regras de proteção

As regras de segurança são aplicadas após a inferência da IA, por meio do módulo `app/seguranca.py`.

O objetivo é impedir que uma recomendação incorreta, uma falha de comunicação ou uma leitura inválida provoque o acionamento indevido da bomba.

As principais proteções são:

| Regra | Comportamento |
|---|---|
| Emergência | Bloqueia todas as irrigações, inclusive manuais. |
| Tempo máximo por ciclo | 30 minutos. |
| Tempo máximo diário | 60 minutos. |
| Intervalo mínimo | 6 horas entre irrigações automáticas. |
| Sensor inválido | Bloqueia a decisão automática e registra o evento. |
| Solo próximo à capacidade de campo | Impede irrigação quando a umidade está a até 1 ponto percentual da capacidade de campo. |
| Modelo indisponível | Utiliza regra alternativa de limiar. |
| Clima indisponível | Utiliza a estratégia de fallback disponível. |
| Dispositivo offline | Não envia comandos. |
| Modo manual | Registra a recomendação da IA, mas não executa automaticamente. |

Outras proteções implementadas:

- Leituras inválidas não consomem a hora de decisão. Uma leitura válida posterior ainda pode gerar uma decisão para aquela hora.
- A emergência publica os comandos `parar` e `emergencia` com retenção MQTT.
- O processamento de consultas climáticas ocorre fora do lock, evitando atrasos em operações de emergência e comandos manuais.
- Cada decisão registra o motivo, os atributos utilizados e eventuais bloqueios.

### Sensor de temperatura e umidade do ar

O projeto utiliza o sensor DHT11, conforme o kit disponível para o grupo.

Os atributos `temp_c` e `umid_ar_pct` são utilizados pelos modelos de IA.

Quando uma leitura do DHT11 é nula ou apresenta valores fora da faixa esperada, o backend pode reutilizar a última leitura válida, desde que tenha até três horas de idade (`NUVIA_AR_MAX_IDADE_H`).

Caso não exista uma leitura válida disponível, a decisão utiliza a regra de limiar.

O dispositivo virtual também simula o comportamento do DHT11 por padrão.

Parâmetros disponíveis:

```bash
# Simulação do DHT11
--sensor-ar dht11

# Valores ideais
--sensor-ar ideal

# Simular falha do sensor de ar
--falha-ar 100:130
```

A avaliação do impacto das falhas do sensor pode ser executada com:

```bash
python -m scripts.avaliar_dht11 --cenario ideal
python -m scripts.avaliar_dht11 --cenario dht11
python -m scripts.avaliar_dht11 --cenario dht11-viesado
```

---

## 7. API e integração com o painel

O backend disponibiliza endpoints REST para que o painel de monitoramento consulte informações e controle o funcionamento do sistema.

### Endpoints de consulta

| Endpoint | Descrição |
|---|---|
| `GET /api/config` | Consulta as configurações do sistema. |
| `GET /api/campos/{campo}/estado` | Consulta o estado atual do campo. |
| `GET /api/campos/{campo}/leituras` | Consulta o histórico de leituras. |
| `GET /api/campos/{campo}/decisoes` | Consulta as decisões da IA. |
| `GET /api/campos/{campo}/irrigacoes` | Consulta o histórico de irrigações. |
| `GET /api/campos/{campo}/eventos` | Consulta os eventos registrados. |

### Endpoints de controle

| Método | Endpoint | Descrição |
|---|---|---|
| POST | `/api/.../modo` | Alterna entre os modos automático e manual. |
| POST | `/api/.../manual/irrigar` | Solicita irrigação manual. |
| POST | `/api/.../emergencia` | Ativa ou desativa a emergência. |

Exemplos de requisições:

```json
{
    "modo": "auto"
}
```

```json
{
    "minutos": 10
}
```

```json
{
    "ativa": true
}
```

### Exportação de dados

O backend também disponibiliza arquivos CSV para análise e retreinamento dos modelos.

| Endpoint | Conteúdo |
|---|---|
| `GET /api/export/leituras.csv` | Histórico de leituras. |
| `GET /api/export/decisoes.csv` | Histórico de decisões. |
| `GET /api/export/comandos.csv` | Histórico de comandos. |
| `GET /api/export/eventos.csv` | Histórico de eventos. |

### Autenticação

Quando `NUVIA_API_TOKEN` estiver configurado, as operações de alteração de estado exigem o cabeçalho:

```http
X-API-Key: <NUVIA_API_TOKEN>
```

As operações protegidas incluem:

- Alteração do modo de operação.
- Solicitação de irrigação manual.
- Ativação ou desativação da emergência.

As operações GET e exportações CSV permanecem abertas ao painel.

O painel deve obter o token por variável de ambiente, nunca armazená-lo diretamente no código-fonte ou no repositório.

No modo `virtual`, sem token configurado, as operações são aceitas sem autenticação.

---

## 8. Banco de dados e gerenciamento

O projeto utiliza SQLite para armazenar os dados de funcionamento do sistema.

São registrados:

- Leituras dos sensores.
- Decisões dos modelos de IA.
- Comandos enviados aos dispositivos.
- Irrigações realizadas.
- Eventos e ocorrências.
- Motivos das decisões e bloqueios de segurança.

O banco utilizado fica em:

```text
data/nuvia.db
```

### Backup e restauração

O projeto possui comandos para gerenciamento do banco:

```bash
# Criar backup
python -m scripts.banco backup

# Restaurar o último backup
python -m scripts.banco restaurar

# Gerar dados de exemplo para sete dias
python -m scripts.banco exemplo --dias 7
```

Os dados de exemplo são identificados pelo evento `dados_exemplo` e não representam resultados produzidos pelo modelo v2.

---

## 9. Treinamento dos modelos e reprodução dos experimentos

Os modelos já treinados estão incluídos no pacote da Parte A. Portanto, não é necessário executar novamente o treinamento para realizar a integração inicial com o backend.

Caso seja necessário reproduzir os experimentos, execute os comandos na pasta `nuvia-ia`.

**1. Instalar as dependências:**

```bash
py -m pip install -r requirements.txt
```

**2. Executar o simulador:**

```bash
py src/simulador_solo.py
```

**3. Gerar as previsões simuladas de chuva:**

```bash
py src/gerar_previsao_ruidosa.py
```

**4. Treinar o classificador v1:**

```bash
py src/treinar_modelo_v1.py
```

**5. Treinar a regressão v2:**

```bash
py src/treinar_modelo_v2.py
```

Os arquivos gerados incluem os modelos `.joblib` e os relatórios de avaliação disponíveis na pasta `reports/`.

### Prevenção de vazamento de dados

O treinamento utiliza divisão temporal:

- Treinamento: até 31/12/2025.
- Teste: de 01/01/2026 até 25/10/2026.

Não são utilizados atributos que dependem de informações futuras, como chuva observada nas próximas seis horas, duração da irrigação ou umidade posterior à decisão.

A previsão simulada de chuva representa a informação disponível no instante da decisão.

---

## 10. Resultados dos modelos de Inteligência Artificial

### Random Forest v1 — Classificação

O classificador é responsável por determinar se a irrigação deve ser realizada.

A classe positiva é rara, representando 143 ocorrências em 26.904 horas simuladas no conjunto original.

Na avaliação do modelo:

| Métrica | Resultado |
|---|---:|
| Precisão da classe irrigar | 0,1241 |
| Recall da classe irrigar | 0,6923 |

A baixa precisão indica que existem falsos positivos, enquanto o recall mostra a capacidade do modelo de identificar uma parcela significativa dos eventos positivos.

Por isso, a avaliação não deve considerar apenas a acurácia. Precisão, recall, F1-score e falsos positivos/falsos negativos são especialmente importantes.

### Random Forest v2 — Regressão

A regressão estima a duração da irrigação quando o classificador indica que ela é necessária.

Foram utilizados:

- 117 eventos positivos no treinamento.
- 26 eventos positivos no teste.

| Modelo | MAE |
|---|---:|
| Regressão principal | 0,1024 minuto |
| Regressão reserva | 0,1024 minuto |
| Baseline da mediana | 3,0876 minutos |

O erro médio absoluto (MAE) é apresentado em minutos.

Embora os resultados sejam favoráveis em relação ao baseline, o desempenho deve ser interpretado com cautela, pois os dados e os rótulos são simulados.

---

## 11. Limitações e considerações importantes

O Nuvia ainda possui limitações que devem ser consideradas durante os testes e a apresentação do projeto.

**Dados simulados:** os modelos foram treinados e avaliados com dados simulados, não representando ainda uma validação em lavoura real.

**Vazão da bomba:** a regressão v2 utiliza uma vazão hipotética de 1,5 mm/min para gerar os rótulos de duração. Esse valor não representa uma medição do hardware.

**Classe positiva rara:** o classificador v1 apresenta baixa precisão para a classe `irrigar`, exigindo a aplicação das regras de segurança do backend.

**Quantidade de eventos:** a regressão v2 possui poucos eventos positivos, o que limita a generalização dos resultados.

**Previsão meteorológica:** as previsões utilizadas no treinamento são simuladas sobre dados ERA5, enquanto as previsões de produção são obtidas por Open-Meteo ou MET Norway. Os erros podem apresentar características diferentes.

**Fallback MET Norway:** esse serviço fornece previsão futura, mas não disponibiliza todos os atributos necessários ao modelo. A ausência de radiação pode fazer o decisor utilizar a regra de limiar, e a ausência de chuva passada pode subestimar `chuva_acum_24h_mm`. Portanto, deve ser considerado uma alternativa de segurança, não um substituto completo do Open-Meteo.

**Hardware real:** os modelos ainda não foram calibrados com os sensores e a bomba reais. A utilização em campo exige calibração, validação agronômica e testes das proteções do backend.

---

## 12. Testes

Para executar os testes automatizados do backend:

```bash
python -m pytest -q tests
```

O projeto possui 69 testes automatizados, incluindo testes de integração com o modelo real, que podem levar aproximadamente um minuto.

Também é possível testar cenários de falha, como:

- Falha nos sensores.
- Dispositivo offline.
- Indisponibilidade dos serviços climáticos.
- Falhas na comunicação MQTT.
- Emergência durante a operação.
- Reinicialização do dispositivo.
- Indisponibilidade dos modelos.

### Relógio e reinicialização

Quando o relógio do dispositivo virtual retorna para um horário mais de duas horas anterior à última decisão registrada, o backend reinicia o marcador e registra o evento `relogio_voltou`.

Para uma demonstração com banco limpo, pode-se utilizar:

```powershell
Remove-Item data\nuvia.db
```

Antes disso, recomenda-se realizar um backup.

---

## 13. Plano B — Contingência

O sistema possui alternativas para situações em que algum componente não esteja disponível.

| Problema | Alternativa |
|---|---|
| Docker indisponível | Executar Python e Mosquitto localmente. |
| Broker público indisponível | Utilizar Mosquitto local e dispositivo virtual. |
| API climática indisponível | Utilizar cache ou CSV local. |
| Previsão com mais de 6 horas | Considerar indisponível e utilizar fallback. |
| Modelo de IA indisponível | Aplicar regra de limiar. |
| Sem internet | Executar localmente com `NUVIA_CLIMA=arquivo`. |
| Banco corrompido | Restaurar o backup disponível. |

O objetivo é manter o funcionamento do sistema e evitar que falhas externas provoquem acionamentos indevidos.

---

## 14. Referências e atribuições

Os dados climáticos utilizados no simulador são provenientes da **Open-Meteo Historical Weather API**, baseada na reanálise ERA5, com atribuição CC BY 4.0.

Também é utilizada a API de previsão meteorológica da **MET Norway** como alternativa para consultas climáticas.

A vazão utilizada na regressão v2 e os demais parâmetros simulados devem ser identificados como premissas experimentais, não como medições reais do hardware.

---

## 15. Considerações finais

O Nuvia integra técnicas de simulação, aprendizado de máquina, comunicação entre dispositivos e desenvolvimento de sistemas para construir uma solução de irrigação inteligente.

A divisão modular permite que os modelos de IA sejam desenvolvidos e avaliados independentemente do backend, enquanto a camada de comunicação e segurança garante o controle das operações e o registro das informações.

A arquitetura também permite evoluir do ambiente virtual para o hardware real, desde que sejam realizadas as calibrações necessárias e validadas as condições de operação.

**Nuvia — Inteligência e tecnologia a favor de uma irrigação mais eficiente.**
