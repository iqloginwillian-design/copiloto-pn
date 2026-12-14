# -*- coding: utf-8 -*-
"""
Robo de Cortes do Willian
--------------------------
1. Baixa o video longo da campanha (link do YouTube, do Google Drive ou arquivo no repositorio).
2. Transcreve com o Whisper (palavra por palavra, em portugues).
3. Escolhe os melhores trechos (ou usa os trechos que voce mandar).
4. Monta cada corte: vertical 1080x1920, sem as pausas, com legenda grande
   e, se quiser, com o gancho no comeco (a frase mais forte do trecho repetida no inicio).
   Faz tambem uma capa vertical pra cada corte, com o gancho escrito grande.
5. Manda os cortes e a transcricao no seu Telegram. Postar fica com voce.

Configuracao (vem do GitHub, na tela do "Run workflow"):
  LINK        link do video ou caminho do arquivo no repositorio
  QUANTIDADE  quantos cortes (padrao 3)
  DUR_MIN     duracao minima de cada corte, em segundos (padrao 20)
  DUR_MAX     duracao maxima, em segundos (padrao 50)
  TRECHOS     opcional: trechos escolhidos na mao, ex: "1:23-2:05, 10:00-10:40"
  GANCHO      "sim" ou "nao" (padrao sim)
  MODELO      modelo do Whisper: base, small ou medium (padrao small)
  TELEGRAM_TOKEN / TELEGRAM_CHAT_ID  (do cofre do GitHub)
"""
import json
import os
import re
import subprocess
import sys
import unicodedata

PASTA = "saida"
VIDEO = os.path.join(PASTA, "video_original.mp4")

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
    if "drive.google.com" in link:
        log("Baixando do Google Drive...")
        rodar(["gdown", "--fuzzy", link, "-O", VIDEO])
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


# ---------------------------------------------------------------- 2. transcrever
def transcrever(modelo_nome):
    from faster_whisper import WhisperModel
    log(f"Transcrevendo com o Whisper '{modelo_nome}' (pode levar uns minutos)...")
    modelo = WhisperModel(modelo_nome, device="cpu", compute_type="int8")
    segs, info = modelo.transcribe(VIDEO, language="pt", word_timestamps=True,
                                   vad_filter=True, beam_size=5)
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
    primeira = sem_acento(frases[0]["palavras"][0]["w"].lower()).strip(",.!?")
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


def escrever_legenda(caminho, palavras, pedacos):
    """pedacos = lista de (inicio_original, fim_original) na ordem em que aparecem no corte."""
    eventos = []
    ofs = 0.0
    for s, e in pedacos:
        dentro = [p for p in palavras if s <= (p["s"] + p["e"]) / 2 <= e]
        # grupos de ate 3 palavras, quebrando na pontuacao
        grupos, atual = [], []
        for p in dentro:
            atual.append(p)
            if len(atual) == 3 or re.search(r"[.!?,]$", p["w"]):
                grupos.append(atual)
                atual = []
        if atual:
            grupos.append(atual)
        for g in grupos:
            textos = [re.sub(r"[{}\\]", "", p["w"]).upper() for p in g]
            for k, p in enumerate(g):
                ini = ofs + max(0.0, p["s"] - s)
                fim = ofs + (min(g[k + 1]["s"], e) - s if k + 1 < len(g) else min(p["e"] + 0.25, e) - s)
                if fim <= ini:
                    continue
                linha = " ".join(("{\\c&H00E5FF&}" + w + "{\\c&HFFFFFF&}") if i == k else w
                                 for i, w in enumerate(textos))
                eventos.append((ini, fim, linha))
        ofs += e - s
    cab = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Corte,DejaVu Sans,86,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,7,2,2,70,70,560,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    with open(caminho, "w", encoding="utf-8") as f:
        f.write(cab)
        for ini, fim, txt in eventos:
            f.write(f"Dialogue: 0,{cor_ass(ini)},{cor_ass(fim)},Corte,,0,0,0,,{txt}\n")


def montar_corte(n, a, b, frases, usar_gancho):
    palavras = palavras_entre(frases, a, b)
    pedacos = tirar_pausas(palavras, a, b)
    gancho = achar_gancho(frases, a, b) if usar_gancho else None
    if gancho:
        pedacos = tirar_pausas(palavras_entre(frases, gancho["s"], gancho["e"]),
                               gancho["s"] - 0.05, gancho["e"] + 0.1) + pedacos
    leg = os.path.join(PASTA, f"corte_{n}.ass")
    escrever_legenda(leg, palavras, pedacos)

    # recorta so o necessario do video (rapido) e monta tudo num filtro so
    ini_arq = max(0.0, min(s for s, _ in pedacos) - 1)
    fim_arq = max(e for _, e in pedacos) + 1
    k = len(pedacos)
    filtros = [f"[0:v]split={k}" + "".join(f"[vi{i}]" for i in range(k)),
               f"[0:a]asplit={k}" + "".join(f"[ai{i}]" for i in range(k))]
    for i, (s, e) in enumerate(pedacos):
        s0, e0 = s - ini_arq, e - ini_arq
        filtros.append(f"[vi{i}]trim=start={s0:.3f}:end={e0:.3f},setpts=PTS-STARTPTS[v{i}]")
        filtros.append(f"[ai{i}]atrim=start={s0:.3f}:end={e0:.3f},asetpts=PTS-STARTPTS[a{i}]")
    filtros.append("".join(f"[v{i}][a{i}]" for i in range(k)) + f"concat=n={k}:v=1:a=1[vc][ac]")
    # vertical: fundo desfocado (feito pequeno, mais rapido) + video inteiro no meio
    filtros.append("[vc]fps=30,split[f1][f2]")
    filtros.append("[f1]scale=270:480:force_original_aspect_ratio=increase,crop=270:480,"
                   "boxblur=8:2,eq=brightness=-0.12,scale=1080:1920[fundo]")
    filtros.append("[f2]scale=1080:-2[frente]")
    leg_ff = leg.replace("\\", "/").replace(":", "\\:")
    filtros.append(f"[fundo][frente]overlay=(W-w)/2:(H-h)/2-180,ass='{leg_ff}'[vf]")
    saida = os.path.join(PASTA, f"corte_{n}.mp4")
    rodar(["ffmpeg", "-y", "-ss", f"{ini_arq:.3f}", "-to", f"{fim_arq:.3f}", "-i", VIDEO,
           "-filter_complex", ";".join(filtros), "-map", "[vf]", "-map", "[ac]",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", saida])
    dur_final = sum(e - s for s, e in pedacos)
    texto_inicio = (gancho["texto"] if gancho else
                    " ".join(p["w"] for p in palavras[:14]))
    tempo_capa = (gancho["s"] + gancho["e"]) / 2 if gancho else pedacos[0][0] + 0.5
    return saida, dur_final, texto_inicio, bool(gancho), tempo_capa



# ---------------------------------------------------------------- capa
def fazer_capa(n, tempo, titulo):
    """Capa vertical 1080x1920: quadro do video + titulo grande em cima."""
    from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageEnhance
    quadro = os.path.join(PASTA, f"quadro_{n}.jpg")
    rodar(["ffmpeg", "-y", "-ss", f"{tempo:.2f}", "-i", VIDEO, "-frames:v", "1", "-q:v", "2", quadro])
    img = Image.open(quadro).convert("RGB")
    W, H = 1080, 1920
    esc = max(W / img.width, H / img.height)
    fundo = img.resize((int(img.width * esc / 4) + 1, int(img.height * esc / 4) + 1))
    fundo = fundo.filter(ImageFilter.GaussianBlur(6)).resize((int(img.width * esc), int(img.height * esc)))
    fundo = ImageEnhance.Brightness(fundo).enhance(0.6)
    fundo = fundo.crop(((fundo.width - W) // 2, (fundo.height - H) // 2,
                        (fundo.width - W) // 2 + W, (fundo.height - H) // 2 + H))
    frente = img.resize((W, int(img.height * W / img.width)))
    fundo.paste(frente, (0, (H - frente.height) // 2 + 120))
    d = ImageDraw.Draw(fundo)
    fonte_arq = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    texto = re.sub(r"\s+", " ", titulo.upper()).strip()
    palavras = texto.split()[:12]
    for tam in (110, 96, 84, 72):
        fonte = ImageFont.truetype(fonte_arq, tam)
        linhas, atual = [], ""
        for p in palavras:
            teste = (atual + " " + p).strip()
            if d.textlength(teste, font=fonte) <= W - 120:
                atual = teste
            else:
                linhas.append(atual)
                atual = p
        linhas.append(atual)
        if len(linhas) <= 4:
            break
    y = 230
    for i, linha in enumerate(linhas):
        cor = (255, 229, 0) if i == 0 else (255, 255, 255)
        x = (W - d.textlength(linha, font=fonte)) / 2
        d.text((x, y), linha, font=fonte, fill=cor, stroke_width=9, stroke_fill=(0, 0, 0))
        y += int(tam * 1.15)
    saida = os.path.join(PASTA, f"capa_{n}.jpg")
    fundo.save(saida, quality=90)
    return saida

# ---------------------------------------------------------------- 5. Telegram
def telegram(metodo, dados, arquivo=None, campo=None):
    import requests
    token = os.environ.get("TELEGRAM_TOKEN", "").strip()
    chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat:
        log("Sem Telegram no cofre: os cortes ficam so no GitHub (Artifacts).")
        return False
    url = f"https://api.telegram.org/bot{token}/{metodo}"
    try:
        if arquivo:
            with open(arquivo, "rb") as f:
                r = requests.post(url, data={**dados, "chat_id": chat}, files={campo: f}, timeout=300)
        else:
            r = requests.post(url, data={**dados, "chat_id": chat}, timeout=60)
        ok = r.json().get("ok")
        if not ok:
            log("Telegram recusou: " + r.text[:300])
        return ok
    except Exception as e:
        log(f"Erro no Telegram: {e}")
        return False


# ---------------------------------------------------------------- principal
def main():
    link = os.environ.get("LINK", "").strip()
    if not link:
        sys.exit("Faltou o LINK do video.")
    qtd = int(os.environ.get("QUANTIDADE") or 3)
    dmin = float(os.environ.get("DUR_MIN") or 20)
    dmax = float(os.environ.get("DUR_MAX") or 50)
    manuais = os.environ.get("TRECHOS", "").strip()
    usar_gancho = os.environ.get("GANCHO", "sim").strip().lower() not in ("nao", "não", "n", "no")
    modelo = os.environ.get("MODELO", "small").strip() or "small"

    baixar(link)
    log(f"Video com {mmss(duracao(VIDEO))}.")
    frases = transcrever(modelo)
    if not frases:
        sys.exit("O Whisper nao achou fala nesse video.")

    trechos = trechos_manuais(manuais) if manuais else escolher_trechos(frases, qtd, dmin, dmax)
    log("Trechos: " + ", ".join(f"{mmss(a)}-{mmss(b)}" for a, b in trechos))

    telegram("sendMessage", {"text": f"✂️ Robô de cortes: {len(trechos)} corte(s) saindo do forno..."})
    resumo = []
    for n, (a, b) in enumerate(trechos, 1):
        log(f"Montando o corte {n} ({mmss(a)}-{mmss(b)})...")
        arq, dur, inicio, tem_gancho, tempo_capa = montar_corte(n, a, b, frases, usar_gancho)
        try:
            capa = fazer_capa(n, tempo_capa, inicio)
            telegram("sendPhoto", {"caption": f"Capa do corte {n}"}, capa, "photo")
        except Exception as e:
            log(f"Nao consegui fazer a capa {n}: {e}")
        mb = os.path.getsize(arq) / 1e6
        legenda = (f"Corte {n} · trecho {mmss(a)}-{mmss(b)} do original · {dur:.0f}s"
                   f"{' · com gancho' if tem_gancho else ''}\nComeça com: \"{inicio[:200]}\"")
        resumo.append(legenda)
        if mb < 49:
            telegram("sendVideo", {"caption": legenda, "supports_streaming": "true",
                                   "width": "1080", "height": "1920"}, arq, "video")
        else:
            telegram("sendMessage", {"text": legenda + f"\n(Arquivo de {mb:.0f} MB: grande demais pro "
                                     "Telegram. Baixe no GitHub, em Actions > Artifacts.)"})
    telegram("sendDocument", {"caption": "Transcrição completa, com os tempos. Se quiser outros "
                              "trechos, me manda que eu escolho."},
             os.path.join(PASTA, "transcricao.txt"), "document")
    with open(os.path.join(PASTA, "resumo.txt"), "w", encoding="utf-8") as f:
        f.write("\n\n".join(resumo))
    log("Pronto!")


if __name__ == "__main__":
    main()
