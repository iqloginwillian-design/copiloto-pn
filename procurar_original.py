# -*- coding: utf-8 -*-
"""
Procura o episodio original de um corte
---------------------------------------
Entra com as frases do corte (ou o link do corte) e com o canal do YouTube.
Lista os videos longos do canal, le a legenda publica de cada um e mostra em
qual episodio e em que minuto esta a fala. Nao baixa nenhum video do canal.

Se o YouTube recusar o acesso, o robo para e avisa. Ele nao tenta burlar.

Configuracao:
  FRASES     falas dos cortes, uma por linha ou separadas por |
  LINK       opcional: link do corte no Google Drive (o robo transcreve)
  CANAL      endereco do canal, ex: https://www.youtube.com/@canal.conselheiro
  MIN_MIN    so olha videos com pelo menos tantos minutos (padrao 4)
  MAX_VIDEOS quantos videos olhar, do mais novo pro mais antigo (padrao 150)
"""
import glob
import json
import os
import re
import subprocess
import sys
import time
import unicodedata

SAIDA = "saida"
LEGENDAS = "legendas"
RECUSA = re.compile(r"confirm you.re not a bot|HTTP Error 429|Too Many Requests|HTTP Error 403", re.I)


def limpar(txt):
    txt = "".join(c for c in unicodedata.normalize("NFD", txt.lower()) if unicodedata.category(c) != "Mn")
    return re.findall(r"[a-z0-9]+", txt)


def mmss(t):
    t = int(t)
    return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60}:{t % 60:02d}"


def ytdlp(*args):
    return subprocess.run(["yt-dlp", "--no-warnings", *args], capture_output=True, text=True)


def listar(canal, minimo, maximo):
    videos, vistos = [], set()
    for aba in ("videos", "streams"):
        r = ytdlp("--flat-playlist", "-J", "--playlist-end", str(maximo), f"{canal.rstrip('/')}/{aba}")
        if r.returncode != 0:
            print(f"Aba {aba}: {r.stderr.strip()[-300:]}", flush=True)
            continue
        for v in json.loads(r.stdout).get("entries") or []:
            if v and v["id"] not in vistos and (v.get("duration") or 0) >= minimo * 60:
                vistos.add(v["id"])
                videos.append({"id": v["id"], "titulo": v.get("title") or "", "dur": v["duration"]})
    return videos[:maximo]


def legenda(vid):
    """Devolve (palavras, motivo). palavras = [(tempo, palavra)]"""
    os.makedirs(LEGENDAS, exist_ok=True)
    pronto = os.path.join(LEGENDAS, vid + ".json")
    if os.path.exists(pronto):
        with open(pronto, encoding="utf-8") as f:
            return json.load(f), ""
    r = ytdlp("--skip-download", "--write-subs", "--write-auto-subs", "--sub-langs", "pt,pt-BR,pt-orig",
              "--sub-format", "json3", "-o", os.path.join(LEGENDAS, "%(id)s.%(ext)s"),
              f"https://www.youtube.com/watch?v={vid}")
    arquivos = glob.glob(os.path.join(LEGENDAS, glob.escape(vid) + ".*.json3"))
    if not arquivos:
        if RECUSA.search(r.stderr):
            return None, "recusado"
        return None, "sem legenda"
    with open(arquivos[0], encoding="utf-8") as f:
        eventos = json.load(f).get("events") or []
    palavras = []
    for ev in eventos:
        for s in ev.get("segs") or []:
            t = (ev.get("tStartMs", 0) + s.get("tOffsetMs", 0)) / 1000
            palavras += [(t, w) for w in limpar(s.get("utf8", ""))]
    for a in arquivos:
        os.remove(a)
    with open(pronto, "w", encoding="utf-8") as f:
        json.dump(palavras, f)
    return palavras, ""


def achar(frase, palavras):
    """Semelhanca de 0 a 1 entre a fala do corte e a melhor janela do episodio, e o tempo dela."""
    alvo = limpar(frase)
    if len(alvo) < 5 or len(palavras) < 5:
        return 0.0, 0.0
    pares = {(a, b) for a, b in zip(alvo, alvo[1:])}
    texto = [w for _, w in palavras]
    marcas = [i for i, p in enumerate(zip(texto, texto[1:])) if p in pares]
    janela = int(len(alvo) * 1.5) + 4
    melhor = (0.0, 0.0)
    for i in marcas:
        achados = {p for p in zip(texto[i:i + janela], texto[i + 1:i + janela]) if p in pares}
        nota = len(achados) / len(pares)
        if nota > melhor[0]:
            melhor = (nota, palavras[i][0])
    return melhor


def frases_do_link(link):
    import cortes
    cortes.baixar(link)
    return [" ".join(f["texto"] for f in cortes.transcrever(os.environ.get("MODELO") or "small"))]


def main():
    os.makedirs(SAIDA, exist_ok=True)
    frases = [f.strip() for f in re.split(r"[|\n]+", os.environ.get("FRASES", "")) if f.strip()]
    link = os.environ.get("LINK", "").strip()
    if link:
        frases += frases_do_link(link)
    if not frases:
        sys.exit("Faltou a fala do corte (FRASES) ou o LINK dele.")
    canal = os.environ.get("CANAL", "").strip()
    videos = listar(canal, float(os.environ.get("MIN_MIN") or 4), int(os.environ.get("MAX_VIDEOS") or 150))
    print(f"{len(videos)} videos longos na lista.", flush=True)
    if not videos:
        sys.exit("O YouTube nao entregou a lista de videos desse canal.")

    melhores = {i: [] for i in range(len(frases))}
    lidos = recusas = sem = 0
    for v in videos:
        palavras, motivo = legenda(v["id"])
        if palavras is None:
            recusas += motivo == "recusado"
            sem += motivo != "recusado"
            if recusas >= 3:
                print("O YouTube recusou a leitura das legendas. Parando por aqui.", flush=True)
                break
        else:
            lidos += 1
            for i, fr in enumerate(frases):
                nota, t = achar(fr, palavras)
                melhores[i].append((nota, t, v))
        time.sleep(1.5)

    linhas = [f"Lista: {len(videos)} videos | legendas lidas: {lidos} | sem legenda: {sem} | recusados: {recusas}", ""]
    for i, fr in enumerate(frases):
        linhas.append("FALA: " + fr[:140])
        for nota, t, v in sorted(melhores[i], key=lambda x: -x[0])[:3]:
            certeza = "ACHEI" if nota >= 0.6 else "talvez" if nota >= 0.35 else "fraco"
            linhas.append(f"  {certeza} {nota:.0%} | {v['titulo']} | {mmss(t)} de {mmss(v['dur'])} | "
                          f"https://www.youtube.com/watch?v={v['id']}&t={int(t)}s")
        linhas.append("")
    linhas.append("VIDEOS DO CANAL:")
    linhas += [f"  {mmss(v['dur'])} | {v['titulo']} | {v['id']}" for v in videos]
    with open(os.path.join(SAIDA, "original.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(linhas))
    print("\n".join(linhas), flush=True)
    if not lidos:
        sys.exit("Nenhuma legenda pode ser lida.")


if __name__ == "__main__":
    main()
