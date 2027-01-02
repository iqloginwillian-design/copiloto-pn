"""Publica os cortes prontos como Reels no Instagram (API oficial, Unified Login).
Segredo: IG_TOKEN (gerado no painel do app da Meta)."""
import json, os, sys, time
import requests
from tiktok_rascunho import Erro, avisar, seg

API = os.environ.get("IG_API", "https://graph.facebook.com")
LISTA = os.path.join("saida", "rascunho.json")
POR_VEZ = 5
CONTA = os.environ.get("IG_USER_ID") or "17841435068484741"  # @cortes.negcio (numero publico, nao e senha)


def pedir(metodo, caminho, **dados):
    r = requests.request(metodo, f"{API}/{caminho}", timeout=90,
                         headers={"Authorization": f"Bearer {seg('IG_TOKEN')}"},
                         **({"params": dados} if metodo == "GET" else {"data": dados})).json()
    if "error" in r:
        e = r["error"]
        if e.get("code") == 190:
            raise Erro("a chave venceu ou foi cancelada. Precisa gerar outra.")
        if e.get("code") in (10, 200):
            raise Erro("falta permissão pra publicar nessa conta.")
        raise Erro(f"o Instagram recusou ({e.get('code')}: {str(e.get('error_user_msg') or e.get('message'))[:180]})")
    return r


def publicar(arq, legenda, so_teste=False, capa_ms=1500, capa_url=""):
    capa = {"cover_url": capa_url} if capa_url else {"thumb_offset": str(capa_ms)}
    c = pedir("POST", f"{CONTA}/media", media_type="REELS", upload_type="resumable",
              caption=legenda[:2200], share_to_feed="true", **capa)
    tam = os.path.getsize(arq)
    with open(arq, "rb") as f:
        u = requests.post(c["uri"], data=f, timeout=900, headers={
            "Authorization": f"OAuth {seg('IG_TOKEN')}", "offset": "0", "file_size": str(tam)})
    if u.status_code != 200 or not u.json().get("success", True):
        raise Erro(f"o envio do vídeo falhou (código {u.status_code}).")
    for _ in range(40):
        s = pedir("GET", c["id"], fields="status_code,status")
        if s.get("status_code") == "FINISHED":
            break
        if s.get("status_code") in ("ERROR", "EXPIRED"):
            raise Erro(f"o Instagram não processou o vídeo ({str(s.get('status'))[:150]}).")
        time.sleep(float(os.environ.get("IG_ESPERA", "15")))
    else:
        raise Erro("o Instagram demorou demais pra processar. Nada foi publicado.")
    if so_teste:
        return "video aceito e processado; NADA foi publicado"
    # daqui pra frente nao tenta de novo: repetir poderia publicar duas vezes
    p = pedir("POST", f"{CONTA}/media_publish", creation_id=c["id"])
    try:
        return pedir("GET", p["id"], fields="permalink").get("permalink", "")
    except (Erro, requests.RequestException, ValueError):
        return ""


def main():
    if not os.path.exists(LISTA):
        print("Nenhum corte pra postar."); return
    if not seg("IG_TOKEN"):
        avisar("⚠️ Instagram: a conta ainda não foi ligada. Os vídeos estão aqui no Telegram."); sys.exit(1)
    falhou = False
    for it in json.load(open(LISTA, encoding="utf-8"))[:POR_VEZ]:
        if not it.get("post"):
            falhou = True
            avisar(f"⚠️ Corte {it['n']} não foi pro Instagram: faltou a legenda com as marcações."); continue
        try:
            link = publicar(it["arq"], it["post"])
            avisar(f"✅ Corte {it['n']} ({it['titulo']}) publicado no Instagram. {link}".strip())
        except (Erro, requests.RequestException, ValueError, KeyError) as e:
            falhou = True
            avisar(f"⚠️ Corte {it['n']}, Instagram: " + (str(e) if isinstance(e, Erro) else
                   "a conexão caiu. Confere no perfil se ele saiu antes de tentar de novo."))
    sys.exit(1 if falhou else 0)


if __name__ == "__main__":
    main()
