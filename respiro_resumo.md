# Backtest Respiro / Retracao com filtro de pullback (v1)

M15/1h EURUSD=X: 4044 velas, 14/10/26 a 11/12/26
M15/1h GBPUSD=X: 4045 velas, 14/10/26 a 11/12/26
M15/1h USDJPY=X: 4029 velas, 14/10/26 a 11/12/26
M15/1h AUDUSD=X: 4055 velas, 14/10/26 a 11/12/26
M15/1h EURJPY=X: 4043 velas, 14/10/26 a 11/12/26
M15/1h USDCAD=X: 4047 velas, 14/10/26 a 11/12/26
M15/1h USDCHF=X: 4036 velas, 14/10/26 a 11/12/26
M15/1h NZDUSD=X: 4055 velas, 14/10/26 a 11/12/26
H1/4h EURUSD=X: 12086 velas, 23/12/24 a 11/12/26
H1/4h GBPUSD=X: 12089 velas, 23/12/24 a 11/12/26
H1/4h USDJPY=X: 12020 velas, 23/12/24 a 11/12/26
H1/4h AUDUSD=X: 12154 velas, 23/12/24 a 11/12/26
H1/4h EURJPY=X: 12096 velas, 23/12/24 a 11/12/26
H1/4h USDCAD=X: 12154 velas, 23/12/24 a 11/12/26
H1/4h USDCHF=X: 12034 velas, 23/12/24 a 11/12/26
H1/4h NZDUSD=X: 12155 velas, 23/12/24 a 11/12/26

Payout 85% -> precisa acertar 54.1% pra empatar.

| escala | modo | variacao | entradas | acerto | 1a metade | 2a metade | pares + | lucro (un) |
|---|---|---|---|---|---|---|---|---|
| M15/1h | B retracao | entra apos 1 vela(s), pulo>=0.75ATR, respiro=sim, tend=nao | 1 | 100.0% | nan% | 100.0% | 1/8 | +0.8 |
| M15/1h | B retracao | entra apos 2 vela(s), pulo>=1.0ATR, respiro=sim, tend=nao | 74 | 64.8% | 64.7% | 64.9% | 5/8 | +14.1 |
| M15/1h | B retracao | entra apos 1 vela(s), pulo>=0.5ATR, respiro=sim, tend=nao | 30 | 62.1% | 64.3% | 60.0% | 5/8 | +4.3 |
| H1/4h | B retracao | entra apos 2 vela(s), pulo>=1.0ATR, respiro=sim, tend=sim | 91 | 61.8% | 58.1% | 65.2% | 5/8 | +12.8 |
| M15/1h | B retracao | entra apos 2 vela(s), pulo>=1.0ATR, respiro=nao, tend=nao | 436 | 59.5% | 60.4% | 58.7% | 7/8 | +43.0 |
| M15/1h | B retracao | entra apos 1 vela(s), pulo>=1.0ATR, respiro=nao, tend=nao | 153 | 58.3% | 56.0% | 60.5% | 4/8 | +11.8 |
| M15/1h | B retracao | entra apos 1 vela(s), pulo>=0.75ATR, respiro=nao, tend=nao | 409 | 58.0% | 57.1% | 58.9% | 5/8 | +29.2 |
| M15/1h | B retracao | entra apos 2 vela(s), pulo>=0.75ATR, respiro=sim, tend=sim | 84 | 57.8% | 59.5% | 56.1% | 4/8 | +5.8 |
| M15/1h | B retracao | entra apos 2 vela(s), pulo>=1.0ATR, respiro=nao, tend=sim | 221 | 56.9% | 60.6% | 53.3% | 5/8 | +11.6 |
| M15/1h | B retracao | entra apos 2 vela(s), pulo>=0.75ATR, respiro=nao, tend=sim | 416 | 56.6% | 60.9% | 52.2% | 7/8 | +19.2 |
| H1/4h | B retracao | entra apos 2 vela(s), pulo>=0.75ATR, respiro=sim, tend=sim | 215 | 56.4% | 60.6% | 52.3% | 5/8 | +9.2 |
| M15/1h | B retracao | entra apos 2 vela(s), pulo>=0.75ATR, respiro=sim, tend=nao | 184 | 55.9% | 58.4% | 53.4% | 4/8 | +6.2 |
| M15/1h | B retracao | entra apos 1 vela(s), pulo>=0.75ATR, respiro=nao, tend=sim | 189 | 55.6% | 53.2% | 58.1% | 4/8 | +5.4 |
| M15/1h | B retracao | entra apos 2 vela(s), pulo>=0.75ATR, respiro=nao, tend=nao | 883 | 55.6% | 55.7% | 55.6% | 7/8 | +24.9 |
| H1/4h | B retracao | entra apos 1 vela(s), pulo>=1.0ATR, respiro=nao, tend=sim | 183 | 55.2% | 47.3% | 63.0% | 2/8 | +3.9 |
| H1/4h | B retracao | entra apos 2 vela(s), pulo>=1.0ATR, respiro=sim, tend=nao | 218 | 55.1% | 57.9% | 52.3% | 5/8 | +4.2 |
| H1/4h | B retracao | entra apos 1 vela(s), pulo>=1.0ATR, respiro=nao, tend=nao | 400 | 54.8% | 53.5% | 56.1% | 5/8 | +5.3 |
| H1/4h | B retracao | entra apos 1 vela(s), pulo>=0.5ATR, respiro=sim, tend=nao | 102 | 54.5% | 47.1% | 62.0% | 3/8 | +0.8 |
| M15/1h | B retracao | entra apos 1 vela(s), pulo>=0.5ATR, respiro=nao, tend=nao | 1152 | 54.2% | 55.8% | 52.7% | 4/8 | +3.8 |
| H1/4h | B retracao | entra apos 1 vela(s), pulo>=0.75ATR, respiro=nao, tend=sim | 436 | 54.0% | 52.3% | 55.8% | 4/8 | -0.2 |
| H1/4h | B retracao | entra apos 2 vela(s), pulo>=0.5ATR, respiro=sim, tend=sim | 612 | 54.0% | 56.0% | 52.0% | 4/8 | -0.9 |
| M15/1h | B retracao | entra apos 2 vela(s), pulo>=0.5ATR, respiro=sim, tend=sim | 229 | 53.8% | 61.5% | 46.4% | 5/8 | -0.8 |
| H1/4h | B retracao | entra apos 2 vela(s), pulo>=0.5ATR, respiro=sim, tend=nao | 1446 | 53.6% | 54.3% | 53.0% | 4/8 | -10.9 |
| H1/4h | B retracao | entra apos 2 vela(s), pulo>=0.75ATR, respiro=sim, tend=nao | 509 | 53.5% | 57.0% | 50.0% | 3/8 | -5.5 |
| M15/1h | B retracao | entra apos 2 vela(s), pulo>=0.5ATR, respiro=nao, tend=sim | 903 | 53.3% | 57.0% | 49.7% | 4/8 | -12.2 |
| H1/4h | B retracao | entra apos 2 vela(s), pulo>=1.0ATR, respiro=nao, tend=sim | 563 | 53.1% | 54.2% | 52.0% | 3/8 | -9.8 |
| H1/4h | B retracao | entra apos 1 vela(s), pulo>=0.5ATR, respiro=nao, tend=nao | 2869 | 53.1% | 53.9% | 52.3% | 3/8 | -50.9 |
| H1/4h | B retracao | entra apos 1 vela(s), pulo>=0.5ATR, respiro=nao, tend=sim | 1264 | 53.0% | 53.1% | 52.8% | 2/8 | -25.3 |
| M15/1h | B retracao | entra apos 2 vela(s), pulo>=0.5ATR, respiro=nao, tend=nao | 1991 | 52.9% | 53.8% | 52.0% | 4/8 | -41.8 |
| M15/1h | A respiro | 3 velas a favor, esticado>=1.0ATR, exp=2 velas, reversao=rsi | 638 | 52.8% | 53.1% | 52.6% | 2/8 | -13.9 |
| M15/1h | B retracao | entra apos 2 vela(s), pulo>=1.0ATR, respiro=sim, tend=sim | 36 | 52.8% | 55.6% | 50.0% | 3/8 | -0.8 |
| M15/1h | A respiro | 3 velas a favor, esticado>=1.0ATR, exp=4 velas, reversao=nenhum | 1373 | 52.7% | 49.9% | 55.6% | 4/8 | -32.5 |
| M15/1h | A respiro | 3 velas a favor, esticado>=0.0ATR, exp=2 velas, reversao=rsi | 638 | 52.7% | 53.1% | 52.3% | 2/8 | -15.8 |
| H1/4h | A respiro | 3 velas a favor, esticado>=0.0ATR, exp=2 velas, reversao=rsi | 1993 | 52.7% | 55.2% | 50.1% | 2/8 | -51.0 |
| H1/4h | A respiro | 3 velas a favor, esticado>=1.0ATR, exp=2 velas, reversao=rsi | 1993 | 52.7% | 55.2% | 50.1% | 2/8 | -51.0 |
| H1/4h | B retracao | entra apos 1 vela(s), pulo>=0.75ATR, respiro=nao, tend=nao | 968 | 52.5% | 53.0% | 52.1% | 2/8 | -26.8 |
| M15/1h | B retracao | entra apos 1 vela(s), pulo>=0.5ATR, respiro=nao, tend=sim | 540 | 52.5% | 55.0% | 50.0% | 3/8 | -15.4 |
| H1/4h | A respiro | 2 velas a favor, esticado>=1.0ATR, exp=2 velas, reversao=rsi | 2935 | 52.4% | 53.4% | 51.4% | 4/8 | -88.0 |
| H1/4h | A respiro | 2 velas a favor, esticado>=0.0ATR, exp=2 velas, reversao=rsi | 2936 | 52.4% | 53.4% | 51.4% | 4/8 | -89.0 |
| H1/4h | A respiro | 2 velas a favor, esticado>=0.0ATR, exp=2 velas, reversao=pavio+rsi | 1331 | 52.2% | 55.5% | 48.9% | 3/8 | -44.9 |
| H1/4h | A respiro | 2 velas a favor, esticado>=1.0ATR, exp=2 velas, reversao=pavio+rsi | 1331 | 52.2% | 55.5% | 48.9% | 3/8 | -44.9 |
| H1/4h | A respiro | 2 velas a favor, esticado>=1.0ATR, exp=4 velas, reversao=nenhum | 6536 | 52.2% | 52.7% | 51.6% | 0/8 | -227.7 |
| H1/4h | B retracao | entra apos 2 vela(s), pulo>=0.5ATR, respiro=nao, tend=nao | 5475 | 52.0% | 51.6% | 52.4% | 1/8 | -201.9 |
| M15/1h | A respiro | 3 velas a favor, esticado>=1.0ATR, exp=2 velas, reversao=pavio+rsi | 282 | 52.0% | 52.9% | 51.1% | 3/8 | -10.4 |
| M15/1h | A respiro | 3 velas a favor, esticado>=0.0ATR, exp=2 velas, reversao=pavio+rsi | 282 | 52.0% | 52.9% | 51.1% | 3/8 | -10.4 |
| M15/1h | B retracao | entra apos 2 vela(s), pulo>=0.5ATR, respiro=sim, tend=nao | 522 | 52.0% | 57.4% | 46.6% | 2/8 | -19.1 |
| M15/1h | A respiro | 3 velas a favor, esticado>=0.0ATR, exp=2 velas, reversao=nenhum | 1982 | 52.0% | 49.8% | 54.1% | 3/8 | -74.2 |
| M15/1h | A respiro | 3 velas a favor, esticado>=0.0ATR, exp=4 velas, reversao=pavio+rsi | 266 | 51.9% | 59.5% | 44.2% | 3/8 | -10.2 |
| M15/1h | A respiro | 3 velas a favor, esticado>=1.0ATR, exp=4 velas, reversao=pavio+rsi | 266 | 51.9% | 59.5% | 44.2% | 3/8 | -10.2 |
| H1/4h | A respiro | 2 velas a favor, esticado>=0.0ATR, exp=2 velas, reversao=nenhum | 11739 | 51.8% | 52.3% | 51.2% | 1/8 | -487.2 |
| H1/4h | A respiro | 2 velas a favor, esticado>=1.0ATR, exp=2 velas, reversao=nenhum | 8088 | 51.8% | 52.0% | 51.5% | 0/8 | -339.8 |
| H1/4h | B retracao | entra apos 2 vela(s), pulo>=0.5ATR, respiro=nao, tend=sim | 2456 | 51.7% | 51.6% | 51.8% | 1/8 | -105.0 |
| H1/4h | A respiro | 2 velas a favor, esticado>=0.0ATR, exp=4 velas, reversao=nenhum | 9246 | 51.7% | 52.2% | 51.2% | 0/8 | -399.0 |
| M15/1h | A respiro | 3 velas a favor, esticado>=1.0ATR, exp=4 velas, reversao=rsi | 569 | 51.7% | 51.6% | 51.8% | 3/8 | -24.4 |
| H1/4h | A respiro | 3 velas a favor, esticado>=1.0ATR, exp=4 velas, reversao=nenhum | 4221 | 51.7% | 52.4% | 51.0% | 1/8 | -183.7 |
| M15/1h | A respiro | 2 velas a favor, esticado>=1.0ATR, exp=4 velas, reversao=nenhum | 2116 | 51.6% | 50.3% | 52.9% | 1/8 | -92.0 |
| M15/1h | A respiro | 2 velas a favor, esticado>=1.0ATR, exp=2 velas, reversao=pavio | 1133 | 51.6% | 49.8% | 53.4% | 3/8 | -49.2 |
| M15/1h | A respiro | 3 velas a favor, esticado>=0.0ATR, exp=4 velas, reversao=rsi | 569 | 51.5% | 51.6% | 51.4% | 2/8 | -26.2 |
| H1/4h | A respiro | 3 velas a favor, esticado>=1.0ATR, exp=2 velas, reversao=nenhum | 4723 | 51.5% | 52.5% | 50.6% | 0/8 | -218.6 |
| M15/1h | A respiro | 3 velas a favor, esticado>=1.0ATR, exp=2 velas, reversao=nenhum | 1540 | 51.5% | 50.7% | 52.3% | 2/8 | -71.3 |
| M15/1h | A respiro | 3 velas a favor, esticado>=0.0ATR, exp=4 velas, reversao=nenhum | 1762 | 51.4% | 48.4% | 54.5% | 0/8 | -83.2 |
| H1/4h | A respiro | 3 velas a favor, esticado>=0.0ATR, exp=2 velas, reversao=nenhum | 6116 | 51.4% | 53.1% | 49.8% | 0/8 | -292.0 |
| H1/4h | A respiro | 2 velas a favor, esticado>=1.0ATR, exp=2 velas, reversao=pavio | 3863 | 51.4% | 52.5% | 50.3% | 2/8 | -187.2 |
| H1/4h | B retracao | entra apos 2 vela(s), pulo>=0.75ATR, respiro=nao, tend=sim | 1129 | 51.4% | 53.2% | 49.5% | 1/8 | -54.5 |
| H1/4h | A respiro | 2 velas a favor, esticado>=0.0ATR, exp=4 velas, reversao=pavio | 5302 | 51.4% | 53.7% | 49.0% | 1/8 | -259.0 |
| H1/4h | A respiro | 3 velas a favor, esticado>=0.0ATR, exp=4 velas, reversao=pavio | 3015 | 51.4% | 53.9% | 48.9% | 0/8 | -148.2 |
| H1/4h | A respiro | 3 velas a favor, esticado>=0.0ATR, exp=4 velas, reversao=nenhum | 5417 | 51.4% | 51.9% | 50.8% | 1/8 | -268.1 |
| M15/1h | A respiro | 3 velas a favor, esticado>=1.0ATR, exp=4 velas, reversao=pavio | 643 | 51.3% | 52.1% | 50.6% | 3/8 | -31.6 |
| M15/1h | A respiro | 2 velas a favor, esticado>=1.0ATR, exp=4 velas, reversao=pavio | 1009 | 51.3% | 49.6% | 52.9% | 2/8 | -51.2 |
| M15/1h | A respiro | 2 velas a favor, esticado>=0.0ATR, exp=4 velas, reversao=nenhum | 2974 | 51.3% | 50.7% | 51.9% | 0/8 | -150.3 |
| H1/4h | A respiro | 2 velas a favor, esticado>=0.0ATR, exp=2 velas, reversao=pavio | 6059 | 51.2% | 52.8% | 49.5% | 0/8 | -321.8 |
| M15/1h | A respiro | 3 velas a favor, esticado>=1.0ATR, exp=2 velas, reversao=pavio | 696 | 51.1% | 51.2% | 51.0% | 2/8 | -37.4 |
| H1/4h | A respiro | 2 velas a favor, esticado>=0.0ATR, exp=4 velas, reversao=pavio+rsi | 1202 | 51.0% | 55.2% | 46.8% | 2/8 | -67.2 |
| H1/4h | A respiro | 2 velas a favor, esticado>=1.0ATR, exp=4 velas, reversao=pavio+rsi | 1202 | 51.0% | 55.2% | 46.8% | 2/8 | -67.2 |
| H1/4h | A respiro | 3 velas a favor, esticado>=1.0ATR, exp=4 velas, reversao=pavio | 2211 | 51.0% | 53.7% | 48.3% | 1/8 | -123.7 |
| H1/4h | A respiro | 2 velas a favor, esticado>=1.0ATR, exp=4 velas, reversao=pavio | 3443 | 51.0% | 53.4% | 48.6% | 1/8 | -194.6 |
| M15/1h | A respiro | 3 velas a favor, esticado>=0.0ATR, exp=4 velas, reversao=pavio | 915 | 50.9% | 50.4% | 51.4% | 3/8 | -51.7 |
| H1/4h | A respiro | 2 velas a favor, esticado>=1.0ATR, exp=4 velas, reversao=rsi | 2427 | 50.9% | 52.5% | 49.4% | 0/8 | -138.8 |
| H1/4h | A respiro | 2 velas a favor, esticado>=0.0ATR, exp=4 velas, reversao=rsi | 2429 | 50.9% | 52.4% | 49.5% | 0/8 | -138.9 |
| H1/4h | A respiro | 3 velas a favor, esticado>=1.0ATR, exp=2 velas, reversao=pavio | 2374 | 50.9% | 53.5% | 48.3% | 1/8 | -136.1 |
| H1/4h | B retracao | entra apos 2 vela(s), pulo>=1.0ATR, respiro=nao, tend=nao | 1175 | 50.8% | 51.6% | 50.0% | 1/8 | -70.0 |
| H1/4h | A respiro | 3 velas a favor, esticado>=1.0ATR, exp=4 velas, reversao=rsi | 1790 | 50.8% | 51.0% | 50.6% | 3/8 | -108.2 |
| H1/4h | A respiro | 3 velas a favor, esticado>=0.0ATR, exp=4 velas, reversao=rsi | 1790 | 50.8% | 51.0% | 50.6% | 3/8 | -108.2 |
| H1/4h | A respiro | 3 velas a favor, esticado>=0.0ATR, exp=2 velas, reversao=pavio+rsi | 943 | 50.7% | 54.5% | 46.9% | 2/8 | -57.6 |
| H1/4h | A respiro | 3 velas a favor, esticado>=1.0ATR, exp=2 velas, reversao=pavio+rsi | 943 | 50.7% | 54.5% | 46.9% | 2/8 | -57.6 |
| H1/4h | B retracao | entra apos 2 vela(s), pulo>=0.75ATR, respiro=nao, tend=nao | 2433 | 50.7% | 51.6% | 49.7% | 0/8 | -149.4 |
| H1/4h | A respiro | 3 velas a favor, esticado>=0.0ATR, exp=2 velas, reversao=pavio | 3250 | 50.7% | 53.9% | 47.5% | 2/8 | -201.3 |
| M15/1h | A respiro | 2 velas a favor, esticado>=0.0ATR, exp=4 velas, reversao=pavio+rsi | 359 | 50.6% | 55.2% | 46.0% | 2/8 | -22.6 |
| M15/1h | A respiro | 3 velas a favor, esticado>=0.0ATR, exp=2 velas, reversao=pavio | 987 | 50.6% | 49.4% | 51.7% | 1/8 | -62.5 |
| M15/1h | A respiro | 2 velas a favor, esticado>=0.0ATR, exp=4 velas, reversao=pavio | 1593 | 50.5% | 48.6% | 52.4% | 0/8 | -103.3 |
| H1/4h | A respiro | 3 velas a favor, esticado>=0.0ATR, exp=4 velas, reversao=pavio+rsi | 878 | 50.5% | 53.2% | 47.7% | 2/8 | -58.1 |
| H1/4h | A respiro | 3 velas a favor, esticado>=1.0ATR, exp=4 velas, reversao=pavio+rsi | 878 | 50.5% | 53.2% | 47.7% | 2/8 | -58.1 |
| M15/1h | A respiro | 2 velas a favor, esticado>=1.0ATR, exp=4 velas, reversao=pavio+rsi | 358 | 50.4% | 55.2% | 45.7% | 2/8 | -23.4 |
| M15/1h | A respiro | 2 velas a favor, esticado>=0.0ATR, exp=2 velas, reversao=pavio | 1806 | 50.4% | 49.3% | 51.5% | 2/8 | -120.0 |
| M15/1h | A respiro | 2 velas a favor, esticado>=0.0ATR, exp=2 velas, reversao=nenhum | 3738 | 50.3% | 49.5% | 51.2% | 0/8 | -250.1 |
| M15/1h | A respiro | 2 velas a favor, esticado>=1.0ATR, exp=2 velas, reversao=nenhum | 2619 | 50.1% | 49.3% | 50.9% | 1/8 | -186.4 |
| M15/1h | A respiro | 2 velas a favor, esticado>=1.0ATR, exp=2 velas, reversao=rsi | 911 | 50.1% | 49.2% | 50.9% | 1/8 | -65.9 |
| M15/1h | A respiro | 2 velas a favor, esticado>=0.0ATR, exp=2 velas, reversao=rsi | 911 | 49.9% | 49.2% | 50.7% | 1/8 | -67.8 |
| M15/1h | A respiro | 2 velas a favor, esticado>=1.0ATR, exp=2 velas, reversao=pavio+rsi | 393 | 49.5% | 49.5% | 49.5% | 3/8 | -32.5 |
| M15/1h | A respiro | 2 velas a favor, esticado>=0.0ATR, exp=2 velas, reversao=pavio+rsi | 394 | 49.4% | 49.2% | 49.5% | 3/8 | -33.5 |
| M15/1h | A respiro | 2 velas a favor, esticado>=0.0ATR, exp=4 velas, reversao=rsi | 746 | 49.2% | 50.7% | 47.7% | 1/8 | -65.8 |
| M15/1h | A respiro | 2 velas a favor, esticado>=1.0ATR, exp=4 velas, reversao=rsi | 746 | 49.2% | 50.7% | 47.7% | 1/8 | -65.8 |
| M15/1h | B retracao | entra apos 1 vela(s), pulo>=1.0ATR, respiro=nao, tend=sim | 84 | 48.2% | 42.9% | 53.7% | 4/8 | -9.0 |
| H1/4h | B retracao | entra apos 1 vela(s), pulo>=1.0ATR, respiro=sim, tend=nao | 17 | 47.1% | 25.0% | 66.7% | 1/8 | -2.2 |
| M15/1h | B retracao | entra apos 1 vela(s), pulo>=0.5ATR, respiro=sim, tend=sim | 15 | 46.7% | 57.1% | 37.5% | 2/8 | -2.0 |
| H1/4h | B retracao | entra apos 1 vela(s), pulo>=0.5ATR, respiro=sim, tend=sim | 41 | 46.3% | 40.0% | 52.4% | 2/8 | -5.8 |
| H1/4h | B retracao | entra apos 1 vela(s), pulo>=0.75ATR, respiro=sim, tend=nao | 31 | 45.2% | 20.0% | 68.8% | 2/8 | -5.1 |
| H1/4h | B retracao | entra apos 1 vela(s), pulo>=0.75ATR, respiro=sim, tend=sim | 11 | 27.3% | 0.0% | 50.0% | 0/8 | -5.5 |
| H1/4h | B retracao | entra apos 1 vela(s), pulo>=1.0ATR, respiro=sim, tend=sim | 9 | 22.2% | 0.0% | 40.0% | 0/8 | -5.3 |
| M15/1h | B retracao | entra apos 1 vela(s), pulo>=0.75ATR, respiro=sim, tend=sim | 0 | nan% | nan% | nan% | 0/8 | +0.0 |
| M15/1h | B retracao | entra apos 1 vela(s), pulo>=1.0ATR, respiro=sim, tend=nao | 0 | nan% | nan% | nan% | 0/8 | +0.0 |
| M15/1h | B retracao | entra apos 1 vela(s), pulo>=1.0ATR, respiro=sim, tend=sim | 0 | nan% | nan% | nan% | 0/8 | +0.0 |

Variacoes que passam (acima de 54.1% nas duas metades, 100+ entradas, lucro em 3/4 dos pares): 2
