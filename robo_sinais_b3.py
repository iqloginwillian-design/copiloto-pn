"""
ROBO DE SINAIS B3 - Rompimento de topo no diario (operacao MANUAL)
So AVISA no Telegram quando uma acao rompe o topo. Quem compra e voce, na sua corretora.
NAO opera nada sozinho, NAO precisa de login de corretora.

Estrategia (a mesma do backtest que rodou em 13/12/2026):
- Filtro: grafico SEMANAL em alta (fechamento acima da MME 30 semanas, e ela subindo).
- Sinal: a vela DIARIA fecha acima do topo dos ultimos 30 dias.
  -> Avisa pra comprar na ABERTURA do dia seguinte.
- Stop sugerido: 2 ATR abaixo. Alvo nao tem: a saida e movel (fundo de 20 dias).

Ele roda uma vez por dia, depois do fechamento do pregao (coloque no GitHub Actions
num horario tipo 18:30 de Brasilia, ou rode na mao no notebook apos o fechamento).

Precisa de TELEGRAM_TOKEN e TELEGRAM_CHAT_ID (as mesmas chaves do outro robo).
Instalar: pip install yfinance pandas requests
"""
import os
from datetime import datetime, timezone, timedelta

import pandas as pd
import requests

ACOES = ["BOVA11", "PETR4", "VALE3", "ITUB4", "BBDC4", "ABEV3", "B3SA3", "WEGE3",
         "RENT3", "BBAS3", "ITSA4", "SUZB3", "GGBR4", "PRIO3", "RADL3", "EQTL3",
         "JBSS3", "LREN3", "RAIL3", "VIVT3", "CSAN3", "ELET3", "HAPV3", "TOTS3",
         "EMBR3", "CMIG4", "BRFS3", "UGPA3", "CPLE6", "SBSP3"]
TOPO = 30          # topo dos ultimos N dias
STOP_ATR = 2.0
BRT = timezone(timedelta(hours=-3))


def telegram(msg):
    print(msg.replace("\n", " | "))
    token = os.environ.get("TELEGRAM_TOKEN", "").strip()
    chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token:
        return
    try:
        requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                      data={"chat_id": chat, "text": msg}, timeout=15)
    except Exception as e:
        print("Erro Telegram:", e)


def dados(ticker):
    import yfinance as yf
    d = yf.download(ticker + ".SA", period="1y", progress=False, auto_adjust=True)
    if d is None or len(d) < 60:
        return None
    if isinstance(d.columns, pd.MultiIndex):
        d.columns = d.columns.get_level_values(0)
    d = d[["Open", "High", "Low", "Close"]].dropna()
    d.columns = ["o", "h", "l", "c"]
    return d


def analisar(d):
    pc = d["c"].shift(1)
    tr = pd.concat([d["h"] - d["l"], (d["h"] - pc).abs(), (d["l"] - pc).abs()], axis=1).max(axis=1)
    atr = tr.rolling(14).mean()
    sem = d["c"].resample("W-FRI").last().dropna()
    ema = sem.ewm(span=30, adjust=False).mean()
    tend_alta = bool(sem.iloc[-1] > ema.iloc[-1] and ema.iloc[-1] > ema.iloc[-2])
    topo = d["c"].iloc[-TOPO - 1:-1].max()   # topo dos N dias anteriores (sem o de hoje)
    fechou = d["c"].iloc[-1]
    rompeu = fechou > topo
    return tend_alta, rompeu, float(fechou), float(atr.iloc[-1]), float(topo)


def main():
    hoje = datetime.now(BRT).strftime("%d/%m/%Y")
    sinais = []
    erros = 0
    for a in ACOES:
        try:
            d = dados(a)
            if d is None:
                erros += 1
                continue
            tend, rompeu, c, atr, topo = analisar(d)
            if tend and rompeu and atr > 0:
                stop = c - STOP_ATR * atr
                sinais.append((a, c, stop, (c - stop) / c * 100))
        except Exception as e:
            print(f"{a}: erro {e}")
            erros += 1

    if sinais:
        linhas = []
        for a, c, stop, sp in sinais:
            linhas.append(f"📈 {a}\n  Rompeu o topo de {TOPO} dias. Fechou {c:.2f}\n"
                          f"  Comprar na ABERTURA de amanha\n"
                          f"  Stop sugerido: {stop:.2f} (~{sp:.1f}%)")
        telegram(f"🔔 SINAIS B3 — {hoje}\n(semanal em alta + rompeu topo diário)\n\n"
                 + "\n\n".join(linhas) +
                 "\n\nSaida e movel: vende quando fechar abaixo do fundo de 20 dias.\n"
                 "Operacao MANUAL, na sua corretora. Isso e estudo, nao recomendacao.")
    else:
        telegram(f"B3 {hoje}: nenhuma acao rompeu o topo com o semanal em alta. "
                 f"Sem entrada hoje (o filtro protege). {erros} acoes sem dados.")


if __name__ == "__main__":
    main()
