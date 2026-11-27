# Como instalar, executar e demonstrar o Nuvia

Este guia reúne os passos mais comuns para executar o Nuvia em modo virtual e iniciar o painel. Para detalhes de cada componente, consulte os documentos em `docs/`.

## 1. Pré-requisitos

- Python compatível com as dependências do projeto.
- Git.
- Docker e Docker Compose (recomendado para execução integrada).
- Mosquitto, caso a execução seja feita sem Docker.
- Para desenvolvimento do firmware: PlatformIO/Arduino e Wokwi.

## 2. Instalar dependências

Na raiz do repositório:

```bash
pip install -r requirements.txt
pip install -r requirements-anne.txt
```

O primeiro arquivo contém as dependências do sistema principal; o segundo reúne as dependências adicionais da Parte C. Se a organização do repositório utilizar ambientes virtuais, ative o ambiente antes de instalar.

## 3. Executar o modo virtual com Docker

```bash
docker compose --profile virtual up --build
```

A API ficará disponível em:

- API: `http://localhost:8000`
- Documentação interativa: `http://localhost:8000/docs`

Para encerrar:

```bash
docker compose --profile virtual down
```

## 4. Executar o painel

Com o backend em execução, abra outro terminal na raiz do projeto:

```bash
streamlit run painel/app.py
```

Variáveis de ambiente utilizadas pelo painel:

```bash
NUVIA_API=http://localhost:8000
NUVIA_API_TOKEN=
NUVIA_CAMPO=
```

Ajuste os valores conforme a configuração do ambiente. Em hardware, não deixe o token vazio quando a autenticação estiver habilitada.

## 5. Executar sem Docker

Instale as dependências:

```bash
pip install -r requirements.txt
```

Inicie um broker Mosquitto local. Em sistemas Linux, por exemplo:

```bash
sudo apt install mosquitto
mosquitto -p 1883
```

Em outro terminal, inicie a API:

```bash
uvicorn app.main:criar_app --factory --port 8000
```

Em outro terminal, inicie o dispositivo virtual:

```bash
python -m device.dispositivo_virtual --seg-por-hora 0.25
```

A simulação de 90 dias pode levar aproximadamente nove minutos, dependendo da máquina e da configuração.

## 6. Cenários do dispositivo virtual

Exemplos de parâmetros para testar situações específicas:

```bash
# Simular falha do sensor entre as horas 240 e 290
python -m device.dispositivo_virtual --falha-sensor 240:290

# Simular período offline entre as horas 500 e 540
python -m device.dispositivo_virtual --offline 500:540

# Começar próximo de uma situação de irrigação
python -m device.dispositivo_virtual --inicio-hora 900 --umidade-inicial 0.65
```

Para simular o comportamento do sensor de temperatura e umidade do ar:

```bash
python -m device.dispositivo_virtual --sensor-ar dht11
python -m device.dispositivo_virtual --sensor-ar ideal
python -m device.dispositivo_virtual --falha-ar 100:130
```

## 7. Testes

Testes automatizados do backend:

```bash
python -m pytest -q tests
```

A documentação da Parte B registra 69 testes no conjunto utilizado durante o desenvolvimento. A quantidade pode mudar conforme novas alterações forem incorporadas.

Teste da lógica de segurança do firmware no computador:

```bash
cd firmware
g++ -std=c++11 -I nuvia_esp32 teste_logica.cpp -o t
./t
```

## 8. Validação experimental

A partir da raiz do repositório:

```bash
python -m validacao.nuvia_validacao
python -m validacao.nuvia_validacao --filtro "falha,TRAVA"
python -m validacao.gerar_figuras
```

Para executar o experimento com veto de seca:

```bash
python -m validacao.nuvia_validacao --veto
```

A execução completa leva aproximadamente 15 minutos, conforme a máquina e os cenários selecionados. Os resultados são salvos em `validacao/resultados/`.

## 9. Inicializador e banco de dados

O projeto também disponibiliza um inicializador auxiliar:

```bash
python -m scripts.iniciar --dispositivo
```

Opções documentadas:

- `--demo`: força clima por CSV/sem nuvem e realiza backup do banco antes da demonstração.
- `--sem-broker`: utiliza um broker que já esteja em execução.

Comandos auxiliares do banco:

```bash
python -m scripts.banco backup
python -m scripts.banco restaurar
python -m scripts.banco exemplo --dias 7
```

Os registros gerados pelo comando `exemplo` são dados demonstrativos e não devem ser confundidos com resultados produzidos pelo modelo v2.

## 10. Configuração para hardware

Antes de conectar o ESP32:

1. Defina `NUVIA_API_TOKEN` no ambiente do backend.
2. Configure usuários e senhas do Mosquitto.
3. Gere as ACLs com `python -m scripts.gerar_acl`.
4. Selecione `NUVIA_MODO=hardware` e utilize a configuração Docker de hardware, quando aplicável.
5. Meça a vazão real da bomba e configure `NUVIA_VAZAO_REAL_MM_MIN`.
6. Configure o firmware para o sensor real utilizado (o kit disponível utiliza DHT11).
7. Calibre o sensor de umidade do solo para converter a leitura bruta em umidade comparável ao campo `solo_pct`.

Não utilize o modo hardware com uma bomba real antes de conferir limites, emergência, autenticação, calibração e vazão.

## 11. Problemas comuns

- **API não inicia em hardware:** confira se `NUVIA_API_TOKEN` está definido.
- **Dispositivo não publica/recebe mensagens:** confira host, porta, credenciais, ACL e prefixo MQTT.
- **Painel não conecta:** confira `NUVIA_API`, token e se a API está ativa.
- **Clima externo indisponível:** o backend pode usar cache ou estratégia de contingência; consulte `docs/BACKEND.md`.
- **Banco inconsistente:** faça uma cópia de `data/nuvia.db` antes de restaurar ou limpar dados.
