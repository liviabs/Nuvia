"""Regras de segurança aplicadas SEMPRE depois da IA (a IA só recomenda).

Funções puras: recebem dados e devolvem (minutos_permitidos, bloqueio | None).
Regras:
  1. emergência ativa            -> nada liga
  2. sensor falhando / leitura inválida -> não irriga automaticamente
  3. bomba já ligada             -> não envia novo comando
  4. intervalo mínimo entre irrigações (o manual ignora, mas não os limites 5 e 6)
  5. tempo máximo por ciclo      -> minutos = min(minutos, max)
  6. tempo máximo por dia        -> minutos = min(minutos, restante do dia)
"""
from __future__ import annotations
from dataclasses import dataclass


@dataclass
class ContextoSeguranca:
    emergencia: bool
    sensor_ok: bool
    solo_pct: float | None
    bomba_ligada: bool
    horas_desde_ultima_irrigacao: float
    minutos_hoje: float
    tempo_max_bomba_min: float
    intervalo_min_h: float
    max_min_dia: float
    solo_min_valido: float = 0.0     # % — leitura abaixo/acima disso é tratada como sensor falho
    solo_max_valido: float = 60.0


def sensor_plausivel(solo_pct: float | None, sensor_ok: bool, ctx_min: float, ctx_max: float) -> bool:
    return bool(sensor_ok) and solo_pct is not None and ctx_min <= solo_pct <= ctx_max


def aplicar(minutos: float, ctx: ContextoSeguranca, manual: bool = False) -> tuple[float, str | None]:
    """Retorna (minutos permitidos, motivo do bloqueio ou None). Minutos 0 = bloqueado."""
    if minutos <= 0:
        return 0.0, None
    if ctx.emergencia:
        return 0.0, "emergencia_ativa"
    if not manual and not sensor_plausivel(ctx.solo_pct, ctx.sensor_ok, ctx.solo_min_valido, ctx.solo_max_valido):
        return 0.0, "sensor_invalido"
    if ctx.bomba_ligada:
        return 0.0, "bomba_ja_ligada"
    if not manual and ctx.horas_desde_ultima_irrigacao < ctx.intervalo_min_h:
        return 0.0, "intervalo_minimo"
    restante = ctx.max_min_dia - ctx.minutos_hoje
    if restante <= 0:
        return 0.0, "limite_diario"
    permitido = min(minutos, ctx.tempo_max_bomba_min, restante)
    bloqueio = None
    if permitido < minutos:
        bloqueio = "minutos_limitados"   # não bloqueia: apenas reduz
    return round(permitido, 2), bloqueio
