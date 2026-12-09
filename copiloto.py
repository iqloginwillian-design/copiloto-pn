# Copiloto Pullback Noturno (BTC) - robo de avisos no Telegram
# Le os candles da Binance (gratis), confere os filtros da estrategia
# e manda mensagem (e imagem do grafico) no Telegram.
# NAO compra nem vende nada sozinho.
#
# Como rodar:
#   No GitHub: roda sozinho a cada 15 minutos (arquivo .github/workflows/copiloto.yml)
#              Botao "Run workflow": modo "teste" ou "backtest".
#   No notebook: python copiloto.py --loop      (fica ligado, roda a cada 15 min)
#                python copiloto.py --teste     (manda o painel atual no Telegram)
#                python copiloto.py --backtest  (testa a estrategia no passado + backtest de filtros)
#                python copiloto.py --filtros   (so o backtest de filtros)
#                python copiloto.py --auto      (backtest da automacao: so BTC, 1 ano)
#              No GitHub, o modo "backtest" agora roda o backtest da automacao.

import csv
import io
import json
import math
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

# ----------------- CONFIGURACAO -----------------
# "TODOS" = todos os pares em USDT da Binance (tira stablecoins e tokens alavancados).
# Para voltar so para a sua lista, troque por:
# PARES = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT"]
PARES = "TODOS"
# Filtro de volume: so as moedas mais negociadas nas ultimas 24 horas.
# 0 = sem filtro (todas).
TOP_VOLUME = 50              # so as 50 moedas mais negociadas em USDT (0 = todas)
# Fase 1 = so BTC. Sinal nos outros chega como "estudo".
# Quando quiser operar outro par, e so colocar ele aqui.
PARES_OPERAVEIS = ["BTCUSDT"]
# Espelho (venda): procura tambem sinais de baixa. Em spot nao da pra vender
# a descoberto, entao a venda chega SEMPRE como estudo.
OLHAR_VENDA = True
STOP_MAX_PCT = 2.0          # stop maior que isso = nao entra
ALVO_X = 2.0                # alvo = 2x a distancia do stop
USAR_JANELA = False         # False = BTC pode dar sinal de entrada a qualquer hora
JANELA_INICIO = (20, 0)     # 20h00 (Brasilia) - so vale se USAR_JANELA = True
JANELA_FIM = (22, 30)       # 22h30 (Brasilia)
AVISAR_FORA_DA_JANELA = True  # fora da janela avisa so como "estudo"
CANDLES_RECUO = 3           # quantos candles de 15 min olhar pro recuo ate a azul
CANDLES_STOP = 5            # stop abaixo da minima desses ultimos candles
FOLGA_STOP_PCT = 0.1        # folguinha abaixo da minima
LEITURAS_JUNTAS = 8         # quantos pares le ao mesmo tempo
# Imagens
TOP_SINAIS = 5              # manda so as 5 melhores oportunidades de cada rodada
NOTA_MINIMA = 6.0           # abaixo disso o sinal nao vai pro Telegram (so fica no notas.csv)
HORAS_SEM_REPETIR = 4       # depois de avisar uma moeda, ela fica 4h sem voltar
PARADA_MAX_PCT = 30         # se mais de 30% dos ultimos 20 candles forem "tracinho", a moeda esta parada
VALIDO_MINUTOS = 15         # da pra entrar ate 15 min depois do fechamento do candle do sinal
#                             depois disso o sinal esta VENCIDO e o robo nao manda
# Filtros extras (os candidatos). Ficam DESLIGADOS ate o backtest de filtros mostrar que ajudam.
# Para ligar, coloque o nome aqui, ex.: LIGAR_EXTRAS = {"btc", "espaco"}
#   "btc"       = BTC como termometro (BTC caindo forte segura compra; subindo forte segura venda)
#   "forca"     = forca relativa (moeda melhor que o BTC em 24h e volume crescendo)
#   "espaco"    = espaco ate o alvo (sem topo/fundo recente no caminho)
#   "inclinada" = amarela do 15 min bem inclinada (deitada = lateral)
#   "recuo"     = recuo devagar (candles pequenos, volume caindo) + candle de confirmacao forte
LIGAR_EXTRAS = set()
BTC_QUEDA_FORTE_PCT = 0.7   # "btc": BTC caiu mais que 0,7% na ultima hora = queda forte
INCLINACAO_MIN_PCT = 0.2    # "inclinada": amarela do 15 min andou pelo menos 0,2% em 2 horas
ESPACO_CANDLES = 64         # "espaco": olha topos/fundos das ultimas 16 horas
ESPACO_ATE = 0.8            # "espaco": topo/fundo antes de 80% do caminho ate o alvo = atrapalha
MAX_IMAGENS = 5             # no maximo 5 graficos por rodada (BTC primeiro, depois maior volume)
CANDLES_NA_IMAGEM = 80      # quantos candles de 15 min aparecem no grafico
# Backtest
BACKTEST_DIAS = 30          # quantos dias para tras
BACKTEST_EXEMPLOS = 5       # 5 que deram certo + 5 que deram errado
BACKTEST_LEITURAS = 4       # mais devagar, pra Binance nao bloquear
MAX_CANDLES_OPERACAO = 96   # se nao bater stop nem alvo em 24h, sai no preco
TAXA_IDA_VOLTA_PCT = 0.2    # taxa da Binance (0,1% pra entrar + 0,1% pra sair)
# Backtest de filtros (liga e desliga cada filtro, um por vez)
FILTROS_DIAS = 60           # quantos dias para tras (2 meses)
FILTROS_UNIVERSO = 100      # testa as 100 maiores, pra comparar "top 50" com "top 100"
META_OPS_DIA = 2.0          # a melhor combinacao precisa dar pelo menos 2 operacoes por dia
MIN_OPERACOES = 30          # com menos operacoes que isso o resultado nao vale (pouca amostra)
# moedas que nao fazem sentido (estaveis, atreladas ao dolar/euro, ouro)
FORA = {"USDC", "FDUSD", "TUSD", "BUSD", "DAI", "USDP", "PAX", "EUR", "AEUR",
        "USDE", "USD1", "RLUSD", "XUSD", "BFUSD", "EURI", "PAXG", "GBP", "TRY", "BRL",
        "U", "USDS", "PYUSD", "USDD", "FRAX", "LUSD", "GUSD", "USTC", "EURC", "XAUT"}
# Moeda que quase nao mexe (stablecoin nova que a lista nao conhece) tambem fica de fora:
STOP_MIN_PCT = 0.3          # stop menor que isso = moeda parada, sinal nao serve
# -------------------------------------------------

BRASILIA = timezone(timedelta(hours=-3))
PASTA = os.path.dirname(os.path.abspath(__file__))
ARQ_ESTADO = os.path.join(PASTA, "estado.json")
ARQ_DIARIO = os.path.join(PASTA, "diario.csv")
ARQ_BACKTEST = os.path.join(PASTA, "backtest.csv")
ARQ_NOTAS = os.path.join(PASTA, "notas.csv")
MS_15M = 15 * 60 * 1000
MS_1H = 60 * 60 * 1000
# tempos usados pela estrategia (o backtest pode trocar pra 1h + 4h)
ENT_MS = MS_15M             # tempo da entrada
CONF_MS = MS_1H             # tempo da confirmacao

# Varios enderecos da Binance: se um bloquear, tenta o proximo.
ENDERECOS = [
    "https://data-api.binance.vision",
    "https://api.binance.com",
    "https://api1.binance.com",
    "https://api.binance.us",
]


# ============================================================
# Binance
# ============================================================

def baixar_json(caminho):
    erros = []
    for base in ENDERECOS:
        try:
            with urllib.request.urlopen(base + caminho, timeout=30) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            if e.code in (418, 429):  # pediu pra ir mais devagar
                time.sleep(5)
            erros.append(f"{base}: {e}")
        except Exception as e:
            erros.append(f"{base}: {e}")
    raise RuntimeError("Nao consegui ler a Binance:\n" + "\n".join(erros))


def baixar_candles(par, intervalo, quantidade=300, fim_ms=None):
    """Baixa candles FECHADOS. Se precisar de mais de 1000, busca em partes."""
    brutos = []
    fim = fim_ms
    while len(brutos) < quantidade:
        lim = min(1000, quantidade - len(brutos))
        q = f"/api/v3/klines?symbol={urllib.parse.quote(par)}&interval={intervalo}&limit={lim}"
        if fim is not None:
            q += f"&endTime={int(fim)}"
        dados = baixar_json(q)
        if not dados:
            break
        brutos = dados + brutos
        fim = dados[0][0] - 1
        if len(dados) < lim:
            break
    agora_ms = time.time() * 1000
    # tira o candle que ainda esta aberto (Regra n 1: so candle fechado)
    return [
        {"abre": int(c[0]), "o": float(c[1]), "h": float(c[2]),
         "l": float(c[3]), "c": float(c[4]), "v": float(c[5])}
        for c in brutos if c[6] < agora_ms
    ]


def listar_pares(top=None):
    """top = quantas moedas mais negociadas (None = usa o TOP_VOLUME)."""
    top = TOP_VOLUME if top is None else top
    if PARES != "TODOS":
        return list(PARES)
    info = baixar_json("/api/v3/exchangeInfo?permissions=SPOT")
    pares = []
    for s in info.get("symbols", []):
        base = s.get("baseAsset", "")
        if (
            s.get("status") == "TRADING"
            and s.get("quoteAsset") == "USDT"
            and base not in FORA
            and not base.endswith(("UP", "DOWN", "BULL", "BEAR"))
        ):
            pares.append(s["symbol"])
    if top:
        vol = volumes_24h()
        pares.sort(key=lambda p: vol.get(p, 0), reverse=True)
        pares = pares[:top]
    # BTC sempre entra, e primeiro: ele puxa o mercado
    if "BTCUSDT" in pares:
        pares.remove("BTCUSDT")
    return ["BTCUSDT"] + pares


def volumes_24h():
    try:
        return {
            t["symbol"]: float(t.get("quoteVolume") or 0)
            for t in baixar_json("/api/v3/ticker/24hr?type=MINI")
        }
    except Exception as e:
        print("Nao consegui ler os volumes:", e)
        return {}


# ============================================================
# Estrategia
# ============================================================

def mme(valores, periodo):
    """Media movel exponencial, igual a do TradingView (comeca pela media simples)."""
    k = 2 / (periodo + 1)
    saida = [None] * len(valores)
    if len(valores) < periodo:
        return saida
    atual = sum(valores[:periodo]) / periodo
    saida[periodo - 1] = atual
    for i in range(periodo, len(valores)):
        atual = valores[i] * k + atual * (1 - k)
        saida[i] = atual
    return saida


def na_janela(agora):
    if not USAR_JANELA:
        return True
    minutos = agora.hour * 60 + agora.minute
    ini = JANELA_INICIO[0] * 60 + JANELA_INICIO[1]
    fim = JANELA_FIM[0] * 60 + JANELA_FIM[1]
    return ini <= minutos <= fim


def hora_fechamento(abre_ms):
    return datetime.fromtimestamp(abre_ms / 1000, BRASILIA) + timedelta(milliseconds=ENT_MS)


def preparar(c1h, c15):
    """Calcula as medias uma vez so. Serve pro robo ao vivo e pro backtest."""
    f1h = [c["c"] for c in c1h]
    f15 = [c["c"] for c in c15]
    ctx = {
        "c1h": c1h, "c15": c15, "f1h": f1h,
        "amarela_1h": mme(f1h, 50),
        "azul": mme(f15, 20),
        "amarela_15": mme(f15, 50),
    }
    # para cada candle de 15 min: qual o ultimo candle de 1h ja FECHADO naquela hora
    idx, j = [], -1
    for c in c15:
        fim15 = c["abre"] + ENT_MS
        while j + 1 < len(c1h) and c1h[j + 1]["abre"] + CONF_MS <= fim15:
            j += 1
        idx.append(j)
    ctx["idx1h"] = idx
    return ctx


def avaliar(ctx, i, lado="compra"):
    """Confere os filtros no candle i (de 15 min). Devolve None se faltar historico."""
    c15, azul = ctx["c15"], ctx["azul"]
    j = ctx["idx1h"][i]
    ama, f1h = ctx["amarela_1h"], ctx["f1h"]
    if i < CANDLES_STOP or i - CANDLES_RECUO + 1 < 0 or azul[i - CANDLES_RECUO + 1] is None:
        return None
    if j < 1 or ama[j] is None or ama[j - 1] is None:
        return None

    ult = c15[i]
    preco = ult["c"]
    corpo = abs(ult["c"] - ult["o"])
    ultimos = range(i - CANDLES_RECUO + 1, i + 1)
    janela_stop = c15[i - CANDLES_STOP + 1: i + 1]

    if lado == "compra":
        # 1: no 1h, preco acima da amarela (MME 50) e ela subindo
        f1 = f1h[j] > ama[j] and ama[j] > ama[j - 1]
        # 2: no 15 min, recuou ate a azul (MME 20)
        f2 = any(c15[k]["l"] <= azul[k] for k in ultimos)
        # 3: candle verde fechado acima da azul
        f3 = ult["c"] > ult["o"] and ult["c"] > azul[i]
        # pavio de cima nao pode ser maior que o corpo
        pavio_ok = (ult["h"] - max(ult["c"], ult["o"])) <= corpo
        stop = min(c["l"] for c in janela_stop) * (1 - FOLGA_STOP_PCT / 100)
        dist_pct = (preco - stop) / preco * 100
        alvo = preco + ALVO_X * (preco - stop)
    else:
        # ESPELHO
        # 1: no 1h, preco abaixo da amarela e ela caindo
        f1 = f1h[j] < ama[j] and ama[j] < ama[j - 1]
        # 2: no 15 min, repicou (subiu) ate a azul
        f2 = any(c15[k]["h"] >= azul[k] for k in ultimos)
        # 3: candle vermelho fechado abaixo da azul
        f3 = ult["c"] < ult["o"] and ult["c"] < azul[i]
        # pavio de baixo nao pode ser maior que o corpo (compradores reagindo)
        pavio_ok = (min(ult["c"], ult["o"]) - ult["l"]) <= corpo
        stop = max(c["h"] for c in janela_stop) * (1 + FOLGA_STOP_PCT / 100)
        dist_pct = (stop - preco) / preco * 100
        alvo = preco - ALVO_X * (stop - preco)

    stop_ok = STOP_MIN_PCT <= dist_pct <= STOP_MAX_PCT
    a15 = ctx["amarela_15"][i]
    if a15 is None:
        medias_ok = False
    elif lado == "compra":
        medias_ok = azul[i] > a15   # compra: azul acima da amarela no 15 min
    else:
        medias_ok = azul[i] < a15   # venda: azul abaixo da amarela no 15 min
    return {
        "lado": lado, "i": i, "candle": ult["abre"], "preco": preco,
        "azul": azul[i], "amarela_15": ctx["amarela_15"][i], "amarela_1h": ama[j],
        "f1": f1, "f2": f2, "f3": f3, "pavio_ok": pavio_ok,
        "stop": stop, "alvo": alvo, "dist_pct": dist_pct, "stop_ok": stop_ok,
        "medias_ok": medias_ok,
        "stop_max_ok": dist_pct <= STOP_MAX_PCT, "stop_min_ok": dist_pct >= STOP_MIN_PCT,
        "sinal": f1 and f2 and f3 and pavio_ok and stop_ok and medias_ok,
    }


def analisar(c1h, c15, lado="compra"):
    """Avalia o ultimo candle fechado (usado ao vivo)."""
    return avaliar(preparar(c1h, c15), len(c15) - 1, lado)


def sn(v):
    return "SIM ✅" if v else "NÃO ❌"


def painel(a, janela):
    if a.get("lado") == "venda":
        t1, t2, t3, tp = ("1h abaixo da amarela, caindo", "Repicou até a azul",
                          "Vermelho abaixo da azul", "Pavio de baixo limpo")
    else:
        t1, t2, t3, tp = ("1h acima da amarela, subindo", "Recuou até a azul",
                          "Verde acima da azul", "Pavio de cima limpo")
    return (
        f"1. {t1}: {sn(a['f1'])}\n"
        f"2. {t2}: {sn(a['f2'])}\n"
        f"3. {t3}: {sn(a['f3'])}\n"
        f"{tp}: {sn(a['pavio_ok'])}\n"
        f"Médias do 15 min na ordem certa: {sn(a.get('medias_ok', True))}\n"
        f"Stop até {STOP_MAX_PCT:g}%: {a['dist_pct']:.2f}% {'✅' if a['stop_ok'] else '❌'}\n"
        + (f"Janela 20h–22h30: {sn(janela)}" if USAR_JANELA else "Janela: desligada (qualquer hora)")
    )


# ============================================================
# Nota de 0 a 10 (pra separar as melhores oportunidades)
# ============================================================

def _faixa(x, ruim, bom):
    """0 quando x <= ruim, 1 quando x >= bom, reto no meio."""
    if bom == ruim:
        return 1.0
    return max(0.0, min(1.0, (x - ruim) / (bom - ruim)))


def dar_nota(a, vol24h):
    """Nota 0-10 de um sinal que ja passou nos filtros. Quanto maior, melhor.
    Pesos: tendencia 1h (2,5) | medias abertas, sem lateral (2) | candle (2) |
           volume do candle (1,5) | stop (1) | liquidez da moeda (1)."""
    ctx, i = a["ctx"], a["i"]
    c15, azul, ama15 = ctx["c15"], ctx["azul"], ctx["amarela_15"]
    j = ctx["idx1h"][i]
    ama1h, f1h = ctx["amarela_1h"], ctx["f1h"]
    venda = a["lado"] == "venda"
    sinal = -1 if venda else 1
    p = a["preco"]
    det = {}

    # 1) Tendencia no 1h: amarela inclinada (ultimas 5 horas) e preco longe dela
    k = max(0, j - 5)
    incl = sinal * (ama1h[j] - ama1h[k]) / ama1h[k] * 100 if ama1h[k] else 0
    dist1h = sinal * (f1h[j] - ama1h[j]) / ama1h[j] * 100
    det["tendencia"] = 2.5 * (0.6 * _faixa(incl, 0, 1.5) + 0.4 * _faixa(dist1h, 0, 3))

    # 2) Medias abertas no 15 min (coladas = mercado de lado = ruim, licao 8)
    abertura = sinal * (azul[i] - ama15[i]) / p * 100 if ama15[i] else 0
    m = max(0, i - 8)
    incl_azul = sinal * (azul[i] - azul[m]) / azul[m] * 100 if azul[m] else 0
    det["sem_lateral"] = 2.0 * (0.6 * _faixa(abertura, 0, 1.2) + 0.4 * _faixa(incl_azul, 0, 1))

    # 3) Candle de confirmacao: corpo grande, pavio contra pequeno
    c = c15[i]
    tam = c["h"] - c["l"]
    corpo = abs(c["c"] - c["o"])
    pavio_contra = (c["h"] - max(c["c"], c["o"])) if not venda else (min(c["c"], c["o"]) - c["l"])
    if tam > 0:
        det["candle"] = 2.0 * (0.6 * (corpo / tam) + 0.4 * (1 - pavio_contra / tam))
    else:
        det["candle"] = 0.0

    # 4) Volume do candle comparado com a media dos 20 anteriores (licao 7)
    ant = [x["v"] for x in c15[max(0, i - 20):i]]
    media_v = sum(ant) / len(ant) if ant else 0
    rel_v = c["v"] / media_v if media_v else 0
    det["volume"] = 1.5 * _faixa(rel_v, 0.8, 2.0)

    # 5) Stop: ideal entre 0,5% e 1,5%. Muito curto = ruido, perto de 2% = caro
    d = a["dist_pct"]
    if d < 0.5:
        det["stop"] = 1.0 * _faixa(d, 0.15, 0.5)
    else:
        det["stop"] = 1.0 * (1 - _faixa(d, 1.5, STOP_MAX_PCT) * 0.7)

    # 6) Liquidez: moeda pequena da muito sinal falso
    det["liquidez"] = 1.0 * _faixa(math.log10(max(vol24h, 1)), 6, 8)  # US$ 1 mi -> 100 mi

    a["nota_det"] = det
    a["vol_rel"] = rel_v
    a["nota"] = round(sum(det.values()), 1)
    return a["nota"]


def motivos(a):
    """Explica a nota em poucas palavras."""
    det, bons, ruins = a["nota_det"], [], []
    regras = [("tendencia", 2.5, "tendência forte no 1h", "tendência fraca no 1h"),
              ("sem_lateral", 2.0, "médias abertas", "médias coladas (lateral)"),
              ("candle", 2.0, "candle forte", "candle fraco"),
              ("volume", 1.5, f"volume {a['vol_rel']:.1f}x a média", "volume baixo"),
              ("stop", 1.0, "stop bom", "stop ruim"),
              ("liquidez", 1.0, "moeda líquida", "moeda pequena")]
    for chave, peso, bom, ruim in regras:
        r = det[chave] / peso
        if r >= 0.7:
            bons.append(bom)
        elif r <= 0.3:
            ruins.append(ruim)
    txt = ""
    if bons:
        txt += "👍 " + ", ".join(bons)
    if ruins:
        txt += ("\n" if txt else "") + "👎 " + ", ".join(ruins)
    return txt


# ============================================================
# Filtros extras (candidatos) - testados no backtest de filtros
# ============================================================

NOMES_EXTRAS = {
    "btc": "BTC como termômetro",
    "forca": "força relativa",
    "espaco": "espaço até o alvo",
    "inclinada": "amarela bem inclinada",
    "recuo": "qualidade do recuo",
}


def mapa_btc(ctx):
    """Guarda os fechamentos do BTC por horario, pra comparar com as outras moedas."""
    if ctx is None:
        return None
    return {"pos": {c["abre"]: k for k, c in enumerate(ctx["c15"])},
            "c": [c["c"] for c in ctx["c15"]]}


def _variacao_btc(btc, abre, n):
    k = btc["pos"].get(abre) if btc else None
    if k is None or k - n < 0:
        return None
    return btc["c"][k] / btc["c"][k - n] - 1


def barreira(ctx, i, lado, a):
    """Topo (compra) ou fundo (venda) recente no caminho ate o alvo.
    Devolve o preco desse topo/fundo (o mais perto da entrada), ou None se o caminho esta livre."""
    c15 = ctx["c15"]
    caminho = abs(a["alvo"] - a["preco"]) * ESPACO_ATE
    achados = []
    for j in range(max(3, i - ESPACO_CANDLES), i - 3):
        viz = c15[j - 3:j + 4]
        if lado == "compra":
            nivel = c15[j]["h"]
            if nivel == max(c["h"] for c in viz) and a["preco"] < nivel < a["preco"] + caminho:
                achados.append(nivel)
        else:
            nivel = c15[j]["l"]
            if nivel == min(c["l"] for c in viz) and a["preco"] - caminho < nivel < a["preco"]:
                achados.append(nivel)
    if not achados:
        return None
    return min(achados) if lado == "compra" else max(achados)


def aviso_barreira(a):
    """Aviso em destaque quando tem topo/fundo no caminho do alvo ('' se o caminho esta livre)."""
    nivel = a.get("barreira")
    if nivel is None:
        return ""
    if a["lado"] == "compra":
        return (f"🚧🚧 ATENÇÃO: TETO NO CAMINHO 🚧🚧\n"
                f"Topo recente em {preco_fmt(nivel)}, antes do alvo. A subida pode travar ali.")
    return (f"🚧🚧 ATENÇÃO: CHÃO NO CAMINHO 🚧🚧\n"
            f"Fundo recente em {preco_fmt(nivel)}, antes do alvo. A queda pode travar ali.")


def extras(ctx, i, lado, a, btc, eh_btc=False):
    """Confere os 5 filtros candidatos no candle i. Devolve {nome: True/False}."""
    c15 = ctx["c15"]
    s = 1 if lado == "compra" else -1
    ult = c15[i]
    out = {}

    # (a) BTC como termometro: BTC caindo forte na ultima hora segura compra (e o contrario)
    vb = None if eh_btc else _variacao_btc(btc, ult["abre"], 4)
    out["btc"] = vb is None or s * vb * 100 > -BTC_QUEDA_FORTE_PCT

    # (b) forca relativa: moeda melhor que o BTC nas ultimas 24h e volume crescendo
    if i >= 96:
        var_moeda = ult["c"] / c15[i - 96]["c"] - 1
        vb24 = 0.0 if eh_btc else _variacao_btc(btc, ult["abre"], 96)
        vol_rec = sum(c["v"] for c in c15[i - 15:i + 1])
        vol_ant = sum(c["v"] for c in c15[i - 31:i - 15])
        out["forca"] = (vb24 is None or eh_btc or s * (var_moeda - vb24) > 0) and vol_rec > vol_ant
    else:
        out["forca"] = False

    # (c) espaco ate o alvo: nenhum topo (compra) / fundo (venda) recente no caminho
    out["espaco"] = barreira(ctx, i, lado, a) is None

    # (d) amarela do 15 min bem inclinada (deitada = mercado de lado)
    ama = ctx["amarela_15"]
    if i >= 8 and ama[i] is not None and ama[i - 8]:
        out["inclinada"] = s * (ama[i] - ama[i - 8]) / ama[i - 8] * 100 >= INCLINACAO_MIN_PCT
    else:
        out["inclinada"] = False

    # (e) qualidade do recuo: recuo devagar (candles pequenos, volume caindo)
    #     e candle de confirmacao forte (corpo grande, fecha na ponta, volume acima da media)
    if i >= 24:
        rec = c15[i - 3:i]
        antes = c15[i - 23:i - 3]
        tam_rec = sum(c["h"] - c["l"] for c in rec) / len(rec)
        tam_ant = sum(c["h"] - c["l"] for c in antes) / len(antes)
        vol_rec = sum(c["v"] for c in rec) / len(rec)
        vol_ant = sum(c["v"] for c in antes) / len(antes)
        tam = ult["h"] - ult["l"]
        if tam > 0:
            corpo = abs(ult["c"] - ult["o"]) / tam
            ponta = (ult["c"] - ult["l"]) / tam if lado == "compra" else (ult["h"] - ult["c"]) / tam
        else:
            corpo = ponta = 0
        out["recuo"] = (tam_rec < tam_ant and vol_rec < vol_ant
                        and corpo >= 0.5 and ponta >= 0.7 and ult["v"] >= vol_ant)
    else:
        out["recuo"] = False
    return out


# ============================================================
# Imagem do grafico
# ============================================================

def grafico(c15, azul, amarela, ini, fim, titulo, entrada=None, stop=None, alvo=None,
            i_ent=None, i_sai=None, lado="compra"):
    """Desenha o grafico (velas + azul + amarela + entrada/stop/alvo) e devolve o PNG."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fundo, texto = "#131722", "#d1d4dc"
    fig, ax = plt.subplots(figsize=(10, 5.6), dpi=110)
    fig.patch.set_facecolor(fundo)
    ax.set_facecolor(fundo)
    xs = list(range(ini, fim + 1))
    menor_corpo = max(abs(c15[fim]["c"]) * 0.00005, 1e-12)
    for x in xs:
        c = c15[x]
        cor = "#26a69a" if c["c"] >= c["o"] else "#ef5350"
        ax.vlines(x, c["l"], c["h"], color=cor, linewidth=1)
        ax.bar(x, max(abs(c["c"] - c["o"]), menor_corpo), bottom=min(c["o"], c["c"]),
               color=cor, width=0.6)
    nan = float("nan")
    ax.plot(xs, [azul[x] if azul[x] is not None else nan for x in xs],
            color="#2962ff", linewidth=1.8, label="MME 20 (azul)")
    ax.plot(xs, [amarela[x] if amarela[x] is not None else nan for x in xs],
            color="#f7c600", linewidth=1.8, label="MME 50 (amarela)")

    def linha(valor, cor, nome):
        ax.axhline(valor, color=cor, linestyle="--", linewidth=1.1)
        ax.text(fim + 0.8, valor, f" {nome} {preco_fmt(valor)}", color=cor,
                va="center", fontsize=8, clip_on=False,
                bbox=dict(facecolor=fundo, edgecolor=cor, boxstyle="round,pad=0.2"))

    if entrada is not None:
        linha(entrada, texto, "Entrada")
    if stop is not None:
        linha(stop, "#ef5350", "Stop")
    if alvo is not None:
        linha(alvo, "#26a69a", "Alvo")
    if i_ent is not None and ini <= i_ent <= fim:
        c = c15[i_ent]
        if lado == "compra":
            ax.scatter([i_ent], [c["l"]], marker="^", s=90, color="#26a69a", zorder=5, label="Entrada")
        else:
            ax.scatter([i_ent], [c["h"]], marker="v", s=90, color="#ef5350", zorder=5, label="Entrada")
    if i_sai is not None and ini <= i_sai <= fim:
        ax.scatter([i_sai], [c15[i_sai]["c"]], marker="X", s=80, color="#ff9800", zorder=5, label="Saída")

    passo = max(1, len(xs) // 8)
    marcas = xs[::passo]
    ax.set_xticks(marcas)
    ax.set_xticklabels([hora_fechamento(c15[x]["abre"]).strftime("%d/%m\n%H:%M") for x in marcas],
                       fontsize=8)
    ax.tick_params(colors=texto, labelsize=8)
    for lado_borda in ax.spines.values():
        lado_borda.set_color("#2a2e39")
    ax.grid(color="#2a2e39", linewidth=0.5)
    ax.set_title(titulo, color=texto, fontsize=12)
    ax.legend(loc="upper left", fontsize=8, facecolor=fundo, edgecolor="#2a2e39", labelcolor=texto)
    ax.set_xlim(ini - 1, fim + 6)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", facecolor=fundo, bbox_inches="tight")
    plt.close(fig)
    return buf.getvalue()


def grafico_ao_vivo(a, ctx, titulo):
    c15 = ctx["c15"]
    fim = len(c15) - 1
    ini = max(0, fim - CANDLES_NA_IMAGEM + 1)
    com_linhas = a["sinal"]
    return grafico(
        c15, ctx["azul"], ctx["amarela_15"], ini, fim, titulo,
        entrada=a["preco"] if com_linhas else None,
        stop=a["stop"] if com_linhas else None,
        alvo=a["alvo"] if com_linhas else None,
        i_ent=fim if com_linhas else None, lado=a["lado"],
    )


# ============================================================
# Telegram
# ============================================================

CHAT_DESCOBERTO = None


def _multipart(campos, foto):
    limite = "----copiloto" + str(int(time.time() * 1000))
    partes = []
    for k, v in campos.items():
        partes.append(
            f'--{limite}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
        )
    partes.append(
        f'--{limite}\r\nContent-Disposition: form-data; name="photo"; filename="grafico.png"\r\n'
        f"Content-Type: image/png\r\n\r\n".encode() + foto + b"\r\n"
    )
    partes.append(f"--{limite}--\r\n".encode())
    return b"".join(partes), f"multipart/form-data; boundary={limite}"


def _chamar_telegram(token, metodo, dados=None, foto=None):
    url = f"https://api.telegram.org/bot{token}/{metodo}"
    cabecalho = {}
    if foto is not None:
        corpo, tipo = _multipart(dados or {}, foto)
        cabecalho["Content-Type"] = tipo
    else:
        corpo = urllib.parse.urlencode(dados).encode() if dados else None
    req = urllib.request.Request(url, data=corpo, headers=cabecalho)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        resposta = e.read().decode(errors="replace")
        return {"ok": False, "error_code": e.code, "description": resposta}


def descobrir_chat(token):
    """Procura o Id de quem mandou mensagem pro robo (a pessoa, nao outro robo)."""
    r = _chamar_telegram(token, "getUpdates")
    for upd in reversed(r.get("result", []) if r.get("ok") else []):
        msg = upd.get("message") or upd.get("edited_message") or {}
        quem = msg.get("from", {})
        chat = msg.get("chat", {})
        if chat.get("type") == "private" and not quem.get("is_bot"):
            return str(chat["id"])
    return None


def _enviar(metodo, dados, foto=None):
    global CHAT_DESCOBERTO
    token = os.environ.get("TELEGRAM_TOKEN", "").strip()
    chat = CHAT_DESCOBERTO or os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token:
        print(f"Sem TELEGRAM_TOKEN. ({metodo}) " + str(dados.get("text") or dados.get("caption") or ""))
        return
    partes = token.split(":")
    if len(partes) != 2 or not partes[0].isdigit() or len(partes[1]) < 30 or " " in token:
        raise RuntimeError(
            "A senha do robo (TELEGRAM_TOKEN) nao esta no formato certo. "
            "Ela deve ser so o codigo: numeros, dois-pontos e letras, sem espaco "
            "e sem o resto da mensagem do BotFather."
        )
    r = {"ok": False, "error_code": 400}
    if chat:
        r = _chamar_telegram(token, metodo, {**dados, "chat_id": chat}, foto)
    if r.get("ok"):
        return
    codigo = r.get("error_code")
    if codigo in (400, 403):
        # Id errado ou de outro robo: o robo tenta descobrir o seu Id sozinho
        certo = descobrir_chat(token)
        if certo and certo != chat:
            print(f"*** ATENCAO: o seu Id certo e {certo}. Troque o TELEGRAM_CHAT_ID no cofre por esse numero. ***")
            CHAT_DESCOBERTO = certo
            novos = dict(dados)
            if "text" in novos:
                novos["text"] += f"\n\n(Aviso: o seu Id certo é {certo}. Troque o TELEGRAM_CHAT_ID no cofre do GitHub.)"
            r = _chamar_telegram(token, metodo, {**novos, "chat_id": certo}, foto)
            if r.get("ok"):
                return
    dicas = {
        401: "a senha do robo (TELEGRAM_TOKEN) esta errada.",
        404: "a senha do robo (TELEGRAM_TOKEN) esta errada ou incompleta.",
        400: "o Id (TELEGRAM_CHAT_ID) esta errado. Mande um 'oi' pro seu robo no Telegram e rode de novo.",
        403: "o Id (TELEGRAM_CHAT_ID) nao e o seu, ou voce nao deu Start no robo. Mande um 'oi' pro seu robo no Telegram e rode de novo.",
    }
    raise RuntimeError(f"Telegram recusou ({codigo}): {dicas.get(codigo, '')} Resposta: {r.get('description')}")


def enviar_telegram(texto):
    _enviar("sendMessage", {"text": texto})


def enviar_foto(png, legenda):
    _enviar("sendPhoto", {"caption": legenda[:1000]}, foto=png)


def enviar_imagens(lista):
    """lista de (funcao_que_gera_png, legenda). Erro numa imagem nao para o robo."""
    for gerar, legenda in lista:
        try:
            png = gerar()
        except ImportError:
            print("Sem a biblioteca de graficos (matplotlib): imagens desligadas.")
            return
        except Exception as e:
            print("Erro ao desenhar imagem:", e)
            continue
        try:
            enviar_foto(png, legenda)
        except Exception as e:
            print("Erro ao mandar imagem:", e)
        time.sleep(1.2)  # o Telegram nao gosta de muitas fotos seguidas


def enviar_em_partes(cabecalho, linhas, rodape=""):
    """Telegram aceita ate 4096 letras por mensagem: divide se precisar."""
    bloco = cabecalho
    for linha in linhas:
        if len(bloco) + len(linha) + len(rodape) > 3800:
            enviar_telegram(bloco)
            bloco = cabecalho + "(continuação)\n"
        bloco += linha + "\n"
    enviar_telegram(bloco + rodape)


# ============================================================
# Estado e diario
# ============================================================

def ler_estado():
    try:
        with open(ARQ_ESTADO) as f:
            return json.load(f)
    except Exception:
        return {}


def salvar_estado(estado):
    with open(ARQ_ESTADO, "w") as f:
        json.dump(estado, f)


def num_csv(v):
    return f"{v:.{casas(v)}f}"


def anotar_diario(par, a, hora, tipo):
    novo = not os.path.exists(ARQ_DIARIO)
    with open(ARQ_DIARIO, "a", newline="") as f:
        w = csv.writer(f)
        if novo:
            w.writerow(["data_hora_brasilia", "par", "tipo", "preco", "stop", "alvo", "stop_pct", "resultado"])
        w.writerow([
            hora.strftime("%d/%m/%Y %H:%M"), par, tipo,
            num_csv(a["preco"]), num_csv(a["stop"]), num_csv(a["alvo"]),
            f"{a['dist_pct']:.2f}", "",  # resultado: preencher depois (ganhou/perdeu)
        ])


def nome(par):
    return par.replace("USDT", "")


def anotar_notas(sinais):
    """Guarda a nota de cada sinal, pra depois ver se nota alta ganha mais."""
    novo = not os.path.exists(ARQ_NOTAS)
    with open(ARQ_NOTAS, "a", newline="") as f:
        w = csv.writer(f)
        if novo:
            w.writerow(["data_hora_brasilia", "par", "lado", "nota", "preco", "stop", "alvo", "stop_pct"])
        for a in sinais:
            w.writerow([a["hora"].strftime("%d/%m/%Y %H:%M"), a["par"], a["lado"], f"{a['nota']:.1f}",
                        num_csv(a["preco"]), num_csv(a["stop"]), num_csv(a["alvo"]), f"{a['dist_pct']:.2f}"])


def casas(v):
    """Quantas casas depois da virgula: moeda barata precisa de mais casas.
    Mostra sempre pelo menos 5 algarismos que importam (ex.: 0.0074812)."""
    v = abs(v)
    if v >= 10:
        return 2
    if v >= 1:
        return 4
    if v == 0:
        return 4
    return min(12, -int(math.floor(math.log10(v))) + 4)


def preco_fmt(v):
    return f"{v:,.{casas(v)}f}"


# ============================================================
# Robo ao vivo
# ============================================================

def moeda_parada(c15, n=20):
    """True se muitos dos ultimos candles forem 'tracinho' (sem movimento ou sem volume)."""
    ult = c15[-n:]
    parados = sum(1 for c in ult if c["h"] <= c["l"] or c["v"] <= 0)
    return parados * 100 > PARADA_MAX_PCT * len(ult)


def analisar_par(par):
    """Le um par e devolve o resultado (ou None se nao tiver historico suficiente)."""
    c1h = baixar_candles(par, "1h")
    c15 = baixar_candles(par, "15m")
    if len(c1h) < 60 or len(c15) < 60:
        return None  # moeda nova demais, sem historico
    if moeda_parada(c15):
        return None  # quase nao mexe (ex.: token de acao com a bolsa fechada)
    ctx = preparar(c1h, c15)
    i = len(c15) - 1

    def completar(a):
        if a is None:
            return None
        a["par"] = par
        a["hora"] = hora_fechamento(a["candle"])
        a["valido_ate"] = a["hora"] + timedelta(minutes=VALIDO_MINUTOS)
        a["janela"] = na_janela(a["hora"])
        a["ctx"] = ctx
        return a

    a = completar(avaliar(ctx, i, "compra"))
    if a is None:
        return None
    a["venda"] = completar(avaliar(ctx, i, "venda")) if OLHAR_VENDA else None
    return a


def ler_todos(pares):
    resultados, falhas = [], []

    def um(par):
        try:
            return par, analisar_par(par), None
        except Exception as e:
            return par, None, e

    with ThreadPoolExecutor(max_workers=LEITURAS_JUNTAS) as ex:
        for par, a, erro in ex.map(um, pares):
            if erro:
                print(f"Erro em {par}: {erro}")
                falhas.append(par)
            elif a:
                resultados.append(a)
    return resultados, falhas


def vencido(a):
    """True se ja passou do horario-limite de entrada (o GitHub atrasou)."""
    return datetime.now(BRASILIA) > a["valido_ate"]


def txt_validade(a):
    return f"Candle fechado às {a['hora']:%H:%M} – válido até {a['valido_ate']:%H:%M} (Brasília)"


def linha_estudo(a):
    return (
        f"• {nome(a['par'])}: entrada {preco_fmt(a['preco'])} | "
        f"stop {preco_fmt(a['stop'])} ({a['dist_pct']:.2f}%) | alvo {preco_fmt(a['alvo'])}"
    )


def legenda_sinal(a, tipo):
    seta = "🟢 COMPRA" if a["lado"] == "compra" else "📉 VENDA (espelho)"
    return (
        f"{seta} – {nome(a['par'])} – {tipo}\n"
        + (aviso_barreira(a) + "\n" if a.get("barreira") is not None else "")
        + f"{txt_validade(a)}\n"
        f"Entrada {preco_fmt(a['preco'])} | Stop {preco_fmt(a['stop'])} ({a['dist_pct']:.2f}%) | "
        f"Alvo {preco_fmt(a['alvo'])}"
        + (f"\nNota {a['nota']:.1f}/10\n{motivos(a)}" if "nota" in a else "")
    )


def linha_ranking(pos, a):
    lado = "🟢 COMPRA" if a["lado"] == "compra" else "📉 VENDA"
    return (
        f"{pos}. {nome(a['par'])} – {lado} – nota {a['nota']:.1f}\n"
        + (f"   🚧 {'TETO' if a['lado'] == 'compra' else 'CHÃO'} NO CAMINHO em {preco_fmt(a['barreira'])}\n"
           if a.get("barreira") is not None else "")
        + f"   Entrada {preco_fmt(a['preco'])} | Stop {preco_fmt(a['stop'])} ({a['dist_pct']:.2f}%) | "
        f"Alvo {preco_fmt(a['alvo'])}"
    )


def rodar_uma_vez(teste=False):
    pares = listar_pares()
    resultados, falhas = ler_todos(pares)
    print(f"Pares lidos: {len(resultados)} de {len(pares)}")
    if not resultados:
        raise RuntimeError("Nenhum par foi lido na Binance.")

    if teste:
        btc = next((a for a in resultados if a["par"] == "BTCUSDT"), None)
        texto = f"🧪 Teste do Copiloto PN\nPares lidos: {len(resultados)} de {len(pares)}\n"
        if btc:
            texto += (
                f"\nBTC: {preco_fmt(btc['preco'])} USDT (candle das {btc['hora']:%H:%M})\n"
                f"{painel(btc, btc['janela'])}\n"
            )
        sinais = [a for a in resultados if a["sinal"]]
        texto += f"\nPares com os 3 filtros SIM agora: {len(sinais)}"
        if sinais:
            texto += " (" + ", ".join(nome(a["par"]) for a in sinais[:30]) + ")"
        if OLHAR_VENDA:
            vendas = [a["venda"] for a in resultados if a.get("venda") and a["venda"]["sinal"]]
            texto += f"\nPares com sinal de VENDA (espelho) agora: {len(vendas)}"
            if vendas:
                texto += " (" + ", ".join(nome(v["par"]) for v in vendas[:30]) + ")"
        enviar_telegram(texto + "\n\nO robô tá funcionando! 👍")
        if btc:
            enviar_imagens([(
                lambda: grafico_ao_vivo(btc, btc["ctx"], f"BTC – gráfico de 15 min – candle das {btc['hora']:%H:%M}"),
                "🧪 Teste: gráfico do BTC agora (linha azul = MME 20, amarela = MME 50)",
            )])
        return

    # teto/chao no caminho do alvo: sempre confere, so pra AVISAR (nao bloqueia, nao mexe na nota)
    for a in resultados:
        for s in (a, a.get("venda")):
            if s and s["sinal"]:
                s["barreira"] = barreira(s["ctx"], s["i"], s["lado"], s)

    # filtros extras que voce ligou (LIGAR_EXTRAS): sinal so vale se passar em todos
    if LIGAR_EXTRAS:
        btc_res = next((a for a in resultados if a["par"] == "BTCUSDT"), None)
        btc = mapa_btc(btc_res["ctx"]) if btc_res else None
        for a in resultados:
            for s in (a, a.get("venda")):
                if s and s["sinal"]:
                    ex = extras(s["ctx"], s["i"], s["lado"], s, btc, eh_btc=(s["par"] == "BTCUSDT"))
                    s["sinal"] = all(ex.get(f, True) for f in LIGAR_EXTRAS)

    estado = ler_estado()
    avisados = estado.get("ultimo_aviso")
    if not isinstance(avisados, dict):
        avisados = {}
    estado["ultimo_aviso"] = avisados

    ultimo_par = estado.get("ultimo_par")
    if not isinstance(ultimo_par, dict):
        ultimo_par = {}
    estado["ultimo_par"] = ultimo_par
    agora_ms = time.time() * 1000
    limite_ms = HORAS_SEM_REPETIR * 3600 * 1000

    def recente(par):
        return agora_ms - ultimo_par.get(par, 0) < limite_ms

    novos = []  # (sinal, tipo) que foram avisados agora -> candidatos a imagem
    estudo = []
    for a in resultados:
        if not a["sinal"] or avisados.get(a["par"]) == a["candle"]:
            continue
        avisados[a["par"]] = a["candle"]
        if vencido(a):
            print(f"{a['par']}: sinal VENCIDO (válido até {a['valido_ate']:%H:%M}), não mandei.")
            continue
        if a["par"] in PARES_OPERAVEIS and a["janela"]:
            enviar_telegram(
                f"🟢 SINAL DE ENTRADA – {nome(a['par'])} – Copiloto PN\n"
                + (aviso_barreira(a) + "\n" if a.get("barreira") is not None else "")
                + f"Par: {a['par']} (Binance)\n{txt_validade(a)}\n"
                f"⏰ Depois das {a['valido_ate']:%H:%M} NÃO entra mais.\n\n"
                f"Entrada: {preco_fmt(a['preco'])}\n"
                f"Stop: {preco_fmt(a['stop'])} ({a['dist_pct']:.2f}%)\n"
                f"Alvo: {preco_fmt(a['alvo'])}\n\n"
                f"{painel(a, a['janela'])}\n\n"
                "Confira no gráfico antes de qualquer coisa.\n"
                "Fase 1: só no simulado. Stop e alvo juntos. Risco de 1%.\n"
                "Máx. 3 operações por noite; 2 perdas seguidas = encerra."
            )
            anotar_diario(a["par"], a, a["hora"], "entrada")
            novos.append((a, "ENTRADA"))
        elif recente(a["par"]):
            continue
        elif AVISAR_FORA_DA_JANELA or a["par"] not in PARES_OPERAVEIS:
            estudo.append(a)
            anotar_diario(a["par"], a, a["hora"], "estudo")
            novos.append((a, "só estudo"))

    vendas = []
    for a in resultados:
        v = a.get("venda")
        if not v or not v["sinal"] or avisados.get(a["par"] + ":venda") == v["candle"]:
            continue
        avisados[a["par"] + ":venda"] = v["candle"]
        if recente(a["par"]) or vencido(v):
            continue
        vendas.append(v)
        anotar_diario(v["par"], v, v["hora"], "estudo-venda")
        novos.append((v, "só estudo"))

    # ---- RANKING: so as melhores oportunidades, com nota de 0 a 10 ----
    if novos:
        vol = volumes_24h()
        for s, _ in novos:
            dar_nota(s, vol.get(s["par"], 0))
        anotar_notas([s for s, _ in novos])
        # BTC de ENTRADA ja foi avisado acima; o ranking fica com o resto
        candidatos = [(s, t) for s, t in novos if t != "ENTRADA" and s["nota"] >= NOTA_MINIMA]
        candidatos.sort(key=lambda x: -x[0]["nota"])
        # confere de novo na hora de mandar: ler 50 moedas leva tempo
        if candidatos and vencido(candidatos[0][0]):
            print(f"Ranking VENCIDO (válido até {candidatos[0][0]['valido_ate']:%H:%M}), não mandei.")
            candidatos = []
        top = candidatos[:TOP_SINAIS]
        for s_, _ in top:
            ultimo_par[s_["par"]] = agora_ms  # fica 4h sem voltar
        if top:
            total = len(candidatos)
            texto = (f"🏆 As {len(top)} melhores de {total} sinal(is) – só ESTUDO, NÃO operar\n"
                     f"{txt_validade(top[0][0])}\n\n"
                     + "\n\n".join(linha_ranking(n + 1, s) for n, (s, _) in enumerate(top)))
            if total > len(top):
                texto += f"\n\n(+{total - len(top)} sinais com nota menor ficaram de fora)"
            texto += ("\n\nNota maior = mais filtros fortes. Não é garantia.\n"
                      "Confira no gráfico. Fase 1 = só BTC, no simulado.")
            enviar_telegram(texto)
        # fotos: BTC de entrada (se tiver) + as melhores do ranking
        fotos = [(s, t) for s, t in novos if t == "ENTRADA"] + top
        lista = []
        for s, tipo in fotos[:MAX_IMAGENS + 1]:
            titulo = (f"{nome(s['par'])} – {'COMPRA' if s['lado'] == 'compra' else 'VENDA (espelho)'}"
                      f" – 15 min – nota {s['nota']:.1f}")
            lista.append((lambda s=s, titulo=titulo: grafico_ao_vivo(s, s["ctx"], titulo),
                          legenda_sinal(s, tipo)))
        if MAX_IMAGENS:
            enviar_imagens(lista)

    salvar_estado(estado)


# ============================================================
# Backtest
# ============================================================

def desfecho(c15, i, a, lado):
    """O que aconteceu depois de entrar no candle i: (resultado, R, candle da saida).
    None se os dados acabaram com a operacao ainda aberta."""
    n = len(c15)
    risco = abs(a["preco"] - a["stop"])
    ultimo = min(n, i + 1 + MAX_CANDLES_OPERACAO)
    for k in range(i + 1, ultimo):
        c = c15[k]
        if lado == "compra":
            bateu_stop, bateu_alvo = c["l"] <= a["stop"], c["h"] >= a["alvo"]
        else:
            bateu_stop, bateu_alvo = c["h"] >= a["stop"], c["l"] <= a["alvo"]
        if bateu_stop:  # se bater os dois no mesmo candle, conta como perda (pessimista)
            return ("perda", -1.0, k)
        if bateu_alvo:
            return ("ganho", ALVO_X, k)
    if ultimo - (i + 1) < MAX_CANDLES_OPERACAO:
        return None
    k = ultimo - 1
    mov = (c15[k]["c"] - a["preco"]) * (1 if lado == "compra" else -1)
    return ("tempo", mov / risco if risco else 0.0, k)


def simular(ctx, lado):
    """Anda candle por candle no passado. Uma operacao por vez em cada par."""
    c15 = ctx["c15"]
    n = len(c15)
    ops = []
    i = 100  # deixa as medias "aquecerem"
    while i < n:
        a = avaliar(ctx, i, lado)
        if not a or not a["sinal"] or not na_janela(hora_fechamento(c15[i]["abre"])):
            i += 1
            continue
        res = desfecho(c15, i, a, lado)
        if res is None:
            break  # os dados acabaram com a operacao ainda aberta: nao conta
        resultado, r, k = res
        ops.append({
            "lado": lado, "resultado": resultado, "R": r,
            "R_liq": r - TAXA_IDA_VOLTA_PCT / a["dist_pct"],
            "t_ent": c15[i]["abre"], "t_sai": c15[k]["abre"],
            "preco": a["preco"], "stop": a["stop"], "alvo": a["alvo"], "dist_pct": a["dist_pct"],
        })
        i = k + 1
    return ops


def backtest_par(par):
    c15 = baixar_candles(par, "15m", BACKTEST_DIAS * 96 + 150)
    c1h = baixar_candles(par, "1h", BACKTEST_DIAS * 24 + 100)
    if len(c15) < 250 or len(c1h) < 60:
        return []
    ctx = preparar(c1h, c15)
    ops = simular(ctx, "compra")
    if OLHAR_VENDA:
        ops += simular(ctx, "venda")
    for o in ops:
        o["par"] = par
    return ops


def resumo_ops(ops):
    g = sum(1 for o in ops if o["resultado"] == "ganho")
    p = sum(1 for o in ops if o["resultado"] == "perda")
    t = sum(1 for o in ops if o["resultado"] == "tempo")
    decididas = g + p
    acerto = g / decididas * 100 if decididas else 0
    r = sum(o["R"] for o in ops)
    rl = sum(o["R_liq"] for o in ops)
    return (f"{len(ops)} operações | ✅ {g} ganhos | ❌ {p} perdas | ⏱ {t} por tempo\n"
            f"Acerto: {acerto:.0f}% | Resultado: {r:+.1f}R (com taxas: {rl:+.1f}R)")


def grafico_exemplo(o):
    """Baixa de novo o pedaco do grafico daquela operacao e desenha."""
    candles_op = int((o["t_sai"] - o["t_ent"]) / MS_15M)
    depois = 10
    fim_ms = o["t_sai"] + depois * MS_15M + MS_15M - 1
    c15 = baixar_candles(o["par"], "15m", candles_op + depois + 300, fim_ms=fim_ms)
    pos = {c["abre"]: k for k, c in enumerate(c15)}
    ie, isai = pos.get(o["t_ent"]), pos.get(o["t_sai"])
    if ie is None or isai is None:
        raise RuntimeError("nao achei os candles da operacao")
    f15 = [c["c"] for c in c15]
    ini = max(60, ie - 60)
    fim = min(len(c15) - 1, isai + depois)
    rotulo = {"ganho": "GANHO", "perda": "PERDA", "tempo": "SAIU POR TEMPO"}[o["resultado"]]
    lado = "COMPRA" if o["lado"] == "compra" else "VENDA (espelho)"
    titulo = f"{nome(o['par'])} – {lado} – {rotulo} ({o['R']:+.1f}R)"
    return grafico(c15, mme(f15, 20), mme(f15, 50), ini, fim, titulo,
                   entrada=o["preco"], stop=o["stop"], alvo=o["alvo"],
                   i_ent=ie, i_sai=isai, lado=o["lado"])


def legenda_exemplo(o):
    ent = hora_fechamento(o["t_ent"])
    sai = hora_fechamento(o["t_sai"])
    rotulo = {"ganho": "✅ GANHO", "perda": "❌ PERDA", "tempo": "⏱ SAIU POR TEMPO"}[o["resultado"]]
    lado = "COMPRA" if o["lado"] == "compra" else "VENDA (espelho)"
    return (f"{rotulo} – {nome(o['par'])} – {lado}\n"
            f"Entrada {ent:%d/%m %H:%M} a {preco_fmt(o['preco'])} | stop {preco_fmt(o['stop'])} "
            f"({o['dist_pct']:.2f}%) | alvo {preco_fmt(o['alvo'])}\n"
            f"Saída {sai:%d/%m %H:%M} → {o['R']:+.1f}R")


def escolher_exemplos(ops, resultado, vol, qtd):
    """BTC primeiro, depois moedas com mais volume; um exemplo por moeda."""
    cand = [o for o in ops if o["resultado"] == resultado]
    cand.sort(key=lambda o: (o["par"] != "BTCUSDT", -vol.get(o["par"], 0), -o["t_ent"]))
    vistos, saida = set(), []
    for o in cand:
        if o["par"] in vistos:
            continue
        vistos.add(o["par"])
        saida.append(o)
        if len(saida) >= qtd:
            break
    return saida


def rodar_backtest():
    pares = listar_pares()
    enviar_telegram(
        f"⏳ Backtest começou: {len(pares)} pares, últimos {BACKTEST_DIAS} dias.\n"
        "Pode levar uns 10 minutos. Já te mando o resultado."
    )
    ops, falhas = [], []

    def um(par):
        try:
            return par, backtest_par(par), None
        except Exception as e:
            return par, [], e

    with ThreadPoolExecutor(max_workers=BACKTEST_LEITURAS) as ex:
        for par, o, erro in ex.map(um, pares):
            if erro:
                print(f"Erro em {par}: {erro}")
                falhas.append(par)
            ops.extend(o)
    print(f"Backtest: {len(ops)} operacoes em {len(pares) - len(falhas)} pares")

    # salva todas as operacoes num arquivo, pra estudar depois
    with open(ARQ_BACKTEST, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["par", "lado", "entrada_brasilia", "preco", "stop", "alvo", "stop_pct",
                    "resultado", "saida_brasilia", "R", "R_com_taxas"])
        for o in sorted(ops, key=lambda o: o["t_ent"]):
            w.writerow([o["par"], o["lado"], hora_fechamento(o["t_ent"]).strftime("%d/%m/%Y %H:%M"),
                        num_csv(o["preco"]), num_csv(o["stop"]), num_csv(o["alvo"]), f"{o['dist_pct']:.2f}",
                        o["resultado"], hora_fechamento(o["t_sai"]).strftime("%d/%m/%Y %H:%M"),
                        f"{o['R']:.2f}", f"{o['R_liq']:.2f}"])

    compra = [o for o in ops if o["lado"] == "compra"]
    venda = [o for o in ops if o["lado"] == "venda"]
    btc_c = [o for o in compra if o["par"] == "BTCUSDT"]
    btc_v = [o for o in venda if o["par"] == "BTCUSDT"]

    por_par = {}
    for o in ops:
        por_par.setdefault(o["par"], []).append(o)
    ranking = [(p, sum(x["R_liq"] for x in l), len(l)) for p, l in por_par.items() if len(l) >= 3]
    ranking.sort(key=lambda x: x[1], reverse=True)
    melhores = ", ".join(f"{nome(p)} {r:+.1f}R" for p, r, _ in ranking[:5]) or "—"
    piores = ", ".join(f"{nome(p)} {r:+.1f}R" for p, r, _ in ranking[-5:][::-1]) or "—"

    texto = (
        f"📊 BACKTEST – últimos {BACKTEST_DIAS} dias (gráfico de 15 min)\n"
        f"Pares testados: {len(pares) - len(falhas)} de {len(pares)}\n\n"
        f"🟢 COMPRA (todos os pares)\n{resumo_ops(compra)}\n\n"
    )
    if OLHAR_VENDA:
        texto += f"📉 VENDA – espelho (todos os pares)\n{resumo_ops(venda)}\n\n"
    texto += f"₿ BTC compra\n{resumo_ops(btc_c)}\n"
    if OLHAR_VENDA:
        texto += f"₿ BTC venda\n{resumo_ops(btc_v)}\n"
    texto += (
        f"\n🏆 Melhores pares (3+ operações, com taxas): {melhores}\n"
        f"⚠️ Piores: {piores}\n\n"
        "Como ler:\n"
        "• R = o tamanho do risco. +2R = ganhou o dobro do que arriscou; −1R = perdeu o que arriscou.\n"
        f"• Com alvo de {ALVO_X:g}x, precisa acertar mais de {100 / (1 + ALVO_X):.0f}% só pra empatar (antes das taxas).\n"
        f"• 'Com taxas' desconta {TAXA_IDA_VOLTA_PCT:g}% por operação (entrar + sair na Binance).\n"
        "• Se stop e alvo bateram no mesmo candle, contei como perda (jeito pessimista).\n"
        f"• Sem stop nem alvo em 24h, saiu no preço (⏱).\n"
        "• Passado não garante futuro. Isso é estudo, não promessa."
    )
    enviar_telegram(texto)

    vol = volumes_24h()
    exemplos = (escolher_exemplos(ops, "ganho", vol, BACKTEST_EXEMPLOS)
                + escolher_exemplos(ops, "perda", vol, BACKTEST_EXEMPLOS))
    if exemplos:
        enviar_telegram(f"🖼 Agora {len(exemplos)} exemplos: primeiro os que deram certo, depois os que deram errado.")
        enviar_imagens([(lambda o=o: grafico_exemplo(o), legenda_exemplo(o)) for o in exemplos])


# ============================================================
# Backtest de filtros: liga e desliga cada filtro, um por vez
# ============================================================

ARQ_FILTROS = os.path.join(PASTA, "backtest_filtros.csv")
# os filtros de hoje (todos ligados = "base")
ATUAIS = ["f1", "f2", "f3", "pavio", "stop_max", "medias", "nota6"]
BASICOS = ["f1", "f2", "f3", "pavio", "stop_max", "medias"]
NOMES_FILTROS = {
    "f1": "filtro 1 (tendência no 1h)",
    "f2": "filtro 2 (recuo até a azul)",
    "f3": "filtro 3 (candle de confirmação)",
    "pavio": "pavio limpo",
    "stop_max": f"stop até {STOP_MAX_PCT:g}%",
    "medias": "médias do 15 min na ordem certa",
    "nota6": "nota mínima 6",
    "nota7": "nota mínima 7",
    **NOMES_EXTRAS,
}


def marcar_par(par, c1h, c15, btc, top50):
    """Para cada candle do passado, anota quais filtros passaram e o que aconteceu
    se tivesse entrado ali. So guarda candles que falham em no maximo 2 filtros basicos."""
    ctx = preparar(c1h, c15)
    eh_btc = par == "BTCUSDT"
    acum = [0.0]
    for c in c15:
        acum.append(acum[-1] + c["v"] * c["c"])  # volume em USDT, pra nota de liquidez
    lados = ["compra", "venda"] if OLHAR_VENDA else ["compra"]
    marcas = {}
    for lado in lados:
        lista = []
        for i in range(100, len(c15)):
            if USAR_JANELA and not na_janela(hora_fechamento(c15[i]["abre"])):
                continue
            a = avaliar(ctx, i, lado)
            if not a or not a["stop_min_ok"]:
                continue
            m = {"f1": a["f1"], "f2": a["f2"], "f3": a["f3"], "pavio": a["pavio_ok"],
                 "stop_max": a["stop_max_ok"], "medias": a["medias_ok"]}
            if sum(1 for v in m.values() if not v) > 2:
                continue
            res = desfecho(c15, i, a, lado)
            if res is None:
                continue  # a operacao nao terminou ate hoje
            a["ctx"] = ctx
            nota = dar_nota(a, acum[i + 1] - acum[max(0, i - 95)])
            m["nota6"] = nota >= 6
            m["nota7"] = nota >= 7
            m.update(extras(ctx, i, lado, a, btc, eh_btc))
            resultado, r, k = res
            lista.append((i, m, resultado, r, r - TAXA_IDA_VOLTA_PCT / a["dist_pct"], k))
        marcas[lado] = lista
    return {"par": par, "top50": top50, "marcas": marcas}


def ops_combo(dado, ligados):
    """Simula um par com so esses filtros ligados. Uma operacao por vez."""
    ops = []
    for lista in dado["marcas"].values():
        livre = 0
        for i, m, resultado, r, rl, k in lista:
            if i < livre or not all(m[f] for f in ligados):
                continue
            ops.append((resultado, r, rl))
            livre = k + 1
    return ops


def medir(dados, ligados, universo):
    ops = []
    for d in dados:
        if universo == 50 and not d["top50"]:
            continue
        ops += ops_combo(d, ligados)
    g = sum(1 for o in ops if o[0] == "ganho")
    p = sum(1 for o in ops if o[0] == "perda")
    rl = sum(o[2] for o in ops)
    return {"n": len(ops), "dia": len(ops) / FILTROS_DIAS,
            "acerto": g / (g + p) * 100 if g + p else 0.0,
            "R": rl, "Rop": rl / len(ops) if ops else 0.0}


def fmt_med(x):
    return (f"{x['n']} op ({x['dia']:.1f}/dia) | acerto {x['acerto']:.0f}% | "
            f"{x['Rop']:+.2f}R por op | total {x['R']:+.1f}R").replace(".", ",")


def melhor_combinacao(dados, base):
    """Vai trocando um filtro por vez enquanto melhorar o resultado por operacao,
    sem deixar cair abaixo de META_OPS_DIA operacoes por dia."""
    ligados, universo = set(ATUAIS), 50
    atual = base
    passos = []
    for _ in range(4):
        opcoes = []
        tirados = sum(1 for f in BASICOS if f not in ligados)
        for f in list(ligados):
            if f in BASICOS and tirados >= 2:
                continue
            opcoes.append((ligados - {f}, universo, f"tirar {NOMES_FILTROS[f]}"))
        for c in NOMES_EXTRAS:
            if c not in ligados:
                opcoes.append((ligados | {c}, universo, f"ligar {NOMES_EXTRAS[c]}"))
        if "nota6" in ligados:
            opcoes.append(((ligados - {"nota6"}) | {"nota7"}, universo, "subir a nota mínima pra 7"))
        if universo == 50:
            opcoes.append((ligados, FILTROS_UNIVERSO, f"usar as {FILTROS_UNIVERSO} maiores moedas"))
        melhor = None
        for lig, uni, desc in opcoes:
            x = medir(dados, lig, uni)
            if x["n"] < MIN_OPERACOES or x["dia"] < META_OPS_DIA:
                continue
            if melhor is None or x["Rop"] > melhor[0]["Rop"]:
                melhor = (x, lig, uni, desc)
        if melhor is None or melhor[0]["Rop"] < atual["Rop"] + 0.02:
            break
        atual, ligados, universo = melhor[0], melhor[1], melhor[2]
        passos.append(melhor[3])
    return passos, atual, ligados, universo


def rodar_backtest_filtros():
    pares = listar_pares(FILTROS_UNIVERSO)
    top50 = set(listar_pares(TOP_VOLUME or 50))
    enviar_telegram(
        f"🔬 Backtest de FILTROS começou: {len(pares)} pares, últimos {FILTROS_DIAS} dias.\n"
        "Vou ligar e desligar cada filtro, um por vez. Pode levar uns 15 minutos."
    )

    def baixar(par):
        c15 = baixar_candles(par, "15m", FILTROS_DIAS * 96 + 150)
        c1h = baixar_candles(par, "1h", FILTROS_DIAS * 24 + 100)
        return c1h, c15

    btc = None
    try:
        c1h_b, c15_b = baixar("BTCUSDT")
        btc = mapa_btc(preparar(c1h_b, c15_b))
    except Exception as e:
        print("Nao consegui ler o BTC:", e)

    dados, falhas = [], []

    def um(par):
        try:
            c1h, c15 = baixar(par)
            if len(c15) < 400 or len(c1h) < 60:
                return par, None, None
            return par, marcar_par(par, c1h, c15, btc, par in top50), None
        except Exception as e:
            return par, None, e

    with ThreadPoolExecutor(max_workers=BACKTEST_LEITURAS) as ex:
        for par, d, erro in ex.map(um, pares):
            if erro:
                print(f"Erro em {par}: {erro}")
                falhas.append(par)
            elif d:
                dados.append(d)
    if not dados:
        raise RuntimeError("Backtest de filtros: nenhum par foi lido.")

    base = medir(dados, set(ATUAIS), 50)
    linhas = []   # (grupo, nome, medida, veredito)

    def veredito(x, tirando):
        if x["n"] < MIN_OPERACOES:
            return "🤷 pouca amostra"
        dif = x["Rop"] - base["Rop"]
        if abs(dif) < 0.03:
            return "➖ quase não muda"
        if tirando:
            return "✅ esse filtro AJUDA" if dif < 0 else "⚠️ esse filtro ATRAPALHA"
        return "✅ AJUDA" if dif > 0 else "❌ atrapalha"

    for f in ATUAIS:
        x = medir(dados, set(ATUAIS) - {f}, 50)
        linhas.append(("tirar", f"Sem {NOMES_FILTROS[f]}", x, veredito(x, True)))
    x = medir(dados, set(ATUAIS), FILTROS_UNIVERSO)
    linhas.append(("tirar", f"Top {FILTROS_UNIVERSO} em vez de top {TOP_VOLUME or 50}", x,
                   veredito(x, True).replace("esse filtro", "o top 50")))
    x = medir(dados, (set(ATUAIS) - {"nota6"}) | {"nota7"}, 50)
    linhas.append(("ligar", "Nota mínima 7 (em vez de 6)", x, veredito(x, False)))
    for c, nm in NOMES_EXTRAS.items():
        x = medir(dados, set(ATUAIS) | {c}, 50)
        linhas.append(("ligar", f"+ {nm}", x, veredito(x, False)))

    passos, combo, lig, uni = melhor_combinacao(dados, base)

    with open(ARQ_FILTROS, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["teste", "operacoes", "por_dia", "acerto_pct", "R_por_op_com_taxas",
                    "R_total_com_taxas", "veredito"])
        w.writerow(["Base (filtros de hoje)", base["n"], f"{base['dia']:.2f}", f"{base['acerto']:.1f}",
                    f"{base['Rop']:.3f}", f"{base['R']:.2f}", ""])
        for _, nm, x, v in linhas:
            w.writerow([nm, x["n"], f"{x['dia']:.2f}", f"{x['acerto']:.1f}", f"{x['Rop']:.3f}",
                        f"{x['R']:.2f}", v])

    def bloco(grupo):
        return "\n".join(f"• {nm}\n   {fmt_med(x)}\n   {v}" for g, nm, x, v in linhas if g == grupo)

    texto1 = (
        f"🔬 BACKTEST DE FILTROS – últimos {FILTROS_DIAS} dias\n"
        f"Pares testados: {len(dados)} de {len(pares)}\n\n"
        f"📍 BASE (filtros de hoje, top {TOP_VOLUME or 50})\n   {fmt_med(base)}\n\n"
        f"✂️ DESLIGANDO um filtro por vez\n{bloco('tirar')}"
    )
    texto2 = f"➕ LIGANDO um candidato por vez (em cima da base)\n{bloco('ligar')}"
    if passos:
        texto3 = ("🏁 MELHOR COMBINAÇÃO (com pelo menos "
                  f"{META_OPS_DIA:g} operações por dia)\n"
                  + "\n".join(f"{n + 1}. {p}" for n, p in enumerate(passos))
                  + f"\n   {fmt_med(combo)}\n"
                  f"   Base era {base['Rop']:+.2f}R por op".replace(".", ",") + "\n")
    else:
        texto3 = ("🏁 MELHOR COMBINAÇÃO\nNenhuma troca melhorou bem o resultado mantendo "
                  f"{META_OPS_DIA:g} operações por dia. Os filtros de hoje continuam a melhor opção.\n")
    texto3 += (
        "\nComo ler:\n"
        "• R por op = quanto ganha, em média, por operação (com taxas). É o número mais importante.\n"
        "• 'Filtro AJUDA' = sem ele o resultado piora. 'ATRAPALHA' = sem ele melhora (só corta sinal bom).\n"
        "• Acerto conta só ganho e perda (sem as que saíram por tempo).\n"
        "• No ao vivo o robô manda só as 5 melhores por rodada e não repete moeda por 4h; aqui conta tudo.\n"
        "• O top 50/100 usa o volume de hoje. Passado não garante futuro: isso é estudo, não promessa.\n"
        f"• Tudo fica salvo no arquivo backtest_filtros.csv."
    )
    for t in (texto1, texto2, texto3):
        enviar_em_partes("", t.split("\n"))


# ============================================================
# Backtest da AUTOMACAO (Etapa 1): so BTC, so compra, varios meses,
# com as travas do robo automatico (3 por dia, 2 perdas seguidas para o dia)
# ============================================================

AUTO_DIAS = 365             # 15 min: 1 ano
AUTO_DIAS_1H = 730          # 1 hora: 2 anos (da menos operacao, precisa de mais tempo)
AUTO_DIAS_4H = 1460         # 4 horas: 4 anos
STOP_MAX_4H_PCT = 6.0       # no 4 horas o stop natural e maior (o risco continua 1% pelo tamanho da posicao)
AUTO_MAX_DIA = 3            # no maximo 3 operacoes por dia
AUTO_PERDAS_PARA = 2        # 2 perdas seguidas = para no dia
AUTO_BANCA = 1000           # banca de treino (US$)
AUTO_RISCO_PCT = 1.0        # risco por operacao
TAXA_BNB_PCT = 0.15         # taxa pagando em BNB (0,075% + 0,075%)
ARQ_AUTO = os.path.join(PASTA, "backtest_automacao.csv")
ARQ_AUTO_OPS = os.path.join(PASTA, "backtest_automacao_operacoes.csv")
EXTRAS_AUTO = ["janela", "nota7", "forca", "espaco", "inclinada", "recuo"]


def _dentro_janela(dt):
    minutos = dt.hour * 60 + dt.minute
    return (JANELA_INICIO[0] * 60 + JANELA_INICIO[1]) <= minutos <= (JANELA_FIM[0] * 60 + JANELA_FIM[1])


def marcar_btc(c_conf, c_ent):
    """Cada candle em que os filtros de hoje passam: anota os extras e o que aconteceu depois."""
    ctx = preparar(c_conf, c_ent)
    btc = mapa_btc(ctx)
    acum = [0.0]
    por_dia = int(86400000 / ENT_MS)
    for c in c_ent:
        acum.append(acum[-1] + c["v"] * c["c"])
    lista = []
    for i in range(100, len(c_ent)):
        a = avaliar(ctx, i, "compra")
        if not a or not a["sinal"]:
            continue
        res = desfecho(c_ent, i, a, "compra")
        if res is None:
            continue
        a["ctx"] = ctx
        nota = dar_nota(a, acum[i + 1] - acum[max(0, i - por_dia + 1)])
        m = extras(ctx, i, "compra", a, btc, eh_btc=True)
        m["nota7"] = nota >= 7
        fech = hora_fechamento(c_ent[i]["abre"])
        m["janela"] = _dentro_janela(fech)
        resultado, r, k = res
        lista.append({"i": i, "k": k, "m": m, "resultado": resultado, "R": r,
                      "dia": fech.date(), "quando": fech, "preco": a["preco"], "stop": a["stop"],
                      "alvo": a["alvo"], "dist_pct": a["dist_pct"], "nota": nota})
    return lista


def simular_auto(lista, ligados, travas=True, taxa=TAXA_IDA_VOLTA_PCT):
    """Uma posicao por vez. travas = max 3 por dia e 2 perdas seguidas para o dia."""
    ops, livre = [], 0
    por_dia, seguidas = {}, {}
    for s in lista:
        if s["i"] < livre or not all(s["m"][f] for f in ligados):
            continue
        d = s["dia"]
        if travas and (por_dia.get(d, 0) >= AUTO_MAX_DIA or seguidas.get(d, 0) >= AUTO_PERDAS_PARA):
            continue
        o = dict(s)
        o["R_liq"] = s["R"] - taxa / s["dist_pct"]
        ops.append(o)
        livre = s["k"] + 1
        por_dia[d] = por_dia.get(d, 0) + 1
        seguidas[d] = seguidas.get(d, 0) + 1 if o["R_liq"] < 0 else 0
    return ops


def medir_auto(ops, dias, meio):
    g = sum(1 for o in ops if o["resultado"] == "ganho")
    p = sum(1 for o in ops if o["resultado"] == "perda")
    rl = sum(o["R_liq"] for o in ops)
    pico = acum = queda = 0.0
    seq = pior_seq = 0
    for o in ops:
        acum += o["R_liq"]
        pico = max(pico, acum)
        queda = max(queda, pico - acum)
        seq = seq + 1 if o["R_liq"] < 0 else 0
        pior_seq = max(pior_seq, seq)
    return {"n": len(ops), "mes": len(ops) / dias * 30,
            "acerto": g / (g + p) * 100 if g + p else 0.0,
            "R": rl, "Rop": rl / len(ops) if ops else 0.0,
            "R0": sum(o["R"] for o in ops),
            "stop": sorted(o["dist_pct"] for o in ops)[len(ops) // 2] if ops else 0.0,
            "queda": queda, "seq": pior_seq,
            "R1": sum(o["R_liq"] for o in ops if o["quando"] < meio),
            "R2": sum(o["R_liq"] for o in ops if o["quando"] >= meio)}


def _br(x, casas=1):
    return f"{x:+.{casas}f}".replace(".", ",")


def fmt_auto(x):
    usd = x["R"] * AUTO_BANCA * AUTO_RISCO_PCT / 100
    return (f"{x['n']} operações (~{x['mes']:.0f} por mês) | acerto {x['acerto']:.0f}%\n"
            f"   Resultado: {_br(x['R'])}R (≈ US$ {_br(usd, 0)} numa banca de US$ {AUTO_BANCA})\n"
            f"   Sem taxa seria: {_br(x['R0'])}R | stop típico: {x['stop']:.2f}%\n".replace(".", ",", 1)
            + f"   Pior sequência: {x['seq']} perdas | maior queda: {_br(x['queda']).lstrip('+')}R\n"
            f"   1ª metade: {_br(x['R1'])}R | 2ª metade: {_br(x['R2'])}R")


NOMES_AUTO = dict(NOMES_EXTRAS, nota7="nota mínima 7", janela="só na janela 20h–22h30")


def _veredito(x, base):
    if x["n"] < MIN_OPERACOES:
        return "🤷 pouca amostra"
    dif = x["Rop"] - base["Rop"]
    if dif < -0.03:
        return "❌ atrapalha"
    if dif < 0.03:
        return "➖ quase não muda"
    return "✅ AJUDA" if x["R"] >= base["R"] else "🤔 melhora a média, mas corta operação demais"


_CACHE = {}


def _baixar_cache(tf, qtd):
    if (tf, qtd) not in _CACHE:
        _CACHE[(tf, qtd)] = baixar_candles("BTCUSDT", tf, qtd)
    return _CACHE[(tf, qtd)]


def _cenario(rotulo, tf_ent, tf_conf, ms_ent, ms_conf, dias, alvo=2.0, stop_max=2.0):
    """Baixa os candles, marca os sinais e testa tudo num par de tempos."""
    global ENT_MS, CONF_MS, ALVO_X, STOP_MAX_PCT
    velhos = (ALVO_X, STOP_MAX_PCT)
    ENT_MS, CONF_MS = ms_ent, ms_conf
    ALVO_X, STOP_MAX_PCT = alvo, stop_max
    por_dia_ent = int(86400000 / ms_ent)
    por_dia_conf = int(86400000 / ms_conf)
    c_ent = _baixar_cache(tf_ent, dias * por_dia_ent + 150)
    c_conf = _baixar_cache(tf_conf, dias * por_dia_conf + 100)
    if len(c_ent) < 1000 or len(c_conf) < 200:
        raise RuntimeError(f"Poucos candles do BTC em {rotulo}.")
    d = (c_ent[-1]["abre"] - c_ent[100]["abre"]) / 86400000
    ini = hora_fechamento(c_ent[100]["abre"])
    fim = hora_fechamento(c_ent[-1]["abre"])
    meio = ini + (fim - ini) / 2
    lista = marcar_btc(c_conf, c_ent)
    print(f"{rotulo}: {len(lista)} sinais")

    def med(lig, travas=True, taxa=TAXA_IDA_VOLTA_PCT):
        return medir_auto(simular_auto(lista, lig, travas, taxa), d, meio)

    base = med(set())
    out = {"rotulo": rotulo, "ini": ini, "fim": fim, "lista": lista, "base": base,
           "sem_travas": med(set(), travas=False),
           "bnb": med(set(), taxa=TAXA_BNB_PCT),
           "testes": []}
    for f in EXTRAS_AUTO:
        x = med({f})
        out["testes"].append((f, x, _veredito(x, base)))
    # melhor combinacao: vai somando o filtro que mais aumenta o resultado total
    combo, atual = set(), base
    while True:
        melhor = None
        for f in EXTRAS_AUTO:
            if f in combo:
                continue
            x = med(combo | {f})
            if x["n"] >= MIN_OPERACOES and x["R"] > atual["R"] + 1 and x["Rop"] >= atual["Rop"]:
                if melhor is None or x["R"] > melhor[1]["R"]:
                    melhor = (f, x)
        if not melhor:
            break
        combo.add(melhor[0])
        atual = melhor[1]
    out["combo"], out["combo_med"] = combo, atual
    out["combo_bnb"] = med(combo, taxa=TAXA_BNB_PCT)
    out["combo_livre"] = med(combo, travas=False)
    ENT_MS, CONF_MS = MS_15M, MS_1H
    ALVO_X, STOP_MAX_PCT = velhos
    return out


def rodar_backtest_automacao():
    enviar_telegram(
        "🤖 Backtest da AUTOMAÇÃO (versão 3) começou: só BTC, só compra.\n"
        f"Compara 1h + 4h ({AUTO_DIAS_1H // 365} anos) com alvo 2x e 3x o stop, "
        f"e 4h + diário ({AUTO_DIAS_4H // 365} anos) com alvo 2x e 3x.\n"
        f"Testa com e sem as travas e com a taxa normal ({TAXA_IDA_VOLTA_PCT:g}%) e com desconto "
        f"em BNB ({TAXA_BNB_PCT:g}%). Leva uns minutos."
    )
    cens = [
        _cenario("1h + 4h, alvo 2x", "1h", "4h", MS_1H, 4 * MS_1H, AUTO_DIAS_1H, 2.0, STOP_MAX_PCT),
        _cenario("1h + 4h, alvo 3x", "1h", "4h", MS_1H, 4 * MS_1H, AUTO_DIAS_1H, 3.0, STOP_MAX_PCT),
        _cenario("4h + diário, alvo 2x", "4h", "1d", 4 * MS_1H, 24 * MS_1H, AUTO_DIAS_4H, 2.0, STOP_MAX_4H_PCT),
        _cenario("4h + diário, alvo 3x", "4h", "1d", 4 * MS_1H, 24 * MS_1H, AUTO_DIAS_4H, 3.0, STOP_MAX_4H_PCT),
    ]

    with open(ARQ_AUTO, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["tempos", "teste", "operacoes", "por_mes", "acerto_pct", "R_total_com_taxas",
                    "R_sem_taxa", "R_por_op", "stop_tipico_pct", "pior_sequencia", "maior_queda_R",
                    "R_1a_metade", "R_2a_metade", "veredito"])
        for c in cens:
            nm_combo = ", ".join(NOMES_AUTO[f] for f in sorted(c["combo"])) or "só a base"
            linhas = [("Base", c["base"], ""), ("Base sem travas", c["sem_travas"], ""),
                      ("Base com taxa BNB", c["bnb"], "")]
            linhas += [(f"+ {NOMES_AUTO[f]}", x, v) for f, x, v in c["testes"]]
            linhas += [(f"Melhor: {nm_combo}", c["combo_med"], ""),
                       (f"Melhor + taxa BNB", c["combo_bnb"], ""),
                       (f"Melhor sem travas", c["combo_livre"], "")]
            for nm, x, v in linhas:
                w.writerow([c["rotulo"], nm, x["n"], f"{x['mes']:.1f}", f"{x['acerto']:.1f}",
                            f"{x['R']:.2f}", f"{x['R0']:.2f}", f"{x['Rop']:.3f}", f"{x['stop']:.2f}",
                            x["seq"], f"{x['queda']:.2f}", f"{x['R1']:.2f}", f"{x['R2']:.2f}", v])
    with open(ARQ_AUTO_OPS, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["tempos", "fechamento_sinal", "preco", "stop", "alvo", "stop_pct", "nota",
                    "resultado", "R_sem_taxa"] + EXTRAS_AUTO)
        for c in cens:
            for o in c["lista"]:
                w.writerow([c["rotulo"], o["quando"].strftime("%Y-%m-%d %H:%M"), f"{o['preco']:.2f}",
                            f"{o['stop']:.2f}", f"{o['alvo']:.2f}", f"{o['dist_pct']:.2f}", o["nota"],
                            o["resultado"], f"{o['R']:.2f}"] + [int(o["m"][e]) for e in EXTRAS_AUTO])

    # mensagem 1: o resumo lado a lado
    t1 = "🤖 BACKTEST DA AUTOMAÇÃO v3 – BTC, só compra\n"
    for c in cens:
        t1 += (f"\n📍 {c['rotulo'].upper()} ({c['ini']:%d/%m/%Y} a {c['fim']:%d/%m/%Y})\n"
               f"Base, com travas e taxa normal:\n   {fmt_auto(c['base'])}\n"
               f"Sem as travas: {c['sem_travas']['n']} op | {_br(c['sem_travas']['R'])}R\n"
               f"Com taxa BNB: {_br(c['bnb']['R'])}R\n")
    # mensagens 2 e 3: filtros de cada tempo
    msgs = [t1]
    for c in cens:
        t = f"➕ {c['rotulo'].upper()} – um filtro extra por vez\n" + "\n".join(
            f"• {NOMES_AUTO[f]}: {x['n']} op | acerto {x['acerto']:.0f}% | {_br(x['R'])}R  {v}"
            for f, x, v in c["testes"])
        nm = ", ".join(NOMES_AUTO[f] for f in sorted(c["combo"])) or "nenhum extra ajudou, fica a base"
        t += (f"\n\n🏁 Melhor combinação: {nm}\n   {fmt_auto(c['combo_med'])}\n"
              f"   Com taxa BNB: {_br(c['combo_bnb']['R'])}R | sem travas: {_br(c['combo_livre']['R'])}R")
        msgs.append(t)
    melhor = max(cens, key=lambda c: c["combo_bnb"]["R"])
    mb = melhor["combo_bnb"]
    if mb["R"] > 0 and mb["n"] >= MIN_OPERACOES and mb["R1"] > 0 and mb["R2"] > 0:
        concl = (f"🟢 {melhor['rotulo']} deu lucro nas duas metades, já com taxas. "
                 "Candidata pra Testnet.")
    elif mb["R"] > 0 and mb["n"] >= MIN_OPERACOES:
        concl = (f"🟡 {melhor['rotulo']} deu lucro no total, mas não nas duas metades. "
                 "Ainda frágil: melhor testar mais antes da Testnet.")
    else:
        concl = "🔴 Nenhum tempo deu lucro com taxas. Ainda não é hora da Testnet."
    msgs.append("🧭 CONCLUSÃO\n" + concl + "\n\nComo ler:\n"
                "• Alvo 2x precisa acertar mais de 33% pra empatar; alvo 3x, mais de 25% (antes das taxas).\n"
                "• R = o que você arriscou. 1R = US$ 10 numa banca de US$ 1.000 com 1% de risco.\n"
                "• 'Sem taxa seria' mostra quanto a taxa está comendo.\n"
                "• Travas = máx. 3 por dia e 2 perdas seguidas para o dia.\n"
                "• Passado não garante futuro. Isso é estudo, não promessa.\n"
                "• Tudo fica salvo em backtest_automacao.csv.")
    for t in msgs:
        enviar_em_partes("", t.split("\n"))


# ============================================================
# Backtest de ESTRATEGIAS (v4): compara varios jeitos de entrar e sair
# no 4 horas (com o diario de filtro), em BTC e ETH, com taxas.
# Uma estrategia so e APROVADA se: lucro com taxa normal no BTC,
# lucro nas duas metades do BTC e lucro tambem no ETH (prova fora do BTC).
# ============================================================

EST_DIAS = 1460             # 4 anos
EST_PARES = ["BTCUSDT", "ETHUSDT"]
EST_STOP_MAX = 8.0          # stop maior que isso = nao entra (risco segue 1% pelo tamanho)
ARQ_EST = os.path.join(PASTA, "backtest_estrategias.csv")


def atr(c, n=14):
    tr = [None] * len(c)
    for i in range(1, len(c)):
        tr[i] = max(c[i]["h"] - c[i]["l"], abs(c[i]["h"] - c[i - 1]["c"]), abs(c[i]["l"] - c[i - 1]["c"]))
    out = [None] * len(c)
    for i in range(n, len(c)):
        out[i] = sum(tr[i - n + 1:i + 1]) / n
    return out


def _op(c, i, k, entrada, stop, saida, fech):
    risco = entrada - stop
    r = (saida - entrada) / risco if risco > 0 else 0.0
    dist = risco / entrada * 100
    return {"i": i, "k": k, "R": r, "dist_pct": dist, "quando": fech(c[i]["abre"]),
            "resultado": "ganho" if r > 0 else "perda", "preco": entrada, "stop": stop}


def _sair(c, i, stop, regra_saida, alvo=None):
    """Anda pra frente depois da entrada. Stop/alvo batem dentro do candle;
    a saida movel so vale no FECHAMENTO do candle (Regra n 1). Devolve (k, preco) ou None."""
    for k in range(i + 1, len(c)):
        if c[k]["l"] <= stop:
            return k, min(stop, c[k]["o"])   # abriu abaixo do stop = sai no preco de abertura
        if alvo is not None and c[k]["h"] >= alvo:
            return k, max(alvo, c[k]["o"]) if c[k]["o"] > alvo else alvo
        if regra_saida and regra_saida(k):
            return k, c[k]["c"]
    return None


def estrategias_par(c4, c1d):
    """Roda todas as estrategias num par. Devolve {nome: lista de operacoes}."""
    global ENT_MS, CONF_MS, ALVO_X, STOP_MAX_PCT
    velhos = (ENT_MS, CONF_MS, ALVO_X, STOP_MAX_PCT)
    ENT_MS, CONF_MS, ALVO_X, STOP_MAX_PCT = 4 * MS_1H, 24 * MS_1H, 2.0, EST_STOP_MAX
    try:
        ctx = preparar(c1d, c4)
        fech = hora_fechamento
        idx, ama_d, f_d = ctx["idx1h"], ctx["amarela_1h"], ctx["f1h"]
        azul, ama4 = ctx["azul"], ctx["amarela_15"]
        at = atr(c4)
        n = len(c4)

        def tendencia(i):
            j = idx[i]
            return j >= 1 and ama_d[j] is not None and ama_d[j - 1] is not None \
                and f_d[j] > ama_d[j] and ama_d[j] > ama_d[j - 1]

        res = {}

        # A) RECUO, alvo 2x (a estrategia de hoje, no 4h)
        ops, i = [], 100
        while i < n:
            a = avaliar(ctx, i, "compra")
            if a and a["sinal"]:
                s = _sair(c4, i, a["stop"], None, a["alvo"])
                if not s:
                    break
                ops.append(_op(c4, i, s[0], a["preco"], a["stop"], s[1], fech))
                i = s[0] + 1
                continue
            i += 1
        res["recuo_alvo"] = ops

        # B) RECUO com saida movel: sai quando FECHAR abaixo da amarela do 4h (deixa o lucro correr)
        ops, i = [], 100
        while i < n:
            a = avaliar(ctx, i, "compra")
            if a and a["sinal"]:
                s = _sair(c4, i, a["stop"], lambda k: ama4[k] is not None and c4[k]["c"] < ama4[k])
                if not s:
                    break
                ops.append(_op(c4, i, s[0], a["preco"], a["stop"], s[1], fech))
                i = s[0] + 1
                continue
            i += 1
        res["recuo_movel"] = ops

        # C) ROMPIMENTO do topo das ultimas 20 velas (com o diario a favor), stop 2 ATR
        def rompeu(i):
            return i >= 100 and at[i] and tendencia(i) and \
                c4[i]["c"] > max(x["h"] for x in c4[i - 20:i]) and c4[i]["c"] > c4[i]["o"]

        for nome, movel in (("rompe_alvo", False), ("rompe_movel", True)):
            ops, i = [], 100
            while i < n:
                if rompeu(i):
                    ent = c4[i]["c"]
                    stop = ent - 2 * at[i]
                    if (ent - stop) / ent * 100 > EST_STOP_MAX or stop <= 0:
                        i += 1
                        continue
                    if movel:   # sai quando fechar abaixo do fundo das ultimas 10 velas
                        s = _sair(c4, i, stop, lambda k: k >= 10 and c4[k]["c"] < min(x["l"] for x in c4[k - 10:k]))
                    else:
                        s = _sair(c4, i, stop, None, ent + 2 * (ent - stop))
                    if not s:
                        break
                    ops.append(_op(c4, i, s[0], ent, stop, s[1], fech))
                    i = s[0] + 1
                    continue
                i += 1
            res[nome] = ops

        # D) TENDENCIA NO DIARIO: entra quando o diario vira (azul 20 acima da amarela 50 e preco acima),
        #    sai quando FECHAR abaixo da amarela 50 do diario. Pouquissimas operacoes.
        fd = [x["c"] for x in c1d]
        e20, e50 = mme(fd, 20), mme(fd, 50)
        atd = atr(c1d)
        fech_d = lambda ms: datetime.fromtimestamp(ms / 1000, BRASILIA) + timedelta(days=1)
        ops, i, nd = [], 60, len(c1d)
        while i < nd:
            ok = e50[i] and e20[i] and atd[i] and fd[i] > e50[i] and e20[i] > e50[i]
            antes = e50[i - 1] and e20[i - 1] and fd[i - 1] > e50[i - 1] and e20[i - 1] > e50[i - 1]
            if ok and not antes:
                ent = fd[i]
                stop = ent - 2 * atd[i]
                if (ent - stop) / ent * 100 <= 15 and stop > 0:
                    s = _sair(c1d, i, stop, lambda k: c1d[k]["c"] < e50[k])
                    if not s:
                        break
                    ops.append(_op(c1d, i, s[0], ent, stop, s[1], fech_d))
                    i = s[0] + 1
                    continue
            i += 1
        res["diario"] = ops

        ini_ms = c4[100]["abre"]
        res["_hold"] = (c4[-1]["c"] / next(x["c"] for x in c4 if x["abre"] >= ini_ms) - 1) * 100
        res["_ini"], res["_fim"] = fech(c4[100]["abre"]), fech(c4[-1]["abre"])
        return res
    finally:
        ENT_MS, CONF_MS, ALVO_X, STOP_MAX_PCT = velhos


NOMES_EST = {
    "recuo_alvo": "Recuo até a média, alvo 2x (a de hoje)",
    "recuo_movel": "Recuo até a média, saída móvel",
    "rompe_alvo": "Rompimento de topo, alvo 2x",
    "rompe_movel": "Rompimento de topo, saída móvel",
    "diario": "Tendência no diário (médias)",
}


def _med_est(ops, dias, meio, taxa):
    for o in ops:
        o["R_liq"] = o["R"] - taxa / o["dist_pct"]
    m = medir_auto(ops, dias, meio)
    m["R0"] = sum(o["R"] for o in ops)
    return m


def rodar_backtest_estrategias():
    enviar_telegram(
        "🧠 Backtest de ESTRATÉGIAS (v4) começou.\n"
        f"Compara 5 jeitos de operar no 4 horas (com o diário de filtro), últimos {EST_DIAS // 365} anos, "
        "em BTC e ETH, só compra, com taxas. Leva uns minutos."
    )
    dados = {}
    for par in EST_PARES:
        c4 = baixar_candles(par, "4h", EST_DIAS * 6 + 150)
        c1d = baixar_candles(par, "1d", EST_DIAS + 120)
        dados[par] = estrategias_par(c4, c1d)
    tab = {}
    for par, r in dados.items():
        dias = (r["_fim"] - r["_ini"]).days or 1
        meio = r["_ini"] + (r["_fim"] - r["_ini"]) / 2
        for est in NOMES_EST:
            tab[(par, est, "normal")] = _med_est([dict(o) for o in r[est]], dias, meio, TAXA_IDA_VOLTA_PCT)
            tab[(par, est, "bnb")] = _med_est([dict(o) for o in r[est]], dias, meio, TAXA_BNB_PCT)

    def aprovada(est):
        b, e = tab[("BTCUSDT", est, "normal")], tab[("ETHUSDT", est, "normal")]
        return b["n"] >= 20 and b["R"] > 0 and b["R1"] > 0 and b["R2"] > 0 and e["R"] > 0

    with open(ARQ_EST, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["par", "estrategia", "taxa", "operacoes", "por_mes", "acerto_pct", "R_total",
                    "R_sem_taxa", "R_por_op", "stop_tipico_pct", "pior_sequencia", "maior_queda_R",
                    "R_1a_metade", "R_2a_metade", "aprovada"])
        for (par, est, tx), x in tab.items():
            w.writerow([par, NOMES_EST[est], tx, x["n"], f"{x['mes']:.1f}", f"{x['acerto']:.1f}",
                        f"{x['R']:.2f}", f"{x['R0']:.2f}", f"{x['Rop']:.3f}", f"{x['stop']:.2f}",
                        x["seq"], f"{x['queda']:.2f}", f"{x['R1']:.2f}", f"{x['R2']:.2f}",
                        "sim" if aprovada(est) else "nao"])

    msgs = []
    for par in EST_PARES:
        r = dados[par]
        t = (f"🧠 {nome(par)} – {r['_ini']:%d/%m/%Y} a {r['_fim']:%d/%m/%Y}\n"
             f"Só comprar e segurar (buy and hold): {r['_hold']:+.0f}% no período\n".replace(".", ","))
        for nm in NOMES_EST:
            x = tab[(par, nm, "normal")]
            t += f"\n• {NOMES_EST[nm]}\n   {fmt_auto(x)}\n"
        msgs.append(t)
    ap = [nm for nm in NOMES_EST if aprovada(nm)]
    rank = sorted(NOMES_EST, key=lambda nm: tab[("BTCUSDT", nm, "normal")]["R"]
                  + tab[("ETHUSDT", nm, "normal")]["R"], reverse=True)
    t = "🏆 RANKING (BTC + ETH, taxa normal)\n"
    for pos, nm in enumerate(rank, 1):
        b, e = tab[("BTCUSDT", nm, "normal")], tab[("ETHUSDT", nm, "normal")]
        t += (f"{pos}. {NOMES_EST[nm]}: BTC {_br(b['R'])}R | ETH {_br(e['R'])}R"
              f"{'  ✅ APROVADA' if nm in ap else ''}\n")
    if ap:
        melhor = max(ap, key=lambda nm: tab[("BTCUSDT", nm, "normal")]["R"])
        t += (f"\n🟢 Melhor aprovada: {NOMES_EST[melhor]}.\n"
              "Lucro no BTC com taxa, nas duas metades, e também no ETH. Candidata pra Testnet.")
    else:
        t += "\n🔴 Nenhuma passou nas 3 provas (lucro no BTC, nas duas metades e no ETH)."
    t += ("\n\nComo ler:\n• 1R = US$ 10 numa banca de US$ 1.000 com 1% de risco.\n"
          "• Saída móvel = sem alvo fixo: segura enquanto a tendência continua.\n"
          "• O ETH serve de prova: se só funciona no BTC, pode ser sorte.\n"
          "• Buy and hold mostra quanto daria só comprar e esperar (sem stop).\n"
          "• Passado não garante futuro. Tudo salvo em backtest_estrategias.csv.")
    msgs.append(t)
    for m in msgs:
        enviar_em_partes("", m.split("\n"))


# ============================================================
# AJUSTE do ROMPIMENTO (v5): a vencedora da v4 em 12 moedas grandes,
# mexendo um pouco nos numeros (pra ver se e robusta) e com o robo
# operando varias moedas ao mesmo tempo (carteira).
# ============================================================

AJ_PARES = ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT", "XRPUSDT", "ADAUSDT",
            "DOGEUSDT", "LINKUSDT", "AVAXUSDT", "LTCUSDT", "DOTUSDT", "TRXUSDT"]
AJ_TOPO = [15, 20, 30]      # rompe o topo de quantas velas
AJ_SAIDA = [10, 20]         # sai quando fechar abaixo do fundo de quantas velas
AJ_ATR = [1.5, 2.0, 3.0]    # stop = quantas vezes o tamanho medio da vela (ATR)
AJ_PADRAO = (20, 10, 2.0)   # a versao que venceu na v4
AJ_MAX_POSICOES = [3, 5]    # no maximo quantas operacoes abertas ao mesmo tempo
ARQ_AJ = os.path.join(PASTA, "backtest_ajuste.csv")
ARQ_AJ_OPS = os.path.join(PASTA, "backtest_ajuste_operacoes.csv")


def _prep_rompe(c4, c1d):
    global ENT_MS, CONF_MS
    velhos = (ENT_MS, CONF_MS)
    ENT_MS, CONF_MS = 4 * MS_1H, 24 * MS_1H
    try:
        ctx = preparar(c1d, c4)
    finally:
        ENT_MS, CONF_MS = velhos
    idx, ama_d, f_d = ctx["idx1h"], ctx["amarela_1h"], ctx["f1h"]
    tend = [j >= 1 and ama_d[j] is not None and ama_d[j - 1] is not None
            and f_d[j] > ama_d[j] and ama_d[j] > ama_d[j - 1] for j in idx]
    return tend, atr(c4)


def _rompe(c4, tend, at, n_topo, n_saida, k_atr):
    """Rompimento de topo com saida movel. Uma operacao por vez na moeda."""
    ops, i, n = [], 100, len(c4)
    fech = lambda ms: datetime.fromtimestamp(ms / 1000, BRASILIA) + timedelta(hours=4)
    while i < n:
        c = c4[i]
        if tend[i] and at[i] and c["c"] > c["o"] and c["c"] > max(x["h"] for x in c4[i - n_topo:i]):
            ent = c["c"]
            stop = ent - k_atr * at[i]
            if stop > 0 and (ent - stop) / ent * 100 <= EST_STOP_MAX:
                s = _sair(c4, i, stop, lambda k: c4[k]["c"] < min(x["l"] for x in c4[k - n_saida:k]))
                if not s:
                    break
                o = _op(c4, i, s[0], ent, stop, s[1], fech)
                o["t_ent"], o["t_sai"] = c["abre"], c4[s[0]]["abre"]
                ops.append(o)
                i = s[0] + 1
                continue
        i += 1
    return ops


def _liq(ops, taxa=TAXA_IDA_VOLTA_PCT):
    for o in ops:
        o["R_liq"] = o["R"] - taxa / o["dist_pct"]
    return ops


def _carteira(por_par, max_pos):
    """Junta as moedas: entra na ordem do tempo, no maximo max_pos abertas ao mesmo tempo."""
    todas = sorted((o for ops in por_par.values() for o in ops), key=lambda o: o["t_ent"])
    abertas, feitas = [], []
    for o in todas:
        abertas = [t for t in abertas if t > o["t_ent"]]
        if len(abertas) >= max_pos:
            continue
        abertas.append(o["t_sai"])
        feitas.append(o)
    feitas.sort(key=lambda o: o["t_sai"])   # o dinheiro entra/sai na hora da saida
    return feitas


def rodar_backtest_ajuste():
    enviar_telegram(
        f"🔧 AJUSTE do rompimento (v5) começou: {len(AJ_PARES)} moedas grandes, 4h + diário, "
        f"últimos {EST_DIAS // 365} anos, com taxa.\n"
        f"Testa {len(AJ_TOPO) * len(AJ_SAIDA) * len(AJ_ATR)} variações dos números e o robô "
        "operando várias moedas ao mesmo tempo. Leva uns minutos."
    )
    base = {}
    for par in AJ_PARES:
        try:
            c4 = baixar_candles(par, "4h", EST_DIAS * 6 + 150)
            c1d = baixar_candles(par, "1d", EST_DIAS + 120)
        except Exception as e:
            print("Erro em", par, e)
            continue
        if len(c4) < 2000 or len(c1d) < 300:
            continue
        tend, at = _prep_rompe(c4, c1d)
        base[par] = (c4, tend, at)
    if not base:
        raise RuntimeError("Ajuste: nenhuma moeda foi lida.")
    t_ini = max(v[0][100]["abre"] for v in base.values())
    t_fim = min(v[0][-1]["abre"] for v in base.values())
    ini = datetime.fromtimestamp(t_ini / 1000, BRASILIA)
    fim = datetime.fromtimestamp(t_fim / 1000, BRASILIA)
    dias = max(1, (fim - ini).days)
    meio = ini + (fim - ini) / 2

    resultados = {}   # (topo, saida, atr) -> {par: ops}
    for nt in AJ_TOPO:
        for ns in AJ_SAIDA:
            for ka in AJ_ATR:
                resultados[(nt, ns, ka)] = {
                    par: _liq([o for o in _rompe(c4, tend, at, nt, ns, ka) if o["t_ent"] >= t_ini])
                    for par, (c4, tend, at) in base.items()}

    def resumo(cfg):
        pp = resultados[cfg]
        por = {par: medir_auto(ops, dias, meio) for par, ops in pp.items()}
        tot = medir_auto(sorted((o for ops in pp.values() for o in ops), key=lambda o: o["t_sai"]), dias, meio)
        tot["moedas_lucro"] = sum(1 for x in por.values() if x["R"] > 0)
        return por, tot

    linhas = {cfg: resumo(cfg) for cfg in resultados}
    nmoedas = len(base)

    def robusta(tot):
        return tot["R"] > 0 and tot["R1"] > 0 and tot["R2"] > 0 and tot["moedas_lucro"] >= 0.7 * nmoedas

    n_rob = sum(1 for _, tot in linhas.values() if robusta(tot))
    candidatas = [cfg for cfg, (_, tot) in linhas.items() if robusta(tot)]
    # entre as robustas, a que tem mais vizinhas robustas tambem (mexe 1 numero = continua boa)
    def vizinhas(cfg):
        nt, ns, ka = cfg
        v = 0
        for alt in resultados:
            dif = sum(1 for a, b in zip(alt, cfg) if a != b)
            if dif == 1 and robusta(linhas[alt][1]):
                v += 1
        return v
    if candidatas:
        escolhida = max(candidatas, key=lambda c: (vizinhas(c), linhas[c][1]["R2"]))
    else:
        escolhida = AJ_PADRAO

    with open(ARQ_AJ, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["topo_velas", "saida_velas", "stop_atr", "par", "operacoes", "acerto_pct",
                    "R_total", "R_1a_metade", "R_2a_metade", "pior_sequencia", "maior_queda_R",
                    "stop_tipico_pct", "moedas_com_lucro", "robusta"])
        for cfg, (por, tot) in linhas.items():
            for par, x in list(por.items()) + [("TODAS", tot)]:
                w.writerow(list(cfg) + [par, x["n"], f"{x['acerto']:.1f}", f"{x['R']:.2f}",
                                        f"{x['R1']:.2f}", f"{x['R2']:.2f}", x["seq"], f"{x['queda']:.2f}",
                                        f"{x['stop']:.2f}", tot["moedas_lucro"],
                                        "sim" if robusta(tot) else "nao"])
    carteiras = {mp: medir_auto(_carteira(resultados[escolhida], mp), dias, meio) for mp in AJ_MAX_POSICOES}
    with open(ARQ_AJ_OPS, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["par", "entrada", "saida", "preco", "stop", "stop_pct", "R_sem_taxa", "R_com_taxa"])
        for par, ops in resultados[escolhida].items():
            for o in ops:
                w.writerow([par, o["quando"].strftime("%Y-%m-%d %H:%M"),
                            datetime.fromtimestamp(o["t_sai"] / 1000, BRASILIA).strftime("%Y-%m-%d %H:%M"),
                            f"{o['preco']:.6g}", f"{o['stop']:.6g}", f"{o['dist_pct']:.2f}",
                            f"{o['R']:.2f}", f"{o['R_liq']:.3f}"])

    def nome_cfg(cfg):
        return f"topo de {cfg[0]} velas, saída no fundo de {cfg[1]}, stop {cfg[2]:g} ATR".replace(".", ",")

    por, tot = linhas[AJ_PADRAO]
    t1 = (f"🔧 AJUSTE – versão que venceu ({nome_cfg(AJ_PADRAO)})\n"
          f"{ini:%d/%m/%Y} a {fim:%d/%m/%Y}, com taxa\n\n")
    for par, x in sorted(por.items(), key=lambda kv: kv[1]["R"], reverse=True):
        t1 += (f"{'✅' if x['R'] > 0 else '❌'} {nome(par)}: {x['n']} op | acerto {x['acerto']:.0f}% | "
               f"{_br(x['R'])}R (metades {_br(x['R1'])} / {_br(x['R2'])})\n")
    t1 += f"\nMoedas com lucro: {tot['moedas_lucro']} de {nmoedas}\nTodas juntas: {_br(tot['R'])}R"
    t2 = (f"🎛️ MEXENDO NOS NÚMEROS ({len(resultados)} variações)\n"
          f"Variações robustas: {n_rob} de {len(resultados)}\n"
          "(robusta = lucro no total, nas duas metades e em pelo menos 70% das moedas)\n\n")
    for cfg, (_, x) in sorted(linhas.items(), key=lambda kv: kv[1][1]["R"], reverse=True):
        t2 += (f"{'✅' if robusta(x) else '➖'} {cfg[0]}/{cfg[1]}/{cfg[2]:g}: {_br(x['R'])}R | "
               f"metades {_br(x['R1'])} / {_br(x['R2'])} | {x['moedas_lucro']} moedas\n").replace("1.5", "1,5")
    t2 += "\n(topo / saída / stop em ATR)"
    t3 = (f"🏁 ESCOLHIDA: {nome_cfg(escolhida)}\n"
          + ("(robusta, e as variações vizinhas também são)\n" if candidatas else
             "(nenhuma variação foi robusta: mantive a versão original só pra referência)\n"))
    for mp, x in carteiras.items():
        t3 += (f"\n💼 Robô nas {nmoedas} moedas, no máximo {mp} operações abertas ao mesmo tempo:\n"
               f"   {fmt_auto(x)}\n")
    if candidatas and all(x["R"] > 0 and x["R1"] > 0 and x["R2"] > 0 for x in carteiras.values()):
        t3 += "\n🟢 Passou. Próximo passo: robô na Testnet (dinheiro de mentira)."
    else:
        t3 += "\n🔴 Ainda não passou em tudo. Testnet fica pra depois."
    t3 += ("\n\nComo ler:\n• 1R = US$ 10 numa banca de US$ 1.000 com 1% de risco por operação.\n"
           "• Com várias moedas abertas juntas, o risco somado pode chegar a 3% ou 5% da banca.\n"
           "• Robusta = continua boa mesmo mexendo um pouco nos números. Isso protege contra sorte.\n"
           "• Passado não garante futuro. Tudo salvo em backtest_ajuste.csv.")
    for m in (t1, t2, t3):
        enviar_em_partes("", m.split("\n"))


# ============================================================
# ESPELHO pra VENDA (v6): rompimento de FUNDO com o diario em baixa.
# Venda so existe em futuros (no spot nao da pra vender o que nao tem).
# Compara: so compra x so venda x compra + venda juntas.
# ============================================================

VD_PADRAO = (20, 20, 2.0)   # a recomendada pra compra (topo/fundo 20, saida 20, stop 2 ATR)
ARQ_VD = os.path.join(PASTA, "backtest_venda.csv")


def _tend_baixa(c4, c1d):
    global ENT_MS, CONF_MS
    velhos = (ENT_MS, CONF_MS)
    ENT_MS, CONF_MS = 4 * MS_1H, 24 * MS_1H
    try:
        ctx = preparar(c1d, c4)
    finally:
        ENT_MS, CONF_MS = velhos
    idx, ama_d, f_d = ctx["idx1h"], ctx["amarela_1h"], ctx["f1h"]
    return [j >= 1 and ama_d[j] is not None and ama_d[j - 1] is not None
            and f_d[j] < ama_d[j] and ama_d[j] < ama_d[j - 1] for j in idx]


def _rompe_venda(c4, tend_b, at, n_fundo, n_saida, k_atr):
    """Espelho: vende quando fecha vela vermelha abaixo do fundo das ultimas n velas.
    Stop acima; sai quando FECHAR acima do topo das ultimas n_saida velas."""
    ops, i, n = [], 100, len(c4)
    fech = lambda ms: datetime.fromtimestamp(ms / 1000, BRASILIA) + timedelta(hours=4)
    while i < n:
        c = c4[i]
        if tend_b[i] and at[i] and c["c"] < c["o"] and c["c"] < min(x["l"] for x in c4[i - n_fundo:i]):
            ent = c["c"]
            stop = ent + k_atr * at[i]
            if (stop - ent) / ent * 100 <= EST_STOP_MAX:
                saida = None
                for k in range(i + 1, n):
                    if c4[k]["h"] >= stop:
                        saida = (k, max(stop, c4[k]["o"]))
                        break
                    if c4[k]["c"] > max(x["h"] for x in c4[k - n_saida:k]):
                        saida = (k, c4[k]["c"])
                        break
                if not saida:
                    break
                k, px = saida
                risco = stop - ent
                ops.append({"i": i, "k": k, "R": (ent - px) / risco, "dist_pct": risco / ent * 100,
                            "quando": fech(c["abre"]), "resultado": "ganho" if ent > px else "perda",
                            "preco": ent, "stop": stop, "t_ent": c["abre"], "t_sai": c4[k]["abre"],
                            "lado": "venda"})
                i = k + 1
                continue
        i += 1
    return ops


def rodar_backtest_venda():
    enviar_telegram(
        f"🪞 ESPELHO pra VENDA (v6) começou: rompimento de FUNDO com o diário em baixa, "
        f"{len(AJ_PARES)} moedas, 4h, últimos {EST_DIAS // 365} anos, com taxa.\n"
        "Compara só compra, só venda e as duas juntas. Leva uns minutos."
    )
    base = {}
    for par in AJ_PARES:
        try:
            c4 = baixar_candles(par, "4h", EST_DIAS * 6 + 150)
            c1d = baixar_candles(par, "1d", EST_DIAS + 120)
        except Exception as e:
            print("Erro em", par, e)
            continue
        if len(c4) < 2000 or len(c1d) < 300:
            continue
        tend, at = _prep_rompe(c4, c1d)
        base[par] = (c4, tend, _tend_baixa(c4, c1d), at)
    if not base:
        raise RuntimeError("Venda: nenhuma moeda foi lida.")
    t_ini = max(v[0][100]["abre"] for v in base.values())
    t_fim = min(v[0][-1]["abre"] for v in base.values())
    ini = datetime.fromtimestamp(t_ini / 1000, BRASILIA)
    fim = datetime.fromtimestamp(t_fim / 1000, BRASILIA)
    dias = max(1, (fim - ini).days)
    meio = ini + (fim - ini) / 2
    nmoedas = len(base)

    vendas = {}
    for nt in AJ_TOPO:
        for ns in AJ_SAIDA:
            for ka in AJ_ATR:
                vendas[(nt, ns, ka)] = {
                    par: _liq([o for o in _rompe_venda(c4, tb, at, nt, ns, ka) if o["t_ent"] >= t_ini])
                    for par, (c4, tu, tb, at) in base.items()}
    compras = {par: _liq([dict(o, lado="compra") for o in _rompe(c4, tu, at, *VD_PADRAO) if o["t_ent"] >= t_ini])
               for par, (c4, tu, tb, at) in base.items()}

    def tot(pp):
        t = medir_auto(sorted((o for ops in pp.values() for o in ops), key=lambda o: o["t_sai"]), dias, meio)
        t["moedas_lucro"] = sum(1 for ops in pp.values() if sum(o["R_liq"] for o in ops) > 0)
        return t

    def robusta(t):
        return t["R"] > 0 and t["R1"] > 0 and t["R2"] > 0 and t["moedas_lucro"] >= 0.7 * nmoedas

    grade = {cfg: tot(pp) for cfg, pp in vendas.items()}
    n_rob = sum(1 for t in grade.values() if robusta(t))
    vp = vendas[VD_PADRAO]

    def por_ano(ops):
        anos = {}
        for o in ops:
            y = datetime.fromtimestamp(o["t_sai"] / 1000, BRASILIA).year
            anos[y] = anos.get(y, 0) + o["R_liq"]
        return " | ".join(f"{y}: {_br(v, 0)}" for y, v in sorted(anos.items()))

    carts = {}
    for mp in AJ_MAX_POSICOES:
        so_c = _carteira(compras, mp)
        so_v = _carteira(vp, mp)
        juntas = _carteira({p: compras[p] + vp[p] for p in base}, mp)
        carts[mp] = [("Só compra", so_c), ("Só venda", so_v), ("Compra + venda", juntas)]

    with open(ARQ_VD, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["teste", "par", "operacoes", "acerto_pct", "R_total", "R_1a_metade", "R_2a_metade",
                    "pior_sequencia", "maior_queda_R", "moedas_com_lucro", "robusta"])
        for cfg, t in grade.items():
            w.writerow([f"venda {cfg[0]}/{cfg[1]}/{cfg[2]:g}", "TODAS", t["n"], f"{t['acerto']:.1f}",
                        f"{t['R']:.2f}", f"{t['R1']:.2f}", f"{t['R2']:.2f}", t["seq"], f"{t['queda']:.2f}",
                        t["moedas_lucro"], "sim" if robusta(t) else "nao"])
        for par, ops in vp.items():
            x = medir_auto(ops, dias, meio)
            w.writerow(["venda 20/20/2", par, x["n"], f"{x['acerto']:.1f}", f"{x['R']:.2f}",
                        f"{x['R1']:.2f}", f"{x['R2']:.2f}", x["seq"], f"{x['queda']:.2f}", "", ""])
        for mp, lst in carts.items():
            for nm, ops in lst:
                x = medir_auto(ops, dias, meio)
                w.writerow([f"carteira max {mp}: {nm}", "TODAS", x["n"], f"{x['acerto']:.1f}", f"{x['R']:.2f}",
                            f"{x['R1']:.2f}", f"{x['R2']:.2f}", x["seq"], f"{x['queda']:.2f}", "", por_ano(ops)])

    t1 = (f"🪞 VENDA (espelho) – fundo de 20 velas, saída no topo de 20, stop 2 ATR\n"
          f"{ini:%d/%m/%Y} a {fim:%d/%m/%Y}, com taxa\n\n")
    for par, ops in sorted(vp.items(), key=lambda kv: -sum(o["R_liq"] for o in kv[1])):
        x = medir_auto(ops, dias, meio)
        t1 += (f"{'✅' if x['R'] > 0 else '❌'} {nome(par)}: {x['n']} op | acerto {x['acerto']:.0f}% | "
               f"{_br(x['R'])}R\n")
    tv = grade[VD_PADRAO]
    t1 += (f"\nMoedas com lucro: {tv['moedas_lucro']} de {nmoedas}\nTodas juntas: {_br(tv['R'])}R "
           f"(metades {_br(tv['R1'])} / {_br(tv['R2'])})\n\n"
           f"🎛️ Variações robustas da venda: {n_rob} de {len(grade)}")
    t2 = "💼 CARTEIRA – o robô nas 12 moedas\n"
    for mp, lst in carts.items():
        t2 += f"\nNo máximo {mp} abertas ao mesmo tempo:\n"
        for nm, ops in lst:
            x = medir_auto(ops, dias, meio)
            t2 += (f"• {nm}: {x['n']} op | acerto {x['acerto']:.0f}% | {_br(x['R'])}R | "
                   f"queda máx {_br(x['queda']).lstrip('+')}R | pior seq {x['seq']}\n"
                   f"   por ano: {por_ano(ops)}\n")
    c3 = medir_auto(carts[3][0][1], dias, meio)
    j3 = medir_auto(carts[3][2][1], dias, meio)
    if robusta(tv) and j3["R"] > c3["R"] and j3["queda"] <= c3["queda"] * 1.1:
        concl = "🟢 A venda AJUDA: somar as duas melhora o resultado sem aumentar a queda."
    elif tv["R"] > 0:
        concl = "🟡 A venda dá algum lucro, mas não melhora com clareza a carteira só de compra."
    else:
        concl = "🔴 A venda NÃO funcionou. Melhor ficar só na compra."
    t3 = ("🧭 CONCLUSÃO\n" + concl +
          "\n\nLembretes:\n• Venda só existe em FUTUROS (no spot não dá). Lá tem taxa de financiamento "
          "(funding), que este teste não conta.\n• Em futuros, usar alavancagem 1x (sem alavancagem de verdade).\n"
          "• 1R = o que arrisca por operação. Com risco de 0,5%, 1R = US$ 5 numa banca de US$ 1.000.\n"
          "• Tudo salvo em backtest_venda.csv.")
    for m in (t1, t2, t3):
        enviar_em_partes("", m.split("\n"))


# ============================================================
# TODAS AS MOEDAS (v7): o rompimento de topo oficial (20/20/2 ATR, 4h + diario)
# em TODOS os pares USDT da Binance, com taxa. Compara com as 12 oficiais.
# ============================================================

TD_MIN_DIAS = 180           # moeda com menos de 6 meses de historico fica de fora
TD_LEITORES = 6             # quantas moedas baixa ao mesmo tempo
ARQ_TD = os.path.join(PASTA, "backtest_todas.csv")


def _um_par_todas(par, t_ini):
    c4 = baixar_candles(par, "4h", EST_DIAS * 6 + 150)
    if len(c4) < TD_MIN_DIAS * 6:
        return None
    c1d = baixar_candles(par, "1d", EST_DIAS + 120)
    if len(c1d) < 60:
        return None
    tend, at = _prep_rompe(c4, c1d)
    ops = _liq([o for o in _rompe(c4, tend, at, *VD_PADRAO) if o["t_ent"] >= t_ini])
    for o in ops:
        o["par"] = par
    dias = (c4[-1]["abre"] - max(c4[100]["abre"], t_ini)) / 86400000
    return {"ops": ops, "dias": dias, "inicio": c4[0]["abre"]}


def rodar_backtest_todas():
    from concurrent.futures import ThreadPoolExecutor
    pares = listar_pares(top=0)
    vol = volumes_24h()
    pares.sort(key=lambda p: vol.get(p, 0), reverse=True)
    rank = {p: i + 1 for i, p in enumerate(pares)}
    enviar_telegram(
        f"🌍 TODAS AS MOEDAS (v7) começou: rompimento de topo (20/20/2 ATR, 4h + diário) em "
        f"{len(pares)} pares USDT da Binance, últimos {EST_DIAS // 365} anos, com taxa.\n"
        "Pode levar uns 10 a 20 minutos."
    )
    agora = time.time() * 1000
    t_ini = agora - EST_DIAS * 86400000 + 100 * MS_1H * 4
    t_fim = agora
    ini = datetime.fromtimestamp(t_ini / 1000, BRASILIA)
    fim = datetime.fromtimestamp(t_fim / 1000, BRASILIA)
    meio = ini + (fim - ini) / 2
    dias_tot = (fim - ini).days

    res, falhas = {}, []

    def tarefa(par):
        try:
            return par, _um_par_todas(par, t_ini), None
        except Exception as e:
            return par, None, str(e)[:120]

    with ThreadPoolExecutor(max_workers=TD_LEITORES) as ex:
        for par, r, erro in ex.map(tarefa, pares):
            if erro:
                falhas.append(par)
            elif r:
                res[par] = r
    if not res:
        raise RuntimeError("Todas as moedas: nenhuma foi lida.")

    por_par = {}
    for par, r in res.items():
        x = medir_auto(r["ops"], max(1, r["dias"]), meio)
        x["dias"] = r["dias"]
        por_par[par] = x

    grupos = [("As 12 oficiais", [p for p in AJ_PARES if p in res]),
              ("Top 13 a 50 em volume", [p for p in res if 13 <= rank.get(p, 999) <= 50 and p not in AJ_PARES]),
              ("Top 51 a 100", [p for p in res if 51 <= rank.get(p, 999) <= 100 and p not in AJ_PARES]),
              ("Da 101ª em diante", [p for p in res if rank.get(p, 999) > 100 and p not in AJ_PARES])]

    def resumo_grupo(lista):
        if not lista:
            return None
        lucro = sum(1 for p in lista if por_par[p]["R"] > 0)
        tot = sum(por_par[p]["R"] for p in lista)
        nops = sum(por_par[p]["n"] for p in lista)
        return {"moedas": len(lista), "lucro": lucro, "R": tot, "n": nops,
                "Rop": tot / nops if nops else 0.0}

    top50 = [p for p in res if rank.get(p, 999) <= 50]
    carteiras = []
    for nm, lista in [("12 oficiais", [p for p in AJ_PARES if p in res]), ("Top 50 em volume", top50),
                      (f"Todas ({len(res)})", list(res))]:
        for mp in AJ_MAX_POSICOES:
            ops = _carteira({p: [dict(o) for o in res[p]["ops"]] for p in lista}, mp)
            carteiras.append((nm, mp, medir_auto(ops, max(1, dias_tot), meio), ops))

    with open(ARQ_TD, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["par", "rank_volume_24h", "dias_testados", "operacoes", "acerto_pct", "R_total",
                    "R_por_op", "R_1a_metade", "R_2a_metade", "pior_sequencia", "maior_queda_R"])
        for p, x in sorted(por_par.items(), key=lambda kv: kv[1]["R"], reverse=True):
            w.writerow([p, rank.get(p, ""), f"{x['dias']:.0f}", x["n"], f"{x['acerto']:.1f}", f"{x['R']:.2f}",
                        f"{x['Rop']:.3f}", f"{x['R1']:.2f}", f"{x['R2']:.2f}", x["seq"], f"{x['queda']:.2f}"])
        w.writerow([])
        w.writerow(["carteira", "max_abertas", "operacoes", "acerto_pct", "R_total", "R_1a_metade",
                    "R_2a_metade", "pior_sequencia", "maior_queda_R", "por_ano"])
        for nm, mp, x, ops in carteiras:
            anos = {}
            for o in ops:
                y = datetime.fromtimestamp(o["t_sai"] / 1000, BRASILIA).year
                anos[y] = anos.get(y, 0) + o["R_liq"]
            w.writerow([nm, mp, x["n"], f"{x['acerto']:.1f}", f"{x['R']:.2f}", f"{x['R1']:.2f}",
                        f"{x['R2']:.2f}", x["seq"], f"{x['queda']:.2f}",
                        " | ".join(f"{y}: {v:+.0f}" for y, v in sorted(anos.items()))])

    lucram = sum(1 for x in por_par.values() if x["R"] > 0)
    t1 = (f"🌍 TODAS AS MOEDAS – {ini:%d/%m/%Y} a {fim:%d/%m/%Y}, com taxa\n"
          f"Moedas testadas: {len(res)} (fora {len(pares) - len(res) - len(falhas)} com menos de 6 meses"
          f"{f' e {len(falhas)} com erro' if falhas else ''})\n"
          f"Deram lucro: {lucram} de {len(res)} ({lucram / len(res) * 100:.0f}%)\n\n")
    for nm, lista in grupos:
        g = resumo_grupo(lista)
        if g:
            t1 += (f"• {nm}: {g['lucro']} de {g['moedas']} com lucro | {_br(g['R'])}R no total | "
                   f"{_br(g['Rop'], 2)}R por operação\n")
    ordem = sorted(por_par.items(), key=lambda kv: kv[1]["R"], reverse=True)
    t1 += "\n🏅 10 melhores: " + ", ".join(f"{nome(p)} {_br(x['R'], 0)}R" for p, x in ordem[:10])
    t1 += "\n💀 10 piores: " + ", ".join(f"{nome(p)} {_br(x['R'], 0)}R" for p, x in ordem[-10:])
    t2 = "💼 CARTEIRAS (o robô operando várias moedas juntas)\n"
    for nm, mp, x, _ in carteiras:
        t2 += (f"\n• {nm}, máx. {mp} abertas:\n   {x['n']} op | acerto {x['acerto']:.0f}% | {_br(x['R'])}R | "
               f"metades {_br(x['R1'])} / {_br(x['R2'])} | queda máx {_br(x['queda']).lstrip('+')}R | "
               f"pior seq {x['seq']}\n")
    of = next(x for nm, mp, x, _ in carteiras if nm == "12 oficiais" and mp == 3)
    td = next(x for nm, mp, x, _ in carteiras if nm.startswith("Todas") and mp == 3)
    t5 = next(x for nm, mp, x, _ in carteiras if nm == "Top 50 em volume" and mp == 3)
    melhor = max([("as 12 oficiais", of), ("o top 50", t5), ("todas", td)],
                 key=lambda kv: (kv[1]["R"] > 0 and kv[1]["R1"] > 0 and kv[1]["R2"] > 0,
                                 kv[1]["R"] / max(kv[1]["queda"], 1)))
    t3 = (f"🧭 CONCLUSÃO\nCom máx. 3 abertas, o melhor equilíbrio (lucro ÷ maior queda) foi com {melhor[0]}.\n"
          f"12 oficiais: {_br(of['R'])}R (queda {_br(of['queda']).lstrip('+')}R) | "
          f"top 50: {_br(t5['R'])}R (queda {_br(t5['queda']).lstrip('+')}R) | "
          f"todas: {_br(td['R'])}R (queda {_br(td['queda']).lstrip('+')}R)\n\n"
          "Cuidados:\n• Moedas que a Binance tirou da lista (muitas caíram até quase zero) não aparecem: "
          "o resultado de 'todas' fica melhor do que seria na vida real.\n"
          "• Moeda pequena tem mais rompimento falso e pode ser difícil de vender.\n"
          "• 1R = o que arrisca por operação (com 0,5% de risco, US$ 5 numa banca de US$ 1.000).\n"
          "• Tudo salvo em backtest_todas.csv.")
    for m in (t1, t2, t3):
        enviar_em_partes("", m.split("\n"))


# ============================================================
# Ligar
# ============================================================

def loop():
    print("Copiloto ligado no notebook. Para desligar: Ctrl + C")
    while True:
        agora = time.time()
        proximo = (int(agora // 900) + 1) * 900 + 15  # 15 s depois do fechamento
        time.sleep(max(1, proximo - agora))
        try:
            rodar_uma_vez()
        except Exception as e:
            print("Erro:", e)


if __name__ == "__main__":
    modo = os.environ.get("MODO", "").strip().lower()
    manual = os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
    if "--loop" in sys.argv:
        loop()
    elif "--filtros" in sys.argv or (manual and modo == "filtros"):
        rodar_backtest_filtros()
    elif "--todas" in sys.argv or (manual and modo == "backtest"):
        # v7: rompimento de topo em todas as moedas USDT da Binance
        rodar_backtest_todas()
    elif "--venda" in sys.argv:
        # v6: espelho pra venda (rompimento de fundo) + carteira compra e venda
        rodar_backtest_venda()
    elif "--ajuste" in sys.argv:
        # v5: ajuste do rompimento em 12 moedas + carteira
        rodar_backtest_ajuste()
    elif "--estrategias" in sys.argv:
        # v4: compara estrategias diferentes (recuo, rompimento, saida movel, diario)
        rodar_backtest_estrategias()
    elif "--auto" in sys.argv:
        # Etapa 1 da automacao: so BTC, 1 ano, com as travas do robo
        rodar_backtest_automacao()
    elif "--backtest" in sys.argv:
        rodar_backtest()
        # depois do backtest normal, ja roda o de filtros
        try:
            rodar_backtest_filtros()
        except Exception as e:
            print("Erro no backtest de filtros:", e)
            enviar_telegram(f"⚠️ O backtest de filtros deu erro: {e}")
    else:
        rodar_uma_vez(teste=("--teste" in sys.argv) or manual)
