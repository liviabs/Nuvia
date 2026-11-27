// logica_local.h — regras de segurança e conversões SEM dependência de Arduino/Wi-Fi.
// Pode ser testada no computador (ver firmware/teste_logica.cpp).
#pragma once
#include <math.h>

struct Limites {
  float tempo_max_min;     // por ciclo (YAML da Stefanne: 30)
  float intervalo_min_h;   // entre irrigações (6)
  float max_min_dia;       // por dia (60)
  float limiar_solo_pct;   // regra local sem conexão (≈ 17,6) — GET /api/config
};

// Converte valor bruto -> umidade volumétrica (%), com limitação à faixa física.
inline float rawParaPct(int raw, int raw_ar, int raw_agua, float pct_agua) {
  float f = (float)(raw_ar - raw) / (float)(raw_ar - raw_agua);
  if (f < 0) f = 0;
  if (f > 1) f = 1;
  return f * pct_agua;
}

inline bool rawPlausivel(int raw, int rmin, int rmax) { return raw >= rmin && raw <= rmax; }

struct Veredito {
  float minutos;       // minutos autorizados (0 = recusado)
  const char* motivo;  // "" se ok; senão: emergencia | bomba_ocupada | intervalo | limite_diario | invalido
  bool limitado;       // true se os minutos foram reduzidos por um limite
};

// O firmware NÃO confia no backend: aplica sempre estes limites antes de ligar a bomba.
inline Veredito autorizarIrrigacao(float minutos_pedidos, const Limites& L, bool emergencia, bool bomba_ligada,
                                   float horas_desde_ultima, float minutos_hoje, bool manual) {
  Veredito v = {0, "", false};
  if (!(minutos_pedidos > 0) || isnan(minutos_pedidos)) { v.motivo = "invalido"; return v; }
  if (emergencia) { v.motivo = "emergencia"; return v; }
  if (bomba_ligada) { v.motivo = "bomba_ocupada"; return v; }
  if (!manual && horas_desde_ultima < L.intervalo_min_h) { v.motivo = "intervalo"; return v; }
  float resta = L.max_min_dia - minutos_hoje;
  if (resta <= 0) { v.motivo = "limite_diario"; return v; }
  float m = minutos_pedidos;
  if (m > L.tempo_max_min) m = L.tempo_max_min;
  if (m > resta) m = resta;
  v.limitado = (m < minutos_pedidos);
  v.minutos = m;
  return v;
}

// Regra local de limiar (modo sem conexão). Devolve os minutos pedidos (0 = não irrigar).
// Mesma conta da Lívia (app/decisao.py::decidir_limiar): repõe até a capacidade de campo.
inline float minutosRegraLocal(float solo_pct, const Limites& L, float cc_pct, float zr_m, float vazao_mm_min) {
  if (solo_pct > L.limiar_solo_pct) return 0;
  float deficit_mm = (cc_pct - solo_pct) / 100.0f * 1000.0f * zr_m;
  if (deficit_mm < 0) deficit_mm = 0;
  float m = deficit_mm / vazao_mm_min;
  return m > L.tempo_max_min ? L.tempo_max_min : m;
}
