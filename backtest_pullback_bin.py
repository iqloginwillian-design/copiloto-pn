"""
Backtest PULLBACK com expiracao longa (binarias) - versao 1

Ideia (conversa de 12/12/2026):
- Tendencia no tempo maior: media de 20 (EMA20) inclinada e preco do lado certo dela.
    M15 -> tendencia no 1h      |  H1 -> tendencia no 4h
- Pullback: as N velas antes da confirmacao foram CONTRA a tendencia (um respiro),
  sem quebrar o ultimo fundo (na alta) / topo (na baixa) das 20 velas anteriores.
- Confirmacao: a vela fecha A FAVOR da tendencia, com corpo >= 50% da vela
  e pavio contra pequeno (<= 30%).
- Entrada na ABERTURA da vela seguinte. Expiracao: E velas pra frente.
    M15: 1, 2 ou 4 velas (15 min, 30 min, 1 hora)
    H1 : 1, 2 ou 4 velas (1 h, 2 h, 4 h)
- Payout 85%: precisa acertar mais de 54,1% pra empatar. Empate devolve.

Dados (Yahoo, gratis): M15 ~59 dias; H1 ~2 anos.
Uso: python backtest_pullback_bin.py          (precos reais)
     python backtest_pullback_bin.py --teste  (precos inventados, so pra ver se roda)
"""
import sys
import itertools
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

PARES = ["EURUSD=X", "GBPUSD=X", "USDJPY=X", "AUDUSD=X", "EURJPY=X",
         "USDCAD=X", "USDCHF=X", "NZDUSD=X"]
PAYOUT = 0.85
EMPATE_MIN = 1 / (1 + PAYOUT)

TEMPOS = {  # vela: (intervalo Yahoo, dias, tempo da tendencia)
    "M15": ("15m", 59, "1h"),
    "H1": ("1h", 720, "4h"),
}
NS = [1, 2, 3]          # velas de pullback contra a tendencia
EXPS = [1, 2, 4]        # expiracao em velas
CONFS = ["corpo", "corpo+maxima"]  # corpo: so o corpo bom; +maxima: tambem fecha alem da max/min da vela anterior


def baixar(ticker, intervalo, dias):
    import yfinance as yf
    fim = datetime.now(timezone.utc)
    partes, a = [], fim - timedelta(days=dias)
    passo = timedelta(days=59 if intervalo == "15m" else 700)
    while a < fim:
        b = min(a + passo, fim)
        d = yf.download(ticker, start=a, end=b, interval=intervalo, progress=False, auto_adjust=False)
        if len(d):
            if isinstance(d.columns, pd.MultiIndex):
                d.columns = d.columns.get_level_values(0)
            partes.append(d[["Open", "High", "Low", "Close"]])
        a = b
    if not partes:
        return None
    df = pd.concat(partes)
    df = df[~df.index.duplicated()].sort_index()
    df.columns = ["o", "h", "l", "c"]
    df.index = pd.to_datetime(df.index, utc=True)
    return df.dropna()


def inventar(freq, n, seed):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2025-01-06", periods=n, freq=freq, tz="UTC")
    c = 1.10 + np.cumsum(rng.normal(0, 0.0008, n))
    o = np.r_[c[0], c[:-1]]
    r = np.abs(rng.normal(0, 0.0005, n))
    idx.name = "Datetime"  # igual ao Yahoo
    return pd.DataFrame({"o": o, "h": np.maximum(o, c) + r, "l": np.minimum(o, c) - r, "c": c}, index=idx)


def preparar(df, tf_maior):
    """Coloca a tendencia do tempo maior (so com velas JA FECHADAS) em cada vela."""
    d = df.copy()
    d.index.name = None
    freq = d.index.to_series().diff().mode().iloc[0]
    maior = d["c"].resample(tf_maior).last().dropna()
    ema = maior.ewm(span=20, adjust=False).mean()
    t = pd.DataFrame({"c_m": maior, "ema": ema, "ema_ant": ema.shift(3)})
    t.index = t.index + pd.Timedelta(tf_maior)          # disponivel so quando a vela maior fecha
    t.index.name = "t"
    esq = pd.DataFrame({"t": d.index + freq})            # hora que a vela atual fecha
    m = pd.merge_asof(esq, t.reset_index(), on="t", direction="backward")
    m.index = d.index
    up = (m["ema"] > m["ema_ant"]) & (m["c_m"] > m["ema"])
    dn = (m["ema"] < m["ema_ant"]) & (m["c_m"] < m["ema"])
    d["tend"] = np.where(up, 1, np.where(dn, -1, 0))
    d["cor"] = np.sign(d["c"] - d["o"])
    rng_ = (d["h"] - d["l"]).replace(0, np.nan)
    d["corpo"] = (d["c"] - d["o"]).abs() / rng_
    d["pav_sup"] = (d["h"] - d[["o", "c"]].max(axis=1)) / rng_
    d["pav_inf"] = (d[["o", "c"]].min(axis=1) - d["l"]) / rng_
    return d


def sinais(d, n, exp, conf):
    o, h, l, c = d["o"].values, d["h"].values, d["l"].values, d["c"].values
    tend, cor = d["tend"].values, d["cor"].values
    corpo, ps, pi = d["corpo"].values, d["pav_sup"].values, d["pav_inf"].values
    out = []
    i = 25
    N = len(d)
    while i < N - exp - 1:
        tdir = tend[i]
        if tdir != 0 and cor[i] == tdir and corpo[i] >= 0.5:
            pav_contra = ps[i] if tdir > 0 else pi[i]
            ok = pav_contra <= 0.3
            ok &= all(cor[i - k] == -tdir for k in range(1, n + 1))
            ini = i - n
            if tdir > 0:
                ok &= l[ini:i].min() > l[ini - 20:ini].min()
                if conf == "corpo+maxima":
                    ok &= c[i] > h[i - 1]
            else:
                ok &= h[ini:i].max() < h[ini - 20:ini].max()
                if conf == "corpo+maxima":
                    ok &= c[i] < l[i - 1]
            if ok:
                ent, sai = o[i + 1], c[i + exp]
                res = np.sign(sai - ent) * tdir
                out.append((d.index[i + 1], res))
                i += exp + 1   # nao abre outra no mesmo par enquanto esta aberta
                continue
        i += 1
    s = pd.DataFrame(out, columns=["t", "res"]).set_index("t")
    s["lucro"] = np.where(s["res"] > 0, PAYOUT, np.where(s["res"] < 0, -1.0, 0.0)) if len(s) else []
    return s


def resumir(s):
    w, l = int((s["res"] > 0).sum()), int((s["res"] < 0).sum())
    return len(s), w, l, (w / (w + l) if w + l else np.nan), round(float(s["lucro"].sum()), 2)


def main():
    teste = "--teste" in sys.argv
    linhas, info = [], []
    for vela, (iv, dias, tf_m) in TEMPOS.items():
        dados = {}
        if teste:
            n = 5600 if vela == "M15" else 12000
            dados = {f"TESTE{k}": inventar(iv.replace("m", "min"), n, k) for k in (1, 2)}
        else:
            for p in PARES:
                try:
                    d = baixar(p, iv, dias)
                except Exception as e:
                    print(f"Erro {p} {iv}: {e}")
                    d = None
                if d is not None and len(d) > 500:
                    dados[p] = d
                    info.append(f"{vela} {p}: {len(d)} velas, {d.index[0]:%d/%m/%y} a {d.index[-1]:%d/%m/%y}")
                else:
                    info.append(f"{vela} {p}: SEM DADOS")
        prep = {}
        for p, d in dados.items():
            try:
                prep[p] = preparar(d, tf_m)
            except Exception as e:
                info.append(f"{vela} {p}: ERRO ao preparar ({e})")
        for n, exp, conf in itertools.product(NS, EXPS, CONFS):
            tudo = []
            for p, d in prep.items():
                s = sinais(d, n, exp, conf)
                tudo.append(s)
                q, w, l, a, lu = resumir(s)
                linhas.append(dict(vela=vela, par=p, pullback=n, exp=exp, conf=conf,
                                   entradas=q, wins=w, losses=l, acerto=a, lucro_un=lu))
            s = pd.concat(tudo).sort_index() if tudo else pd.DataFrame(columns=["res", "lucro"])
            q, w, l, a, lu = resumir(s)
            meio = len(s) // 2
            a1 = resumir(s.iloc[:meio])[3] if meio else np.nan
            a2 = resumir(s.iloc[meio:])[3] if meio else np.nan
            pos = sum(1 for x in linhas if x["vela"] == vela and x["par"] != "TODOS" and x["pullback"] == n
                      and x["exp"] == exp and x["conf"] == conf and x["lucro_un"] > 0)
            linhas.append(dict(vela=vela, par="TODOS", pullback=n, exp=exp, conf=conf, entradas=q,
                               wins=w, losses=l, acerto=a, lucro_un=lu,
                               acerto_1a_metade=a1, acerto_2a_metade=a2, pares_positivos=pos))

    r = pd.DataFrame(linhas)
    r.to_csv("pullback_bin_resultados.csv", index=False)
    t = r[r["par"] == "TODOS"].sort_values("acerto", ascending=False)
    txt = ["# Backtest Pullback com expiracao longa (v1)" + (" - DADOS DE TESTE" if teste else ""), ""]
    txt += info + ["", f"Payout {PAYOUT:.0%} -> precisa acertar {EMPATE_MIN:.1%} pra empatar.",
                   "exp = expiracao em velas (M15: 4 = 1 hora; H1: 4 = 4 horas)", "",
                   "| vela | pullback (velas) | exp | confirmacao | entradas | acerto | 1a metade | 2a metade | pares + | lucro (un) |",
                   "|---|---|---|---|---|---|---|---|---|---|"]
    for _, x in t.iterrows():
        txt.append(f"| {x.vela} | {x.pullback} | {x.exp} | {x.conf} | {x.entradas} | {x.acerto:.1%} | "
                   f"{x.acerto_1a_metade:.1%} | {x.acerto_2a_metade:.1%} | {int(x.pares_positivos)} | {x.lucro_un:+.1f} |")
    bons = t[(t.acerto > EMPATE_MIN) & (t.acerto_1a_metade > EMPATE_MIN)
             & (t.acerto_2a_metade > EMPATE_MIN) & (t.entradas >= 100)]
    txt += ["", f"Variacoes que passam (acima de {EMPATE_MIN:.1%} nas duas metades, 100+ entradas): {len(bons)}"]
    open("pullback_bin_resumo.md", "w").write("\n".join(txt) + "\n")
    print("\n".join(txt))


if __name__ == "__main__":
    main()
