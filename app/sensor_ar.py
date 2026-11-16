"""Sensor de temperatura/umidade do AR: DHT11 (kit do grupo). Constantes e degradação para o dispositivo virtual.

DHT11 (valores típicos; confira o datasheet do seu módulo): temperatura 0–50 °C ±2 °C, umidade 20–90 %UR ±5 %UR,
resolução de 1 unidade, intervalo mínimo entre leituras ~1 s. Leitura falha (NaN) -> o firmware envia `null`.
O modelo usa temp_c e umid_ar_pct (~16 % da importância somados); o solo continua dominando a decisão.
"""
from __future__ import annotations

T_MIN, T_MAX = 0.0, 50.0
UR_MIN, UR_MAX = 20.0, 90.0
ERRO_T, ERRO_UR = 2.0, 5.0
# faixa de sanidade no backend: valores fora disso são lixo de leitura (ex.: 0xFF, 85 °C), não clima
SANIDADE_T = (-10.0, 60.0)
SANIDADE_UR = (0.0, 100.0)


def plausivel_ar(temp: float | None, ur: float | None) -> bool:
    return (temp is not None and ur is not None
            and SANIDADE_T[0] <= temp <= SANIDADE_T[1] and SANIDADE_UR[0] <= ur <= SANIDADE_UR[1])


def degradar_dht11(temp: float, ur: float, rng, vies: bool = False) -> tuple[float, float]:
    """Aplica erro, passo de 1 unidade e limites do DHT11 a uma leitura 'exata'."""
    et, eu = (ERRO_T, -ERRO_UR) if vies else (rng.uniform(-ERRO_T, ERRO_T), rng.uniform(-ERRO_UR, ERRO_UR))
    t = min(max(round(temp + et), T_MIN), T_MAX)
    u = min(max(round(ur + eu), UR_MIN), UR_MAX)
    return float(t), float(u)
