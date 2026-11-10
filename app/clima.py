"""Fontes de clima/previsão. Duas implementações com a mesma interface: obter(ts_local) -> dict | None.

  ClimaArquivo : modo virtual. Lê o CSV da parte A (inclui a previsão ruidosa). 100% offline.
  ClimaAPI     : modo hardware. Open-Meteo (cache em disco) -> MET Norway (só previsão) -> cache velho.

Dicionário devolvido (campos podem ser None quando indisponíveis):
  radiacao_w_m2, chuva_mm, chuva_acum_24h_mm,
  previsao_chuva_6h_mm, previsao_chuva_6h_sim, idade_h (idade da previsão), fonte
Atribuição: dados Open-Meteo (CC BY 4.0, uso não comercial) e MET Norway.
"""
from __future__ import annotations
import json
import time
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

from .config import Settings

OPEN_METEO = "https://api.open-meteo.com/v1/forecast"
MET_NO = "https://api.met.no/weatherapi/locationforecast/2.0/compact"


class ClimaArquivo:
    def __init__(self, s: Settings):
        df = pd.read_csv(s.clima_csv, parse_dates=["time"])
        n = s.nivel_previsao
        cols = ["time", "radiacao_w_m2", "chuva_mm", "chuva_acum_24h_mm", f"previsao_chuva_6h_{n}_mm", f"previsao_chuva_6h_{n}_sim"]
        self.df = df[cols].set_index("time")
        self.n = n

    def obter(self, ts: datetime) -> dict | None:
        chave = pd.Timestamp(ts).floor("h")
        if chave not in self.df.index:
            return None
        r = self.df.loc[chave]
        return {
            "radiacao_w_m2": float(r["radiacao_w_m2"]),
            "chuva_mm": float(r["chuva_mm"]),
            "chuva_acum_24h_mm": float(r["chuva_acum_24h_mm"]),
            "previsao_chuva_6h_mm": float(r[f"previsao_chuva_6h_{self.n}_mm"]),
            "previsao_chuva_6h_sim": int(r[f"previsao_chuva_6h_{self.n}_sim"]),
            "idade_h": 0.0,
            "fonte": f"arquivo:{self.n}",
        }


class ClimaAPI:
    def __init__(self, s: Settings, http=None):
        self.s = s
        self.cache = Path(s.cache_previsao)
        self.http = http  # injetável nos testes (precisa de .get(url, params=, headers=, timeout=))

    # ---- rede ----
    def _cliente(self):
        if self.http is None:
            import httpx
            self.http = httpx
        return self.http

    def _baixar_open_meteo(self) -> dict:
        params = {
            "latitude": self.s.lat, "longitude": self.s.lon, "timezone": "America/Sao_Paulo",
            "hourly": "temperature_2m,relative_humidity_2m,precipitation,shortwave_radiation",
            "past_days": 2, "forecast_days": 2,
        }
        r = self._cliente().get(OPEN_METEO, params=params, timeout=10)
        r.raise_for_status()
        h = r.json()["hourly"]
        return {"baixado_em": time.time(), "fonte": "open-meteo", "hourly": h}

    def _baixar_met(self) -> dict:
        r = self._cliente().get(MET_NO, params={"lat": self.s.lat, "lon": self.s.lon},
                                headers={"User-Agent": self.s.user_agent}, timeout=10)
        r.raise_for_status()
        ts = r.json()["properties"]["timeseries"]
        times, precip = [], []
        for e in ts:
            p = e["data"].get("next_1_hours", {}).get("details", {}).get("precipitation_amount")
            if p is None:
                continue
            t = pd.Timestamp(e["time"]).tz_convert("America/Sao_Paulo").tz_localize(None)
            times.append(t.strftime("%Y-%m-%dT%H:%M"))
            precip.append(p)
        return {"baixado_em": time.time(), "fonte": "met.no",
                "hourly": {"time": times, "precipitation": precip}}

    # ---- cache ----
    def _ler_cache(self) -> dict | None:
        try:
            return json.loads(self.cache.read_text(encoding="utf-8"))
        except Exception:
            return None

    def _gravar_cache(self, d: dict) -> None:
        try:
            self.cache.parent.mkdir(parents=True, exist_ok=True)
            self.cache.write_text(json.dumps(d), encoding="utf-8")
        except Exception:
            pass

    def atualizar(self, forcar: bool = False) -> dict | None:
        c = self._ler_cache()
        if c and not forcar and (time.time() - c["baixado_em"]) < self.s.previsao_ttl_min * 60:
            return c
        for fn in (self._baixar_open_meteo, self._baixar_met):
            try:
                novo = fn()
                self._gravar_cache(novo)
                return novo
            except Exception:
                continue
        return c  # plano B: último cache (pode estar velho; a idade é checada em obter)

    # ---- consulta ----
    def obter(self, ts: datetime) -> dict | None:
        d = self.atualizar()
        if not d:
            return None
        idade_h = (time.time() - d["baixado_em"]) / 3600.0
        h = d["hourly"]
        serie = pd.DataFrame({"time": pd.to_datetime(h["time"]), "p": h["precipitation"]}).set_index("time")["p"].astype(float)
        chave = pd.Timestamp(ts).floor("h")
        if chave not in serie.index:
            return None
        chuva = float(serie.loc[chave])
        acum = float(serie.loc[chave - pd.Timedelta(hours=23): chave].sum())
        prev = float(serie.loc[chave + pd.Timedelta(hours=1): chave + pd.Timedelta(hours=6)].sum())
        rad = None
        if "shortwave_radiation" in h:
            rs = pd.Series(h["shortwave_radiation"], index=pd.to_datetime(h["time"]))
            rad = float(rs.loc[chave]) if chave in rs.index and pd.notna(rs.loc[chave]) else None
        previsao_valida = idade_h <= self.s.previsao_max_idade_h
        return {
            "radiacao_w_m2": rad, "chuva_mm": chuva, "chuva_acum_24h_mm": acum,
            "previsao_chuva_6h_mm": prev if previsao_valida else None,
            "previsao_chuva_6h_sim": int(prev >= self.s.chuva_relevante_mm) if previsao_valida else None,
            "idade_h": round(idade_h, 2), "fonte": d["fonte"],
        }


def criar_clima(s: Settings):
    return ClimaArquivo(s) if s.clima_fonte == "arquivo" else ClimaAPI(s)


if __name__ == "__main__":  # python -m app.clima  -> baixa/atualiza o cache (rodar antes da demo)
    from .config import get_settings
    st = get_settings()
    api = ClimaAPI(st)
    d = api.atualizar(forcar=True)
    print("OK" if d else "FALHOU", d and d["fonte"], st.cache_previsao)
