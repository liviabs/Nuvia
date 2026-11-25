// Teste no computador:  g++ -std=c++11 -I nuvia_esp32 teste_logica.cpp -o t && ./t
#include <cstdio>
#include <cmath>
#include "logica_local.h"
static int falhas = 0;
#define CHECK(c) do { if(!(c)) { printf("FALHOU linha %d: %s\n", __LINE__, #c); falhas++; } } while(0)
int main() {
  Limites L = {30, 6, 60, 17.6f};
  // conversão
  CHECK(fabs(rawParaPct(4095, 4095, 0, 45) - 0) < 1e-3);
  CHECK(fabs(rawParaPct(0, 4095, 0, 45) - 45) < 1e-3);
  CHECK(fabs(rawParaPct(2494, 4095, 0, 45) - 17.6f) < 0.05);
  CHECK(rawParaPct(5000, 4095, 0, 45) == 0);               // fora da faixa é limitado
  CHECK(!rawPlausivel(4095, 20, 4075) && rawPlausivel(2000, 20, 4075));
  // limites: a bomba NUNCA excede o tempo máximo
  Veredito v = autorizarIrrigacao(100, L, false, false, 48, 0, false);
  CHECK(v.minutos == 30 && v.limitado);
  v = autorizarIrrigacao(20, L, false, false, 48, 50, false);  // resta 10 min no dia
  CHECK(v.minutos == 10 && v.limitado);
  v = autorizarIrrigacao(20, L, false, false, 48, 60, false);
  CHECK(v.minutos == 0 && v.motivo[0] == 'l');
  // intervalo mínimo vale no automático, não no manual
  v = autorizarIrrigacao(10, L, false, false, 2, 0, false); CHECK(v.minutos == 0);
  v = autorizarIrrigacao(10, L, false, false, 2, 0, true);  CHECK(v.minutos == 10);
  // emergência bloqueia tudo, inclusive manual
  v = autorizarIrrigacao(10, L, true, false, 48, 0, true);  CHECK(v.minutos == 0);
  v = autorizarIrrigacao(10, L, false, true, 48, 0, true);  CHECK(v.minutos == 0);  // bomba já ligada
  v = autorizarIrrigacao(NAN, L, false, false, 48, 0, false); CHECK(v.minutos == 0);
  v = autorizarIrrigacao(-5, L, false, false, 48, 0, false);  CHECK(v.minutos == 0);
  // regra local
  CHECK(minutosRegraLocal(20.0f, L, 23, 0.6f, 1.5f) == 0);            // solo acima do gatilho
  float m = minutosRegraLocal(17.0f, L, 23, 0.6f, 1.5f);               // déficit 36 mm / 1,5 = 24 min
  CHECK(fabs(m - 24.0f) < 0.1f);
  CHECK(minutosRegraLocal(12.0f, L, 23, 0.6f, 1.5f) == 30);            // limitada a 30
  printf(falhas ? "%d falha(s)\n" : "OK: todos os testes passaram\n", falhas);
  return falhas ? 1 : 0;
}
