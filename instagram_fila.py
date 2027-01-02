"""Publica a fila de cortes ja conferidos, um por vez, com intervalo.
Nao repete: pula legenda que ja esta no perfil. Para tudo no primeiro erro."""
import json, os, sys, time
import requests
import instagram_postar as ig

CAPAS = "https://raw.githubusercontent.com/iqloginwillian-design/copiloto-pn/ig-fila"
PASTA = os.environ.get("FILA", "fila")
LIMITE = int(os.environ.get("LIMITE") or 1)
INTERVALO = float(os.environ.get("INTERVALO_MIN") or 45) * 60


def chave(t):
    # o Instagram devolve a legenda sem o arroba
    return " ".join((t or "").replace("@", "").split())


def no_perfil():
    d = ig.pedir("GET", f"{ig.CONTA}/media", fields="caption,permalink,timestamp,media_product_type,thumbnail_url", limit="50")
    return {chave(m.get("caption")): m for m in d.get("data", [])}


def main():
    fila = json.load(open(os.path.join(PASTA, "fila.json"), encoding="utf-8"))
    feitos = 0
    try:
        ja = no_perfil()
        print(f"posts no perfil antes: {len(ja)}", flush=True)
        for k, m in list(ja.items())[:10]:
            print("perfil legenda:", m.get("media_product_type"), m.get("permalink"), repr(k), flush=True)
        for it in fila:
            if chave(it["post"]) in ja:
                print(f"{it['arq']}: ja estava no perfil", flush=True); continue
            if feitos >= LIMITE:
                break
            if feitos or os.environ.get("ESPERAR_ANTES") == "sim":
                time.sleep(INTERVALO)
            link = ig.publicar(os.path.join(PASTA, it["arq"]), it["post"], capa_ms=it["capa_ms"],
                               capa_url=f"{CAPAS}/{it['capa']}" if it.get("capa") else "")
            feitos += 1
            print(f"{it['arq']}: PUBLICADO {link}", flush=True)
            ig.avisar(f"✅ Instagram: \"{it['titulo']}\" publicado.\n{link}")
        time.sleep(20)
        ja = no_perfil()
        for it in fila:
            m = ja.get(chave(it["post"]))
            if m and m.get("thumbnail_url") and it.get("capa"):
                from PIL import Image, ImageChops, ImageStat
                um = Image.open(requests.get(m["thumbnail_url"], stream=True, timeout=60).raw).convert("L").resize((90, 160))
                dois = Image.open(os.path.join(PASTA, it["capa"])).convert("L").resize((90, 160))
                dif = ImageStat.Stat(ImageChops.difference(um, dois)).mean[0]
                print(f"capa de {it['arq']}: {'certa' if dif < 12 else 'DIFERENTE'} ({dif:.0f})", flush=True)
        faltam = [i["arq"] for i in fila if chave(i["post"]) not in ja]
        print("conferencia no perfil, faltam:", faltam or "nenhum", flush=True)
    except (ig.Erro, requests.RequestException, ValueError, KeyError) as e:
        msg = str(e) if isinstance(e, ig.Erro) else "a conexao caiu (" + type(e).__name__ + ")"
        print("PAROU:", msg, flush=True)
        ig.avisar(f"⚠️ Instagram: a fila parou. {msg}"); sys.exit(1)


if __name__ == "__main__":
    main()
