// config.h — configuração do firmware. NÃO coloque senhas/tokens aqui: o Wokwi gratuito deixa o projeto PÚBLICO.
#pragma once

#define FW_VERSAO "nuvia-fw-1.0"
#define ORIGEM    "wokwi"      // "wokwi" no simulador, "esp32" no hardware real (contrato MQTT v1)

// ---- Rede -------------------------------------------------------------------
#define WIFI_SSID  "Wokwi-GUEST"   // rede do Wokwi (sem senha). No hardware real: use a sua, fora do repositório
#define WIFI_SENHA ""

// ---- MQTT -------------------------------------------------------------------
// Wokwi gratuito NÃO alcança "localhost": use um broker público com PREFIXO EXCLUSIVO (qualquer um lê/escreve
// nesses brokers; nada sensível). O backend da Lívia deve usar o MESMO prefixo (NUVIA_PREFIXO) e broker (MQTT_HOST).
#define MQTT_HOST    "broker.hivemq.com"
#define MQTT_PORTA   1883
#define PREFIXO      "nuvia-ufv-sin323-nrm46ry4"   // <- troque por algo único (ex.: nuvia-ufv-sin323-x7k2)
#define CAMPO        "campo01"

// ---- Tempo (demonstração x real) ---------------------------------------------
// Real: leitura a cada 10 min e 60 s por minuto de bomba. Demo no Wokwi: valores menores.
#define PERIODO_LEITURA_S      10     // real: 600
#define SEGUNDOS_POR_MINUTO    6      // real: 60  (demo: 1 "minuto" de bomba dura 6 s)
#define OFFLINE_APOS_S         45     // sem Wi-Fi/MQTT por este tempo -> regra local de limiar
#define PERIODO_REGRA_LOCAL_S  60     // real: 3600 (o modelo decide 1x/hora) — regra local offline

// ---- Limites de segurança (valem para todos; ver GET /api/config do backend) --
// Fonte: YAML da Stefanne (30 min, 6 h) e backend (60 min/dia). Em demo o "intervalo" também é acelerado.
#define TEMPO_MAX_BOMBA_MIN    30.0f
#define INTERVALO_MIN_H        6.0f
#define MAX_MIN_DIA            60.0f
#define SEGUNDOS_POR_HORA      3600   // demo: 36 (hora acelerada em 100x) para exercitar o intervalo mínimo
#define LIMIAR_LOCAL_PCT       17.6f  // do backend: /api/config -> limiar_solo_pct

// ---- Parâmetros agronômicos da regra local (YAML da Stefanne) -----------------
#define CC_PCT        23.0f   // capacidade de campo (%)
#define ZR_M          0.6f    // profundidade da raiz (m)
#define VAZAO_MM_MIN  1.5f    // vazão assumida pelo modelo; recalibrar com a bomba real (NUVIA_VAZAO_REAL_MM_MIN)

// ---- Pinos ------------------------------------------------------------------
#define PINO_RELE     26   // relé / LED verde = bomba
#define PINO_LED_ERRO 25   // LED vermelho = emergência / sensor falho
#define PINO_EMERG    27   // botão de parada de emergência (alterna)
#define PINO_DHT      15
// Wokwi só tem DHT22. O kit real usa DHT11: troque para DHT11 aqui (mesma biblioteca).
#define DHT_TIPO      DHT22
