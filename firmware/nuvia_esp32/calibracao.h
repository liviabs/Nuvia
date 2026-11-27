// ============================================================================
// calibracao.h — ÚNICO lugar que muda ao trocar do Wokwi para o hardware real
// (leitura do sensor de solo + constantes de calibração). O resto do firmware
// usa só solo_pct e sensor_ok, iguais aos do dispositivo virtual da Lívia.
// ============================================================================
#pragma once
#include <Arduino.h>

// ---- Constantes de calibração (REFAZER com o sensor capacitivo real) --------
// Procedimento: (1) sensor no ar, seco -> anote o valor bruto = SOLO_RAW_AR
//               (2) sensor em copo d'água até a linha -> SOLO_RAW_AGUA
// No sensor capacitivo o valor bruto DIMINUI quando o solo fica mais úmido.
// No Wokwi o potenciômetro faz esse papel (0..4095 no ADC de 12 bits).
const int   SOLO_RAW_AR   = 4095;   // valor no ar (0 % de umidade)
const int   SOLO_RAW_AGUA = 0;      // valor na água (= SOLO_PCT_AGUA)
const float SOLO_PCT_AGUA = 45.0f;  // umidade volumétrica (%) associada ao "valor na água" (≈ saturação)

// Faixa em que o valor bruto é considerado plausível. Fora dela o sensor é dado como falho
// (desconectado = ADC flutuando/encostado no limite). No Wokwi, evite deixar o potenciômetro nos extremos.
const int SOLO_RAW_MIN_OK = 20;
const int SOLO_RAW_MAX_OK = 4075;

// Detecção de sensor travado (valor idêntico por N leituras seguidas). Em campo, o solo sempre varia
// um pouco; no Wokwi o potenciômetro parado pareceria "travado", por isso começa desligada.
#define DETECTAR_TRAVAMENTO 0
const int TRAVADO_N_LEITURAS = 24;
const int TRAVADO_TOLERANCIA_RAW = 2;

const int PINO_SOLO = 34;  // ADC1 (ADC2 não funciona com Wi-Fi ligado)

// ---- Leitura do sensor (isolada aqui) ----------------------------------------
inline int lerSoloBruto() {
  // média de 8 amostras para reduzir ruído
  long soma = 0;
  for (int i = 0; i < 8; i++) { soma += analogRead(PINO_SOLO); delay(2); }
  return (int)(soma / 8);
}
