# -*- coding: utf-8 -*-
"""
Robo de Cortes do Willian
--------------------------
1. Baixa o video longo da campanha (link do YouTube, do Google Drive ou arquivo no repositorio).
2. Transcreve com o Whisper (palavra por palavra, em portugues).
3. Escolhe os melhores trechos (ou usa os trechos que voce mandar).
4. Monta cada corte no visual do Cortes Negocio: faixa azul-marinho em cima com o titulo,
   o rosto de quem fala centralizado embaixo, legenda branca e o finalzinho sem legenda.
   Faz tambem uma capa pra cada corte, sem legenda e com o rosto livre.
5. Manda os cortes e a transcricao no seu Telegram. Postar fica com voce.

Configuracao (vem do GitHub, na tela do "Run workflow"):
  LINK        link do video, caminho do arquivo no repositorio ou, pra pegar direto da pasta
              da campanha no OneDrive, "campanha: 02 Podcast e outros brutos/PODCAST 25_11/nome.MOV"
  QUANTIDADE  quantos cortes (padrao 5)
  DUR_MIN     duracao minima de cada corte, em segundos (padrao 15)
  DUR_MAX     duracao maxima, em segundos (padrao 60)
  TRECHOS     opcional: trechos escolhidos na mao, ex: "1:23-2:05, 10:00-10:40"
  GANCHO      "sim" ou "nao" (padrao nao: a campanha do Farias nao permite)
  ARROBA      arroba pequeno no video (padrao @fariassouza.br)
  MODELO      modelo do Whisper: base, small ou medium (padrao small)
  MODO        "cortar" (padrao), "transcrever" (so a transcricao, nao corta nada) ou
              "horizontal" (corte longo deitado, tela cheia, nos TRECHOS informados)
  FRASES      opcional, no modo transcrever: falas de cortes curtos, separadas por |.
              O robo mostra em que minuto do video longo cada uma esta
  TITULOS     opcional: titulo de cada corte, na ordem dos TRECHOS, separados por |
  CORRECOES   opcional: palavra errada=certa na legenda, separadas por |, ex: borde=Board
              Nos TRECHOS do modo horizontal, + junta dois pedacos no mesmo video
  TELEGRAM_TOKEN / TELEGRAM_CHAT_ID  (do cofre do GitHub)
"""
import json
import os
import re
import subprocess
import sys
import time
import unicodedata

PASTA = "saida"
VIDEO = os.path.join(PASTA, "video_original.mp4")
RECURSOS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "robo_cortes")

# visual do Cortes Negocio
FAIXA = 480                 # altura da faixa azul-marinho do titulo
QUADRO_H = 1920 - FAIXA     # altura do video embaixo da faixa
LINHA_QUEIXO = 1180         # o queixo fica acima daqui; a legenda comeca em 1200
MARINHO, DOURADO = "07122B", "F2C34F"
FINAL_LIMPO = 0.7           # segundos sem legenda no fim, pra escolher a capa no TikTok

PALAVRAS_GANCHO = [
    "nunca", "ninguém", "ninguem", "segredo", "verdade", "dinheiro", "milhão", "milhao",
    "erro", "errado", "maior", "pior", "melhor", "morreu", "morte", "mentira",
    "absurdo", "incrível", "incrivel", "polêmica", "polemica", "proibido", "chocante",
    "olha", "imagina", "sabia", "cuidado", "ninguém", "todo mundo",
    "rico", "pobre", "quebrei", "perdi", "ganhei", "traição", "traicao", "briga",
]
CONECTORES_INICIO = {"e", "mas", "então", "entao", "aí", "ai", "porque", "que", "né", "ne",
                     "tipo", "daí", "dai", "ou", "pra", "só", "so"}


# ---------------------------------------------------------------- utilidades
def log(msg):
    print(msg, flush=True)


def rodar(cmd):
    log("$ " + " ".join(cmd[:6]) + (" ..." if len(cmd) > 6 else ""))
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        log(r.stdout[-2000:])
        log(r.stderr[-4000:])
        raise RuntimeError("Comando falhou: " + cmd[0])
    return r.stdout


def mmss(t):
    t = max(0, int(round(t)))
    h, resto = divmod(t, 3600)
    m, s = divmod(resto, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def ler_tempo(txt):
    partes = [float(p) for p in txt.strip().split(":")]
    t = 0.0
    for p in partes:
        t = t * 60 + p
    return t


def sem_acento(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


# ---------------------------------------------------------------- 1. baixar
def baixar(link):
    os.makedirs(PASTA, exist_ok=True)
    link = link.strip()
    if os.path.exists(link):
        log(f"Usando o arquivo do repositorio: {link}")
        rodar(["ffmpeg", "-y", "-i", link, "-c", "copy", VIDEO])
        return
    if link.lower().startswith("campanha:"):
        from onedrive import Pasta
        log("Baixando direto da pasta da campanha...")
        tam = Pasta(os.environ["ONEDRIVE_PASTA"]).baixar(link.split(":", 1)[1].strip(), VIDEO)
        log(f"Baixado: {tam / 1e6:.0f} MB.")
        return
    if "drive.google.com" in link:
        log("Baixando do Google Drive...")
        achou = re.search(r"/d/([\w-]{20,})|[?&]id=([\w-]{20,})", link)
        rodar(["gdown", f"https://drive.google.com/uc?id={achou.group(1) or achou.group(2)}" if achou else link, "-O", VIDEO])
        return
    log("Baixando o video...")
    try:
        rodar(["yt-dlp", "-f", "bv*[height<=1080]+ba/b[height<=1080]/b",
               "--merge-output-format", "mp4", "--no-playlist", "-o", VIDEO, link])
    except RuntimeError:
        raise RuntimeError(
            "Nao consegui baixar esse link. O YouTube costuma bloquear o GitHub. "
            "Saida: baixe o video da campanha, suba no Google Drive (compartilhar: "
            "'qualquer pessoa com o link') e rode de novo com o link do Drive."
        )


def duracao(arquivo):
    return float(rodar(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", arquivo]).strip())


def aliviar(ate=None):
    """Gravacao de celular em 4K ou HDR deixa tudo lento e com a cor lavada: converte pra Full HD comum."""
    d = json.loads(rodar(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height,color_transfer,avg_frame_rate", "-of", "json", VIDEO]))["streams"][0]
    hdr = d.get("color_transfer") in ("arib-std-b67", "smpte2084")
    log(f"Imagem: {d['width']}x{d['height']}, {d.get('avg_frame_rate')} quadros, HDR: {'sim' if hdr else 'nao'}")
    if min(d["width"], d["height"]) <= 1080 and not hdr:
        return
    log("Deixando o video mais leve antes de cortar...")
    cor = ("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,"
           "zscale=t=bt709:m=bt709:r=tv," if hdr else "")
    leve = VIDEO.replace(".mp4", "_leve.mp4")
    rodar(["ffmpeg", "-y", *(["-t", f"{ate:.1f}"] if ate else []), "-i", VIDEO, "-map", "0:v:0", "-map", "0:a:0",
           "-vf", f"fps=30,scale='if(gt(iw,ih),-2,1080)':'if(gt(iw,ih),1080,-2)',{cor}format=yuv420p",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-g", "30", "-c:a", "aac", "-b:a", "192k", leve])
    os.replace(leve, VIDEO)


# ---------------------------------------------------------------- 2. transcrever
def transcrever(modelo_nome, trechos=None):
    from faster_whisper import WhisperModel
    log(f"Transcrevendo com o Whisper '{modelo_nome}' (pode levar uns minutos)...")
    modelo = WhisperModel(modelo_nome, device="cpu", compute_type="int8")
    if trechos:   # so transcreve o que vai ser cortado
        juntos = []   # trechos vizinhos viram um so, pra nenhuma palavra sair repetida
        for a, b in sorted(trechos):
            if juntos and a - 30 <= juntos[-1][1]:
                juntos[-1][1] = max(juntos[-1][1], b + 2)
            else:
                juntos.append([max(0, a - 2), b + 2])
        pontos = [x for j in juntos for x in j]
        opcoes = {"clip_timestamps": pontos, "condition_on_previous_text": False}
    else:
        opcoes = {"vad_filter": True}
    segs, info = modelo.transcribe(VIDEO, language="pt", word_timestamps=True, beam_size=5, **opcoes)
    frases = []
    for s in segs:
        palavras = [{"w": w.word.strip(), "s": float(w.start), "e": float(w.end)}
                    for w in (s.words or []) if w.word.strip()]
        if not palavras:
            continue
        frases.append({"s": palavras[0]["s"], "e": palavras[-1]["e"],
                       "texto": s.text.strip(), "palavras": palavras})
        if len(frases) % 25 == 0:
            log(f"  ... {mmss(frases[-1]['e'])} transcritos")
    with open(os.path.join(PASTA, "transcricao.json"), "w", encoding="utf-8") as f:
        json.dump(frases, f, ensure_ascii=False)
    with open(os.path.join(PASTA, "transcricao.txt"), "w", encoding="utf-8") as f:
        for fr in frases:
            f.write(f"[{mmss(fr['s'])}-{mmss(fr['e'])}] {fr['texto']}\n")
    log(f"Transcricao pronta: {len(frases)} frases.")
    return frases


def corrigir(frases, regras):
    """Troca palavras que o Whisper ouviu errado. Mantem o tempo de cada fala."""
    def norma(w):
        return re.sub(r"[^a-z0-9]", "", sem_acento(w.lower()))
    lista = [r.split("=", 1) for r in regras.split("|") if "=" in r]
    for f in frases:
        for errado, certo in lista:
            alvo, novo, i = [norma(w) for w in errado.split()], certo.split(), 0
            while alvo and i + len(alvo) <= len(f["palavras"]):
                grupo = f["palavras"][i:i + len(alvo)]
                if [norma(p["w"]) for p in grupo] != alvo:
                    i += 1
                    continue
                fim = re.search(r"[.,!?;:]*$", grupo[-1]["w"]).group()
                ini, tam = grupo[0]["s"], grupo[-1]["e"] - grupo[0]["s"]
                troca = [{"w": w, "s": ini + tam * k / len(novo), "e": ini + tam * (k + 1) / len(novo)}
                         for k, w in enumerate(novo)]
                if troca and fim and not re.search(r"[.,!?;:]$", troca[-1]["w"]):
                    troca[-1]["w"] += fim
                f["palavras"][i:i + len(alvo)] = troca
                i += max(1, len(troca))
        f["texto"] = " ".join(p["w"] for p in f["palavras"])
    return [f for f in frases if f["palavras"]]


# ---------------------------------------------------------------- 3. escolher trechos
def nota_gancho(texto):
    t = sem_acento(texto.lower())
    nota = 0.0
    if "?" in texto:
        nota += 1.0
    if "!" in texto:
        nota += 0.7
    for p in PALAVRAS_GANCHO:
        if re.search(r"\b" + re.escape(sem_acento(p)) + r"\b", t):
            nota += 0.5
    if re.search(r"\d", texto):
        nota += 0.5
    return nota


def nota_trecho(frases):
    dur = frases[-1]["e"] - frases[0]["s"]
    n_pal = sum(len(f["palavras"]) for f in frases)
    fala = sum(f["e"] - f["s"] for f in frases)
    densidade = n_pal / dur                       # fala rapida e sem buraco segura a pessoa
    cobertura = fala / dur                        # pouco silencio
    gancho = nota_gancho(frases[0]["texto"]) * 1.5 + max(nota_gancho(f["texto"]) for f in frases)
    nota = densidade * 0.8 + cobertura * 2 + gancho
    nota += min(dur, 30) / 30 * 2                 # ideal da campanha: 30 segundos ou mais
    if frases[0]["texto"][:1].islower():
        nota -= 1.5                               # frase comecou antes do corte
    primeira = frases[0]["palavras"][0]["w"].lower().strip(",.!?")
    if primeira in CONECTORES_INICIO:
        nota -= 1.5                               # comeca no meio do raciocinio
    if not re.search(r"[.!?]$", frases[-1]["texto"]):
        nota -= 1.0                               # termina no meio da frase
    return nota


def escolher_trechos(frases, qtd, dmin, dmax):
    candidatos = []
    for i in range(len(frases)):
        for j in range(i, len(frases)):
            dur = frases[j]["e"] - frases[i]["s"]
            if dur > dmax:
                break
            if dur >= dmin:
                candidatos.append((nota_trecho(frases[i:j + 1]), frases[i]["s"], frases[j]["e"]))
    candidatos.sort(reverse=True)
    escolhidos = []
    for nota, s, e in candidatos:
        if all(e <= a - 5 or s >= b + 5 for _, a, b in escolhidos):
            escolhidos.append((nota, s, e))
        if len(escolhidos) >= qtd:
            break
    if not escolhidos:
        raise RuntimeError("Nao achei trechos com essa duracao. Tente DUR_MIN menor.")
    return sorted([(s, e) for _, s, e in escolhidos])


def trechos_manuais(txt):
    lista = []
    for parte in re.split(r"[,;\n]+", txt):
        if "-" in parte:
            a, b = parte.split("-", 1)
            lista.append((ler_tempo(a), ler_tempo(b)))
    return lista


def fechar_frase(frases, a, b):
    """Se o corte acabou a uma ou duas palavras do ponto final, estica ate ele."""
    ps = [p for f in frases for p in f["palavras"]]
    dentro = [i for i, p in enumerate(ps) if p["s"] >= a - 0.05 and p["e"] <= b + 0.05]
    if not dentro or re.search(r"[.!?]$", ps[dentro[-1]]["w"]):
        return b
    for p in ps[dentro[-1] + 1:dentro[-1] + 3]:
        if p["e"] > b + 1.2:
            break
        if re.search(r"[.!?]$", p["w"]):
            return p["e"] + 0.05
    return b


def tirar_buracos(frases, manuais):
    """Nos TRECHOS, 1:00-1:20+1:25-1:40 e um corte so, sem a fala que fica entre os dois pedacos."""
    trechos, buracos = [], []
    for grupo in re.split(r"[,;\n]+", manuais):
        ps = trechos_manuais(grupo.replace("+", ","))
        if ps:
            trechos.append((ps[0][0], ps[-1][1]))
            buracos += [(x[1], y[0]) for x, y in zip(ps, ps[1:])]
    for f in frases:
        f["palavras"] = [p for p in f["palavras"] if not any(i <= p["s"] + 0.05 < j for i, j in buracos)]
    return trechos, [f for f in frases if f["palavras"]]


# ---------------------------------------------------------------- 4. montar o corte
def palavras_entre(frases, a, b):
    return [p for f in frases for p in f["palavras"] if p["s"] >= a - 0.05 and p["e"] <= b + 0.05]


def tirar_pausas(palavras, a, b):
    """Junta os pedacos com fala; pausas maiores que 0,35 s somem (jump cut)."""
    if not palavras:
        return [(a, b)]
    blocos = []
    for p in palavras:
        s, e = max(a, p["s"] - 0.08), min(b, p["e"] + 0.12)
        if blocos and s - blocos[-1][1] < 0.35:
            blocos[-1][1] = max(blocos[-1][1], e)
        else:
            blocos.append([s, e])
    return [(s, e) for s, e in blocos if e - s > 0.15]


def achar_gancho(frases, a, b):
    """A frase mais forte do trecho (que nao seja a primeira), entre 1,2 e 7 segundos."""
    dentro = [f for f in frases if f["s"] >= a and f["e"] <= b]
    melhor, nota_melhor = None, 0.9
    for f in dentro[1:]:
        dur = f["e"] - f["s"]
        if 1.2 <= dur <= 7:
            n = nota_gancho(f["texto"])
            if n > nota_melhor:
                melhor, nota_melhor = f, n
    return melhor


def cor_ass(t):
    cs = int(round(t * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def escrever_legenda(caminho, palavras, pedacos, titulo, arroba, total):
    """pedacos = lista de (inicio_original, fim_original) na ordem em que aparecem no corte."""
    limpa = lambda t: re.sub(r"[{}\\\\]", "", t)
    eventos = []
    ofs = 0.0
    for s, e in pedacos:
        dentro = [p for p in palavras if s <= (p["s"] + p["e"]) / 2 <= e]
        # poucas palavras por vez, quebrando na pontuacao
        grupos, atual = [], []
        for p in dentro:
            if atual and len(" ".join(x["w"] for x in atual + [p])) > 20:
                grupos.append(atual)
                atual = []
            atual.append(p)
            if re.search(r"[.!?,:;]$", p["w"]):
                grupos.append(atual)
                atual = []
        if atual:
            grupos.append(atual)
        for i, g in enumerate(grupos):
            ini = ofs + max(0.0, g[0]["s"] - s)
            limite = grupos[i + 1][0]["s"] if i + 1 < len(grupos) else e
            fim = ofs + min(g[-1]["e"] + 0.3, limite, e) - s
            if fim > ini:
                eventos.append((ini, fim, limpa(" ".join(p["w"] for p in g))))
        ofs += e - s
    linhas = titulo_em_linhas(titulo)
    maior = max(len(x) for x in linhas)
    tam = min(122, int(2500 / max(1, maior)))
    if len(linhas) > 2:
        tam = min(tam, 92)
    y_titulo = 195 if len(linhas) == 2 else 255 if len(linhas) == 1 else 160
    linhas[-1] = "{\\c&H4FC3F2&}" + linhas[-1]
    cab = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Fala,Poppins,108,&H00FFFFFF,&H00FFFFFF,&H402B1207,&H502B1207,-1,0,0,0,100,100,0,0,1,4,5,8,80,80,1200,1
Style: Titulo,Poppins,{tam},&H00FFFFFF,&H00FFFFFF,&H002B1207,&H002B1207,-1,0,0,0,100,100,0,0,1,0,0,8,30,30,{y_titulo},1
Style: Arroba,Poppins,36,&H50FFFFFF,&H00FFFFFF,&H602B1207,&H602B1207,0,0,0,0,100,100,0,0,1,1,2,2,60,60,390,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    with open(caminho, "w", encoding="utf-8") as f:
        f.write(cab)
        f.write(f"Dialogue: 1,{cor_ass(0)},{cor_ass(total)},Titulo,,0,0,0,,{(chr(92) + 'N').join(linhas)}\n")
        if arroba:
            f.write(f"Dialogue: 0,{cor_ass(0)},{cor_ass(total)},Arroba,,0,0,0,,{limpa(arroba)}\n")
        for ini, fim, txt in eventos:
            f.write(f"Dialogue: 0,{cor_ass(ini)},{cor_ass(fim)},Fala,,0,0,0,,{txt}\n")


# ---------------------------------------------------------------- titulo
def escolher_titulo(palavras):
    """Uma frase COMPLETA e curta do proprio trecho (nada inventado). Prefere pergunta e frase forte."""
    frases, atual = [], []
    for p in palavras:
        atual.append(p["w"])
        if re.search(r"[.!?]$", p["w"]):
            frases.append(" ".join(atual))
            atual = []
    if atual:
        frases.append(" ".join(atual))
    opcoes = []
    for i, f in enumerate(frases):
        for pedaco, inteira in [(f, True)] + [(x, False) for x in re.split(r"[,;:]\s+", f)]:
            t = re.sub(r",?\s+(né|tá|ok|sabe)\?$", "", pedaco.strip(" ,;:."), flags=re.I)
            ws = t.split()
            while ws and ws[0].lower().strip(",.") in CONECTORES_INICIO | {"assim", "ah", "olha", "cara", "tá", "por", "exemplo", "como,"}:
                ws = ws[1:]
            t = " ".join(ws)
            if len(ws) >= 3 and 12 <= len(t) <= 44:
                nota = nota_gancho(t) + (1.0 if inteira else 0.0) - i * 0.03
                if len(t) < 18:
                    nota -= 1.0               # curto demais quase nunca explica o assunto
                if re.search(r"vamos imaginar|sei lá|e aí|\bah\b|\bok$", t, re.I):
                    nota -= 2.0
                opcoes.append((nota, t))
    if opcoes:
        return max(opcoes)[1]
    ws = " ".join(p["w"] for p in palavras[:6]).strip(" ,;:.")
    return ws + "..."


def titulo_em_linhas(titulo):
    """Ate 2 linhas equilibradas, em maiuscula (3 se for comprido)."""
    ws = re.sub(r"[{}\\\\]", "", titulo).upper().split()
    if len(" ".join(ws)) <= 16 or len(ws) == 1:
        return [" ".join(ws)]
    opcoes = [(" ".join(ws[:i]), " ".join(ws[i:])) for i in range(1, len(ws))]
    return list(min(opcoes, key=lambda x: max(len(x[0]), len(x[1]))))


# ---------------------------------------------------------------- rosto
_detector = None


def achar_rosto(img, completo=False):
    """Centro (x, y) e altura do maior rosto do quadro, ou None."""
    global _detector
    import cv2
    h, w = img.shape[:2]
    esc = 640 / max(h, w)
    peq = cv2.resize(img, (int(w * esc), int(h * esc)))
    if _detector is None:
        _detector = cv2.FaceDetectorYN.create(os.path.join(RECURSOS, "rosto_yunet.onnx"), "", (320, 320), 0.6)
    _detector.setInputSize((peq.shape[1], peq.shape[0]))
    _, faces = _detector.detect(peq)
    if faces is None or not len(faces):
        return None
    f = max(faces, key=lambda r: r[2] * r[3])
    if completo:
        return [v / esc for v in f[:14]]
    return (f[0] + f[2] / 2) / esc, (f[1] + f[3] / 2) / esc, f[3] / esc


_leitor = None


def topo_da_legenda(img):
    """Se o quadro ja tem legenda gravada (texto no meio/embaixo), devolve onde ela comeca
    (0 a 1, de cima pra baixo). Sem legenda, devolve None."""
    global _leitor
    import cv2
    if _leitor is None:
        _leitor = cv2.dnn_TextDetectionModel_DB(cv2.dnn.readNet(os.path.join(RECURSOS, "texto_ppocr.onnx")))
        _leitor.setBinaryThreshold(0.3)
        _leitor.setPolygonThreshold(0.5)
        _leitor.setUnclipRatio(2.0)
        _leitor.setMaxCandidates(200)
        _leitor.setInputParams(1 / 255.0, (736, 736), (122.67891434, 116.66876762, 104.00698793))
    caixas, _ = _leitor.detect(cv2.resize(img, (736, 736)))
    topos = []
    for c in caixas:
        xs, ys = [p[0] / 736 for p in c], [p[1] / 736 for p in c]
        largura, meio_x, meio_y = max(xs) - min(xs), (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
        if largura > 0.08 and 0.3 < meio_x < 0.7 and meio_y > 0.45:
            topos.append(min(ys))
    return min(topos) if topos else None


def ler_quadro(cap, t):
    import cv2
    cap.set(cv2.CAP_PROP_POS_MSEC, max(0, t) * 1000)
    ok, img = cap.read()
    return img if ok else None


def trocas_de_camera(a, b):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-ss", f"{a:.3f}", "-to", f"{b:.3f}", "-i", VIDEO, "-an",
                        "-vf", "scale=320:-2,select='gt(scene,0.2)',showinfo", "-f", "null", "-"],
                       capture_output=True, text=True)
    return [a + float(x) for x in re.findall(r"pts_time:([0-9.]+)", r.stderr)]


def janela(cap, s, e, W, H):
    """Recorte 3:4 (o formato do quadro embaixo da faixa) com o rosto livre da legenda."""
    rostos = []
    for k in range(12):
        img = ler_quadro(cap, s + (e - s) * (k + 0.5) / 12)
        r = achar_rosto(img) if img is not None else None
        if r:
            rostos.append(r)
    if W * 4 >= H * 3:
        ch, cw = H, int(H * 3 / 4)
    else:
        cw, ch = W, int(W * 4 / 3)
    if rostos:
        rostos.sort(key=lambda r: r[2])
        alt = rostos[len(rostos) // 2][2]
        cx = sorted(r[0] for r in rostos)[len(rostos) // 2]
        cy = sorted(r[1] for r in rostos)[len(rostos) // 2]
        # rosto pequeno (plano aberto): aproxima, mas no maximo 2x
        zoom = min(2.0, max(1.0, 0.2 * ch / alt))
        cw, ch = int(cw / zoom), int(ch / zoom)
        x, y = cx - cw / 2, cy - ch * 0.27
    else:
        x, y = (W - cw) / 2, (H - ch) * 0.2
    x = int(max(0, min(W - cw, x))) // 2 * 2
    y = int(max(0, min(H - ch, y))) // 2 * 2
    if rostos:
        # a legenda comeca em y=1200: o queixo tem que ficar acima dela
        queixos = sorted(r[1] + r[2] * 0.52 for r in rostos)
        testas = sorted(r[1] - r[2] * 0.85 for r in rostos)
        queixo, testa = queixos[int(len(queixos) * 0.85)], testas[int(len(testas) * 0.15)]
        livre = LINHA_QUEIXO - FAIXA
        if (queixo - y) * QUADRO_H / ch > livre:
            # 1o sobe a imagem (tira a sobra acima da cabeca); se nao bastar, abre o enquadramento
            y = int(max(y, min(testa, queixo - livre * ch / QUADRO_H)))
            escala = min(QUADRO_H / ch, livre / max(1, queixo - y))
            cw = int(min(W, 1080 / escala))
            x = int(max(0, min(W - cw, cx - cw / 2)))
            ch = int(min(H - y, QUADRO_H * cw / 1080))
            log(f"Rosto grande: enquadramento ajustado pra legenda nao cobrir ({cw}x{ch} em {x},{y}).")
    return cw // 2 * 2, ch // 2 * 2, x // 2 * 2, y // 2 * 2


def altura_final(cw, ch):
    """Altura do video no quadro. Menor que QUADRO_H quando o enquadramento foi aberto por causa do rosto."""
    h = int(1080 * ch / cw) // 2 * 2
    return QUADRO_H if abs(h - QUADRO_H) < 12 else min(h, QUADRO_H)


def montar_corte(n, a, b, frases, usar_gancho, titulo="", balao=""):
    import cv2
    palavras = palavras_entre(frases, a, b)
    pedacos = tirar_pausas(palavras, a, b)
    gancho = achar_gancho(frases, a, b) if usar_gancho else None
    if gancho:
        pedacos = tirar_pausas(palavras_entre(frases, gancho["s"], gancho["e"]),
                               gancho["s"] - 0.05, gancho["e"] + 0.1) + pedacos

    # cada troca de camera ganha o proprio enquadramento
    cortes_cam = trocas_de_camera(min(s for s, _ in pedacos), max(e for _, e in pedacos))
    cap = cv2.VideoCapture(VIDEO)
    W, H = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    planos, cache = [], {}
    for s, e in pedacos:
        pontos = [s] + [t for t in cortes_cam if s + 0.1 < t < e - 0.1] + [e]
        for p0, p1 in zip(pontos, pontos[1:]):
            tomada = sum(1 for t in cortes_cam if t <= p0 + 0.05)
            if tomada not in cache:
                fim_t = next((t for t in cortes_cam if t > p0 + 0.05), max(e for _, e in pedacos))
                cache[tomada] = janela(cap, p0, max(p1, fim_t), W, H)
            planos.append((p0, p1, cache[tomada]))

    titulo = titulo or escolher_titulo(palavras)
    dur_final = sum(e - s for s, e in pedacos) + FINAL_LIMPO
    leg = os.path.join(PASTA, f"corte_{n}.ass")
    escrever_legenda(leg, palavras, pedacos, titulo, os.environ.get("ARROBA", "@fariassouza.br").strip(), dur_final)

    # recorta so o necessario do video (rapido) e monta tudo num filtro so
    ini_arq = max(0.0, min(s for s, _ in pedacos) - 1)
    fim_arq = max(e for _, e in pedacos) + 1
    k, m = len(planos), len(pedacos)
    filtros = [f"[0:v]split={k}" + "".join(f"[vi{i}]" for i in range(k)),
               f"[0:a:0]asplit={m}" + "".join(f"[ai{i}]" for i in range(m))]
    for i, (s, e, (cw, ch, x, y)) in enumerate(planos):
        filtros.append(f"[vi{i}]trim=start={s - ini_arq:.3f}:end={e - ini_arq:.3f},setpts=PTS-STARTPTS,"
                       f"crop={cw}:{ch}:{x}:{y},scale=1080:{altura_final(cw, ch)}:flags=lanczos,setsar=1,"
                       f"pad=1080:{QUADRO_H}:0:0:color=0x{MARINHO}"
                       + (f",drawbox=x=0:y={altura_final(cw, ch) - 6}:w=1080:h=6:color=0x{DOURADO}:t=fill"
                          if altura_final(cw, ch) < QUADRO_H else "") + f"[v{i}]")
    for i, (s, e) in enumerate(pedacos):
        filtros.append(f"[ai{i}]atrim=start={s - ini_arq:.3f}:end={e - ini_arq:.3f},asetpts=PTS-STARTPTS[a{i}]")
    filtros.append("".join(f"[v{i}]" for i in range(k)) + f"concat=n={k}:v=1:a=0[vc]")
    filtros.append("".join(f"[a{i}]" for i in range(m)) + f"concat=n={m}:v=0:a=1,loudnorm=I=-14:TP=-1.5,"
                   f"aresample=48000,apad=pad_dur={FINAL_LIMPO}[ac]")
    leg_ff = leg.replace("\\", "/").replace(":", "\\:")
    fontes = RECURSOS.replace("\\", "/").replace(":", "\\:")
    filtros.append(f"[vc]fps=30,tpad=stop_mode=clone:stop_duration={FINAL_LIMPO},"
                   f"pad=1080:1920:0:{FAIXA}:color=0x{MARINHO},"
                   f"drawbox=x=0:y={FAIXA - 6}:w=1080:h=6:color=0x{DOURADO}:t=fill,"
                   f"ass='{leg_ff}':fontsdir='{fontes}'[vf]")
    log(f"Legenda do corte {n}: " + " ".join(p["w"] for p in palavras))
    saida = os.path.join(PASTA, f"corte_{n}.mp4")
    rodar(["ffmpeg", "-y", "-ss", f"{ini_arq:.3f}", "-to", f"{fim_arq:.3f}", "-i", VIDEO,
           "-filter_complex", ";".join(filtros), "-map", "[vf]", "-map", "[ac]",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-maxrate", "6M", "-bufsize", "9M",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-map_metadata", "-1",
           "-movflags", "+faststart", saida])
    texto_inicio = " ".join(p["w"] for p in palavras[:14])
    com = sum(1 for s, e, _ in planos if (q := ler_quadro(cap, (s + e) / 2)) is not None and achar_rosto(q))
    log(f"Rosto na tela em {com} de {len(planos)} pedacos do corte {n}.")
    capa = None
    if balao:
        try:
            capa = capa_nova(n, cap, palavras, planos, titulo, balao, os.environ.get("NOME", "").strip())
        except Exception as e:      # a capa nunca pode derrubar o corte
            log(f"A capa nova falhou ({type(e).__name__}: {e}). Indo de capa simples.")
    capa = capa or [c for c in [fazer_capa(n, cap, palavras, planos, titulo)] if c]
    cap.release()
    return saida, dur_final, texto_inicio, bool(gancho), titulo, capa


# ---------------------------------------------------------------- textos do canal (abertura e fim)
TEMPO_ABRE, TEMPO_FECHA = 3.5, 3.0


def por_textos(arq, abre, fecha):
    """Comentario escrito do proprio canal: um texto no comeco e uma opiniao/pergunta no fim,
    sobre o ultimo quadro escurecido. E do canal, nunca assinado como fala do convidado."""
    def quebrar(t, largura):
        """Usa o minimo de linhas e deixa todas com tamanho parecido (sem palavra sozinha)."""
        ws = re.sub(r"[{}\\\\]", "", t).split()
        def montar(larg):
            linhas = [""]
            for w in ws:
                if linhas[-1] and len(linhas[-1]) + 1 + len(w) > larg:
                    linhas.append("")
                linhas[-1] = (linhas[-1] + " " + w).strip()
            return linhas
        melhor = montar(largura)
        for larg in range(largura - 1, 5, -1):
            tenta = montar(larg)
            if len(tenta) > len(melhor):
                break
            melhor = tenta
        return (chr(92) + "N").join(melhor)
    if not (abre or fecha):
        return arq
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=duration",
                                "-of", "csv=p=0", arq], capture_output=True, text=True).stdout.strip().strip(","))
    extra = TEMPO_FECHA if fecha else 0
    leg = arq[:-4] + "_textos.ass"
    with open(leg, "w", encoding="utf-8") as f:
        f.write("""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Abre,Poppins,76,&H4FC3F2,&H00FFFFFF,&H002B1207,&H502B1207,-1,0,0,0,100,100,0,0,1,5,3,8,60,60,1335,1
Style: Fecha,Poppins,140,&H00FFFFFF,&H00FFFFFF,&H002B1207,&H502B1207,-1,0,0,0,100,100,0,0,1,4,3,5,70,70,0,1
Style: Canal,Poppins,64,&H4FC3F2,&H00FFFFFF,&H002B1207,&H502B1207,-1,0,0,0,100,100,0,0,1,3,2,8,60,60,1330,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""")
        if abre:
            f.write(f"Dialogue: 2,{cor_ass(0)},{cor_ass(min(TEMPO_ABRE, dur))},Abre,,0,0,0,,{{\\fad(0,250)}}{quebrar(abre, 28)}\n")
        if fecha:
            f.write(f"Dialogue: 2,{cor_ass(dur)},{cor_ass(dur + extra)},Fecha,,0,0,0,,{{\\fad(200,0)}}{quebrar(fecha, 17)}\n")
            f.write(f"Dialogue: 2,{cor_ass(dur)},{cor_ass(dur + extra)},Canal,,0,0,0,,{os.environ.get('CANAL') or 'Cortes Negócio'}\n")
    pronto = arq[:-4] + "_pronto.mp4"
    f_ass = f"ass='{leg}':fontsdir='{RECURSOS}'"
    if fecha:
        v = (f"[0:v]split[a][b];[b]trim=start={max(0, dur - 0.1):.3f},setpts=PTS-STARTPTS,select='eq(n,0)',boxblur=18,"
             f"drawbox=c=0x{MARINHO}@0.72:t=fill,loop=loop={int(extra * 30)}:size=1,setpts=N/30/TB,trim=duration={extra},setsar=1[fim];"
             f"[a]fps=30,setsar=1[ini];[ini][fim]concat=n=2:v=1:a=0,{f_ass}[v]")
    else:
        v = f"[0:v]{f_ass}[v]"
    rodar(["ffmpeg", "-y", "-i", arq, "-filter_complex", v + f";[0:a]apad=whole_dur={dur + extra:.3f}[a0]",
           "-map", "[v]", "-map", "[a0]", "-t", f"{dur + extra:.3f}",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-maxrate", "6M", "-bufsize", "9M",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", pronto])
    os.replace(pronto, arq)
    return arq


# ---------------------------------------------------------------- capa
def fazer_capa(n, cap, palavras, planos, titulo):
    """Capa no mesmo visual do video, SEM legenda. Usa um quadro nitido, numa pausa da fala
    (a boca costuma estar fechada) e com o rosto aparecendo bem."""
    import cv2
    from PIL import Image, ImageDraw, ImageFont
    # a tomada mais longa do corte costuma ser a de quem esta falando (nao o entrevistador)
    soma = {}
    for s, e, jan in planos:
        soma[jan] = soma.get(jan, 0) + e - s
    principal = max(soma, key=soma.get)
    planos = [pl for pl in planos if pl[2] == principal]
    tempos = []
    for p, q in zip(palavras, palavras[1:]):
        meio = (p["e"] + q["s"]) / 2
        if q["s"] - p["e"] > 0.12 and any(s <= meio <= e for s, e, _ in planos):
            tempos.append((q["s"] - p["e"], (p["e"] + q["s"]) / 2))
    tempos = [t for _, t in sorted(tempos, reverse=True)[:14]]
    ini, fim = min(s for s, _, _ in planos), max(e for _, e, _ in planos)
    tempos += [ini + (fim - ini) * (k + 0.5) / 26 for k in range(26)]
    melhor = None
    for t in tempos:
        plano = next((pl for pl in planos if pl[0] <= t <= pl[1]), None) \
            or min(planos, key=lambda pl: min(abs(pl[0] - t), abs(pl[1] - t)))
        t = min(max(t, plano[0] + 0.05), plano[1] - 0.05)
        img = ler_quadro(cap, t)
        if img is None:
            continue
        cw, ch, x, y = plano[2]
        img = img[y:y + ch, x:x + cw]
        rosto = achar_rosto(img)
        nitidez = cv2.Laplacian(cv2.cvtColor(cv2.resize(img, (540, 720)), cv2.COLOR_BGR2GRAY), cv2.CV_64F).var()
        texto = topo_da_legenda(img)
        nota = (rosto[2] / ch * 10 if rosto else 0) + min(nitidez, 400) / 400 - (20 if texto else 0)
        if melhor is None or nota > melhor[0]:
            melhor = (nota, img, texto, rosto)
    if melhor is None:
        return None
    if melhor[2]:
        # todo quadro tem legenda gravada: aproxima e corta a imagem acima dela
        _, img, texto, rosto = melhor
        h, w = img.shape[:2]
        nh = int(h * (texto - 0.01))
        nw = int(nh * 3 / 4)
        if rosto and nh > rosto[1] + rosto[2] * 0.6:
            x = int(max(0, min(w - nw, rosto[0] - nw / 2)))
            melhor = (0, img[0:nh, x:x + nw])
    img = Image.fromarray(cv2.cvtColor(melhor[1], cv2.COLOR_BGR2RGB))
    img = img.resize((1080, altura_final(*img.size)), Image.LANCZOS)
    capa = Image.new("RGB", (1080, 1920), "#" + MARINHO)
    capa.paste(img, (0, FAIXA))
    d = ImageDraw.Draw(capa)
    d.rectangle([0, FAIXA - 6, 1080, FAIXA], fill="#" + DOURADO)
    linhas = titulo_em_linhas(titulo)
    tam = 88
    while tam > 40:
        fonte = ImageFont.truetype(os.path.join(RECURSOS, "Poppins-Bold.ttf"), tam)
        if max(d.textlength(x, font=fonte) for x in linhas) <= 960:
            break
        tam -= 4
    y = 325 - len(linhas) * tam * 1.35 / 2
    for i, linha in enumerate(linhas):
        d.text(((1080 - d.textlength(linha, font=fonte)) / 2, y), linha, font=fonte,
               fill="#" + DOURADO if i == len(linhas) - 1 else "white")
        y += tam * 1.35
    saida = os.path.join(PASTA, f"capa_{n}.jpg")
    capa.save(saida, quality=92)
    return saida


# ---------------------------------------------------------------- capa nova (rosto recortado, balao e titulo grande)
def capa_nova(n, cap, palavras, planos, titulo, balao, nome, quantas=2):
    """Recorta a pessoa do fundo e monta a capa em pe. Devolve ate `quantas` opcoes, com fotos diferentes.
    Tudo que importa fica entre y=250 e y=1670, que e o que aparece na grade do perfil (3:4)."""
    import cv2
    import numpy as np
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont
    from rembg import new_session, remove
    soma = {}
    for s, e, jan in planos:
        soma[jan] = soma.get(jan, 0) + e - s
    principal = [pl for pl in planos if pl[2] == max(soma, key=soma.get)]
    dentro = lambda t: any(s <= t <= e for s, e, _ in principal)
    tempos = [((p["e"] + q["s"]) / 2, 0.5) for p, q in zip(palavras, palavras[1:]) if q["s"] - p["e"] > 0.12]
    ini, fim = min(s for s, _, _ in principal), max(e for _, e, _ in principal)
    tempos += [(ini + (fim - ini) * (k + 0.5) / 60, 0) for k in range(60)]
    fotos = []
    for t, bonus in tempos:
        img = ler_quadro(cap, t) if dentro(t) else None
        r = achar_rosto(img, completo=True) if img is not None else None
        if r is None:
            continue
        x, y, w, h = [int(v) for v in r[:4]]
        olho1, olho2, nariz = r[4:6], r[6:8], r[8:10]
        rosto = img[max(0, y):y + h, max(0, x):x + w]
        if h < 60 or rosto.size == 0:
            continue
        cinza = cv2.resize(cv2.cvtColor(rosto, cv2.COLOR_BGR2GRAY), (200, 260))
        nitido = cv2.Laplacian(cinza, cv2.CV_64F).var()
        lado = abs(nariz[0] - (olho1[0] + olho2[0]) / 2) / w        # 0 = de frente
        torto = abs(olho1[1] - olho2[1]) / w
        # olho aberto tem branco e preto perto um do outro
        abertura = 0
        for ox, oy in (olho1, olho2):
            m = int(w * 0.1)
            pedaco = img[max(0, int(oy) - m // 2):int(oy) + m // 2 + 1, max(0, int(ox) - m):int(ox) + m + 1]
            abertura += float(np.std(pedaco)) / 2 if pedaco.size else 0
        # boca aberta deixa uma mancha escura entre os cantos da boca
        b1, b2 = r[10:12], r[12:14]
        bx, by, bl = (b1[0] + b2[0]) / 2, (b1[1] + b2[1]) / 2, max(4, abs(b1[0] - b2[0]) * 0.3)
        boca = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)[max(0, int(by - h * 0.05)):int(by + h * 0.09),
                                                    max(0, int(bx - bl)):int(bx + bl)]
        escuro = float((boca < 0.38 * np.median(cinza)).mean()) if boca.size else 1
        bonus -= 5 * escuro
        fotos.append([t, nitido, lado, torto, abertura, bonus, (x, y, w, h), img])
    if not fotos:
        return []
    mn, ma = max(f[1] for f in fotos), max(f[4] for f in fotos)
    nota = lambda f: 1.3 * f[1] / mn + 1.2 * f[4] / (ma or 1) + f[5] - 4 * f[2] - 2 * f[3]
    escolhidas = []
    for f in sorted(fotos, key=nota, reverse=True):
        if all(abs(f[0] - g[0]) > 2 for g in escolhidas):
            escolhidas.append(f)
        if len(escolhidas) == quantas:
            break
    sessao = new_session("isnet-general-use")
    navy, ouro = tuple(bytes.fromhex(MARINHO)), tuple(bytes.fromhex(DOURADO))
    anton, pop = os.path.join(RECURSOS, "Anton-Regular.ttf"), os.path.join(RECURSOS, "Poppins-Bold.ttf")

    def cabe(d, txt, arq, larg, tam):
        while tam > 30 and d.textlength(txt, font=ImageFont.truetype(arq, tam)) > larg:
            tam -= 3
        return ImageFont.truetype(arq, tam)

    L, A, saidas = 1080, 1920, []
    for k, f in enumerate(escolhidas, 1):
        x, y, w, h = f[6]
        foto = Image.fromarray(cv2.cvtColor(f[7], cv2.COLOR_BGR2RGB))
        m = int(h * 2.6)          # so a regiao da pessoa, pra o recorte nao pegar grafico nem objeto
        caixa = (max(0, x + w // 2 - m), max(0, y - h), min(foto.width, x + w // 2 + m), min(foto.height, y + int(h * 3.4)))
        foto = foto.crop(caixa)
        masc = remove(foto, session=sessao, only_mask=True, post_process_mask=True)
        esc = 480 / h
        novo = (int(foto.width * esc), int(foto.height * esc))
        foto = foto.resize(novo, Image.LANCZOS).filter(ImageFilter.UnsharpMask(2.2, 70, 2))
        masc = masc.resize(novo, Image.LANCZOS).filter(ImageFilter.GaussianBlur(2))
        pos = (int(540 - (x + w / 2 - caixa[0]) * esc), int(625 - (y - caixa[1]) * esc))
        M = Image.new("L", (L, A)); M.paste(masc, pos)
        F = Image.new("RGB", (L, A), navy)
        luz = Image.radial_gradient("L").resize((1500, 1500)).point(lambda v: max(0, 150 - v))
        c = Image.new("L", (L, A)); c.paste(luz, (-210, 200))
        F.paste(Image.new("RGB", (L, A), (38, 66, 128)), (0, 0), c)
        F.paste(Image.new("RGB", (L, A), ouro), (0, 0), M.filter(ImageFilter.GaussianBlur(24)).point(lambda v: int(v * .6)))
        frente = Image.new("RGB", (L, A))
        frente.paste(ImageEnhance.Contrast(ImageEnhance.Brightness(foto).enhance(1.07)).enhance(1.05), pos)
        F.paste(frente, (0, 0), M)
        g = Image.new("L", (1, A))
        for yy in range(A):
            g.putpixel((0, yy), int(max(0, min(1, (yy - 1170) / 150)) * 252))
        F.paste(Image.new("RGB", (L, A), navy), (0, 0), g.resize((L, A)))
        if balao:
            S, (x0, y0, x1, y1) = 2, (165, 275, 915, 505)
            b = Image.new("RGBA", (L * S, A * S)); d = ImageDraw.Draw(b)
            for cor, e in (((10, 10, 10, 255), 8 * S), ((255, 255, 255, 255), 0)):
                d.polygon([(745 * S + e * .5, 585 * S + e * 1.8), ((x1 - 260) * S - e * 1.3, (y1 - 30) * S),
                           ((x1 - 140) * S + e * 1.3, (y1 - 30) * S)], fill=cor)
                d.rounded_rectangle((x0 * S - e, y0 * S - e, x1 * S + e, y1 * S + e), radius=70 * S, fill=cor)
            b = b.resize((L, A), Image.LANCZOS); F.paste(b, (0, 0), b)
        d = ImageDraw.Draw(F)
        if balao:
            ls = [t.strip().upper() for t in balao.split("/")]
            alt = (y1 - y0 - 36) / len(ls)
            for i, t in enumerate(ls):
                d.text((540, y0 + 18 + alt * (i + .5)), t, font=cabe(d, t, pop, x1 - x0 - 80, int(alt * .88)),
                       fill=(196, 20, 28) if i == len(ls) - 1 else (15, 15, 15), anchor="mm")
        ls = [t.upper() for t in titulo_em_linhas(titulo)][:3]
        centros, tam = {1: ([1440], 230), 2: ([1345, 1530], 200), 3: ([1320, 1450, 1585], 135)}[len(ls)]
        for i, (t, yy) in enumerate(zip(ls, centros)):
            d.text((540, yy), t, font=cabe(d, t, anton, 980, tam), fill=ouro if i == len(ls) - 1 else "white",
                   stroke_width=9, stroke_fill="black", anchor="mm")
        if nome:
            f34 = ImageFont.truetype(pop, 34); lg = d.textlength(nome.upper(), font=f34)
            d.rounded_rectangle((540 - lg / 2 - 24, 1186, 540 + lg / 2 + 24, 1244), 10, fill=ouro)
            d.text((540, 1215), nome.upper(), font=f34, fill=navy, anchor="mm")
        arq = os.path.join(PASTA, f"capa_nova_{n}_{k}.jpg")
        F.save(arq, quality=95)
        saidas.append(arq)
    return saidas


# ---------------------------------------------------------------- 5. Telegram
def telegram(metodo, dados, arquivo=None, campo=None):
    import requests
    token = os.environ.get("TELEGRAM_TOKEN", "").strip()
    chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat:
        log("Sem Telegram no cofre: os cortes nao foram entregues. Confira os segredos.")
        return False
    url = f"https://api.telegram.org/bot{token}/{metodo}"
    for tentativa in range(1, 5):
        try:
            if arquivo:
                with open(arquivo, "rb") as f:
                    r = requests.post(url, data={**dados, "chat_id": chat}, files={campo: f}, timeout=300)
            else:
                r = requests.post(url, data={**dados, "chat_id": chat}, timeout=60)
            ok = r.json().get("ok")
            if not ok:
                log("Telegram recusou: " + r.text[:300])
            else:
                log(f"Telegram: {metodo} enviado.")
            return ok
        except Exception as e:
            log(f"Telegram: {metodo} falhou na tentativa {tentativa} ({type(e).__name__}).")
            time.sleep(5 * tentativa)
    return False


# ---------------------------------------------------------------- corte longo e deitado
def localizar_frases(frases, falas):
    """Mostra em que minuto do video longo esta cada fala de corte curto."""
    from procurar_original import achar, limpar
    palavras = [(p["s"], w) for f in frases for p in f["palavras"] for w in limpar(p["w"])]
    linhas = []
    for fala in [x.strip() for x in re.split(r"[|\n]+", falas) if x.strip()]:
        nota, t = achar(fala, palavras)
        onde = f"esta em {mmss(t)}" if nota >= 0.5 else f"NAO achei (mais parecido em {mmss(t)})"
        linhas.append(f"{onde} ({nota:.0%}): {fala[:120]}")
    return linhas


def montar_horizontal(n, pedacos):
    """Um video deitado, tela cheia. Com mais de um pedaco, escurece de leve na passagem."""
    arq = os.path.join(PASTA, f"corte_longo_{n}.mp4")
    entradas, filtros = [], []
    for i, (a, b) in enumerate(pedacos):
        d = b - a
        entradas += ["-ss", f"{a:.3f}", "-t", f"{d:.3f}", "-i", VIDEO]
        v = f"fade=t=in:d=0.3:color=0x{MARINHO}," if i else ""
        if i < len(pedacos) - 1:
            v += f"fade=t=out:st={d - 0.3:.3f}:d=0.3:color=0x{MARINHO},"
        filtros.append(f"[{i}:v:0]fps=30,scale=1920:1080:force_original_aspect_ratio=decrease,"
                       f"pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=0x{MARINHO},setsar=1,{v}format=yuv420p[v{i}]")
        filtros.append(f"[{i}:a:0]aresample=48000,aformat=channel_layouts=stereo,afade=t=in:d=0.1,"
                       f"afade=t=out:st={max(0, d - 0.3):.3f}:d=0.3[a{i}]")
    filtros.append("".join(f"[v{i}][a{i}]" for i in range(len(pedacos)))
                   + f"concat=n={len(pedacos)}:v=1:a=1[v][ac];[ac]loudnorm=I=-14:TP=-1.5:LRA=11[a]")
    rodar(["ffmpeg", "-y", *entradas, "-filter_complex", ";".join(filtros), "-map", "[v]", "-map", "[a]",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-maxrate", "5M", "-bufsize", "10M",
           "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-map_metadata", "-1", "-movflags", "+faststart", arq])
    return arq


def montar_leve(arq, dur):
    """Versao 720p que cabe nos 50 MB do Telegram."""
    saida = arq.replace("corte_longo", "corte_leve") if "corte_longo" in arq else arq.replace(".mp4", "_leve.mp4")
    kbps = max(150, int(43 * 8000 / dur) - 96)
    rodar(["ffmpeg", "-y", "-i", arq, "-vf", "scale=trunc(iw/3)*2:trunc(ih/3)*2,fps=30", "-c:v", "libx264", "-preset", "veryfast",
           "-b:v", f"{kbps}k", "-maxrate", f"{int(kbps * 1.2)}k", "-bufsize", f"{kbps * 2}k",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", saida])
    return saida


def main_horizontal(manuais):
    total = duracao(VIDEO)
    grupos = [trechos_manuais(g.replace("+", ",")) for g in re.split(r"[,;\n]+", manuais) if "-" in g]
    if not grupos:
        sys.exit("O corte horizontal precisa dos TRECHOS, ex: 10:00-20:00 ou 10:00-14:00+20:00-25:00")
    for n, pedacos in enumerate(grupos, 1):
        pedacos = [(a, min(b, total)) for a, b in pedacos]
        if any(b <= a for a, b in pedacos):
            sys.exit(f"Trecho {n} esta fora do video, que tem {mmss(total)}.")
        onde = " + ".join(f"{mmss(a)}-{mmss(b)}" for a, b in pedacos)
        log(f"Montando o corte longo {n} ({onde})...")
        arq = montar_horizontal(n, pedacos)
        dur, mb = duracao(arq), os.path.getsize(arq) / 1e6
        texto = f"Corte longo {n} · {onde} do original · {mmss(dur)} · {mb:.0f} MB"
        if mb < 49:
            telegram("sendVideo", {"caption": texto, "supports_streaming": "true",
                                   "width": "1920", "height": "1080"}, arq, "video")
        else:
            leve = montar_leve(arq, dur)
            telegram("sendVideo", {"caption": texto + "\nVersão leve (720p), pra caber no Telegram.", "supports_streaming": "true",
                                   "width": "1280", "height": "720"}, leve, "video")


# ---------------------------------------------------------------- principal
def main():
    link = os.environ.get("LINK", "").strip()
    if not link:
        sys.exit("Faltou o LINK do video.")
    qtd = int(os.environ.get("QUANTIDADE") or 5)
    dmin = float(os.environ.get("DUR_MIN") or 15)
    dmax = float(os.environ.get("DUR_MAX") or 60)
    manuais = os.environ.get("TRECHOS", "").strip()
    usar_gancho = os.environ.get("GANCHO", "nao").strip().lower() in ("sim", "s", "yes")
    modelo = os.environ.get("MODELO", "small").strip() or "small"

    modo = (os.environ.get("MODO") or "cortar").strip().lower()

    baixar(link)
    log(f"Video com {mmss(duracao(VIDEO))}.")
    if modo == "horizontal":
        main_horizontal(manuais)
        log("Pronto!")
        return
    if modo != "transcrever":
        fins = [b for _, b in trechos_manuais(manuais.replace("+", ","))]
        aliviar(max(fins) + 5 if fins else None)
    titulos = [t.strip() for t in os.environ.get("TITULOS", "").split("|")]
    frases = transcrever(modelo, trechos_manuais(manuais.replace("+", ",")) if manuais else None)
    frases = corrigir(frases, os.environ.get("CORRECOES", ""))
    if not frases:
        sys.exit("O Whisper nao achou fala nesse video.")
    if modo == "transcrever":
        linhas = localizar_frases(frases, os.environ.get("FRASES", ""))
        with open(os.path.join(PASTA, "resumo.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(linhas) or "So transcricao.")
        log("\n".join(linhas))
        log("=== TRANSCRICAO ===")
        for fr in frases:
            log(f"[{mmss(fr['s'])}-{mmss(fr['e'])}] {fr['texto']}")
            if manuais:   # tempo de cada palavra, pra acertar o ponto do corte
                log("   " + " ".join(f"{p['w']}({p['s']:.1f})" for p in fr["palavras"]))
        log("=== FIM ===")
        telegram("sendMessage", {"text": "📝 Transcrição pronta. Nada foi cortado ainda: "
                                 "falta escolher os trechos no chat."})
        log("Pronto!")
        return

    if manuais:
        trechos, frases = tirar_buracos(frases, manuais)
        trechos = [(a, fechar_frase(frases, a, b)) for a, b in trechos]
    else:
        trechos = escolher_trechos(frases, qtd, dmin, dmax)
    log("Trechos: " + ", ".join(f"{mmss(a)}-{mmss(b)}" for a, b in trechos))

    telegram("sendMessage", {"text": f"✂️ Robô de cortes: {len(trechos)} corte(s) saindo do forno..."})
    resumo, rascunhos = [], []
    lista = lambda nome: [p.strip() for p in os.environ.get(nome, "").split("|")]
    posts, abres, fechas, baloes = lista("POSTS"), lista("ABRE"), lista("FECHA"), lista("BALOES")
    for n, (a, b) in enumerate(trechos, 1):
        log(f"Montando o corte {n} ({mmss(a)}-{mmss(b)})...")
        arq, dur, inicio, tem_gancho, titulo, capa = montar_corte(
            n, a, b, frases, usar_gancho, titulos[n - 1] if n <= len(titulos) else "",
            baloes[n - 1] if n <= len(baloes) else "")
        for k, c in enumerate(capa, 1):     # documento: o Telegram nao estraga a qualidade da imagem
            telegram("sendDocument", {"caption": f"Capa do corte {n}" + (f", opcao {k}" if len(capa) > 1 else "")}, c, "document")
        abre, fecha = abres[n - 1] if n <= len(abres) else "", fechas[n - 1] if n <= len(fechas) else ""
        por_textos(arq, abre, fecha)
        dur += TEMPO_FECHA if fecha else 0
        mb = os.path.getsize(arq) / 1e6
        legenda = (f"Corte {n} · trecho {mmss(a)}-{mmss(b)} do original · {dur:.0f}s"
                   f"{' · com gancho' if tem_gancho else ''}\nTítulo: {titulo}\nComeça com: \"{inicio[:200]}\"")
        resumo.append(legenda)
        rascunhos.append({"n": n, "arq": arq, "titulo": titulo, "post": posts[n - 1] if n <= len(posts) else ""})
        if mb < 49:
            telegram("sendVideo", {"caption": legenda, "supports_streaming": "true",
                                   "width": "1080", "height": "1920"}, arq, "video")
        else:
            telegram("sendVideo", {"caption": legenda, "supports_streaming": "true",
                                   "width": "720", "height": "1280"}, montar_leve(arq, dur), "video")
        if n <= len(posts) and posts[n - 1] and os.environ.get("TIKTOK") != "sim":
            telegram("sendMessage", {"text": posts[n - 1]})     # legenda do post, facil de copiar
    telegram("sendDocument", {"caption": "Transcrição completa, com os tempos. Se quiser outros "
                              "trechos, me manda que eu escolho."},
             os.path.join(PASTA, "transcricao.txt"), "document")
    with open(os.path.join(PASTA, "resumo.txt"), "w", encoding="utf-8") as f:
        f.write("\n\n".join(resumo))
    with open(os.path.join(PASTA, "rascunho.json"), "w", encoding="utf-8") as f:
        json.dump(rascunhos, f, ensure_ascii=False)
    log("Pronto!")


if __name__ == "__main__":
    main()
