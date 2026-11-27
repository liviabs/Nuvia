# Contrato MQTT/JSON — Nuvia v1 (congelar com Stefanne e Anne)

Mesmo contrato para **dispositivo virtual**, **firmware no Wokwi** e **ESP32 real**. Só muda quem publica.

## Tópicos (`{prefixo}` padrão `nuvia`; em broker público use prefixo exclusivo)

| Tópico | Quem publica | QoS | Retain | Conteúdo |
|---|---|---|---|---|
| `{prefixo}/{campo}/leitura` | dispositivo | 1 | não | leitura dos sensores |
| `{prefixo}/{campo}/comando` | backend | 1 | não | ligar / parar a bomba |
| `{prefixo}/{campo}/status` | dispositivo | 1 | sim (online/LWT) | estado + confirmação (ack) |
| `{prefixo}/{campo}/emergencia` | backend | 1 | **sim** | parada de emergência ativa/liberada |

- Dispositivo assina `comando` e `emergencia`; backend assina `leitura` e `status` (`+` no campo).
- Dispositivo configura **LWT** em `status`: `{"v":1,"online":false}` (retain).
- Ao conectar, publica em `status`: `{"v":1,"online":true,"fw":"...","modo_local":"normal"}` (retain).

## `leitura` (dispositivo → backend)

```json
{"v":1,"campo":"campo01","ts":"2026-03-01T10:00:00-03:00","origem":"esp32",
 "solo_pct":18.4,"solo_raw":2310,"temp_c":31.4,"umid_ar_pct":30.0,"bomba":false,"sensor_ok":true}
```

| Campo | Unidade / regra |
|---|---|
| `ts` | ISO 8601 com fuso. Virtual: **tempo simulado**. ESP32: hora real (NTP) |
| `solo_pct` | umidade **volumétrica %** (escala do simulador: 0,174 m³/m³ = 17,4). `null` se o sensor falhou |
| `solo_raw` | opcional: leitura bruta do ADC (para recalibrar depois) |
| `temp_c`, `umid_ar_pct` | **DHT11** (kit): °C e %UR, passo de 1. Faixa 0–50 °C e 20–90 %UR, erro típico ±2 °C / ±5 %UR. Leitura falhou (NaN) → enviar `null`, **nunca 0**. Mínimo ~1 s entre leituras |
| `bomba` | `true` se a bomba está ligada no momento da leitura |
| `sensor_ok` | `false` se o firmware detectou falha (fora de faixa, travado, desconectado) |
| `origem` | `virtual` \| `wokwi` \| `esp32` |

Periodicidade: o backend decide **1 vez por hora** (o modelo foi treinado com passo horário). O dispositivo pode
publicar com mais frequência (ex.: a cada 5–10 min): as leituras extras só alimentam histórico e painel.
O modelo usa `temp_c` e `umid_ar_pct` como atributos (peso pequeno; o solo domina). Se vierem `null` ou absurdas (fora de -10..60 °C / 0..100 %UR), o backend reaproveita a última leitura válida de até 3 h (`NUVIA_AR_MAX_IDADE_H`); passando disso, a decisão cai na regra de limiar.
Radiação e chuva **não** vêm do dispositivo: o backend busca no clima (CSV no virtual, API no hardware).

## `comando` (backend → dispositivo)

```json
{"v":1,"cmd_id":"3f9a1c2b7d4e8a10","ts":"2026-03-01T10:00:00","acao":"ligar","minutos":18.4,
 "origem":"modelo_v2","expira_em":"2026-03-01T13:05:00+00:00"}
```

- `acao`: `ligar` (com `minutos`) ou `parar` (desliga já; `origem:"emergencia"`).
- `origem`: `modelo_v2` \| `modelo_reserva` \| `limiar` \| `manual` \| `emergencia`.
- `expira_em` (UTC): se o relógio do dispositivo passou disso, **não executa** e responde `expirado`
  (sem NTP, o firmware ignora este campo).
- O dispositivo **sempre** aplica o limite local `minutos <= tempo_max_bomba_min` (não confia no backend).

## `status` (dispositivo → backend)

```json
{"v":1,"ts":"2026-03-01T10:00:02-03:00","online":true,"modo_local":"normal",
 "ack":{"cmd_id":"3f9a1c2b7d4e8a10","resultado":"executado","minutos_executados":18.4,"motivo":""}}
```

- `resultado`: `executado` \| `recusado` (emergência, limite local, bomba ocupada) \| `expirado`.
- `modo_local`: `normal` \| `offline_limiar` \| `manual` \| `emergencia`.

## `emergencia` (backend → dispositivo, retain)

`{"v":1,"ativa":true,"ts":"..."}`. Com `ativa:true` o dispositivo desliga a bomba e recusa `ligar` até receber `ativa:false`.
Por ser retain, um dispositivo que reconecta fica sabendo do estado.

## Parâmetros que o firmware deve usar (valem para todos; ver `GET /api/config`)

| Parâmetro | Valor atual | Origem |
|---|---|---|
| `tempo_max_bomba_min` | 30 | YAML da parte A |
| `intervalo_min_h` entre irrigações | 6 | YAML da parte A |
| `limiar_solo_pct` (regra local sem conexão) | ≈ 17,6 | calculado do YAML (CC − RAW) |
| `max_min_dia` | 60 | backend (`NUVIA_MAX_MIN_DIA`) |

## Regras de falha (resumo)

- Sem conexão: firmware aplica a regra de limiar local + limites acima e informa `modo_local:"offline_limiar"` ao voltar.
- Sensor falhando: firmware envia `sensor_ok:false` / `solo_pct:null`; o backend **não irriga automaticamente**.
- Mudança de contrato: só com acordo dos três; incrementar `v`.
