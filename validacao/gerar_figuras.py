"""Gera as figuras do pôster a partir de validacao/resultados/*.csv.   python -m validacao.gerar_figuras"""
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

R = Path(__file__).resolve().parent / "resultados"
COR = {"Cronograma fixo": "#999999", "Limiar": "#ff7f0e", "Limiar + previsão": "#2ca02c", "Random Forest (Nuvia)": "#1f77b4"}
EST = list(COR)


def fig_curvas():
    nomes = {"cronograma": "Cronograma fixo", "limiar": "Limiar", "limiar_previsao": "Limiar + previsão", "random_forest": "Random Forest (Nuvia)"}
    fig, ax = plt.subplots(len(nomes), 1, figsize=(11, 8), sharex=True, sharey=True)
    for a, (arq, nome) in zip(ax, nomes.items()):
        d = pd.read_csv(R / f"serie_J2_{arq}.csv", parse_dates=["time"])
        a.plot(d["time"], d["solo_pct"], color=COR[nome], lw=1.2)
        a.axhline(17.6, color="#ff7f0e", ls="--", lw=0.8); a.axhline(23, color="green", ls=":", lw=0.8); a.axhline(11, color="red", ls=":", lw=0.8)
        i = d[d["min_bomba"] > 0]
        a.scatter(i["time"], [d["solo_pct"].max() + 0.6] * len(i), marker="v", color="#17becf", s=22)
        a.set_ylabel("Solo (%)"); a.set_title(f"{nome} — {len(i)} irrigações", loc="left", fontsize=10)
    ax[-1].set_xlabel("Janela J2 (90 dias, abr–jul/2026)")
    fig.suptitle("Umidade do solo por estratégia (tracejado = gatilho 17,6 %; pontilhado = capacidade de campo e ponto de murcha)", fontsize=10)
    fig.tight_layout(); fig.savefig(R / "fig_curvas_J2.png", dpi=160); plt.close(fig)


def fig_janelas():
    d = pd.read_csv(R / "tabela_janelas.csv")
    d = d[(d["Estratégia"] != "Sem irrigação")]
    jan = list(dict.fromkeys(d["Janela"]))
    fig, ax = plt.subplots(1, 3, figsize=(14, 4.2))
    for a, col, tit in zip(ax, ["Água (mm)", "Horas de estresse", "Água perdida (mm)"], ["Água aplicada (mm)", "Horas de estresse da planta", "Água perdida por drenagem (mm)"]):
        w = 0.2
        for k, e in enumerate(EST):
            v = [d[(d["Janela"] == j) & (d["Estratégia"] == e)][col].iloc[0] for j in jan]
            a.bar([x + (k - 1.5) * w for x in range(len(jan))], v, w, label=e, color=COR[e])
        a.set_xticks(range(len(jan))); a.set_xticklabels([j.split(" (")[0] for j in jan], fontsize=8, rotation=10); a.set_title(tit, fontsize=10)
    ax[0].legend(fontsize=7)
    fig.tight_layout(); fig.savefig(R / "fig_janelas.png", dpi=160); plt.close(fig)


def fig_cenarios():
    d = pd.read_csv(R / "tabela_cenarios.csv")
    d = d[d["Estratégia"] != "Cronograma fixo"]
    cen = list(dict.fromkeys(d["Cenário"]))
    fig, ax = plt.subplots(1, 2, figsize=(14, 4.8), sharey=True)
    for a, col, tit in zip(ax, ["Horas de estresse", "Água (mm)"], ["Horas de estresse (menor é melhor)", "Água aplicada, mm"]):
        h = 0.2
        for k, e in enumerate(EST[1:]):
            v = [d[(d["Cenário"] == c) & (d["Estratégia"] == e)][col].iloc[0] for c in cen]
            a.barh([y + (k - 1) * h for y in range(len(cen))], v, h, label=e, color=COR[e])
        a.set_title(tit, fontsize=10); a.set_yticks(range(len(cen))); a.set_yticklabels(cen, fontsize=8); a.invert_yaxis()
    ax[0].legend(fontsize=7)
    fig.tight_layout(); fig.savefig(R / "fig_cenarios.png", dpi=160); plt.close(fig)


def fig_veto():
    d = pd.read_csv(R / "tabela_veto.csv")
    est = ["Limiar", "Random Forest (Nuvia)", "RF + veto (nível 14%)", "RF + veto (persistência 12 h)"]
    cor = {"Limiar": COR["Limiar"], "Random Forest (Nuvia)": COR["Random Forest (Nuvia)"],
           "RF + veto (nível 14%)": "#9467bd", "RF + veto (persistência 12 h)": "#d62728"}
    casos = list(dict.fromkeys(d["Caso"]))
    fig, ax = plt.subplots(figsize=(10, 5.2))
    h, teto = 0.2, 120
    for k, e in enumerate(est):
        v = [d[(d["Caso"] == c) & (d["Estratégia"] == e)]["Horas de estresse"].iloc[0] for c in casos]
        ys = [y + (k - 1.5) * h for y in range(len(casos))]
        ax.barh(ys, [min(x, teto) for x in v], h, label=e, color=cor[e])
        for y, x in zip(ys, v):
            ax.text(min(x, teto) + 2, y, f"{x:.0f}" + (" →" if x > teto else ""), va="center", fontsize=7)
    ax.set_yticks(range(len(casos))); ax.set_yticklabels(casos, fontsize=8); ax.invert_yaxis()
    ax.set_xlim(0, teto + 25); ax.set_xlabel("Horas de estresse em 90 dias (menor é melhor; barras cortadas em 120 h)")
    ax.legend(fontsize=7, loc="lower right"); ax.set_title("Efeito do veto de seca sobre o Random Forest", fontsize=10)
    fig.tight_layout(); fig.savefig(R / "fig_veto.png", dpi=160); plt.close(fig)


if __name__ == "__main__":
    fig_curvas(); fig_janelas(); fig_cenarios()
    if (R / "tabela_veto.csv").exists():
        fig_veto()
    print("figuras em", R)
