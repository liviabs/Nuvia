"""
Simulador horário do balanço hídrico do solo do Nuvia.

Executar a partir de qualquer diretório:
    python src/simulador_solo.py

Entradas:
  - config/config_cultura_solo.yaml
  - data/raw/clima_horario.csv

Saídas:
  - data/processed/dados_simulados.csv (todo o histórico)
  - data/processed/dados_simulados_90_dias.csv (primeiro ciclo de 90 dias)

Convenções:
  - A umidade volumétrica é representada por theta (m³/m³).
  - solo_pct = theta * 100, isto é, porcentagem volumétrica, NÃO a leitura
    bruta de um sensor físico. O firmware deverá calibrar solo_raw para esta
    escala antes de integrar dados reais.
  - A chuva futura real é usada somente para construir o rótulo-oráculo
    supervisionado (irrigar/não irrigar). Ela NÃO é uma entrada do modelo.
  - A previsão ruidosa será gerada em etapa separada para simular o que o
    sistema realmente saberia no momento da decisão.

Modelo simplificado de "balde" na zona radicular:
  D(t+1) = limitar(D(t) + ETc_h - chuva_h - irrigacao_h, 0, TAW)
  TAW = 1000 * (CC - PM) * Zr
  RAW = p * TAW
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "config_cultura_solo.yaml"
CLIMATE_PATH = ROOT / "data" / "raw" / "clima_horario.csv"
OUTPUT_DIR = ROOT / "data" / "processed"

REQUIRED_CLIMATE = {
    "time",
    "temperature_2m",
    "relative_humidity_2m",
    "precipitation",
    "shortwave_radiation",
    "et0_fao_evapotranspiration",
}


def load_config():
    with CONFIG_PATH.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def get_value(section, key):
    """Lê parâmetros agronômicos no formato {valor: ..., fonte: ...}."""
    return float(section[key]["valor"])


def kc_for_day(day_in_cycle: int, culture: dict) -> float:
    """Kc: inicial constante, desenvolvimento linear e meio de ciclo constante."""
    phases = culture["duracao_fases_dias"]
    n_initial = int(phases["inicial"]["valor"])
    n_dev = int(phases["desenvolvimento"]["valor"])
    n_mid = int(phases["meio_ciclo"]["valor"])
    kc_initial = get_value(culture["kc"], "inicial")
    kc_mid = get_value(culture["kc"], "meio_ciclo")

    if day_in_cycle <= n_initial:
        return kc_initial
    if day_in_cycle <= n_initial + n_dev:
        fraction = (day_in_cycle - n_initial) / max(n_dev, 1)
        return kc_initial + fraction * (kc_mid - kc_initial)
    # A janela do projeto termina no meio do ciclo; o Kc final fica fora dela.
    if day_in_cycle <= n_initial + n_dev + n_mid:
        return kc_mid
    return get_value(culture["kc"], "final")


def soil_moisture_from_depletion(depletion_mm, field_capacity, wilting_point, root_depth):
    theta = field_capacity - depletion_mm / (1000.0 * root_depth)
    return float(np.clip(theta, wilting_point, field_capacity))


def simulate(config: dict, climate: pd.DataFrame) -> pd.DataFrame:
    culture = config["cultura"]
    soil = config["solo"]
    sim = config["simulador"]
    labels = config["rotulos"]

    field_capacity = get_value(soil, "capacidade_campo")
    wilting_point = get_value(soil, "ponto_murcha")
    root_depth = get_value(culture, "profundidade_raiz_m")
    taw = 1000.0 * (field_capacity - wilting_point) * root_depth
    p_tab = get_value(culture, "fracao_deplecao_p")
    kc_initial = get_value(culture["kc"], "inicial")
    kc_mid = get_value(culture["kc"], "meio_ciclo")

    if taw <= 0:
        raise ValueError("TAW deve ser positivo; confira capacidade de campo e ponto de murcha.")
    if not (0 < wilting_point < field_capacity < 1):
        raise ValueError("Confira os valores de umidade volumétrica do solo.")

    step_hours = int(sim.get("passo_horas", 1))
    if step_hours != 1:
        raise ValueError("Esta versão do simulador espera passo_horas = 1.")
    pump_rate = float(sim["vazao_bomba_mm_por_min"])
    max_minutes = float(sim["tempo_max_bomba_min"])
    min_interval = int(sim["intervalo_min_irrigacao_h"])
    max_irrigation_mm = pump_rate * max_minutes
    initial_available_fraction = float(sim["umidade_inicial_fracao_agua_disponivel"])

    rain_threshold = float(labels["limiar_chuva_hora_mm"])
    rain_next_threshold = float(labels["chuva_relevante_proximas_6h_mm"])
    p_adjust = bool(culture["fracao_deplecao_p"].get("ajuste_por_etc", False))

    df = climate.copy()
    missing = REQUIRED_CLIMATE - set(df.columns)
    if missing:
        raise ValueError(f"CSV climático sem colunas obrigatórias: {sorted(missing)}")

    df["time"] = pd.to_datetime(df["time"], errors="coerce")
    df = df.dropna(subset=["time"]).sort_values("time").drop_duplicates("time").reset_index(drop=True)
    numeric_cols = sorted(REQUIRED_CLIMATE - {"time"})
    for col in numeric_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df[numeric_cols] = df[numeric_cols].interpolate(limit_direction="both")
    if df[numeric_cols].isna().any().any():
        raise ValueError("Há valores climáticos ausentes que não puderam ser preenchidos.")

    # Pequenas proteções contra valores fisicamente impossíveis.
    df["precipitation"] = df["precipitation"].clip(lower=0)
    df["et0_fao_evapotranspiration"] = df["et0_fao_evapotranspiration"].clip(lower=0)
    df["relative_humidity_2m"] = df["relative_humidity_2m"].clip(0, 100)
    df["shortwave_radiation"] = df["shortwave_radiation"].clip(lower=0)

    # Chuva futura observada: usada apenas para formar o rótulo supervisionado.
    future_rain = (
        df["precipitation"].shift(-1).fillna(0)
        .rolling(window=6, min_periods=1).sum()
    )
    # A expressão acima alinha a janela para trás; deslocamos para que a linha t
    # contenha t+1 ... t+6, sem incluir a chuva da própria hora.
    future_rain = sum(
        df["precipitation"].shift(-h).fillna(0) for h in range(1, 7)
    )

    # Histórico de chuva anterior, sem olhar para o futuro.
    rain_24h = df["precipitation"].rolling(24, min_periods=1).sum()

    times = df["time"]
    day_number = ((times - times.iloc[0]).dt.total_seconds() // 86400).astype(int)
    day_in_cycle = (day_number % 90) + 1
    kc_values = np.array([kc_for_day(int(d), culture) for d in day_in_cycle])

    # ET0 do CSV está em mm/h. Kc multiplica ET0 para obter ETc horário.
    etc_hour = df["et0_fao_evapotranspiration"].to_numpy() * kc_values

    # p é ajustado usando a ETc diária aproximada; o ajuste é limitado a [0.1, 0.8].
    etc_daily = pd.Series(etc_hour).rolling(24, min_periods=1).sum().to_numpy()
    p_values = np.clip(p_tab + 0.04 * (5.0 - etc_daily), 0.1, 0.8) if p_adjust else np.full(len(df), p_tab)
    raw_values = p_values * taw

    # Reinicia a condição inicial no início de cada ciclo de 90 dias.
    depletion = (1.0 - initial_available_fraction) * taw
    last_irrigation_index = -10**9
    rows = []

    for i, row in df.iterrows():
        if i > 0 and day_number.iloc[i] != day_number.iloc[i - 1] and day_in_cycle.iloc[i] == 1:
            depletion = (1.0 - initial_available_fraction) * taw
            last_irrigation_index = -10**9

        depletion_before = float(depletion)
        theta_before = soil_moisture_from_depletion(
            depletion_before, field_capacity, wilting_point, root_depth
        )
        hours_since = min(i - last_irrigation_index, 10**6)
        recent_rain = float(rain_24h.iloc[i])
        next_rain = float(future_rain.iloc[i])
        can_irrigate = (i - last_irrigation_index) >= min_interval
        agronomic_trigger = depletion >= raw_values[i]
        no_relevant_rain = next_rain < rain_next_threshold

        # Rótulo ideal: decisão agronômica com chuva realmente observada nas 6 h seguintes.
        irrigate = bool(agronomic_trigger and no_relevant_rain and can_irrigate)

        # Reposição parcial até a capacidade de campo, limitada pelo ciclo de segurança.
        irrigation_mm = 0.0
        minutes = 0.0
        if irrigate:
            irrigation_mm = min(depletion, max_irrigation_mm)
            minutes = min(max_minutes, irrigation_mm / pump_rate)
            depletion = max(0.0, depletion - irrigation_mm)
            last_irrigation_index = i

        # Chuva infiltra no perfil; excedente acima da capacidade de campo é drenado.
        rain_mm = float(row["precipitation"])
        depletion = max(0.0, depletion - rain_mm)

        # Evapotranspiração aumenta a depleção.
        depletion = min(taw, max(0.0, depletion + float(etc_hour[i])))
        theta_after = soil_moisture_from_depletion(
            depletion, field_capacity, wilting_point, root_depth
        )

        rows.append({
            "time": row["time"],
            "dia_ciclo": int(day_in_cycle.iloc[i]),
            "kc": float(kc_values[i]),
            "et0_mm_h": float(row["et0_fao_evapotranspiration"]),
            "etc_mm_h": float(etc_hour[i]),
            "temp_c": float(row["temperature_2m"]),
            "umid_ar_pct": float(row["relative_humidity_2m"]),
            "radiacao_w_m2": float(row["shortwave_radiation"]),
            "chuva_mm": rain_mm,
            "chuva_acum_24h_mm": recent_rain,
            "chuva_observada_proximas_6h_mm": next_rain,
            "solo_umidade_m3_m3_antes": theta_before,
            "solo_pct_antes": theta_before * 100.0,
            "deplecao_mm_antes": depletion_before,
            "raw_mm": float(raw_values[i]),
            "irrigar": irrigate,
            "minutos": float(minutes),
            "irrigacao_mm": float(irrigation_mm),
            "horas_desde_ultima_irrigacao": int(hours_since),
            "solo_umidade_m3_m3": theta_after,
            "solo_pct": theta_after * 100.0,
            "sensor_ok": True,
            "bomba": bool(irrigate),
        })

    result = pd.DataFrame(rows)

    # Atributos de histórico: defasagens e tendência, calculados sem dados futuros.
    for lag in (1, 3, 6):
        result[f"solo_pct_lag_{lag}h"] = result["solo_pct"].shift(lag)
    result["solo_pct_lag_1h"] = result["solo_pct_lag_1h"].fillna(result["solo_pct"])
    result["solo_pct_lag_3h"] = result["solo_pct_lag_3h"].fillna(result["solo_pct"])
    result["solo_pct_lag_6h"] = result["solo_pct_lag_6h"].fillna(result["solo_pct"])
    result["tendencia_solo_6h"] = result["solo_pct"] - result["solo_pct_lag_6h"]
    result["hora"] = result["time"].dt.hour
    result["dia_ano"] = result["time"].dt.dayofyear

    # Nome de conveniência para o alvo de classificação.
    result["alvo_irrigar"] = result["irrigar"].astype(int)
    return result


def main():
    parser = argparse.ArgumentParser(description="Simula o balanço hídrico do solo do Nuvia.")
    parser.add_argument("--csv", default=str(CLIMATE_PATH), help="CSV climático de entrada.")
    parser.add_argument("--saida", default=str(OUTPUT_DIR), help="Pasta de saída.")
    args = parser.parse_args()

    config = load_config()
    climate_path = Path(args.csv)
    output_dir = Path(args.saida)
    if not climate_path.exists():
        raise FileNotFoundError(
            f"Não encontrei {climate_path}. Execute primeiro: python src/baixar_clima.py"
        )

    climate = pd.read_csv(climate_path)
    simulated = simulate(config, climate)
    output_dir.mkdir(parents=True, exist_ok=True)

    full_path = output_dir / "dados_simulados.csv"
    simulated.to_csv(full_path, index=False, float_format="%.6f")

    first_cycle = simulated[simulated["dia_ciclo"] <= 90].copy()
    # Mantém somente os primeiros 90 dias corridos para a entrega de validação.
    first_cycle = first_cycle.iloc[: 90 * 24]
    cycle_path = output_dir / "dados_simulados_90_dias.csv"
    first_cycle.to_csv(cycle_path, index=False, float_format="%.6f")

    print("Simulação concluída.")
    print(f"Registros simulados: {len(simulated):,}")
    print(f"Período: {simulated['time'].min()} até {simulated['time'].max()}")
    print(f"TAW: {1000 * (get_value(config['solo'], 'capacidade_campo') - get_value(config['solo'], 'ponto_murcha')) * get_value(config['cultura'], 'profundidade_raiz_m'):.2f} mm")
    print(f"RAW médio: {simulated['raw_mm'].mean():.2f} mm")
    print(f"Decisões positivas: {int(simulated['alvo_irrigar'].sum()):,}")
    print(f"Minutos totais de bomba: {simulated['minutos'].sum():.1f}")
    print(f"Arquivo completo: {full_path}")
    print(f"Janela de 90 dias: {cycle_path}")
    print("Observação: solo_pct é umidade volumétrica (%) estimada pelo simulador.")


if __name__ == "__main__":
    main()
