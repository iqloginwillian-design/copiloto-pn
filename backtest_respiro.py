"""
Backtest RESPIRO / RETRACAO COM FILTRO DE PULLBACK (binarias) - versao 1
Ideia do Willian (12/12/2026): o pullback e so FILTRO, pra saber que o preco vai respirar;
a entrada e de RETRACAO, CONTRA o preco, com expiracao longa (1 hora).

Dois jeitos de ler a ideia, os dois testados:

MODO A "respiro":
  - Tendencia no tempo maior (EMA20 inclinada, preco do lado certo).
  - O preco correu a favor da tendencia: as ultimas K velas fecharam a favor
    e o preco esta esticado X ATR longe da media de 20.
  - Filtro de reversaozinha (testado): nenhum / pavio de rejeicao >= 30% na ultima vela /
    RSI(14) >= 70 na alta (<= 30 na baixa) / os dois juntos.
  - Entra CONTRA a tendencia (apostando no respiro/pullback) na abertura da proxima vela.
  - Expiracao: 2 ou 4 velas.

MODO B "retracao da vela grande":
  - Igual a retracao do Tiago, so que numa vela maior: a vela de 1 hora da um pulo
    de K x ATR nos primeiros 15 ou 30 minutos (velas de M15).
  - Filtro de respiro (opcional): a ultima vela de M15 ja mostra pavio contra o pulo
    (>= 40% da vela) ou fechou contra.
  - Filtro de tendencia (opcional): o pulo foi a favor da tendencia maior.
  - Entra CONTRA o pulo; expiracao no FIM da vela de 1 hora.

Cada modo roda em duas escalas:
  "M15/1h" : velas de 15 min, tendencia/vela grande de 1 hora   (~59 dias de dados)
  "H1/4h"  : tudo 4x maior, so pra ver se a ideia aguenta 2 anos de dados
Payout 85% -> precisa acertar mais de 54,1%.

Uso: python backtest_respiro.py          (precos reais)
     python backtest_respiro.py --teste  (precos inventados)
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
ESCALAS = {  # nome: (intervalo Yahoo, dias, tempo maior)
    "M15/1h": ("15m", 59, "1h"),
    "H1/4h": ("1h", 720, "4h"),
}


# ------------------------------------------------------------------ dados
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
    df.index.name = None
    return df.dropna()


def inventar(freq, n, seed):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2025-01-06", periods=n, freq=freq, tz="UTC", name="Datetime")
    c = 1.10 + np.cumsum(rng.normal(0, 0.0008, n))
    o = np.r_[c[0], c[:-1]]
    r = np.abs(rng.normal(0, 0.0005, n))
    d = pd.DataFrame({"o": o, "h": np.maximum(o, c) + r, "l": np.minimum(o, c) - r, "c": c}, index=idx)
    d.index.name = None
    return d


def atr(d, n=14):
    pc = d["c"].shift(1)
    tr = pd.concat([d["h"] - d["l"], (d["h"] - pc).abs(), (d["l"] - pc).abs()], axis=1).max(axis=1)
    return tr.rolling(n).mean()


def tendencia(d, tf_maior):
    """Tendencia do tempo maior usando so velas maiores JA FECHADAS no momento do sinal."""
    freq = d.index.to_series().diff().mode().iloc[0]
    maior = d["c"].resample(tf_maior).last().dropna()
    ema = maior.ewm(span=20, adjust=False).mean()
    t = pd.DataFrame({"c_m": maior, "ema": ema, "ema_ant": ema.shift(3)})
    t.index = t.index + pd.Timedelta(tf_maior)
    t.index.name = "t"
    esq = pd.DataFrame({"t": d.index + freq})
    m = pd.merge_asof(esq, t.reset_index(), on="t", direction="backward")
    up = ((m["ema"] > m["ema_ant"]) & (m["c_m"] > m["ema"])).values
    dn = ((m["ema"] < m["ema_ant"]) & (m["c_m"] < m["ema"])).values
    return np.where(up, 1, np.where(dn, -1, 0))


# ------------------------------------------------------------------ modo A
def rsi(c, n=14):
    dlt = c.diff()
    up = dlt.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-dlt.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def modo_a(d, tend, K, X, E, rev="nenhum"):
    o, h, l, c = d["o"].values, d["h"].values, d["l"].values, d["c"].values
    cor = np.sign(c - o)
    rng_ = np.where(h - l > 0, h - l, np.nan)
    pav_topo = (h - np.maximum(o, c)) / rng_
    pav_fundo = (np.minimum(o, c) - l) / rng_
    rs = rsi(d["c"]).values
    ema = d["c"].ewm(span=20, adjust=False).mean().values
    at = atr(d).values
    out, i, N = [], 30, len(d)
    while i < N - E - 1:
        td = tend[i]
        if td != 0 and np.isfinite(at[i]) and at[i] > 0 \
                and all(cor[i - k] == td for k in range(K)) \
                and (c[i] - ema[i]) * td / at[i] >= X \
                and _reversao(rev, td, pav_topo[i], pav_fundo[i], rs[i]):
            res = np.sign(c[i + E] - o[i + 1]) * (-td)
            out.append((d.index[i + 1], res))
            i += E + 1
            continue
        i += 1
    return out


def _reversao(rev, td, pt, pf, r):
    """Filtro de reversaozinha na ultima vela antes da entrada."""
    if rev == "nenhum":
        return True
    if rev == "pavio":   # a vela ja deixou pavio de rejeicao contra a corrida (>= 30%)
        return (pt if td > 0 else pf) >= 0.3
    if rev == "rsi":     # sobrecomprado (>= 70) na alta / sobrevendido (<= 30) na baixa
        return r >= 70 if td > 0 else r <= 30
    if rev == "pavio+rsi":
        return _reversao("pavio", td, pt, pf, r) and _reversao("rsi", td, pt, pf, r)
    return True


# ------------------------------------------------------------------ modo B
def preparar_b(d, tf_maior):
    F = tf_maior
    base = d.index.floor(F)
    freq = d.index.to_series().diff().mode().iloc[0]
    por_vela = int(pd.Timedelta(F) / freq)
    pos = ((d.index - base) / freq).astype(int)
    g = d.groupby(base)
    big = pd.DataFrame({"o": g["o"].first(), "h": g["h"].max(), "l": g["l"].min(),
                        "c": g["c"].last(), "n": g["c"].size()})
    big["atr"] = atr(big).shift(1)
    for n in (1, 2):
        sub = d[pos == n - 1]
        sb = sub.index.floor(F)
        big[f"p{n}"] = sub["c"].groupby(sb).last()
        big[f"so{n}"] = sub["o"].groupby(sb).last()
        big[f"sh{n}"] = sub["h"].groupby(sb).last()
        big[f"sl{n}"] = sub["l"].groupby(sb).last()
    tend = pd.Series(tendencia(d, F), index=d.index)
    big["tend"] = tend.groupby(base).first()
    big = big[big["n"] == por_vela].dropna()
    return big


def modo_b(big, n, k, respiro, filtro_tend):
    p, o_ = big[f"p{n}"], big["o"]
    pulo = (p - o_) / big["atr"]
    s = big[pulo.abs() >= k].copy()
    s["dir"] = -np.sign(pulo[pulo.abs() >= k])  # contra o pulo
    if respiro:
        so, sh, sl, sc = s[f"so{n}"], s[f"sh{n}"], s[f"sl{n}"], s[f"p{n}"]
        rng_ = (sh - sl).replace(0, np.nan)
        pav_topo = (sh - np.maximum(so, sc)) / rng_
        pav_fundo = (np.minimum(so, sc) - sl) / rng_
        subiu = s["dir"] < 0
        pav = np.where(subiu, pav_topo, pav_fundo)
        contra = np.sign(sc - so) == s["dir"]
        s = s[(pav >= 0.4) | contra]
    if filtro_tend:
        s = s[s["tend"] == -s["dir"]]  # o pulo foi a favor da tendencia
    res = np.sign(s["c"] - s[f"p{n}"]) * s["dir"]
    return list(zip(s.index, res))


# ------------------------------------------------------------------ resumo
def resumir(lista):
    if not lista:
        return 0, 0, 0, np.nan, 0.0
    r = np.array([x[1] for x in lista])
    w, l = int((r > 0).sum()), int((r < 0).sum())
    lucro = w * PAYOUT - l
    return len(r), w, l, (w / (w + l) if w + l else np.nan), round(lucro, 2)


def main():
    teste = "--teste" in sys.argv
    linhas, info = [], []
    for esc, (iv, dias, tf_m) in ESCALAS.items():
        dados = {}
        if teste:
            n = 5600 if iv == "15m" else 12000
            dados = {f"TESTE{s}": inventar(iv.replace("m", "min"), n, s) for s in (1, 2, 3)}
        else:
            for p in PARES:
                try:
                    d = baixar(p, iv, dias)
                except Exception as e:
                    print(f"Erro {p} {iv}: {e}")
                    d = None
                if d is not None and len(d) > 500:
                    dados[p] = d
                    info.append(f"{esc} {p}: {len(d)} velas, {d.index[0]:%d/%m/%y} a {d.index[-1]:%d/%m/%y}")
                else:
                    info.append(f"{esc} {p}: SEM DADOS")
        tends, bigs = {}, {}
        for p, d in dados.items():
            try:
                tends[p] = tendencia(d, tf_m)
                bigs[p] = preparar_b(d, tf_m)
            except Exception as e:
                info.append(f"{esc} {p}: ERRO ao preparar ({e})")

        variacoes = []
        for K, X, E, rev in itertools.product([2, 3], [0.0, 1.0], [2, 4], ["nenhum", "pavio", "rsi", "pavio+rsi"]):
            variacoes.append(("A respiro", f"{K} velas a favor, esticado>={X}ATR, exp={E} velas, reversao={rev}",
                              lambda p, K=K, X=X, E=E, rev=rev: modo_a(dados[p], tends[p], K, X, E, rev)))
        for n, k, rsp, ft in itertools.product([1, 2], [0.5, 0.75, 1.0], [False, True], [False, True]):
            variacoes.append(("B retracao", f"entra apos {n} vela(s), pulo>={k}ATR, respiro={'sim' if rsp else 'nao'}, tend={'sim' if ft else 'nao'}",
                              lambda p, n=n, k=k, rsp=rsp, ft=ft: modo_b(bigs[p], n, k, rsp, ft)))

        for modo, desc, fn in variacoes:
            tudo, pos = [], 0
            for p in bigs:
                lst = fn(p)
                tudo += lst
                q, w, l, a, lu = resumir(lst)
                pos += lu > 0
                linhas.append(dict(escala=esc, modo=modo, variacao=desc, par=p, entradas=q,
                                   wins=w, losses=l, acerto=a, lucro_un=lu))
            tudo.sort(key=lambda x: x[0])
            q, w, l, a, lu = resumir(tudo)
            meio = len(tudo) // 2
            linhas.append(dict(escala=esc, modo=modo, variacao=desc, par="TODOS", entradas=q,
                               wins=w, losses=l, acerto=a, lucro_un=lu,
                               acerto_1a_metade=resumir(tudo[:meio])[3], acerto_2a_metade=resumir(tudo[meio:])[3],
                               pares_positivos=pos, pares=len(bigs)))

    r = pd.DataFrame(linhas)
    r.to_csv("respiro_resultados.csv", index=False)
    t = r[r["par"] == "TODOS"].sort_values("acerto", ascending=False)
    txt = ["# Backtest Respiro / Retracao com filtro de pullback (v1)" + (" - DADOS DE TESTE" if teste else ""), ""]
    txt += info + ["", f"Payout {PAYOUT:.0%} -> precisa acertar {EMPATE_MIN:.1%} pra empatar.", "",
                   "| escala | modo | variacao | entradas | acerto | 1a metade | 2a metade | pares + | lucro (un) |",
                   "|---|---|---|---|---|---|---|---|---|"]
    for _, x in t.iterrows():
        txt.append(f"| {x.escala} | {x.modo} | {x.variacao} | {x.entradas} | {x.acerto:.1%} | "
                   f"{x.acerto_1a_metade:.1%} | {x.acerto_2a_metade:.1%} | {int(x.pares_positivos)}/{int(x.pares)} | {x.lucro_un:+.1f} |")
    bons = t[(t.acerto > EMPATE_MIN) & (t.acerto_1a_metade > EMPATE_MIN) & (t.acerto_2a_metade > EMPATE_MIN)
             & (t.entradas >= 100) & (t.pares_positivos >= 0.75 * t.pares)]
    txt += ["", f"Variacoes que passam (acima de {EMPATE_MIN:.1%} nas duas metades, 100+ entradas, lucro em 3/4 dos pares): {len(bons)}"]
    open("respiro_resumo.md", "w").write("\n".join(txt) + "\n")
    print("\n".join(txt))


if __name__ == "__main__":
    main()
