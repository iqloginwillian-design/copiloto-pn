# Robo Testnet - Copiloto PN
# Compra e vende SOZINHO na Binance Spot TESTNET (dinheiro de mentira).
#
# Estrategia oficial (aprovada no backtest em 09/12/2026): ROMPIMENTO DE TOPO
#   Filtro:  so opera quando o DIARIO esta em alta (fechou acima da MME 50 e ela subindo)
#   Entrada: vela VERDE de 4 horas FECHA acima da maxima das ultimas 20 velas
#   Stop:    2 ATR abaixo da entrada (ordem de stop colocada na Binance na hora)
#   Saida:   quando uma vela de 4h FECHAR abaixo do fundo das ultimas 20 velas
#   12 moedas, no maximo 3 abertas, risco de 0,5% da banca por operacao.
#   Spot, so compra, sem alavancagem.
#
# Como rodar:
#   No GitHub: sozinho a cada 4 horas (arquivo .github/workflows/robo_testnet.yml)
#              Botao "Run workflow": modo "verificar" (confere a chave e mostra o painel, NAO compra)
#                                    ou "operar" (faz uma rodada de verdade na Testnet)
#   No computador: python robo_testnet.py --verificar   |   python robo_testnet.py
#
# Segredos no cofre do GitHub: BINANCE_KEY, BINANCE_SECRET, TELEGRAM_TOKEN, TELEGRAM_CHAT_ID

import csv
import hashlib
import hmac
import json
import math
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

# ----------------- CONFIGURACAO -----------------
PARES = ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT", "XRPUSDT", "ADAUSDT",
         "DOGEUSDT", "LINKUSDT", "AVAXUSDT", "LTCUSDT", "DOTUSDT", "TRXUSDT"]
N_TOPO = 20                # rompe a maxima das ultimas 20 velas de 4h
N_SAIDA = 20               # sai quando fechar abaixo do fundo das ultimas 20 velas
K_ATR = 2.0                # stop = 2 x ATR abaixo da entrada
N_ATR = 14
MME_DIARIO = 50
MAX_POSICOES = 3           # no maximo 3 operacoes abertas ao mesmo tempo
RISCO_PCT = 0.5            # risco por operacao (% da banca)
BANCA_INICIAL = 1000.0     # banca de TREINO (US$). O risco e calculado sobre ela + lucro/prejuizo.
STOP_MAX_PCT = 8.0         # stop maior que isso = nao entra
VALIDADE_MIN = 90          # so entra se a vela do sinal fechou ha menos de 90 minutos
MAX_POSICAO_PCT = 30.0     # nenhuma posicao maior que 30% da banca (trava extra)
# Enderecos
TESTNET = "https://testnet.binance.vision"           # onde as ORDENS vao (dinheiro de mentira)
DADOS = ["https://data-api.binance.vision", "https://api.binance.com"]  # graficos REAIS pros sinais
# -------------------------------------------------

BRASILIA = timezone(timedelta(hours=-3))
PASTA = os.path.dirname(os.path.abspath(__file__))
ARQ_ESTADO = os.path.join(PASTA, "robo_estado.json")
ARQ_DIARIO = os.path.join(PASTA, "robo_diario.csv")
MS_4H = 4 * 3600 * 1000


# ============================================================
# Telegram
# ============================================================

def telegram(texto):
    token = os.environ.get("TELEGRAM_TOKEN", "").strip()
    chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    print("TELEGRAM:", texto)
    if not token or not chat:
        return
    dados = urllib.parse.urlencode({"chat_id": chat, "text": texto[:4000]}).encode()
    try:
        urllib.request.urlopen(f"https://api.telegram.org/bot{token}/sendMessage", dados, timeout=30).read()
    except Exception as e:
        print("Erro ao mandar pro Telegram:", e)


# ============================================================
# Binance: dados publicos (graficos reais) e conta (Testnet)
# ============================================================

def _get_json(url):
    with urllib.request.urlopen(url, timeout=30) as r:
        return json.loads(r.read().decode())


def publico(caminho):
    erros = []
    for base in DADOS:
        try:
            return _get_json(base + caminho)
        except Exception as e:
            erros.append(f"{base}: {e}")
    raise RuntimeError("Nao consegui ler os graficos da Binance:\n" + "\n".join(erros))


def candles(par, intervalo, qtd):
    """So candles FECHADOS."""
    q = f"/api/v3/klines?symbol={par}&interval={intervalo}&limit={qtd}"
    agora = time.time() * 1000
    return [{"abre": int(c[0]), "o": float(c[1]), "h": float(c[2]), "l": float(c[3]),
             "c": float(c[4]), "fecha": int(c[6])} for c in publico(q) if c[6] < agora]


class ErroBinance(Exception):
    pass


def assinado(metodo, caminho, params):
    chave = os.environ.get("BINANCE_KEY", "").strip()
    segredo = os.environ.get("BINANCE_SECRET", "").strip()
    if not chave or not segredo:
        raise ErroBinance("Faltam os segredos BINANCE_KEY e/ou BINANCE_SECRET no cofre do GitHub.")
    params = dict(params, timestamp=int(time.time() * 1000), recvWindow=10000)
    q = urllib.parse.urlencode(params)
    assinatura = hmac.new(segredo.encode(), q.encode(), hashlib.sha256).hexdigest()
    url = f"{TESTNET}{caminho}?{q}&signature={assinatura}"
    req = urllib.request.Request(url, method=metodo, headers={"X-MBX-APIKEY": chave})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        corpo = e.read().decode(errors="ignore")
        raise ErroBinance(f"Binance Testnet recusou ({e.code}): {corpo}")


def info_pares():
    """Regras de cada moeda na Testnet: casas da quantidade e do preco, valor minimo, tipos de ordem."""
    info = _get_json(TESTNET + "/api/v3/exchangeInfo?symbols=" + urllib.parse.quote(json.dumps(PARES, separators=(",", ":"))))
    regras = {}
    for s in info["symbols"]:
        f = {x["filterType"]: x for x in s["filters"]}
        regras[s["symbol"]] = {
            "base": s["baseAsset"],
            "passo": float(f["LOT_SIZE"]["stepSize"]),
            "min_qtd": float(f["LOT_SIZE"]["minQty"]),
            "tick": float(f["PRICE_FILTER"]["tickSize"]),
            "min_valor": float((f.get("NOTIONAL") or f.get("MIN_NOTIONAL") or {}).get("minNotional", 0)),
            "tipos": s.get("orderTypes", []),
            "ativa": s.get("status") == "TRADING",
        }
    return regras


def preco_testnet(par):
    return float(_get_json(f"{TESTNET}/api/v3/ticker/price?symbol={par}")["price"])


def _casas(passo):
    return max(0, -int(math.floor(math.log10(passo)))) if passo < 1 else 0


def arred_baixo(x, passo):
    v = math.floor(x / passo + 1e-9) * passo
    return float(f"{v:.{_casas(passo)}f}")


def fmt(x, passo):
    return f"{arred_baixo(x, passo):.{_casas(passo)}f}"


def saldo_livre(conta, ativo):
    for b in conta.get("balances", []):
        if b["asset"] == ativo:
            return float(b["free"])
    return 0.0


# ============================================================
# Estrategia
# ============================================================

def mme(valores, periodo):
    k = 2 / (periodo + 1)
    out = [None] * len(valores)
    if len(valores) < periodo:
        return out
    atual = sum(valores[:periodo]) / periodo
    out[periodo - 1] = atual
    for i in range(periodo, len(valores)):
        atual = valores[i] * k + atual * (1 - k)
        out[i] = atual
    return out


def atr(c, n=N_ATR):
    tr = [None] + [max(c[i]["h"] - c[i]["l"], abs(c[i]["h"] - c[i - 1]["c"]), abs(c[i]["l"] - c[i - 1]["c"]))
                   for i in range(1, len(c))]
    out = [None] * len(c)
    for i in range(n, len(c)):
        out[i] = sum(tr[i - n + 1:i + 1]) / n
    return out


def diario_em_alta(c1d, ate_ms):
    """Diario em alta no momento ate_ms: ultimo diario FECHADO acima da MME 50 e ela subindo."""
    fechados = [x for x in c1d if x["fecha"] < ate_ms]
    if len(fechados) < MME_DIARIO + 2:
        return False
    m = mme([x["c"] for x in fechados], MME_DIARIO)
    return fechados[-1]["c"] > m[-1] and m[-1] > m[-2]


def analisar(par):
    """Le os graficos reais e devolve o retrato da moeda na ultima vela de 4h fechada."""
    c4 = candles(par, "4h", 120)
    c1d = candles(par, "1d", 120)
    if len(c4) < max(N_TOPO, N_SAIDA, N_ATR) + 2:
        raise RuntimeError(f"{par}: poucos candles")
    ult = c4[-1]
    at = atr(c4)[-1]
    topo = max(x["h"] for x in c4[-1 - N_TOPO:-1])
    fundo = min(x["l"] for x in c4[-1 - N_SAIDA:-1])
    alta = diario_em_alta(c1d, ult["fecha"])
    verde = ult["c"] > ult["o"]
    rompeu = ult["c"] > topo
    stop = ult["c"] - K_ATR * at
    stop_pct = (ult["c"] - stop) / ult["c"] * 100
    return {"par": par, "vela": ult["abre"], "fecha": ult["fecha"], "preco": ult["c"], "atr": at,
            "topo": topo, "fundo": fundo, "diario_alta": alta, "verde": verde, "rompeu": rompeu,
            "stop": stop, "stop_pct": stop_pct,
            "sinal": alta and verde and rompeu and 0 < stop_pct <= STOP_MAX_PCT,
            "sair": ult["c"] < fundo}


def hora(ms):
    return datetime.fromtimestamp(ms / 1000, BRASILIA).strftime("%d/%m %H:%M")


def nome(par):
    return par.replace("USDT", "")


# ============================================================
# Estado e diario
# ============================================================

def ler_estado():
    try:
        with open(ARQ_ESTADO) as f:
            e = json.load(f)
    except Exception:
        e = {}
    e.setdefault("banca", BANCA_INICIAL)
    e.setdefault("posicoes", {})
    e.setdefault("ultimo_sinal", {})
    e.setdefault("travado", "")
    return e


def salvar_estado(e):
    with open(ARQ_ESTADO, "w") as f:
        json.dump(e, f, indent=2, ensure_ascii=False)


def anotar(linha):
    novo = not os.path.exists(ARQ_DIARIO)
    with open(ARQ_DIARIO, "a", newline="") as f:
        w = csv.writer(f)
        if novo:
            w.writerow(["quando", "moeda", "acao", "quantidade", "preco", "stop", "resultado_usd",
                        "resultado_R", "banca", "motivo"])
        w.writerow(linha)


def agora_txt():
    return datetime.now(BRASILIA).strftime("%Y-%m-%d %H:%M")


# ============================================================
# Ordens
# ============================================================

def colocar_stop(par, qtd, stop, regras):
    r = regras[par]
    q = fmt(qtd, r["passo"])
    p = fmt(stop, r["tick"])
    if "STOP_LOSS" in r["tipos"]:
        return assinado("POST", "/api/v3/order", {"symbol": par, "side": "SELL", "type": "STOP_LOSS",
                                                  "quantity": q, "stopPrice": p})
    # sem stop a mercado: stop com limite 1% abaixo (pra garantir a venda numa queda rapida)
    lim = fmt(stop * 0.99, r["tick"])
    return assinado("POST", "/api/v3/order", {"symbol": par, "side": "SELL", "type": "STOP_LOSS_LIMIT",
                                              "timeInForce": "GTC", "quantity": q, "stopPrice": p, "price": lim})


def preco_medio(ordem):
    exe = float(ordem.get("executedQty") or 0)
    quote = float(ordem.get("cummulativeQuoteQty") or 0)
    return quote / exe if exe else 0.0


def fechar_posicao(e, par, preco_saida, motivo, regras):
    p = e["posicoes"].pop(par)
    resultado = (preco_saida - p["entrada"]) * p["qtd"]
    risco = (p["entrada"] - p["stop"]) * p["qtd"]
    r = resultado / risco if risco > 0 else 0
    e["banca"] = round(e["banca"] + resultado, 2)
    anotar([agora_txt(), nome(par), "VENDA", p["qtd"], f"{preco_saida:.8g}", f"{p['stop']:.8g}",
            f"{resultado:.2f}", f"{r:.2f}", f"{e['banca']:.2f}", motivo])
    emoji = "✅" if resultado > 0 else "❌"
    telegram(f"{emoji} SAÍ de {nome(par)} ({motivo})\n"
             f"Entrada {p['entrada']:.8g} → saída {preco_saida:.8g}\n"
             f"Resultado: {resultado:+.2f} US$ ({r:+.1f}R)\n"
             f"Banca de treino: US$ {e['banca']:.2f}")


def cuidar_posicoes(e, regras, retratos, avisos):
    """1) o stop ja foi executado na Binance?  2) a saida movel mandou sair?"""
    for par in list(e["posicoes"]):
        p = e["posicoes"][par]
        try:
            ordem = assinado("GET", "/api/v3/order", {"symbol": par, "orderId": p["stop_id"]})
        except ErroBinance as ex:
            avisos.append(f"⚠️ {nome(par)}: não consegui conferir o stop ({ex}).")
            continue
        status = ordem.get("status")
        if status == "FILLED":
            px = preco_medio(ordem) or p["stop"]
            fechar_posicao(e, par, px, "bateu no stop", regras)
            continue
        if status in ("CANCELED", "EXPIRED", "REJECTED"):
            # o stop sumiu: coloca de novo (nunca fica posicao sem protecao)
            try:
                novo = colocar_stop(par, p["qtd"], p["stop"], regras)
                p["stop_id"] = novo["orderId"]
                avisos.append(f"🛡️ {nome(par)}: o stop tinha sumido ({status}) e foi colocado de novo.")
            except ErroBinance as ex:
                avisos.append(f"🚨 {nome(par)}: SEM STOP! Não consegui recolocar: {ex}")
            continue
        a = retratos.get(par)
        if a and a["sair"] and a["vela"] > p.get("vela_entrada", 0):
            try:
                assinado("DELETE", "/api/v3/order", {"symbol": par, "orderId": p["stop_id"]})
            except ErroBinance as ex:
                # pode ter sido executado entre a conferencia e agora
                avisos.append(f"⚠️ {nome(par)}: não consegui cancelar o stop ({ex}). Confiro na próxima rodada.")
                continue
            try:
                venda = assinado("POST", "/api/v3/order", {"symbol": par, "side": "SELL", "type": "MARKET",
                                                           "quantity": fmt(p["qtd"], regras[par]["passo"])})
                px = preco_medio(venda) or a["preco"]
                fechar_posicao(e, par, px, f"saída móvel: fechou abaixo do fundo de {N_SAIDA} velas", regras)
            except ErroBinance as ex:
                # nao conseguiu vender: recoloca o stop pra nao ficar desprotegido
                try:
                    novo = colocar_stop(par, p["qtd"], p["stop"], regras)
                    p["stop_id"] = novo["orderId"]
                except ErroBinance:
                    pass
                avisos.append(f"🚨 {nome(par)}: a saída móvel mandou sair, mas a venda falhou: {ex}")


def entrar(e, a, regras, conta, avisos):
    par = a["par"]
    r = regras.get(par)
    if not r or not r["ativa"]:
        avisos.append(f"ℹ️ {nome(par)}: deu sinal, mas a moeda não está disponível na Testnet.")
        return
    preco_ref = preco_testnet(par)
    # o stop fica na mesma distancia (%) do grafico real, aplicada ao preco da Testnet
    stop = preco_ref * (1 - a["stop_pct"] / 100)
    risco_usd = e["banca"] * RISCO_PCT / 100
    valor = risco_usd / (a["stop_pct"] / 100)
    valor = min(valor, e["banca"] * MAX_POSICAO_PCT / 100)
    usdt = saldo_livre(conta, "USDT")
    if valor > usdt * 0.98:
        avisos.append(f"⚠️ {nome(par)}: sinal, mas falta USDT na Testnet (tem {usdt:.2f}).")
        return
    qtd = arred_baixo(valor / preco_ref, r["passo"])
    if qtd < r["min_qtd"] or qtd * preco_ref < r["min_valor"]:
        avisos.append(f"ℹ️ {nome(par)}: sinal, mas a ordem ficaria menor que o mínimo da Binance.")
        return
    compra = assinado("POST", "/api/v3/order", {"symbol": par, "side": "BUY", "type": "MARKET",
                                                "quantity": fmt(qtd, r["passo"]), "newOrderRespType": "FULL"})
    exe = float(compra.get("executedQty") or 0)
    if exe <= 0:
        avisos.append(f"⚠️ {nome(par)}: a compra não foi executada ({compra.get('status')}).")
        return
    entrada = preco_medio(compra)
    taxa_base = sum(float(f.get("commission", 0)) for f in compra.get("fills", [])
                    if f.get("commissionAsset") == r["base"])
    qtd_liq = arred_baixo(exe - taxa_base, r["passo"])
    stop = entrada * (1 - a["stop_pct"] / 100)
    try:
        ordem_stop = colocar_stop(par, qtd_liq, stop, regras)
    except ErroBinance as ex:
        # sem stop nao fica: vende na hora
        try:
            assinado("POST", "/api/v3/order", {"symbol": par, "side": "SELL", "type": "MARKET",
                                               "quantity": fmt(qtd_liq, r["passo"])})
        except ErroBinance:
            pass
        avisos.append(f"🚨 {nome(par)}: comprei mas o stop falhou ({ex}). Vendi de volta por segurança.")
        return
    e["posicoes"][par] = {"qtd": qtd_liq, "entrada": entrada, "stop": stop, "stop_id": ordem_stop["orderId"],
                          "vela_entrada": a["vela"], "quando": agora_txt()}
    anotar([agora_txt(), nome(par), "COMPRA", qtd_liq, f"{entrada:.8g}", f"{stop:.8g}", "", "",
            f"{e['banca']:.2f}", f"rompeu o topo de {N_TOPO} velas ({a['topo']:.8g})"])
    telegram(f"🟢 ENTREI em {nome(par)} (Testnet, dinheiro de mentira)\n"
             f"Vela de 4h fechada às {hora(a['fecha'] + 1)}: rompeu o topo de {N_TOPO} velas, diário em alta.\n"
             f"Compra: {qtd_liq:g} a {entrada:.8g} (≈ US$ {qtd_liq * entrada:.2f})\n"
             f"Stop: {stop:.8g} ({a['stop_pct']:.2f}%) | risco ≈ US$ {(entrada - stop) * qtd_liq:.2f}\n"
             f"Sem alvo: saio quando fechar abaixo do fundo de {N_SAIDA} velas.\n"
             f"Posições abertas: {len(e['posicoes'])} de {MAX_POSICOES}")


# ============================================================
# Rodadas
# ============================================================

def ler_retratos():
    retratos, falhas = {}, []
    for par in PARES:
        try:
            retratos[par] = analisar(par)
        except Exception as ex:
            falhas.append(f"{nome(par)}: {ex}")
    return retratos, falhas


def painel(e, retratos):
    linhas = []
    for par in PARES:
        a = retratos.get(par)
        if not a:
            linhas.append(f"• {nome(par)}: sem dados")
            continue
        if par in e["posicoes"]:
            p = e["posicoes"][par]
            linhas.append(f"• {nome(par)}: 📦 ABERTA desde {p['quando']} (entrada {p['entrada']:.8g}, stop {p['stop']:.8g})")
        else:
            falta = (a["topo"] - a["preco"]) / a["preco"] * 100
            linhas.append(f"• {nome(par)}: diário {'em alta ✅' if a['diario_alta'] else 'fraco ❌'} | "
                          f"topo de {N_TOPO} velas a {max(falta, 0):.1f}%"
                          + (" | 🚀 SINAL" if a["sinal"] else ""))
    return "\n".join(linhas)


def verificar():
    """Confere a chave e mostra o painel. NAO compra nem vende."""
    e = ler_estado()
    try:
        conta = assinado("GET", "/api/v3/account", {})
        usdt = saldo_livre(conta, "USDT")
        chave = f"✅ Chave da Testnet funcionando. USDT disponível na Testnet: {usdt:,.2f}"
    except ErroBinance as ex:
        chave = f"❌ Problema com a chave da Testnet: {ex}"
    retratos, falhas = ler_retratos()
    texto = (f"🔎 VERIFICAÇÃO do Robô Testnet (não compra nada)\n{chave}\n"
             f"Banca de treino: US$ {e['banca']:.2f} | risco por operação: {RISCO_PCT:g}% | "
             f"posições: {len(e['posicoes'])} de {MAX_POSICOES}\n\n{painel(e, retratos)}")
    if falhas:
        texto += "\n\n⚠️ Falhas ao ler: " + "; ".join(falhas)
    telegram(texto)


def operar():
    e = ler_estado()
    avisos = []
    if e.get("travado"):
        telegram(f"⛔ Robô Testnet TRAVADO: {e['travado']}\nApague o motivo no arquivo robo_estado.json "
                 "(campo \"travado\") depois de resolver.")
        return
    try:
        conta = assinado("GET", "/api/v3/account", {})
        regras = info_pares()
    except ErroBinance as ex:
        telegram(f"❌ Robô Testnet: não consegui entrar na conta.\n{ex}\n"
                 "Confira BINANCE_KEY e BINANCE_SECRET no cofre do GitHub.")
        return
    retratos, falhas = ler_retratos()

    # 1) cuidar das posicoes abertas (stop e saida movel)
    cuidar_posicoes(e, regras, retratos, avisos)

    # 2) procurar entradas novas
    agora_ms = time.time() * 1000
    for par in PARES:
        if len(e["posicoes"]) >= MAX_POSICOES:
            break
        a = retratos.get(par)
        if not a or not a["sinal"] or par in e["posicoes"]:
            continue
        if e["ultimo_sinal"].get(par) == a["vela"]:
            continue  # esse sinal ja foi usado
        if agora_ms - a["fecha"] > VALIDADE_MIN * 60 * 1000:
            avisos.append(f"⏰ {nome(par)}: sinal da vela de {hora(a['fecha'] + 1)} está vencido. Não entro.")
            e["ultimo_sinal"][par] = a["vela"]
            continue
        e["ultimo_sinal"][par] = a["vela"]
        try:
            conta = assinado("GET", "/api/v3/account", {})
            entrar(e, a, regras, conta, avisos)
        except ErroBinance as ex:
            avisos.append(f"🚨 {nome(par)}: erro ao comprar: {ex}")
        salvar_estado(e)

    salvar_estado(e)
    if falhas:
        avisos.append("⚠️ Não consegui ler: " + "; ".join(falhas))
    if avisos:
        telegram("🤖 Robô Testnet – avisos\n" + "\n".join(avisos))
    print(painel(e, retratos))


if __name__ == "__main__":
    modo = os.environ.get("MODO", "").strip().lower()
    if "--verificar" in sys.argv or modo == "verificar":
        verificar()
    else:
        operar()
