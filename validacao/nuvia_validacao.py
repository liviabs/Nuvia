"""Nuvia — Validação de 90 dias (frente C, Anne).

Roda a MESMA estação simulada (mesmo clima, mesma planta, mesma bomba) para cada estratégia de irrigação
e mede: água usada, horas de estresse da planta e irrigações desnecessárias.

O que é reaproveitado das colegas (nada é reimplementado):
  - Física do solo e da cultura ........ ia/config/config_cultura_solo.yaml (Stefanne): balde FAO-56, Kc, TAW, RAW
  - Modelo de IA ....................... app.decisao.decidir -> ia/src/predict_v2.predict (Stefanne + Lívia)
  - Regra de limiar .................... app.decisao.decidir_limiar (Lívia)
  - Regras de segurança ................ app.seguranca.aplicar + veto de solo úmido (Lívia)
  - Sensor de ar DHT11 ................. app.sensor_ar.degradar_dht11 (Lívia)

Uso (na raiz do repositório Nuvia-main, com a pasta validacao/ dentro dele):
    python -m validacao.nuvia_validacao            # tudo: janelas + cenários -> validacao/resultados/
    python -m validacao.nuvia_validacao --rapido   # só as 3 janelas, 1 semente
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import warnings
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

warnings.filterwarnings("ignore")

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("NUVIA_ROOT", HERE.parent))  # raiz do repo Nuvia-main (tem app/ e ia/)
sys.path.insert(0, str(ROOT))

from app import decisao, seguranca  # noqa: E402
from app.config import Settings  # noqa: E402
from app.sensor_ar import degradar_dht11  # noqa: E402

CLIMA_CSV = HERE / "data" / "clima_validacao.csv"
SAIDA = HERE / "resultados"
VAZAO_BOMBA = 1.5          # mm/min — vazão da bomba virtual (a do modelo v2 / dispositivo virtual)
SEM_IRRIGACAO_H = 1_000_000  # mesmo valor do treino quando nunca houve irrigação
HORAS = 2160
GUARDA_PP = float(os.environ.get("NUVIA_GUARDA_PP", "4"))  # 0 desliga o atalho (mais lento)

# Janelas de 90 dias. As de 2026 estão no período de TESTE da Stefanne (o modelo não viu esses dados no treino).
JANELAS = {
    "J1 chuvosa (jan-mar/26)": "2026-01-01 00:00",
    "J2 transição (abr-jul/26)": "2026-04-01 00:00",
    "J3 seca→chuva (jul-out/26)": "2026-07-26 00:00",
}
JANELA_TREINO = {"Seca de 2024 (VISTA no treino)": "2024-05-28 14:00"}

VETO_RE = re.compile(r"^RF \+ veto \((nível|persistência) ([0-9.]+)")  # ex.: "RF + veto (nível 14%)", "RF + veto (persistência 12 h)"
ESTRATEGIAS_VETO = ["Limiar", "Random Forest (Nuvia)", "RF + veto (nível 14%)", "RF + veto (persistência 12 h)"]
SENSIBILIDADE_VETO = ["RF + veto (nível 12.5%)", "RF + veto (nível 15.5%)", "RF + veto (persistência 6 h)", "RF + veto (persistência 24 h)"]
SLUG = {"Sem irrigação": "sem", "Cronograma fixo": "cronograma", "Limiar": "limiar",
        "Limiar + previsão": "limiar_previsao", "Random Forest (Nuvia)": "random_forest"}
ESTRATEGIAS = ["Sem irrigação", "Cronograma fixo", "Limiar", "Limiar + previsão", "Random Forest (Nuvia)"]


# --------------------------------------------------------------------------- planta e solo (verdade física)
class Planta:
    """Balde de água da zona radicular (mesmas equações do simulador da Stefanne)."""

    def __init__(self, y: dict):
        s, c = y["solo"], y["cultura"]
        self.cc = float(s["capacidade_campo"]["valor"])
        self.pm = float(s["ponto_murcha"]["valor"])
        self.zr = float(c["profundidade_raiz_m"]["valor"])
        self.p = float(c["fracao_deplecao_p"]["valor"])
        self.ajuste_p = bool(c["fracao_deplecao_p"].get("ajuste_por_etc", False))
        self.taw = 1000 * (self.cc - self.pm) * self.zr
        f = c["duracao_fases_dias"]
        self.n_ini, self.n_dev, self.n_mid = (int(f[k]["valor"]) for k in ("inicial", "desenvolvimento", "meio_ciclo"))
        self.kc_ini, self.kc_mid, self.kc_fim = (float(c["kc"][k]["valor"]) for k in ("inicial", "meio_ciclo", "final"))
        self.frac0 = float(y["simulador"]["umidade_inicial_fracao_agua_disponivel"])

    def kc(self, dia: int) -> float:
        if dia <= self.n_ini:
            return self.kc_ini
        if dia <= self.n_ini + self.n_dev:
            return self.kc_ini + (dia - self.n_ini) / self.n_dev * (self.kc_mid - self.kc_ini)
        return self.kc_mid if dia <= self.n_ini + self.n_dev + self.n_mid else self.kc_fim

    def theta(self, dep: float) -> float:
        return float(np.clip(self.cc - dep / (1000 * self.zr), self.pm, self.cc))


# --------------------------------------------------------------------------- cenários
@dataclass
class Cenario:
    nome: str = "base"
    previsao: str = "leve"              # leve | forte | invertida | indisponivel
    sem_chuva: bool = False             # seca prolongada sintética (zera a chuva da janela)
    sensor_falha: tuple | None = None   # (h_ini, h_fim): sensor de solo devolve null (sensor_ok=false)
    sensor_travado: tuple | None = None # (h_ini, h_fim): sensor trava num valor alto e continua "ok" (falha NÃO detectada)
    offline: tuple | None = None        # (h_ini, h_fim): sem conexão -> regra local de limiar
    ruido_solo_pp: float = 0.0          # desvio-padrão do erro do sensor de solo (pontos percentuais)
    descricao: str = ""


CENARIOS = [
    Cenario("Base (previsão leve)", descricao="Clima real, previsão com erro leve (±20 %)."),
    Cenario("Previsão com erro forte", previsao="forte", descricao="Erro de ±50 %, chuvas não previstas e falsos alarmes."),
    Cenario("Previsão totalmente errada", previsao="invertida",
            descricao="Pior caso: avisa chuva quando não chove e 'tempo seco' quando chove."),
    Cenario("Previsão indisponível", previsao="indisponivel",
            descricao="Sem previsão: o RF usa o modelo reserva; a regra de limiar já não usa previsão."),
    Cenario("Seca prolongada", sem_chuva=True, descricao="Chuva zerada nos 90 dias."),
    Cenario("Sensor de solo falha (5 dias)", sensor_falha=(0, 0),
            descricao="Sensor devolve null por 120 h; falha detectada (sensor_ok=false)."),
    Cenario("Sensor TRAVA e não avisa (5 dias)", sensor_travado=(0, 0),
            descricao="Sensor fica preso em 30 % e continua dizendo ok. Falha silenciosa: é o risco real."),
    Cenario("Perda de conexão (5 dias)", offline=(0, 0),
            descricao="Sem rede por 120 h: o dispositivo usa a regra local de limiar + limites de segurança."),
    Cenario("Sensor de solo ruidoso (σ=1 pp)", ruido_solo_pp=1.0, descricao="Erro gaussiano de 1 ponto percentual."),
]


# --------------------------------------------------------------------------- simulação de uma estação
def _prever(c: Cenario, row, nivel_df: pd.DataFrame | None = None):
    """Devolve (previsao_mm, previsao_sim) vistas pelo sistema, ou (None, None) se indisponível."""
    if c.previsao == "indisponivel":
        return None, None
    if c.previsao == "invertida":
        real = row["chuva_observada_proximas_6h_mm"]
        mm = 0.0 if real >= 2.0 else 6.0
        return mm, int(mm > 0)
    k = c.previsao
    return float(row[f"previsao_chuva_6h_{k}_mm"]), int(row[f"previsao_chuva_6h_{k}_sim"])


def simular(estrategia: str, clima: pd.DataFrame, planta: Planta, st: Settings, cen: Cenario, semente: int = 0) -> dict:
    """Roda uma estação de 90 dias, hora a hora. `clima` tem 2160 linhas."""
    rng = np.random.default_rng(semente)
    n = len(clima)
    et0 = clima["et0_mm_h"].to_numpy()
    chuva = clima["chuva_mm"].to_numpy().copy()
    if cen.sem_chuva:
        chuva[:] = 0.0
    chuva_acum = pd.Series(chuva).rolling(24, min_periods=1).sum().to_numpy()
    prox6 = sum(pd.Series(chuva).shift(-h).fillna(0) for h in range(1, 7)).to_numpy()
    clima = clima.copy()
    clima["chuva_observada_proximas_6h_mm"] = prox6
    dia = np.arange(n) // 24 + 1
    kc = np.array([planta.kc(int(d)) for d in dia])
    etc = et0 * kc
    etc_dia = pd.Series(etc).rolling(24, min_periods=1).sum().to_numpy()
    raw = (np.clip(planta.p + 0.04 * (5.0 - etc_dia), 0.1, 0.8) if planta.ajuste_p else np.full(n, planta.p)) * planta.taw

    dep = (1 - planta.frac0) * planta.taw
    ultima = -SEM_IRRIGACAO_H
    theta_antes: list[float] = []      # verdade física
    leit_antes: list[float | None] = []  # o que o sensor mostrou (None = falha)
    minutos_dia: dict[int, float] = {}
    ultimo_ar_ok: tuple[float, float, int] | None = None
    horas_abaixo = 0  # horas seguidas com o solo no gatilho ou abaixo (para o veto por persistência)
    mveto = VETO_RE.match(estrategia)
    ev = dict(agua_mm=0.0, minutos=0.0, n_irrig=0, desnec=0, perdida_irrig_mm=0.0, estresse_h=0, estresse_sev_h=0,
              veto_irrig=0, modelo_h=0, limiar_h=0, reserva_h=0, bloq_seg=0, deplecao_max_mm=0.0)
    serie = []

    for i in range(n):
        d0 = dep
        th = planta.theta(d0)
        theta_antes.append(th * 100)
        ts = clima["time"].iloc[i]
        sf = bool(cen.sensor_falha and cen.sensor_falha[0] <= i < cen.sensor_falha[1])
        stk = bool(cen.sensor_travado and cen.sensor_travado[0] <= i < cen.sensor_travado[1])
        off = bool(cen.offline and cen.offline[0] <= i < cen.offline[1])
        if sf:
            leitura = None
        elif stk:
            leitura = 30.0
        else:
            leitura = th * 100 + (rng.normal(0, cen.ruido_solo_pp) if cen.ruido_solo_pp else 0.0)
        leit_antes.append(leitura)

        minutos, origem, bloqueio = 0.0, "-", None
        h_desde = min(i - ultima, SEM_IRRIGACAO_H)

        if estrategia == "Cronograma fixo":
            # calendário do produtor: 13 min (≈ 20 mm) às 6 h, a cada 4 dias, sem olhar sensor nem clima.
            # Dimensionado para a demanda do meio de ciclo (≈ 4,6 mm/dia): é o melhor calendário FIXO possível
            # para o ciclo inteiro, por isso rega demais na fase inicial (Kc baixo).
            if ts.hour == 6 and dia[i] % 4 == 1:
                minutos, origem = 13.0, "cronograma"
        elif estrategia != "Sem irrigação" and leitura is not None:
            horas_abaixo = horas_abaixo + 1 if leitura <= st.limiar_solo_pct else 0
            # --- o que o backend sabe: a leitura do sensor, o DHT11 e o clima/previsão ---
            temp, umid = degradar_dht11(float(clima["temp_c"].iloc[i]), float(clima["umid_ar_pct"].iloc[i]), rng)
            ultimo_ar_ok = (temp, umid, i)
            lag = lambda k: (leit_antes[i - (k - 1)] if i - (k - 1) >= 0 and leit_antes[i - (k - 1)] is not None else leitura)
            prev_mm, prev_sim = _prever(cen, clima.iloc[i])
            if off:  # sem rede: o dispositivo só tem a regra local de limiar (sem previsão)
                prev_mm = prev_sim = None
            f = {
                "solo_pct_antes": leitura, "temp_c": temp, "umid_ar_pct": umid,
                "radiacao_w_m2": float(clima["radiacao_w_m2"].iloc[i]), "chuva_mm": float(chuva[i]),
                "chuva_acum_24h_mm": float(chuva_acum[i]),
                "solo_pct_lag_1h": lag(1), "solo_pct_lag_3h": lag(3), "solo_pct_lag_6h": lag(6),
                "hora": ts.hour, "dia_ano": ts.timetuple().tm_yday, "horas_desde_ultima_irrigacao": h_desde,
                "previsao_chuva_6h_leve_mm": prev_mm, "previsao_chuva_6h_leve_sim": prev_sim,
            }
            veto = planta.cc * 100 - 1.0
            vetado = seguranca_precheck(h_desde, st)
            if vetado:
                pass
            elif estrategia == "Limiar":
                f_l = dict(f, previsao_chuva_6h_leve_mm=None, previsao_chuva_6h_leve_sim=None)
                r = decisao.decidir_limiar(f_l, st)
                minutos, origem = (r.minutos, "limiar") if r.irrigar else (0.0, "-")
            elif estrategia == "Limiar + previsão" or off:
                r = decisao.decidir_limiar(f, st)
                minutos, origem = (r.minutos, "limiar") if r.irrigar else (0.0, "-")
            elif leitura > st.limiar_solo_pct + GUARDA_PP and not off:
                # atalho de desempenho: com o solo muito acima do gatilho o modelo nunca pede irrigação
                # (conferido: resultados idênticos com e sem o atalho). Conta como decisão do modelo.
                ev["modelo_h" if prev_mm is not None else "reserva_h"] += 1
            else:  # Random Forest (Nuvia): decidir() do backend, com queda para limiar se o modelo falhar
                r = decisao.decidir(f, st)
                if mveto and not r.irrigar:
                    # VETO DE SECA: regra de segurança que vale mesmo contra o modelo e contra a previsão de chuva
                    lim = float(mveto.group(2))
                    acionou = leitura <= lim if mveto.group(1) == "nível" else horas_abaixo >= lim
                    if acionou:
                        r2 = decisao.decidir_limiar(dict(f, previsao_chuva_6h_leve_mm=None, previsao_chuva_6h_leve_sim=None), st)
                        if r2.irrigar:
                            r = decisao.Resultado(True, r2.minutos, "veto_seca", "veto de seca")
                            ev["veto_irrig"] += 1
                if r.irrigar and r.origem != "limiar" and leitura > veto:
                    r = decisao.Resultado(False, 0.0, r.origem, "veto solo úmido")
                    ev["bloq_seg"] += 1
                minutos, origem = (r.minutos, r.origem) if r.irrigar else (0.0, "-")
                ev["modelo_h" if r.origem == "modelo_v2" else "reserva_h" if r.origem == "modelo_reserva" else "limiar_h"] += 1

            if minutos > 0:  # segurança sempre depois da IA (a mesma função do backend)
                ctx = seguranca.ContextoSeguranca(
                    emergencia=False, sensor_ok=True, solo_pct=leitura, bomba_ligada=False,
                    horas_desde_ultima_irrigacao=h_desde, minutos_hoje=minutos_dia.get(int(dia[i]), 0.0),
                    tempo_max_bomba_min=st.tempo_max_bomba_min, intervalo_min_h=st.intervalo_min_h,
                    max_min_dia=st.max_min_dia, solo_min_valido=0.0, solo_max_valido=60.0)
                minutos, bloqueio = seguranca.aplicar(minutos, ctx)
                if minutos <= 0 and bloqueio:
                    ev["bloq_seg"] += 1

        elif estrategia != "Sem irrigação" and leitura is None:
            pass  # sensor falhou (detectado): nenhuma decisão automática (regra do backend)

        # ---- executa a irrigação (a bomba real aplica o limite local de 30 min) ----
        if minutos > 0:
            minutos = min(minutos, st.tempo_max_bomba_min)
            if estrategia == "Cronograma fixo" and minutos_dia.get(int(dia[i]), 0.0) >= st.max_min_dia:
                minutos = 0.0
        irrig_nominal = minutos * VAZAO_BOMBA
        if irrig_nominal > 0:
            aplicada = min(dep, irrig_nominal)
            perdida = irrig_nominal - aplicada
            dep -= aplicada
            ultima = i
            minutos_dia[int(dia[i])] = minutos_dia.get(int(dia[i]), 0.0) + minutos
            ev["agua_mm"] += irrig_nominal
            ev["minutos"] += minutos
            ev["n_irrig"] += 1
            ev["perdida_irrig_mm"] += perdida
            if perdida > 0.5 * irrig_nominal or prox6[i] >= st.chuva_relevante_mm:
                ev["desnec"] += 1
        dep = max(0.0, dep - chuva[i])
        dep = min(planta.taw, dep + etc[i])

        if d0 >= raw[i]:
            ev["estresse_h"] += 1
        if d0 >= 0.9 * planta.taw:
            ev["estresse_sev_h"] += 1
        ev["deplecao_max_mm"] = max(ev["deplecao_max_mm"], d0)
        serie.append((ts, th * 100, irrig_nominal / VAZAO_BOMBA if irrig_nominal else 0.0, origem))

    ev["agua_m3_ha"] = ev["agua_mm"] * 10.0
    ev["estresse_dias"] = ev["estresse_h"] / 24.0
    ev["serie"] = serie
    return ev


def seguranca_precheck(h_desde: float, st: Settings) -> bool:
    """Atalho de desempenho: se o intervalo mínimo ainda não passou a decisão seria bloqueada de qualquer jeito."""
    return h_desde < st.intervalo_min_h


# --------------------------------------------------------------------------- experimentos
def carregar_clima() -> pd.DataFrame:
    return pd.read_csv(CLIMA_CSV, parse_dates=["time"])


def recorte(clima: pd.DataFrame, inicio: str) -> pd.DataFrame:
    i = clima.index[clima["time"] >= pd.Timestamp(inicio)][0]
    return clima.iloc[i:i + HORAS].reset_index(drop=True)


def resumo(ev: dict) -> dict:
    return {
        "Água (mm)": round(ev["agua_mm"], 1), "Água (m³/ha)": round(ev["agua_m3_ha"], 0),
        "Irrigações": ev["n_irrig"], "Bomba (min)": round(ev["minutos"], 0),
        "Horas de estresse": ev["estresse_h"], "Horas de estresse severo": ev["estresse_sev_h"],
        "Irrig. desnecessárias": ev["desnec"], "Água perdida (mm)": round(float(ev["perdida_irrig_mm"]), 1),
        "Bloqueios de segurança": ev["bloq_seg"], "Irrig. por veto": ev["veto_irrig"],
    }


def adaptar_falha(c: Cenario, est: str) -> Cenario:
    """As falhas (120 h) começam 6 h antes da 2ª irrigação que ESTA estratégia faz no caso base da janela J2.
    Falha em hora em que nada seria feito não testa nada, e cada estratégia irriga em horas diferentes."""
    if not (c.sensor_falha or c.sensor_travado or c.offline):
        return c
    arq = SAIDA / f"serie_J2_{SLUG[est]}.csv"
    horas = list(np.flatnonzero(pd.read_csv(arq)["min_bomba"].to_numpy() > 0)) if arq.exists() else []
    alvo = int(horas[1]) if len(horas) > 1 else (int(horas[0]) if horas else 300)
    ini, fim = max(0, alvo - 6), min(HORAS, alvo + 114)
    c = Cenario(**{**c.__dict__})
    if c.sensor_falha: c.sensor_falha = (ini, fim)
    if c.sensor_travado: c.sensor_travado = (ini, fim)
    if c.offline: c.offline = (ini, fim)
    return c


def _tarefa(args):
    est, w, cen, sem, rot = args
    y = yaml.safe_load(open(ROOT / "ia" / "config" / "config_cultura_solo.yaml", encoding="utf-8"))
    ev = simular(est, w, Planta(y), Settings(), cen, sem)
    return rot, est, sem, ev


def rodar(rapido: bool = False, nproc: int | None = None, so_cenarios: bool = False, filtro: list[str] | None = None) -> dict:
    y = yaml.safe_load(open(ROOT / "ia" / "config" / "config_cultura_solo.yaml", encoding="utf-8"))
    planta, st, clima = Planta(y), Settings(), carregar_clima()
    SAIDA.mkdir(exist_ok=True)
    out: dict = {"janelas": [], "cenarios": [], "ruido": []}
    t0 = time.time()

    from multiprocessing import Pool
    todas = {**JANELAS, **JANELA_TREINO}
    if rapido:
        todas = {k: v for k, v in todas.items() if not k.startswith(("J3", "Seca"))}
    tarefas = []
    for nome, ini in ({} if so_cenarios else todas).items():
        w = recorte(clima, ini)
        for est in ESTRATEGIAS:
            tarefas.append((est, w, CENARIOS[0], 0, ("J", nome)))
    w2 = recorte(clima, JANELAS["J2 transição (abr-jul/26)"])
    CEN = [c for c in CENARIOS if not filtro or any(f in c.nome for f in filtro)]
    for cen in ([] if rapido else CEN):
        for est in ESTRATEGIAS[1:]:
            for s_ in (range(5) if cen.ruido_solo_pp else range(1)):
                tarefas.append((est, w2, adaptar_falha(cen, est), s_, ("C", cen.nome)))
    tarefas.sort(key=lambda t: t[0] != "Random Forest (Nuvia)")  # as lentas primeiro
    print(f"{len(tarefas)} simulações...", flush=True)
    with Pool(nproc or max(1, (os.cpu_count() or 2))) as pool:
        resultados = list(pool.imap_unordered(_tarefa, tarefas))
    print(f"[{time.time()-t0:5.0f}s] simulações prontas", flush=True)

    agrup: dict = {}
    for (tipo, rot), est, sem, ev in resultados:
        agrup.setdefault((tipo, rot, est), []).append(ev)
    for nome in ({} if so_cenarios else todas):
        chuva_tot = float(recorte(clima, todas[nome])["chuva_mm"].sum())
        for est in ESTRATEGIAS:
            ev = agrup[("J", nome, est)][0]
            out["janelas"].append({"Janela": nome, "Chuva (mm)": round(chuva_tot, 0), "Estratégia": est, **resumo(ev)})
            if nome.startswith("J2"):
                pd.DataFrame(ev["serie"], columns=["time", "solo_pct", "min_bomba", "origem"]).to_csv(
                    SAIDA / f"serie_J2_{SLUG[est]}.csv", index=False)
    for cen in ([] if rapido else CEN):
        for est in ESTRATEGIAS[1:]:
            evs = agrup[("C", cen.nome, est)]
            r = {k: np.mean([resumo(e)[k] for e in evs]) for k in resumo(evs[0])}
            out["cenarios"].append({"Cenário": cen.nome, "Estratégia": est, **{k: round(float(v), 1) for k, v in r.items()}})

    dj, dc = pd.DataFrame(out["janelas"]), pd.DataFrame(out["cenarios"])
    if not so_cenarios:
        dj.to_csv(SAIDA / "tabela_janelas.csv", index=False)
    if len(dc):
        arq = SAIDA / "tabela_cenarios.csv"
        if filtro and arq.exists():  # atualiza só os cenários filtrados e mantém os demais
            antigo = pd.read_csv(arq)
            dc = pd.concat([antigo[~antigo["Cenário"].isin(dc["Cenário"])], dc])
            ordem = {c.nome: i for i, c in enumerate(CENARIOS)}
            dc = dc.sort_values("Cenário", key=lambda x: x.map(ordem), kind="stable")
        dc.to_csv(arq, index=False)
    json.dump({"cenarios": {c.nome: c.descricao for c in CENARIOS}, "janelas": {**JANELAS, **JANELA_TREINO}},
              open(SAIDA / "descricao_experimentos.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    return out


def rodar_veto(nproc: int | None = None, sementes_ruido: int = 3) -> pd.DataFrame:
    """Compara o RF com e sem o VETO DE SECA nas 3 janelas e em 3 cenários difíceis, mais uma análise de sensibilidade
    do limite do veto na janela chuvosa J1. Saída: resultados/tabela_veto.csv e tabela_veto_sensibilidade.csv"""
    from multiprocessing import Pool
    y = yaml.safe_load(open(ROOT / "ia" / "config" / "config_cultura_solo.yaml", encoding="utf-8"))
    clima, t0 = carregar_clima(), time.time()
    SAIDA.mkdir(exist_ok=True)
    cen = {c.nome: c for c in CENARIOS}
    casos = [(nome, recorte(clima, ini), CENARIOS[0], 1) for nome, ini in JANELAS.items()]
    w2 = recorte(clima, JANELAS["J2 transição (abr-jul/26)"])
    for nome, n in [("Previsão totalmente errada", 1), ("Seca prolongada", 1), ("Sensor de solo ruidoso (σ=1 pp)", sementes_ruido)]:
        casos.append((nome, w2, cen[nome], n))
    tarefas = []
    for nome, w, c, nsem in casos:
        for est in ESTRATEGIAS_VETO:
            for sem in range(nsem):
                tarefas.append((est, w, c, sem, ("V", nome)))
    w1 = recorte(clima, JANELAS["J1 chuvosa (jan-mar/26)"])
    for est in SENSIBILIDADE_VETO:
        tarefas.append((est, w1, CENARIOS[0], 0, ("S", "J1 chuvosa (jan-mar/26)")))
    tarefas.sort(key=lambda t: t[0] == "Limiar")
    print(f"{len(tarefas)} simulações...", flush=True)
    with Pool(nproc or max(1, (os.cpu_count() or 2))) as pool:
        res = list(pool.imap_unordered(_tarefa, tarefas))
    print(f"[{time.time()-t0:5.0f}s] simulações prontas", flush=True)
    agrup: dict = {}
    for (tipo, rot), est, sem, ev in res:
        agrup.setdefault((tipo, rot, est), []).append(ev)
    linhas, sens = [], []
    for nome, *_ in casos:
        for est in ESTRATEGIAS_VETO:
            evs = agrup[("V", nome, est)]
            r = {k: float(np.mean([resumo(e)[k] for e in evs])) for k in resumo(evs[0])}
            linhas.append({"Caso": nome, "Estratégia": est, **{k: round(v, 1) for k, v in r.items()}})
    for est in ["Random Forest (Nuvia)", "RF + veto (nível 14%)", "RF + veto (persistência 12 h)"] + SENSIBILIDADE_VETO:
        ev = (agrup.get(("S", "J1 chuvosa (jan-mar/26)", est)) or agrup[("V", "J1 chuvosa (jan-mar/26)", est)])[0]
        sens.append({"Janela": "J1 chuvosa (jan-mar/26)", "Estratégia": est, **resumo(ev)})
    dv, ds = pd.DataFrame(linhas), pd.DataFrame(sens)
    dv.to_csv(SAIDA / "tabela_veto.csv", index=False)
    ds.to_csv(SAIDA / "tabela_veto_sensibilidade.csv", index=False)
    return dv


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rapido", action="store_true", help="só janelas, sem cenários")
    ap.add_argument("--so-cenarios", action="store_true", help="refaz só os cenários difíceis (mantém tabela_janelas.csv)")
    ap.add_argument("--veto", action="store_true", help="avalia o veto de seca (RF com e sem a regra de segurança)")
    ap.add_argument("--filtro", default="", help="trechos de nomes de cenário, separados por vírgula (ex.: falha,TRAVA,conexão)")
    a = ap.parse_args()
    if a.veto:
        rodar_veto()
        print("Resultados em", SAIDA)
        return
    rodar(a.rapido, so_cenarios=a.so_cenarios or bool(a.filtro), filtro=[f for f in a.filtro.split(",") if f] or None)
    print("Resultados em", SAIDA)


if __name__ == "__main__":
    main()
