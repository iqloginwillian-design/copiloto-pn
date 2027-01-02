"""Backtest do checklist da Retracao M5. Usa a MESMA conta que o robo de sinais usa (checklist_m5.py)."""
import sys
import numpy as np
import pandas as pd
from backtest_retracao import baixar, inventar, PAYOUT, EMPATE_MIN
from checklist_m5 import preparar, avaliar, REGRAS

PARES = ["EURUSD=X", "GBPUSD=X", "USDJPY=X", "AUDUSD=X", "EURJPY=X", "USDCAD=X", "USDCHF=X", "NZDUSD=X"]


def rodar(par, df1):
    pre, linhas = preparar(df1), []
    grupos = {k: g for k, g in df1.groupby(df1.index.floor("5min"))}
    for i, T in enumerate(pre["m5"].index):
        g = grupos.get(T)
        if g is None or len(g) < 5:
            continue
        atr = pre["m5"]["atr"].values[i]
        p2 = (g["c"].iloc[1] - g["o"].iloc[0]) / atr if atr > 0 else np.nan
        if abs(p2) >= 1:
            linhas.append(dict(par=par, t=T, tipo="antigo", r=np.sign(g["c"].iloc[-1] - g["c"].iloc[1]) * -np.sign(p2)))
        for n in (1, 2):
            s = avaliar(pre, i, g.iloc[:n])
            if s:
                linhas.append(dict(par=par, t=T, tipo="zona", r=np.sign(g["c"].iloc[-1] - s["entrada"]) * s["dir"],
                                   pulo=abs(s["pulo"]), **s["regras"]))
                break
    return linhas


def linha(nome, d):
    w, l = int((d.r > 0).sum()), int((d.r < 0).sum())
    n = w + l
    if not n:
        return f"{nome:<34} sem entradas"
    a = w / n
    d = d.sort_values("t"); m = len(d) // 2
    f = lambda x: (x.r > 0).sum() / max(1, (x.r != 0).sum())
    e = 1.96 * (a * (1 - a) / n) ** .5
    return (f"{nome:<34} n={n:<5} acerto={a:6.1%} (entre {max(0, a - e):.0%} e {min(1, a + e):.0%}) "
            f"metades={f(d.iloc[:m]):.0%}/{f(d.iloc[m:]):.0%} lucro={w * PAYOUT - l:+.1f}")


def main():
    teste = "--teste" in sys.argv
    L = []
    for k, p in enumerate(PARES[:2] if teste else PARES):
        d = inventar(seed=k) if teste else baixar(p, "1m")
        if d is None or len(d) < 5000:
            print(p, "sem dados"); continue
        print(f"{p}: {len(d)} velas, {d.index[0]:%d/%m} a {d.index[-1]:%d/%m}", flush=True)
        L += rodar(p, d)
    d = pd.DataFrame(L)
    z = d[d.tipo == "zona"].copy()
    z[REGRAS] = z[REGRAS].astype(bool)
    print(f"\nPrecisa de {EMPATE_MIN:.1%} pra empatar.\n")
    print(linha("ANTIGO: pulo de 1 ATR", d[d.tipo == "antigo"]))
    print(linha("SO A ZONA (regras 2 e 5)", z))
    for r in REGRAS:
        print(linha(f"  zona + {r}", z[z[r]]))
        print(linha(f"  zona SEM passar em {r}", z[~z[r]]))
    todas = z[REGRAS].sum(axis=1)
    for q in range(4, len(REGRAS) + 1):
        print(linha(f"  passa em {q}+ das {len(REGRAS)}", z[todas >= q]))
    print(linha("CHECKLIST COMPLETO", z[todas == len(REGRAS)]))
    print(linha("zona + pulo de 1 ATR", z[z.pulo >= 1]))
    print("\nAntigo por par / zona por par")
    for p in d.par.unique():
        print(linha(f"  {p} antigo", d[(d.par == p) & (d.tipo == 'antigo')])); print(linha(f"  {p} zona", z[z.par == p]))


if __name__ == "__main__":
    main()
