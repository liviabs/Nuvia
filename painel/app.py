"""Painel Nuvia (Streamlit) — frente C, Anne.

Mostra em tempo real o que a API da Lívia entrega: umidade, bomba, histórico de irrigações e, principalmente,
o MOTIVO de cada decisão. Controles: modo automático/manual, irrigação manual e parada de emergência.

Rodar (com a API no ar):
    pip install streamlit plotly pandas requests
    export NUVIA_API=http://localhost:8000        # padrão
    export NUVIA_API_TOKEN=...                    # só se a API exigir (modo hardware). NUNCA no código/repositório
    streamlit run painel/app.py
"""
from __future__ import annotations

import os
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st

API = os.environ.get("NUVIA_API", "http://localhost:8000").rstrip("/")
TOKEN = os.environ.get("NUVIA_API_TOKEN", "")
CAMPO = os.environ.get("NUVIA_CAMPO", "campo01")
RESULTADOS = Path(__file__).resolve().parents[1] / "validacao" / "resultados"
ASSETS = Path(__file__).resolve().parent / "assets"
LOGO = ASSETS / "logo_nuvia.png"
FAVICON = ASSETS / "favicon_nuvia.png"

st.set_page_config(page_title="Nuvia — Irrigação inteligente",
                   page_icon=str(FAVICON) if FAVICON.exists() else "💧", layout="wide")

ORIGEM_TXT = {"modelo_v2": "IA (modelo v2)", "modelo_reserva": "IA (modelo reserva, sem previsão)",
              "limiar": "Regra de limiar", "manual": "Manual", "emergencia": "Emergência", "cronograma": "Cronograma"}
BLOQUEIO_TXT = {"emergencia_ativa": "emergência ativa", "sensor_invalido": "sensor inválido", "bomba_ja_ligada": "bomba já ligada",
                "intervalo_minimo": "intervalo mínimo entre irrigações", "limite_diario": "limite diário de bomba",
                "minutos_limitados": "minutos reduzidos pelo limite de segurança", "solo_umido": "veto: solo já úmido",
                "offline": "dispositivo offline"}


# ------------------------------------------------------------------ acesso à API
def get(caminho: str, **params):
    try:
        r = requests.get(f"{API}{caminho}", params=params, timeout=5)
        r.raise_for_status()
        return r.json()
    except Exception as e:  # noqa: BLE001
        return {"_erro": str(e)}


def post(caminho: str, corpo: dict):
    h = {"X-API-Key": TOKEN} if TOKEN else {}
    try:
        r = requests.post(f"{API}{caminho}", json=corpo, headers=h, timeout=5)
        if r.status_code == 401:
            return False, "A API exige token: defina NUVIA_API_TOKEN no ambiente do painel."
        r.raise_for_status()
        return True, r.json()
    except Exception as e:  # noqa: BLE001
        return False, str(e)


def agir(ok: bool, resposta, msg_ok: str) -> None:
    """Mostra o resultado e recarrega a página para os botões refletirem o novo estado."""
    if ok:
        st.toast(msg_ok, icon="✅")
        st.rerun()
    else:
        st.error(f"Não foi possível: {resposta}")


def df_de(lista) -> pd.DataFrame:
    d = pd.DataFrame(lista if isinstance(lista, list) else [])
    if "ts" in d:
        # a API mistura horários com e sem frações de segundo; sem format="ISO8601" o pandas descarta os do 2º formato
        try:
            d["ts"] = pd.to_datetime(d["ts"], errors="coerce", format="ISO8601")
        except (TypeError, ValueError):  # pandas < 2.0
            d["ts"] = pd.to_datetime(d["ts"], errors="coerce")
        d = d.sort_values("ts")
    return d


# ------------------------------------------------------------------ gráficos
def grafico_umidade(leit: pd.DataFrame, irrig: pd.DataFrame, cfg: dict) -> go.Figure:
    fig = go.Figure()
    ok = leit[leit["sensor_ok"] == True] if "sensor_ok" in leit else leit  # noqa: E712
    fig.add_trace(go.Scatter(x=ok["ts"], y=ok["solo_pct"], mode="lines", name="Umidade do solo (%)", line=dict(color="#1f77b4", width=2)))
    if "sensor_ok" in leit and (~leit["sensor_ok"].astype(bool)).any():
        f = leit[leit["sensor_ok"] == False]  # noqa: E712
        fig.add_trace(go.Scatter(x=f["ts"], y=[cfg.get("pm_pct", 11)] * len(f), mode="markers", name="Sensor falhou",
                                 marker=dict(color="#d62728", symbol="x", size=7)))
    for y, nome, cor, dash in [(cfg.get("cc_pct"), "Capacidade de campo", "#2ca02c", "dot"),
                               (cfg.get("limiar_solo_pct"), "Gatilho de irrigação", "#ff7f0e", "dash"),
                               (cfg.get("pm_pct"), "Ponto de murcha", "#d62728", "dot")]:
        if y is not None:
            fig.add_hline(y=y, line=dict(color=cor, dash=dash, width=1), annotation_text=nome, annotation_position="top left")
    if len(irrig):
        i2 = irrig.dropna(subset=["ts"])
        ys = [ok.loc[ok["ts"] <= t, "solo_pct"].iloc[-1] if (ok["ts"] <= t).any() else None for t in i2["ts"]]
        fig.add_trace(go.Scatter(x=i2["ts"], y=ys, mode="markers", name="Irrigação",
                                 marker=dict(color="#17becf", symbol="triangle-up", size=11),
                                 text=[f"{m:.0f} min ({o})" for m, o in zip(i2["minutos"], i2["origem"])], hoverinfo="text+x"))
    fig.update_layout(height=380, margin=dict(l=10, r=10, t=20, b=10), yaxis_title="Umidade volumétrica (%)",
                      legend=dict(orientation="h", y=-0.2))
    return fig


# ------------------------------------------------------------------ componentes
@st.fragment(run_every=5)
def painel_vivo():
    cfg = get("/api/config")
    if "_erro" in cfg:
        st.error(f"Sem conexão com a API em {API}. Suba o backend (`docker compose --profile virtual up`) "
                 f"e confira NUVIA_API. Detalhe: {cfg['_erro']}")
        return
    est = get(f"/api/campos/{CAMPO}/estado")
    if "_erro" in est:
        st.info("Backend no ar, mas o campo ainda não enviou leituras. Ligue o dispositivo virtual ou o ESP32/Wokwi.")
        return

    ult, dec = est.get("ultima_leitura") or {}, est.get("ultima_decisao") or {}
    if est.get("emergencia"):
        st.error("🛑 PARADA DE EMERGÊNCIA ATIVA — a bomba não liga até a liberação.")
    elif not est.get("online"):
        st.warning(f"Dispositivo OFFLINE — modo local: {est.get('modo_local')}. Nenhum comando é enviado; vale a regra local de limiar.")
    if ult and ult.get("sensor_ok") is False:
        st.warning("Sensor de solo com falha: o sistema NÃO irriga automaticamente enquanto a leitura for inválida.")

    c = st.columns(5)
    solo = ult.get("solo_pct")
    c[0].metric("Umidade do solo", f"{solo:.1f} %" if solo is not None else "—",
                None if solo is None else f"{solo - cfg['limiar_solo_pct']:+.1f} pp do gatilho", help="Gatilho = ponto em que a planta começa a sofrer (FAO-56).")
    c[1].metric("Bomba", "LIGADA 💧" if ult.get("bomba") else "desligada")
    c[2].metric("Temperatura do ar", f"{ult['temp_c']:.0f} °C" if ult.get("temp_c") is not None else "—")
    c[3].metric("Umidade do ar", f"{ult['umid_ar_pct']:.0f} %" if ult.get("umid_ar_pct") is not None else "—")
    c[4].metric("Modo", est.get("modo", "auto").upper(), "dispositivo online" if est.get("online") else "dispositivo offline", delta_color="normal" if est.get("online") else "inverse")
    st.caption(f"Última leitura: {ult.get('ts', '—')} · origem do dispositivo: {ult.get('origem', '—')}")

    st.subheader("Última decisão do sistema")
    if dec:
        origem = ORIGEM_TXT.get(dec.get("origem"), dec.get("origem"))
        veto = "VETO DE SECA" in (dec.get("motivo") or "")
        if veto:
            origem = "🛟 Veto de seca (regra de segurança, acima do modelo)"
            if not dec.get("executada") and dec.get("bloqueio"):
                origem = "🛟 Veto de seca acionado, mas barrado pelos limites de segurança"
        corpo = f"**{origem}** · {dec.get('ts')}\n\n{dec.get('motivo')}"
        if dec.get("bloqueio"):
            corpo += f"\n\n⚠️ Ajuste de segurança: {BLOQUEIO_TXT.get(dec['bloqueio'], dec['bloqueio'])}"
        (st.warning if veto else st.success if dec.get("executada") else st.info)(corpo)
    else:
        st.write("Ainda sem decisões.")

    nleit = st.sidebar.slider("Horas de histórico no gráfico", 24, 720, 168, 24)
    leit = df_de(get(f"/api/campos/{CAMPO}/leituras", limite=nleit * 6))
    irr = df_de(get(f"/api/campos/{CAMPO}/irrigacoes", limite=300))
    irr = irr.rename(columns={"minutos": "minutos"}) if len(irr) else irr
    if len(leit):
        st.plotly_chart(grafico_umidade(leit, irr, cfg), width="stretch")


def aba_decisoes():
    d = df_de(get(f"/api/campos/{CAMPO}/decisoes", limite=300))
    if d.empty:
        st.info("Sem decisões ainda.")
        return
    d["Origem"] = d["origem"].map(ORIGEM_TXT).fillna(d["origem"])
    d.loc[d["motivo"].fillna("").str.contains("VETO DE SECA"), "Origem"] = "Veto de seca"
    d["Ação"] = d.apply(lambda r: f"Irrigou {r['minutos_final']:.0f} min" if r["executada"] else ("Bloqueada" if r["bloqueio"] else "Não irrigou"), axis=1)
    so_irrig = st.checkbox("Mostrar só decisões de irrigar", value=True)
    v = d[(d["irrigar_modelo"] == True) | (d["executada"] == True)] if so_irrig else d  # noqa: E712
    st.dataframe(v.sort_values("ts", ascending=False)[["ts", "Ação", "Origem", "prob", "motivo"]].rename(
        columns={"ts": "Quando", "prob": "Prob. IA", "motivo": "Por quê"}), width="stretch", hide_index=True)
    st.caption("Cada linha é uma decisão horária. A coluna **Por quê** é o texto gerado pelo backend para essa decisão.")


def aba_irrigacoes():
    irr = df_de(get(f"/api/campos/{CAMPO}/irrigacoes", limite=500))
    if irr.empty:
        st.info("Nenhuma irrigação registrada.")
        return
    irr["Origem"] = irr["origem"].map(ORIGEM_TXT).fillna(irr["origem"])
    c = st.columns(3)
    c[0].metric("Irrigações", len(irr))
    c[1].metric("Minutos de bomba", f"{irr['minutos_executados'].fillna(irr['minutos']).sum():.0f}")
    c[2].metric("Última", str(irr["ts"].max()))
    st.dataframe(irr.sort_values("ts", ascending=False)[["ts", "minutos", "minutos_executados", "Origem", "estado", "detalhe"]].rename(
        columns={"ts": "Quando", "minutos": "Min. pedidos", "minutos_executados": "Min. executados", "estado": "Estado do comando"}),
        width="stretch", hide_index=True)
    por_dia = irr.assign(dia=irr["ts"].dt.date).groupby("dia")["minutos"].sum().reset_index()
    st.bar_chart(por_dia, x="dia", y="minutos")


def aba_eventos():
    e = df_de(get(f"/api/campos/{CAMPO}/eventos", limite=200))
    if e.empty:
        st.info("Sem eventos.")
        return
    st.dataframe(e.sort_values("ts", ascending=False)[["ts", "tipo", "detalhe"]], width="stretch", hide_index=True)


def aba_controles():
    est = get(f"/api/campos/{CAMPO}/estado")
    cfg = get("/api/config")
    if "_erro" in cfg:
        st.error("API indisponível: controles desativados.")
        return
    modo_atual = est.get("modo", "auto") if "_erro" not in est else "auto"
    st.markdown(f"**Modo atual:** `{modo_atual}` — no modo **manual** a IA continua decidindo e registrando, mas **não executa**.")
    a, b = st.columns(2)
    if a.button("Modo automático", disabled=modo_atual == "auto", width="stretch"):
        ok, r = post(f"/api/campos/{CAMPO}/modo", {"modo": "auto"})
        agir(ok, r, "Modo automático ligado.")
    if b.button("Modo manual", disabled=modo_atual == "manual", width="stretch"):
        ok, r = post(f"/api/campos/{CAMPO}/modo", {"modo": "manual"})
        agir(ok, r, "Modo manual ligado.")

    st.divider()
    st.markdown("#### Irrigar agora")
    tmax = float(cfg["tempo_max_bomba_min"])
    mins = st.number_input("Minutos", min_value=1.0, max_value=tmax, value=10.0, step=1.0,
                           help=f"Limite por ciclo: {tmax:.0f} min · por dia: {cfg['max_min_dia']:.0f} min. O firmware também aplica esses limites.")
    if st.button("💧 Irrigar", width="stretch"):
        ok, r = post(f"/api/campos/{CAMPO}/manual/irrigar", {"minutos": mins})
        (st.success if ok else st.error)(f"Resposta do sistema: {r}")

    st.divider()
    st.markdown("#### Parada de emergência")
    em = bool(est.get("emergencia")) if "_erro" not in est else False
    if em:
        st.error("Emergência ATIVA.")
        if st.button("Liberar emergência", width="stretch"):
            ok, r = post(f"/api/campos/{CAMPO}/emergencia", {"ativa": False})
            agir(ok, r, "Emergência liberada.")
    else:
        if st.button("🛑 PARAR TUDO (emergência)", type="primary", width="stretch"):
            ok, r = post(f"/api/campos/{CAMPO}/emergencia", {"ativa": True})
            agir(ok, r, "Emergência ativada: bomba desligada e comandos bloqueados.")
    if not cfg.get("api_exige_token"):
        st.caption("⚠️ A API está sem token (aceitável só em modo virtual).")


def aba_validacao():
    st.markdown("Resultados da simulação de 90 dias (mesmo clima para todas as estratégias). Gerados por `python -m validacao.nuvia_validacao`.")
    for arq, titulo in [("tabela_janelas.csv", "Janelas de clima (caso base)"), ("tabela_cenarios.csv", "Cenários difíceis (janela J2)")]:
        p = RESULTADOS / arq
        if p.exists():
            st.subheader(titulo)
            st.dataframe(pd.read_csv(p), width="stretch", hide_index=True)
        else:
            st.info(f"Rode a validação para gerar {arq}.")
    st.caption("Atenção: validação 100 % simulada (solo simulado, previsão ruidosa simulada). Não é prova de campo.")


# ------------------------------------------------------------------ página
if LOGO.exists():
    col_logo, col_titulo = st.columns([1, 9], vertical_alignment="center")
    col_logo.image(str(LOGO), width=90)
    col_titulo.title("Nuvia — irrigação inteligente")
else:  # sem a logo, mantém o título antigo
    st.title("💧 Nuvia — irrigação inteligente")
st.caption(f"Campo **{CAMPO}** · feijão · solo franco-arenoso · API: {API}")
painel_vivo()
t = st.tabs(["Decisões e justificativas", "Irrigações", "Eventos", "Controles", "Validação (90 dias)"])
with t[0]:
    aba_decisoes()
with t[1]:
    aba_irrigacoes()
with t[2]:
    aba_eventos()
with t[3]:
    aba_controles()
with t[4]:
    aba_validacao()
st.sidebar.markdown("---\nDados de clima: Open-Meteo (CC BY 4.0, uso não comercial).")