"""
Backtest da RETRACAO (Tiago Goetten / Aulas Trader) - versao 2: M5, mais variacoes em M15 e M30
Regras que o Willian lembrou (o resto foi deduzido e testado em variacoes):

- Vela de M5. Olha o preco depois de 2 minutos (usa velas de 1 minuto).
- Pulo de forca: nos 2 primeiros minutos o preco andou pelo menos K x ATR(14) do M5.
  Se o pulo vier depois disso, nao entra.
- Entrada CONTRA o pulo (pulo pra cima = PUT, pulo pra baixo = CALL),
  expiracao no fim da MESMA vela de M5.
- Filtro de pavio: so entra se as ultimas 20 velas de M5 estao deixando muito pavio.
- Confirmacao no 15, 30 e 60 min (testado de 3 jeitos):
    nenhum : sem confirmacao
    cor    : a vela atual do 15, 30 e 60 esta a favor da entrada
    nivel  : o pulo bateu na maxima/minima da vela anterior do 15, 30 ou 60
Payout 85%. Empate devolve o dinheiro.

Uso:  python backtest_retracao.py          (baixa precos reais do Yahoo)
      python backtest_retracao.py --teste  (dados inventados, so pra ver se o codigo roda)
"""
import sys
import itertools
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

PARES = ["EURUSD=X", "GBPUSD=X", "USDJPY=X", "AUDUSD=X", "EURJPY=X"]
PAYOUT = 0.85
EMPATE_MIN = 1 / (1 + PAYOUT)  # acerto minimo pra empatar (~54,1%)

KS = [0.5, 0.75, 1.0]           # tamanho do pulo (x ATR do M5)
PAVIOS = [None, 0.5, 0.6]       # pavio medio minimo (pavios / tamanho da vela)
CONFIRMS = ["nenhum", "cor", "nivel"]
# vela da operacao: (minutos da vela, dados base em min, velas base ate o ponto de entrada, tempos de confirmacao)
VELAS = {
    "M5":  (5, 1, 2, [15, 30, 60]),      # entra ate 2 min (regra do Tiago: antes de 2,5 min)
    "M15": (15, 5, 1, [45, 90, 180]),    # variacao: entra ate 5 min (1/3 da vela)
    "M30": (30, 5, 2, [90, 180, 360]),   # variacao: entra ate 10 min (1/3 da vela)
}


# ---------------------------------------------------------------- dados
def baixar(ticker, intervalo="1m"):
    """1m: ultimos ~29 dias. 5m: ultimos ~59 dias (limites gratis do Yahoo)."""
    import yfinance as yf
    fim = datetime.now(timezone.utc)
    ini = fim - timedelta(days=29 if intervalo == "1m" else 59)
    partes = []
    a = ini
    while a < fim:
        b = min(a + timedelta(days=7 if intervalo == "1m" else 59), fim)
        d = yf.download(ticker, start=a, end=b, interval=intervalo,
                        progress=False, auto_adjust=False)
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


def inventar(n_dias=20, seed=1, passo=1):
    """Passeio aleatorio de 1 minuto, so pra testar o codigo."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2026-01-05", periods=n_dias * 1440 // passo, freq=f"{passo}min", tz="UTC")
    idx = idx[idx.dayofweek < 5]
    passos = rng.normal(0, 0.00012 * passo ** 0.5, len(idx))
    c = 1.10 + np.cumsum(passos)
    o = np.r_[c[0], c[:-1]]
    ruido = np.abs(rng.normal(0, 0.00008 * passo ** 0.5, len(idx)))
    h = np.maximum(o, c) + ruido
    l = np.minimum(o, c) - ruido * rng.random(len(idx))
    return pd.DataFrame({"o": o, "h": h, "l": l, "c": c}, index=idx)


# ---------------------------------------------------------------- sinais
def montar(df1, vela="M5"):
    """Monta a tabela de velas da operacao com tudo que a estrategia precisa."""
    T, bm, nchk, tfs = VELAS[vela]
    F = f"{T}min"
    base = df1.index.floor(F)
    pos = ((df1.index - base).total_seconds() // 60 // bm).astype(int)
    g = df1.groupby(base)
    m5 = pd.DataFrame({
        "o": g["o"].first(), "h": g["h"].max(), "l": g["l"].min(),
        "c": g["c"].last(), "n": g["c"].size(),
    })
    ini = df1[pos <= nchk - 1]
    gi = ini.groupby(ini.index.floor(F))
    chk = df1[pos == nchk - 1]
    m5["p2"] = chk["c"].groupby(chk.index.floor(F)).last()
    m5["h2"] = gi["h"].max()
    m5["l2"] = gi["l"].min()
    m5["n2"] = gi["c"].size()

    # ATR(14) e pavio medio das velas ANTERIORES (sem olhar o futuro)
    pc = m5["c"].shift(1)
    tr = pd.concat([m5["h"] - m5["l"], (m5["h"] - pc).abs(), (m5["l"] - pc).abs()], axis=1).max(axis=1)
    m5["atr"] = tr.rolling(14).mean().shift(1)
    rng_ = (m5["h"] - m5["l"]).replace(0, np.nan)
    pavio = ((m5["h"] - m5["l"]) - (m5["c"] - m5["o"]).abs()) / rng_
    m5["pavio"] = pavio.rolling(20).mean().shift(1)

    # tempos maiores
    for i, tf in enumerate(tfs):
        htf = df1.resample(f"{tf}min").agg({"o": "first", "h": "max", "l": "min", "c": "last"}).dropna()
        k = m5.index.floor(f"{tf}min")
        m5[f"o{i}"] = htf["o"].reindex(k).values               # abertura da vela atual
        m5[f"ph{i}"] = htf["h"].shift(1).reindex(k).values     # maxima da vela anterior
        m5[f"pl{i}"] = htf["l"].shift(1).reindex(k).values     # minima da vela anterior

    m5 = m5[(m5["n"] == T // bm) & (m5["n2"] == nchk)].dropna()
    m5["pulo"] = (m5["p2"] - m5["o"]) / m5["atr"]
    m5["dir"] = -np.sign(m5["pulo"])  # +1 = CALL, -1 = PUT (contra o pulo)
    res = np.sign(m5["c"] - m5["p2"]) * m5["dir"]
    m5["lucro"] = np.where(res > 0, PAYOUT, np.where(res < 0, -1.0, 0.0))
    m5["res"] = res
    return m5


def filtrar(m5, k, pav, conf):
    s = m5[m5["pulo"].abs() >= k]
    if pav is not None:
        s = s[s["pavio"] >= pav]
    if conf == "cor":
        ok = np.ones(len(s), bool)
        for i in range(3):
            ok &= (s["dir"] * (s["p2"] - s[f"o{i}"]) > 0).values
        s = s[ok]
    elif conf == "nivel":
        ok = np.zeros(len(s), bool)
        for i in range(3):
            put = (s["dir"] < 0) & (s["h2"] >= s[f"ph{i}"])
            call = (s["dir"] > 0) & (s["l2"] <= s[f"pl{i}"])
            ok |= (put | call).values
        s = s[ok]
    return s


def resumir(s):
    n = len(s)
    w = int((s["res"] > 0).sum())
    l = int((s["res"] < 0).sum())
    acerto = w / (w + l) if (w + l) else np.nan
    return n, w, l, acerto, round(float(s["lucro"].sum()), 2)


# ---------------------------------------------------------------- main
def main():
    teste = "--teste" in sys.argv
    d1, d5 = {}, {}
    if teste:
        d1 = {"TESTE1": inventar(seed=1), "TESTE2": inventar(seed=2)}
        d5 = {"TESTE1": inventar(40, 3, 5), "TESTE2": inventar(40, 4, 5)}
    else:
        for p in PARES:
            for iv, alvo, minimo in (("1m", d1, 5000), ("5m", d5, 2000)):
                try:
                    d = baixar(p, iv)
                except Exception as e:
                    print(f"Erro ao baixar {p} {iv}: {e}")
                    d = None
                if d is not None and len(d) > minimo:
                    alvo[p] = d
                    print(f"{p} {iv}: {len(d)} velas, de {d.index[0]:%d/%m} a {d.index[-1]:%d/%m}")
                else:
                    print(f"{p} {iv}: sem dados suficientes")

    linhas = []
    for vela, (T, bm, nchk, tfs) in VELAS.items():
        dados = d1 if bm == 1 else d5
        if not dados:
            continue
        tabelas = {p: montar(d, vela) for p, d in dados.items()}
        for k, pav, conf in itertools.product(KS, PAVIOS, CONFIRMS):
            tudo = []
            for p, m in tabelas.items():
                s = filtrar(m, k, pav, conf)
                tudo.append(s)
                n, w, l, a, lu = resumir(s)
                linhas.append(dict(vela=vela, par=p, k=k, pavio=pav or "-", conf=conf, entradas=n,
                                   wins=w, losses=l, acerto=a, lucro_un=lu))
            s = pd.concat(tudo).sort_index()
            n, w, l, a, lu = resumir(s)
            meio = len(s) // 2
            a1 = resumir(s.iloc[:meio])[3] if meio else np.nan
            a2 = resumir(s.iloc[meio:])[3] if meio else np.nan
            linhas.append(dict(vela=vela, par="TODOS", k=k, pavio=pav or "-", conf=conf, entradas=n,
                               wins=w, losses=l, acerto=a, lucro_un=lu,
                               acerto_1a_metade=a1, acerto_2a_metade=a2))
    if not linhas:
        print("Nenhum dado baixado.")
        sys.exit(1)

    r = pd.DataFrame(linhas)
    r.to_csv("retracao_resultados.csv", index=False)

    t = r[r["par"] == "TODOS"].sort_values("acerto", ascending=False)
    txt = ["# Backtest Retracao (v2: M5, M15, M30)" + (" - DADOS DE TESTE" if teste else ""), "",
           f"Pares: {', '.join(PARES if not teste else d1)}",
           f"Payout {PAYOUT:.0%} -> precisa acertar {EMPATE_MIN:.1%} pra empatar.",
           "M5 usa ~29 dias (velas de 1 min). M15 e M30 usam ~59 dias (velas de 5 min).", "",
           "| vela | pulo (xATR) | pavio | confirmacao | entradas | acerto | 1a metade | 2a metade | lucro (un) |",
           "|---|---|---|---|---|---|---|---|---|"]
    for _, x in t.iterrows():
        txt.append(f"| {x.vela} | {x.k} | {x.pavio} | {x.conf} | {x.entradas} | {x.acerto:.1%} | "
                   f"{x.acerto_1a_metade:.1%} | {x.acerto_2a_metade:.1%} | {x.lucro_un:+.1f} |")
    bons = t[(t.acerto > EMPATE_MIN) & (t.acerto_1a_metade > EMPATE_MIN)
             & (t.acerto_2a_metade > EMPATE_MIN) & (t.entradas >= 100)]
    txt += ["", f"Variacoes que passam (acima de {EMPATE_MIN:.1%} nas duas metades, 100+ entradas): {len(bons)}"]
    open("retracao_resumo.md", "w").write("\n".join(txt) + "\n")
    print("\n".join(txt))


if __name__ == "__main__":
    main()
