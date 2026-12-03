# Como instalar, executar e demonstrar o Nuvia

Tudo está integrado nesta pasta: backend (Lívia), modelo de IA (Stefanne), painel, firmware, validação e veto de seca.
Abra **esta pasta** (a que contém `app/`, `ia/` e `data/`) no VS Code: *File → Open Folder*. Os terminais abaixo devem estar nela.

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

## 1. Dispositivo: escolha UM (só um por vez com o mesmo prefixo MQTT)

**a) Wokwi (navegador).** Cole no projeto os arquivos de `firmware/nuvia_esp32/` (`.ino`, `config.h`, `calibracao.h`, `logica_local.h`) e o `diagram.json`.
No `config.h` do Wokwi: `#define PREFIXO "nuvia-ufv-sin323-nrm46ry4"` (igual ao dos scripts de `backend_wokwi/`) e aperte play.
O Wokwi gratuito é **público**: não coloque senha de Wi-Fi nele.

**b) Protótipo físico (ESP32 real):** veja a seção 5.

## 2. Backend (Terminal 1): escolha UMA versão
```powershell
Set-ExecutionPolicy -Scope Process Bypass
Remove-Item data\nuvia.db -ErrorAction SilentlyContinue     # banco limpo: a 1ª leitura já gera decisão
```

O comando leva `.\backend_wokwi\` na frente (não basta digitar o nome do script). O backend decide **uma vez por hora**; o banco limpo faz a 1ª leitura decidir na hora.

**Para trocar de versão:** Ctrl+C, apague o banco de novo e **feche este terminal e abra um novo** antes de rodar o outro script. O veto fica guardado na sessão do
PowerShell: se você rodar `iniciar_wokwi_veto.ps1` e depois `iniciar_wokwi.ps1` no mesmo terminal, o veto continua ligado. (Alternativa: `$env:NUVIA_VETO_SECA_PCT = "0"` antes do script sem veto.)

```bash
python -m device.dispositivo_virtual --sensor-ar dht11
python -m device.dispositivo_virtual --sensor-ar ideal
python -m device.dispositivo_virtual --falha-ar 100:130
```
Abre em `http://localhost:8501`. Variáveis opcionais: `NUVIA_API`, `NUVIA_API_TOKEN` e `NUVIA_CAMPO`.

## 4. Demonstração do veto de seca (Wokwi)
1. Potenciômetro em raw ≈ 3062 (solo ≈ 11 %).
2. Com `iniciar_wokwi.ps1`: a IA diz "Não irrigar" (o "antes").
3. Em um **terminal novo**: apague o banco e rode `iniciar_wokwi_veto.ps1`. Aparece a caixa amarela **Veto de seca** e o LED verde acende.
4. Para a bomba andar mais rápido na demo, `SEGUNDOS_POR_MINUTO` em `config.h` pode ser 2 (1 "minuto" de bomba = 2 s).

## 5. Protótipo físico (ESP32 real)
1. **Arduino IDE 2.x** com a placa *esp32 by Espressif Systems* (Boards Manager) e as bibliotecas **PubSubClient, ArduinoJson 7, DHT sensor library** e **Adafruit Unified Sensor**.
   Driver USB (CP210x ou CH340) se a porta COM não aparecer.
2. Abra `firmware/nuvia_esp32/nuvia_esp32.ino` (placa *ESP32 Dev Module*). No `config.h`: Wi-Fi de **2,4 GHz**, `PREFIXO` igual ao do backend, `ORIGEM "esp32"`, `DHT_TIPO`
   (DHT11 no protótipo), pinos conforme a fiação e os tempos reais (`SEGUNDOS_POR_MINUTO 60` etc.).
   **Não faça commit do `config.h` com a senha do Wi-Fi:** confira o `git status` antes de cada commit.
3. Calibre o sensor de solo em `calibracao.h`: `SOLO_RAW_AR` (sensor seco, no ar) e `SOLO_RAW_AGUA` (no copo d'água); depois confira com a terra seca e molhada.
4. **Teste o relé sem a bomba ligada.** Alimente a bomba por fonte própria passando pelos contatos do relé (nunca pelos pinos da ESP32) e não a deixe rodar a seco.
5. Backend e painel: seções 2 e 3 (o mesmo script e o mesmo prefixo).
6. Se a placa reiniciar sem parar com `Brownout detector was triggered`, é problema de alimentação (troque o cabo USB, use outra porta ou uma fonte melhor).
7. **Teste do veto com o sensor físico:** o veto só age com a umidade lida **menor ou igual** ao valor configurado e, na prática, até 17,6 % (o gatilho da regra de limiar).
   Para testar, edite em `backend_wokwi\iniciar_wokwi_veto.ps1` a linha `$env:NUVIA_VETO_SECA_PCT = "14"` para `"17.6"`, rode com o banco limpo e **volte para `"14"`** depois.
   Se o sensor nunca fica abaixo disso na terra, tire-o da terra só para o teste. Mais detalhes em `docs/VETO_DE_SECA.md`.

## 6. Plano B
Sem internet: `iniciar_wokwi_limiar.ps1` (sem IA; o backend registra `clima_indisponivel`). Sem Wi-Fi no local: hotspot do celular. Com falha geral: vídeo gravado da demonstração.

```bash
python -m pytest -q tests
```
(77 testes; inclui `tests/test_veto_seca.py`). Se o `pytest` não estiver instalado: `python -m pip install pytest`.
