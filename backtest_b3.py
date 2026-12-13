"""
BACKTEST B3 - Rompimento de topo no diario (adaptacao da estrategia da cripto)
Roda no GitHub (baixa precos do Yahoo Finance, sufixo .SA).

Estrategia (igual ao cartao):
- Filtro: grafico SEMANAL em alta (fechamento acima da MME 30 semanas, e ela subindo).
- Entrada: a vela DIARIA fecha acima do topo dos ultimos 20 dias (rompimento).
  Compra na ABERTURA do dia seguinte (a bolsa fecha a noite).
- Stop: 2 ATR(14) abaixo da entrada.
- Saida movel: quando o fechamento diario cai abaixo do fundo dos ultimos 20 dias.
- Risco 0,5% por operacao, sem alavancagem. Custos: 0,05% por ponta.
- Dados desde 2010. Testa variacoes (topo 15/20/30, saida 10/20, stop 1,5/2/3 ATR)
  e divide em duas metades, pra ver se e robusta.

Uso: python backtest_b3.py
"""
import itertools
from datetime import datetime

import numpy as np
import pandas as pd

ACOES = ["BOVA11", "PETR4", "VALE3", "ITUB4", "BBDC4", "ABEV3", "B3SA3", "WEGE3",
         "RENT3", "BBAS3", "ITSA4", "SUZB3", "GGBR4", "PRIO3", "RADL3", "EQTL3",
         "JBSS3", "LREN3", "RAIL3", "VIVT3", "CSAN3", "ELET3", "HAPV3", "TOTS3",
         "EMBR3", "CMIG4", "BRFS3", "UGPA3", "CPLE6", "SBSP3"]
RISCO = 0.005
CUSTO = 0.0005
TOPOS = [15, 20, 30]
SAIDAS = [10, 20]
STOPS = [1.5, 2.0, 3.0]


def baixar(ticker):
    import yfinance as yf
    d = yf.download(ticker + ".SA", start="2010-01-01", progress=False, auto_adjust=True)
    if d is None or len(d) < 300:
        return None
    if isinstance(d.columns, pd.MultiIndex):
        d.columns = d.columns.get_level_values(0)
    d = d[["Open", "High", "Low", "Close"]].dropna()
    d.columns = ["o", "h", "l", "c"]
    return d


def inventar(seed):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2010-01-04", periods=4000)
    c = 10 * np.exp(np.cumsum(rng.normal(0.0004, 0.02, len(idx))))
    o = c * (1 + rng.normal(0, 0.005, len(idx)))
    h = np.maximum(o, c) * (1 + np.abs(rng.normal(0, 0.008, len(idx))))
    l = np.minimum(o, c) * (1 - np.abs(rng.normal(0, 0.008, len(idx))))
    return pd.DataFrame({"o": o, "h": h, "l": l, "c": c}, index=idx)


def preparar(d):
    pc = d["c"].shift(1)
    tr = pd.concat([d["h"] - d["l"], (d["h"] - pc).abs(), (d["l"] - pc).abs()], axis=1).max(axis=1)
    d["atr"] = tr.rolling(14).mean()
    # tendencia semanal: MME 30 semanas, so com semanas ja fechadas
    sem = d["c"].resample("W-FRI").last().dropna()
    ema = sem.ewm(span=30, adjust=False).mean()
    alta = (sem > ema) & (ema > ema.shift(1))
    alta.index = alta.index + pd.Timedelta(days=3)  # disponivel na semana seguinte
    d["tend_sem"] = alta.reindex(d.index, method="ffill").fillna(False)
    return d


def rodar(d, topo, saida, stop_atr):
    o, h, l, c = d["o"].values, d["h"].values, d["l"].values, d["c"].values
    atr = d["atr"].values
    tend = d["tend_sem"].values
    hi = pd.Series(c).rolling(topo).max().shift(1).values   # topo dos N dias anteriores
    lo = pd.Series(c).rolling(saida).min().shift(1).values  # fundo dos N dias anteriores
    n = len(d)
    pos = False
    ent = stp = 0.0
    tam = 0.0
    trades = []
    for i in range(35, n - 1):
        if not pos:
            if tend[i] and np.isfinite(atr[i]) and atr[i] > 0 and c[i] > hi[i]:
                ent = o[i + 1]                      # compra na abertura do dia seguinte
                stp = ent - stop_atr * atr[i]
                risco_un = ent - stp
                if risco_un <= 0:
                    continue
                tam = RISCO / (risco_un / ent)      # fracao da banca
                pos = True
                ent_i = i + 1
        else:
            # stop intradia
            if l[i] <= stp:
                ret = (stp - ent) / ent - 2 * CUSTO
                trades.append((d.index[i], ret * tam))
                pos = False
            # saida movel no fechamento
            elif c[i] < lo[i]:
                ret = (c[i] - ent) / ent - 2 * CUSTO
                trades.append((d.index[i], ret * tam))
                pos = False
    return trades


def resumo(trades):
    if not trades:
        return 0, np.nan, 0.0, 0.0
    r = np.array([t[1] for t in trades])
    R = r / RISCO  # em multiplos de risco
    acerto = (r > 0).mean()
    # curva e drawdown
    eq = np.cumsum(R)
    dd = (np.maximum.accumulate(eq) - eq).max() if len(eq) else 0
    return len(r), acerto, round(eq[-1], 1), round(dd, 1)


def main():
    import os
    teste = not os.environ.get("REAL") and "--real" not in __import__("sys").argv
    dados = {}
    if teste:
        dados = {f"T{i}": inventar(i) for i in range(1, 6)}
        print("MODO TESTE (precos inventados)")
    else:
        for a in ACOES:
            try:
                d = baixar(a)
            except Exception as e:
                print(f"{a}: erro {e}"); d = None
            if d is not None:
                dados[a] = d
                print(f"{a}: {len(d)} dias, {d.index[0]:%Y} a {d.index[-1]:%Y}")
            else:
                print(f"{a}: sem dados")
    prep = {a: preparar(d.copy()) for a, d in dados.items()}

    linhas = []
    for topo, saida, st in itertools.product(TOPOS, SAIDAS, STOPS):
        todos = []
        porpar = {}
        for a, d in prep.items():
            tr = rodar(d, topo, saida, st)
            todos += tr
            porpar[a] = resumo(tr)[2]
        todos.sort(key=lambda x: x[0])
        n, ac, lucro, dd = resumo(todos)
        meio = len(todos) // 2
        l1 = resumo(todos[:meio])[2]; l2 = resumo(todos[meio:])[2]
        pos = sum(1 for v in porpar.values() if v > 0)
        linhas.append(dict(topo=topo, saida=saida, stop=st, trades=n, acerto=ac,
                           lucro_R=lucro, queda_R=dd, metade1_R=l1, metade2_R=l2,
                           acoes_lucro=pos, acoes=len(porpar)))

    r = pd.DataFrame(linhas).sort_values("lucro_R", ascending=False)
    r.to_csv("backtest_b3_resultados.csv", index=False)
    out = ["# BACKTEST B3 (v9) - rompimento de topo no diario" + (" - TESTE" if teste else ""), "",
           f"Acoes: {len(prep)} | risco {RISCO:.1%}/op | custo {CUSTO:.2%}/ponta",
           "R = multiplo de risco. +100R com risco 0,5% ~ +50% na banca (aprox, sem juros compostos).", "",
           "| topo | saida | stop(ATR) | trades | acerto | lucro(R) | queda(R) | 1a met | 2a met | acoes+ |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for _, x in r.iterrows():
        out.append(f"| {x.topo} | {x.saida} | {x.stop} | {x.trades} | {x.acerto:.0%} | "
                   f"{x.lucro_R:+.0f} | {x.queda_R:.0f} | {x.metade1_R:+.0f} | {x.metade2_R:+.0f} | "
                   f"{int(x.acoes_lucro)}/{int(x.acoes)} |")
    robusta = r[(r.metade1_R > 0) & (r.metade2_R > 0) & (r.acoes_lucro >= 0.6 * r.acoes)]
    out += ["", f"Variacoes robustas (lucro nas duas metades e em 60%+ das acoes): {len(robusta)} de {len(r)}"]
    open("backtest_b3_resumo.md", "w").write("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
