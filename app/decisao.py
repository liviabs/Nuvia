"""Decisor: tenta o modelo da parte A; se não puder, cai na regra de limiar. Sempre devolve um motivo em texto."""
from __future__ import annotations
import sys
from dataclasses import dataclass, field
from pathlib import Path

from .config import ROOT, Settings

_IA = Path(__import__("os").environ.get("NUVIA_IA_PATH", str(ROOT / "ia")))
if str(_IA) not in sys.path:
    sys.path.insert(0, str(_IA))

CAMPOS_OBRIGATORIOS = [
    "solo_pct_antes", "temp_c", "umid_ar_pct", "radiacao_w_m2", "chuva_mm", "chuva_acum_24h_mm",
    "solo_pct_lag_1h", "solo_pct_lag_3h", "solo_pct_lag_6h", "hora", "dia_ano", "horas_desde_ultima_irrigacao",
]


@dataclass
class Resultado:
    irrigar: bool
    minutos: float
    origem: str               # modelo_v2 | modelo_reserva | limiar
    motivo: str
    prob: float | None = None
    features: dict = field(default_factory=dict)


def _predict_modelo(features: dict) -> dict:
    from src.predict_v2 import predict  # pacote da parte A (pasta ia/)
    return predict(features)


def decidir_limiar(f: dict, s: Settings, motivo_extra: str = "") -> Resultado:
    """Regra de limiar (decisor provisório / modo de falha): umidade <= gatilho e sem chuva relevante prevista."""
    solo = f["solo_pct_antes"]
    prev = f.get("previsao_chuva_6h_leve_mm")
    chuva_prevista = prev is not None and prev >= s.chuva_relevante_mm
    base = f"regra de limiar: umidade {solo:.1f}% (gatilho {s.limiar_solo_pct:.1f}%)"
    if prev is None:
        base += ", previsão indisponível"
    else:
        base += f", chuva prevista 6 h {prev:.1f} mm"
    if motivo_extra:
        base += f" [{motivo_extra}]"
    if solo <= s.limiar_solo_pct and not chuva_prevista:
        deficit_mm = max(0.0, (s.cc * 100 - solo) / 100.0 * 1000.0 * s.zr)
        minutos = min(deficit_mm / s.vazao_modelo_mm_min, s.tempo_max_bomba_min)
        return Resultado(True, round(minutos, 2), "limiar", f"Irrigar {minutos:.1f} min — {base}.", None, f)
    if solo <= s.limiar_solo_pct and chuva_prevista:
        return Resultado(False, 0.0, "limiar", f"Não irrigar — {base}: chuva relevante prevista.", None, f)
    return Resultado(False, 0.0, "limiar", f"Não irrigar — {base}: solo acima do gatilho.", None, f)


def _decidir_base(f: dict, s: Settings, usar_modelo: bool = True, predict_fn=None) -> Resultado:
    """f: atributos do contrato da parte A (previsao_* pode ser None)."""
    faltando = [c for c in CAMPOS_OBRIGATORIOS if f.get(c) is None]
    if not usar_modelo:
        return decidir_limiar(f, s, "modelo desativado")
    if faltando:
        return decidir_limiar(f, s, f"modelo indisponível: faltam {', '.join(faltando)}")
    try:
        res = (predict_fn or _predict_modelo)(f)
    except Exception as e:  # modelo ausente, versão do sklearn, etc.
        return decidir_limiar(f, s, f"erro no modelo: {type(e).__name__}")
    tem_prev = f.get("previsao_chuva_6h_leve_mm") is not None and f.get("previsao_chuva_6h_leve_sim") is not None
    origem = "modelo_v2" if tem_prev else "modelo_reserva"
    prev_txt = f"chuva prevista 6 h {f['previsao_chuva_6h_leve_mm']:.1f} mm" if tem_prev else "sem previsão (modelo reserva)"
    ctx = (f"umidade {f['solo_pct_antes']:.1f}% (gatilho {s.limiar_solo_pct:.1f}%), {prev_txt}, "
           f"prob. do modelo {res['prob']:.2f}")
    if res["irrigar"]:
        return Resultado(True, float(res["minutos"]), origem,
                         f"Irrigar {res['minutos']:.1f} min (modelo) — {ctx}.", res["prob"], f)
    return Resultado(False, 0.0, origem, f"Não irrigar — {ctx}.", res["prob"], f)


def decidir(f: dict, s: Settings, usar_modelo: bool = True, predict_fn=None) -> Resultado:
    """Decisão final = decisão base (modelo ou limiar) + VETO DE SECA (regra de segurança independente do modelo).

    O veto só age quando a decisão base foi "não irrigar" e o solo está em `s.veto_seca_pct` ou abaixo, perto do ponto de
    murcha. Ele ignora a previsão de chuva e o modelo (que, em estação chuvosa, aprendeu a esperar). A origem fica "limiar"
    (já prevista no contrato MQTT); o texto do motivo diz que foi o veto. Os limites de segurança seguem valendo depois."""
    r = _decidir_base(f, s, usar_modelo, predict_fn)
    lim = getattr(s, "veto_seca_pct", 0.0) or 0.0
    solo = f.get("solo_pct_antes")
    if r.irrigar or lim <= 0 or solo is None or solo > lim:
        return r
    sem_prev = dict(f, previsao_chuva_6h_leve_mm=None, previsao_chuva_6h_leve_sim=None)
    v = decidir_limiar(sem_prev, s)
    if not v.irrigar:
        return r
    motivo = (f"Irrigar {v.minutos:.1f} min — VETO DE SECA: umidade {solo:.1f}% no limite de segurança ({lim:.1f}%, "
              f"ponto de murcha {s.pm * 100:.0f}%); a decisão anterior era esperar ({r.motivo})")
    return Resultado(True, v.minutos, "limiar", motivo, r.prob, f)
