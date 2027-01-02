"""
RETRACAO M5 pelo CHECKLIST (Aulas Trader), transformado em numeros.
So olha o passado: nada aqui usa preco que ainda nao existia na hora da entrada.
Os numeros foram escolhidos ANTES do teste, lendo o checklist, e nao ajustados pelo resultado.

 1 macro      : no 1h, mercado lateral ou a favor da entrada
 2 zona       : 2 topos (ou 2 fundos) no mesmo preco, com 2h a 6h entre eles, e zona ainda nao rompida;
                ou 1 topo/fundo de 2h a 6h atras confluindo com linha de tendencia
 3 pavio      : as 2 ultimas velas de M5 deixaram pavio (30% ou mais da vela)
 4 explosao   : da abertura ate o toque o preco andou pelo menos 0,75 ATR
 5 tempo      : toque ate o fim do 2o minuto
 6 m15_m30    : as velas de M15 e M30 em andamento ainda nao estao voltando (pavio < metade do corpo)
 7 posicao    : 1a ou 2a vela de M5 do M15; na 3a, so com confluencia (3+ toques, ou zona + linha)
 8 nascer     : a vela do toque abriu a pelo menos 0,5 ATR da zona
 9 forca      : a vela anterior nao pode ser de forca indo pra zona
10 acumulo    : menos de 3 das ultimas 6 velas fecharam coladas na zona
"""
import numpy as np
import pandas as pd

REGRAS = ["macro", "pavio", "explosao", "m15_m30", "posicao", "nascer", "forca", "acumulo"]
TOL = 0.25      # "mesmo preco" = ate 0,25 ATR


def velas(df1, minutos):
    return df1.resample(f"{minutos}min").agg({"o": "first", "h": "max", "l": "min", "c": "last"}).dropna()


def preparar(df1):
    """Velas de M5 e H1 com ATR, media e topos/fundos."""
    m5 = velas(df1, 5)
    pc = m5["c"].shift(1)
    tr = pd.concat([m5["h"] - m5["l"], (m5["h"] - pc).abs(), (m5["l"] - pc).abs()], axis=1).max(axis=1)
    m5["atr"] = tr.rolling(14).mean().shift(1)
    h1 = velas(df1, 60)
    tr1 = pd.concat([h1["h"] - h1["l"], (h1["h"] - h1["c"].shift(1)).abs(), (h1["l"] - h1["c"].shift(1)).abs()], axis=1).max(axis=1)
    med = h1["c"].rolling(20).mean()
    h1["incl"] = (med - med.shift(5)) / tr1.rolling(14).mean()
    h1["incl"] = h1["incl"].shift(1)      # so velas de 1h ja fechadas
    H, L = m5["h"].values, m5["l"].values
    n, k = len(m5), 3
    topo, fundo = np.zeros(n, bool), np.zeros(n, bool)
    for i in range(k, n - k):
        topo[i] = H[i] == H[i - k:i + k + 1].max() and H[i] > H[i - 1]
        fundo[i] = L[i] == L[i - k:i + k + 1].min() and L[i] < L[i - 1]
    return dict(m5=m5, h1=h1, topo=topo, fundo=fundo, t=m5.index.values.astype("datetime64[s]").astype("int64"))


def zonas(pre, i, lado):
    """Zonas validas antes da vela i. lado=+1 resistencia, -1 suporte. Devolve [(preco, confluencia)]."""
    m5, t = pre["m5"], pre["t"]
    a = m5["atr"].values[i]
    serie = (m5["h"] if lado > 0 else m5["l"]).values
    fech = m5["c"].values
    marca = pre["topo"] if lado > 0 else pre["fundo"]
    ini = max(0, i - 200)
    # o topo so vale depois de 3 velas confirmando
    ps = [j for j in range(ini, i - 3) if marca[j] and t[i] - t[j] <= 12 * 3600]
    out = []

    def intacta(j, z):
        return not (lado * (fech[j + 1:i] - z) > TOL * a).any()

    def linha(z):
        for x in range(len(ps)):
            for y in range(x + 1, len(ps)):
                p, q = ps[x], ps[y]
                if t[q] - t[p] < 3600 or lado * (serie[q] - serie[p]) >= 0:
                    continue          # linha de baixa na resistencia, de alta no suporte
                proj = serie[q] + (serie[q] - serie[p]) / (t[q] - t[p]) * (t[i] - t[q])
                if abs(proj - z) <= TOL * a:
                    return True
        return False

    for y in range(len(ps)):
        q = ps[y]
        toques = [q] + [p for p in ps[:y] if abs(serie[p] - serie[q]) <= TOL * a]
        par = any(2 * 3600 <= t[q] - t[p] <= 6 * 3600 for p in toques[1:])
        z = float(np.mean(serie[toques])) if par else float(serie[q])
        if not intacta(min(toques) if par else q, z):
            continue
        if par:
            out.append((z, len(toques) >= 3 or linha(z)))
        elif 2 * 3600 <= t[i] - t[q] <= 6 * 3600 and linha(z):
            out.append((z, True))
    return out


def avaliar(pre, i, m1):
    """m1 = velas de 1 min da vela i ja FECHADAS (1 ou 2). Devolve None ou o toque com as regras."""
    m5 = pre["m5"]
    a = m5["atr"].values[i]
    if not (a > 0) or i < 50 or not len(m1):
        return None
    ab, preco = float(m1["o"].iloc[0]), float(m1["c"].iloc[-1])
    melhor = None
    for lado in (1, -1):
        ext = float(m1["h"].max() if lado > 0 else m1["l"].min())
        antes = None
        if len(m1) > 1:
            antes = float(m1["h"].iloc[:-1].max() if lado > 0 else m1["l"].iloc[:-1].min())
        for z, conf in zonas(pre, i, lado):
            if lado * (z - ab) <= 0 or lado * (ext - z) < 0:
                continue                                 # nasceu depois da zona, ou nao tocou
            if antes is not None and lado * (antes - z) >= 0:
                continue                                 # ja tinha tocado no minuto anterior
            if lado * (preco - z) > 0.5 * a:
                continue                                 # passou reto: isso e rompimento
            if melhor is None or abs(z - ab) < abs(melhor["zona"] - ab):
                melhor = dict(zona=z, lado=lado, conf=conf)
    if melhor is None:
        return None
    z, lado, conf = melhor["zona"], melhor["lado"], melhor["conf"]
    T = m5.index[i]
    o, h, l, c = (m5[x].values for x in "ohlc")
    incl = pre["h1"]["incl"].get(T.floor("60min"), np.nan)
    r = {"macro": bool(np.isnan(incl) or lado * incl <= 0.5)}

    def pav(j):
        return (h[j] - l[j] - abs(c[j] - o[j])) / max(h[j] - l[j], 1e-12)
    r["pavio"] = pav(i - 1) >= 0.3 and pav(i - 2) >= 0.3
    r["explosao"] = lado * (z - ab) >= 0.75 * a
    ok = True
    for tf in (15, 30):
        j0 = i - int((T - T.floor(f"{tf}min")).total_seconds() // 300)
        ab_t = o[j0] if j0 < i else ab
        ext_t = max([m1["h"].max(), *h[j0:i]]) if lado > 0 else min([m1["l"].min(), *l[j0:i]])
        corpo = lado * (preco - ab_t)
        ok &= corpo > 0 and lado * (ext_t - preco) < 0.5 * corpo
    r["m15_m30"] = bool(ok)
    r["posicao"] = bool((T.minute % 15) // 5 < 2 or conf)
    r["nascer"] = lado * (z - ab) >= 0.5 * a
    r["forca"] = not (lado * (c[i - 1] - o[i - 1]) >= 0.7 * (h[i - 1] - l[i - 1]) and h[i - 1] - l[i - 1] >= 1.2 * a)
    r["acumulo"] = int((np.abs(c[i - 6:i] - z) <= 0.5 * a).sum()) < 3
    return dict(dir=-lado, zona=z, entrada=preco, pulo=(preco - ab) / a, conf=conf, regras={k: bool(v) for k, v in r.items()})
