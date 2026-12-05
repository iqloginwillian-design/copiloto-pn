# Copiloto Pullback Noturno (BTC) - robo de avisos no Telegram
# Le os candles da Binance (gratis), confere os filtros da estrategia
# e manda mensagem no Telegram. NAO compra nem vende nada sozinho.
#
# Como rodar:
#   No GitHub: roda sozinho a cada 15 minutos (arquivo .github/workflows/copiloto.yml)
#   No notebook: python copiloto.py --loop   (fica ligado ate fechar a janela)
#   Teste:       python copiloto.py --teste  (manda o painel atual no Telegram)

import csv
from concurrent.futures import ThreadPoolExecutor
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

# ----------------- CONFIGURACAO -----------------
# "TODOS" = todos os pares em USDT da Binance (tira stablecoins e tokens alavancados).
# Para voltar so para a sua lista, troque por:
# PARES = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT"]
PARES = "TODOS"
# Filtro de volume: so as moedas mais negociadas nas ultimas 24 horas.
# Moeda com muito volume da menos sinal falso. 0 = sem filtro (todas).
TOP_VOLUME = 0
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
# moedas que nao fazem sentido (estaveis, atreladas ao dolar/euro, ouro)
FORA = {"USDC", "FDUSD", "TUSD", "BUSD", "DAI", "USDP", "PAX", "EUR", "AEUR",
        "USDE", "USD1", "RLUSD", "XUSD", "BFUSD", "EURI", "PAXG", "GBP", "TRY", "BRL"}
# -------------------------------------------------

BRASILIA = timezone(timedelta(hours=-3))
PASTA = os.path.dirname(os.path.abspath(__file__))
ARQ_ESTADO = os.path.join(PASTA, "estado.json")
ARQ_DIARIO = os.path.join(PASTA, "diario.csv")

# Varios enderecos da Binance: se um bloquear, tenta o proximo.
ENDERECOS = [
    "https://data-api.binance.vision",
    "https://api.binance.com",
    "https://api1.binance.com",
    "https://api.binance.us",
]


def baixar_candles(par, intervalo, quantidade=300):
    erros = []
    for base in ENDERECOS:
        url = f"{base}/api/v3/klines?symbol={urllib.parse.quote(par)}&interval={intervalo}&limit={quantidade}"
        try:
            with urllib.request.urlopen(url, timeout=15) as r:
                dados = json.loads(r.read().decode())
            agora_ms = time.time() * 1000
            # tira o candle que ainda esta aberto (Regra n 1: so candle fechado)
            fechados = [c for c in dados if c[6] < agora_ms]
            return [
                {
                    "abre": int(c[0]),
                    "o": float(c[1]),
                    "h": float(c[2]),
                    "l": float(c[3]),
                    "c": float(c[4]),
                    "v": float(c[5]),
                }
                for c in fechados
            ]
        except Exception as e:  # tenta o proximo endereco
            erros.append(f"{base}: {e}")
    raise RuntimeError("Nao consegui ler a Binance:\n" + "\n".join(erros))


def baixar_json(caminho):
    erros = []
    for base in ENDERECOS:
        try:
            with urllib.request.urlopen(base + caminho, timeout=30) as r:
                return json.loads(r.read().decode())
        except Exception as e:
            erros.append(f"{base}: {e}")
    raise RuntimeError("Nao consegui ler a Binance:\n" + "\n".join(erros))


def listar_pares():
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
    if TOP_VOLUME:
        volumes = {
            t["symbol"]: float(t.get("quoteVolume") or 0)
            for t in baixar_json("/api/v3/ticker/24hr?type=MINI")
        }
        pares.sort(key=lambda p: volumes.get(p, 0), reverse=True)
        pares = pares[:TOP_VOLUME]
    # BTC sempre entra, e primeiro: ele puxa o mercado
    if "BTCUSDT" in pares:
        pares.remove("BTCUSDT")
    return ["BTCUSDT"] + pares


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


def analisar(c1h, c15, lado="compra"):
    """lado = "compra" (tendencia de alta) ou "venda" (espelho, tendencia de baixa)."""
    fech1h = [c["c"] for c in c1h]
    amarela_1h = mme(fech1h, 50)
    fech15 = [c["c"] for c in c15]
    azul = mme(fech15, 20)
    amarela_15 = mme(fech15, 50)

    ult = c15[-1]
    preco = ult["c"]
    corpo = abs(ult["c"] - ult["o"])

    if lado == "compra":
        # 1: no 1h, preco acima da amarela (MME 50) e ela subindo
        f1 = fech1h[-1] > amarela_1h[-1] and amarela_1h[-1] > amarela_1h[-2]
        # 2: no 15 min, recuou ate a azul (MME 20)
        f2 = any(c15[-i]["l"] <= azul[-i] for i in range(1, CANDLES_RECUO + 1))
        # 3: candle verde fechado acima da azul
        f3 = ult["c"] > ult["o"] and ult["c"] > azul[-1]
        # pavio de cima nao pode ser maior que o corpo
        pavio_ok = (ult["h"] - max(ult["c"], ult["o"])) <= corpo
        minima = min(c["l"] for c in c15[-CANDLES_STOP:])
        stop = minima * (1 - FOLGA_STOP_PCT / 100)
        dist_pct = (preco - stop) / preco * 100
        alvo = preco + ALVO_X * (preco - stop)
    else:
        # ESPELHO
        # 1: no 1h, preco abaixo da amarela e ela caindo
        f1 = fech1h[-1] < amarela_1h[-1] and amarela_1h[-1] < amarela_1h[-2]
        # 2: no 15 min, repicou (subiu) ate a azul
        f2 = any(c15[-i]["h"] >= azul[-i] for i in range(1, CANDLES_RECUO + 1))
        # 3: candle vermelho fechado abaixo da azul
        f3 = ult["c"] < ult["o"] and ult["c"] < azul[-1]
        # pavio de baixo nao pode ser maior que o corpo (compradores reagindo)
        pavio_ok = (min(ult["c"], ult["o"]) - ult["l"]) <= corpo
        maxima = max(c["h"] for c in c15[-CANDLES_STOP:])
        stop = maxima * (1 + FOLGA_STOP_PCT / 100)
        dist_pct = (stop - preco) / preco * 100
        alvo = preco - ALVO_X * (stop - preco)

    return {
        "lado": lado,
        "candle": ult["abre"],
        "preco": preco,
        "azul": azul[-1],
        "amarela_15": amarela_15[-1],
        "amarela_1h": amarela_1h[-1],
        "f1": f1,
        "f2": f2,
        "f3": f3,
        "pavio_ok": pavio_ok,
        "stop": stop,
        "alvo": alvo,
        "dist_pct": dist_pct,
        "stop_ok": 0 < dist_pct <= STOP_MAX_PCT,
    }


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
        f"Stop até {STOP_MAX_PCT:g}%: {a['dist_pct']:.2f}% {'✅' if a['stop_ok'] else '❌'}\n"
        + (f"Janela 20h–22h30: {sn(janela)}" if USAR_JANELA else "Janela: desligada (qualquer hora)")
    )


CHAT_DESCOBERTO = None


def _chamar_telegram(token, metodo, dados=None):
    url = f"https://api.telegram.org/bot{token}/{metodo}"
    corpo = urllib.parse.urlencode(dados).encode() if dados else None
    try:
        with urllib.request.urlopen(url, data=corpo, timeout=15) as r:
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


def enviar_telegram(texto):
    global CHAT_DESCOBERTO
    token = os.environ.get("TELEGRAM_TOKEN", "").strip()
    chat = CHAT_DESCOBERTO or os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token:
        print("Sem TELEGRAM_TOKEN. Mensagem seria:\n" + texto)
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
        r = _chamar_telegram(token, "sendMessage", {"chat_id": chat, "text": texto})
    if r.get("ok"):
        return
    codigo = r.get("error_code")
    if codigo in (400, 403):
        # Id errado ou de outro robo: o robo tenta descobrir o seu Id sozinho
        certo = descobrir_chat(token)
        if certo and certo != chat:
            print(f"*** ATENCAO: o seu Id certo e {certo}. Troque o TELEGRAM_CHAT_ID no cofre por esse numero. ***")
            CHAT_DESCOBERTO = certo
            r = _chamar_telegram(token, "sendMessage", {
                "chat_id": certo,
                "text": texto + f"\n\n(Aviso: o seu Id certo é {certo}. Troque o TELEGRAM_CHAT_ID no cofre do GitHub.)",
            })
            if r.get("ok"):
                return
    dicas = {
        401: "a senha do robo (TELEGRAM_TOKEN) esta errada.",
        404: "a senha do robo (TELEGRAM_TOKEN) esta errada ou incompleta.",
        400: "o Id (TELEGRAM_CHAT_ID) esta errado. Mande um 'oi' pro seu robo no Telegram e rode de novo.",
        403: "o Id (TELEGRAM_CHAT_ID) nao e o seu, ou voce nao deu Start no robo. Mande um 'oi' pro seu robo no Telegram e rode de novo.",
    }
    raise RuntimeError(f"Telegram recusou ({codigo}): {dicas.get(codigo, '')} Resposta: {r.get('description')}")


def ler_estado():
    try:
        with open(ARQ_ESTADO) as f:
            return json.load(f)
    except Exception:
        return {}


def salvar_estado(estado):
    with open(ARQ_ESTADO, "w") as f:
        json.dump(estado, f)


def anotar_diario(par, a, hora, tipo):
    novo = not os.path.exists(ARQ_DIARIO)
    with open(ARQ_DIARIO, "a", newline="") as f:
        w = csv.writer(f)
        if novo:
            w.writerow(["data_hora_brasilia", "par", "tipo", "preco", "stop", "alvo", "stop_pct", "resultado"])
        w.writerow([
            hora.strftime("%d/%m/%Y %H:%M"), par, tipo,
            *[(f"{v:.4f}" if v < 10 else f"{v:.2f}") for v in (a["preco"], a["stop"], a["alvo"])],
            f"{a['dist_pct']:.2f}", "",  # resultado: preencher depois (ganhou/perdeu)
        ])


def nome(par):
    return par.replace("USDT", "")


def preco_fmt(v):
    return f"{v:,.4f}" if v < 10 else f"{v:,.2f}"


def analisar_par(par):
    """Le um par e devolve o resultado (ou None se nao tiver historico suficiente)."""
    c1h = baixar_candles(par, "1h")
    c15 = baixar_candles(par, "15m")
    if len(c1h) < 60 or len(c15) < 60:
        return None  # moeda nova demais, sem historico
    def completar(a):
        a["par"] = par
        a["hora"] = datetime.fromtimestamp(a["candle"] / 1000, BRASILIA) + timedelta(minutes=15)
        a["janela"] = na_janela(a["hora"])
        a["sinal"] = a["f1"] and a["f2"] and a["f3"] and a["pavio_ok"] and a["stop_ok"]
        return a

    a = completar(analisar(c1h, c15, "compra"))
    a["venda"] = completar(analisar(c1h, c15, "venda")) if OLHAR_VENDA else None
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


def linha_estudo(a):
    return (
        f"• {nome(a['par'])}: entrada {preco_fmt(a['preco'])} | "
        f"stop {preco_fmt(a['stop'])} ({a['dist_pct']:.2f}%) | alvo {preco_fmt(a['alvo'])}"
    )


def enviar_em_partes(cabecalho, linhas, rodape=""):
    """Telegram aceita ate 4096 letras por mensagem: divide se precisar."""
    bloco = cabecalho
    for linha in linhas:
        if len(bloco) + len(linha) + len(rodape) > 3800:
            enviar_telegram(bloco)
            bloco = cabecalho + "(continuação)\n"
        bloco += linha + "\n"
    enviar_telegram(bloco + rodape)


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
        return

    estado = ler_estado()
    avisados = estado.get("ultimo_aviso")
    if not isinstance(avisados, dict):
        avisados = {}
    estado["ultimo_aviso"] = avisados

    estudo = []
    for a in resultados:
        if not a["sinal"] or avisados.get(a["par"]) == a["candle"]:
            continue
        avisados[a["par"]] = a["candle"]
        if a["par"] in PARES_OPERAVEIS and a["janela"]:
            enviar_telegram(
                f"🟢 SINAL DE ENTRADA – {nome(a['par'])} – Copiloto PN\n"
                f"Par: {a['par']} (Binance)\nCandle fechado às {a['hora']:%H:%M} (Brasília)\n\n"
                f"Entrada: {preco_fmt(a['preco'])}\n"
                f"Stop: {preco_fmt(a['stop'])} ({a['dist_pct']:.2f}%)\n"
                f"Alvo: {preco_fmt(a['alvo'])}\n\n"
                f"{painel(a, a['janela'])}\n\n"
                "Confira no gráfico antes de qualquer coisa.\n"
                "Fase 1: só no simulado. Stop e alvo juntos. Risco de 1%.\n"
                "Máx. 3 operações por noite; 2 perdas seguidas = encerra."
            )
            anotar_diario(a["par"], a, a["hora"], "entrada")
        elif AVISAR_FORA_DA_JANELA or a["par"] not in PARES_OPERAVEIS:
            estudo.append(a)
            anotar_diario(a["par"], a, a["hora"], "estudo")

    vendas = []
    for a in resultados:
        v = a.get("venda")
        if not v or not v["sinal"] or avisados.get(a["par"] + ":venda") == v["candle"]:
            continue
        avisados[a["par"] + ":venda"] = v["candle"]
        vendas.append(v)
        anotar_diario(v["par"], v, v["hora"], "estudo-venda")

    if estudo:
        hora = estudo[0]["hora"]
        enviar_em_partes(
            f"📚 Sinais para ESTUDO – NÃO operar\nCandle das {hora:%H:%M} (Brasília) – {len(estudo)} par(es)\n\n",
            [linha_estudo(a) for a in estudo],
            "\nFase 1 = só BTC, na janela das 20h às 22h30.\n"
            "Moeda pequena dá muito sinal falso: olhe o BTC primeiro.",
        )

    if vendas:
        hora = vendas[0]["hora"]
        enviar_em_partes(
            f"📉 Sinais de VENDA (espelho) – só ESTUDO, NÃO operar\nCandle das {hora:%H:%M} (Brasília) – {len(vendas)} par(es)\n\n",
            [linha_estudo(v) for v in vendas],
            "\nNa venda o stop fica ACIMA e o alvo ABAIXO da entrada.\n"
            "Em spot não dá pra vender a descoberto: isso aqui é só pra aprender.",
        )

    salvar_estado(estado)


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
    if "--loop" in sys.argv:
        loop()
    else:
        manual = os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
        rodar_uma_vez(teste=("--teste" in sys.argv) or manual)
