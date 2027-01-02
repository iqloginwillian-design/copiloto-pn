"""Manda os cortes prontos pro TikTok como RASCUNHO (aviso na caixa de entrada).
Quem publica e o Willian, no celular. API oficial: Content Posting API, video.upload.

O TikTok troca o refresh token a cada uso e invalida o antigo. Por isso o novo fica em
tiktok_chave.enc, criptografado com uma chave derivada do TIKTOK_CLIENT_SECRET.
"""
import base64, hashlib, json, os, subprocess, sys, time
import requests
from cryptography.fernet import Fernet, InvalidToken

API = os.environ.get("TIKTOK_API", "https://open.tiktokapis.com")
COFRE = "tiktok_chave.enc"
LISTA = os.path.join("saida", "rascunho.json")
MAX_PENDENTES = 5          # limite do TikTok: 5 rascunhos sem postar em 24 h
MB = 1024 * 1024


class Erro(Exception):
    pass


def seg(nome):
    return os.environ.get(nome, "").strip()


def esconder(v):
    if v and os.environ.get("GITHUB_ACTIONS"):
        print(f"::add-mask::{v}", flush=True)


def caixa():
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(b"rascunho:" + seg("TIKTOK_CLIENT_SECRET").encode()).digest()))


def marca():
    return hashlib.sha256(seg("TIKTOK_REFRESH_TOKEN").encode()).hexdigest()


def ler_refresh():
    """Usa o do cofre; se o segredo do GitHub mudou (login novo), vale o segredo."""
    if os.path.exists(COFRE):
        try:
            d = json.loads(caixa().decrypt(open(COFRE, "rb").read()))
            if d["origem"] == marca():
                return d["refresh"]
        except (InvalidToken, KeyError, ValueError):
            pass
    return seg("TIKTOK_REFRESH_TOKEN")


def guardar_refresh(novo):
    with open(COFRE, "wb") as f:
        f.write(caixa().encrypt(json.dumps({"refresh": novo, "origem": marca()}).encode()))
    if not os.environ.get("GITHUB_ACTIONS"):
        return True
    def git(*a):
        return subprocess.run(["git", *a], capture_output=True).returncode == 0
    git("config", "user.name", "robo-cortes")
    git("config", "user.email", "robo-cortes@users.noreply.github.com")
    git("add", COFRE)
    git("commit", "-m", "Chave do rascunho renovada (criptografada)", "--", COFRE)
    for i in range(6):
        if git("push", "origin", "HEAD:main"):
            return True
        git("pull", "--rebase", "--autostash", "origin", "main")
        time.sleep(2 * i)
    return False


def entrar():
    r = requests.post(f"{API}/v2/oauth/token/", timeout=60, data={
        "client_key": seg("TIKTOK_CLIENT_KEY"), "client_secret": seg("TIKTOK_CLIENT_SECRET"),
        "grant_type": "refresh_token", "refresh_token": ler_refresh()}).json()
    if "access_token" not in r:
        raise Erro(f"o TikTok não aceitou a chave ({r.get('error', 'sem detalhe')}). Precisa ligar a conta de novo.")
    esconder(r["access_token"]); esconder(r["refresh_token"])
    return r["access_token"], guardar_refresh(r["refresh_token"])


def pedacos(tam):
    """Ate 64 MB vai inteiro; acima disso, pedacos de 32 MB e o ultimo leva a sobra."""
    if tam <= 64 * MB:
        return tam, 1
    return 32 * MB, tam // (32 * MB)


def enviar(token, arq):
    tam = os.path.getsize(arq)
    ped, qtd = pedacos(tam)
    r = requests.post(f"{API}/v2/post/publish/inbox/video/init/", timeout=60,
                      headers={"Authorization": f"Bearer {token}"},
                      json={"source_info": {"source": "FILE_UPLOAD", "video_size": tam,
                                            "chunk_size": ped, "total_chunk_count": qtd}}).json()
    cod = r.get("error", {}).get("code")
    if cod != "ok":
        raise Erro({"spam_risk_too_many_pending_share": "já tem 5 rascunhos esperando. Posta ou apaga algum e tenta depois.",
                    "scope_not_authorized": "o app ainda não tem permissão de rascunho."}.get(cod, f"o TikTok recusou ({cod})."))
    with open(arq, "rb") as f:
        for i in range(qtd):
            ini = i * ped
            dados = f.read() if i == qtd - 1 else f.read(ped)
            p = requests.put(r["data"]["upload_url"], data=dados, timeout=600, headers={
                "Content-Type": "video/mp4",
                "Content-Range": f"bytes {ini}-{ini + len(dados) - 1}/{tam}"})
            if p.status_code not in (200, 201, 206):
                raise Erro(f"o envio do vídeo falhou (código {p.status_code}).")
    for _ in range(30):
        s = requests.post(f"{API}/v2/post/publish/status/fetch/", timeout=60,
                          headers={"Authorization": f"Bearer {token}"},
                          json={"publish_id": r["data"]["publish_id"]}).json().get("data", {})
        if s.get("status") in ("SEND_TO_USER_INBOX", "PUBLISH_COMPLETE"):
            return True
        if s.get("status") == "FAILED":
            raise Erro(f"o TikTok não processou o vídeo ({s.get('fail_reason', 'sem detalhe')}).")
        time.sleep(float(os.environ.get("TIKTOK_ESPERA", "6")))
    return False           # enviado, mas ainda processando


def avisar(txt):
    from cortes import telegram
    telegram("sendMessage", {"text": txt})


def main():
    if not os.path.exists(LISTA):
        print("Nenhum corte pra mandar."); return
    if not all(map(seg, ("TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET", "TIKTOK_REFRESH_TOKEN"))):
        avisar("⚠️ Rascunho do TikTok: a conta ainda não foi ligada. Os vídeos estão aqui no Telegram."); sys.exit(1)
    itens = json.load(open(LISTA, encoding="utf-8"))
    falhou = False
    try:
        token, guardou = entrar()
    except (Erro, requests.RequestException, ValueError) as e:
        avisar(f"⚠️ Rascunho do TikTok: {e if isinstance(e, Erro) else 'sem conexão com o TikTok.'}"); sys.exit(1)
    if not guardou:
        falhou = True
        avisar("⚠️ Rascunho do TikTok: não consegui guardar a chave nova. Na próxima vez vai precisar ligar a conta de novo.")
    for it in itens[:MAX_PENDENTES]:
        try:
            pronto = enviar(token, it["arq"])
        except (Erro, requests.RequestException, ValueError, KeyError) as e:
            falhou = True
            avisar(f"⚠️ Corte {it['n']} não foi pro TikTok: {e if isinstance(e, Erro) else 'falha no envio.'}")
            continue
        avisar(f"✅ Corte {it['n']} ({it['titulo']}) " + ("tá no TikTok. Abre o aviso na caixa de entrada pra postar."
               if pronto else "foi enviado e ainda tá processando. Olha a caixa de entrada daqui a pouco."))
        if it.get("post"):
            avisar(it["post"])      # legenda sozinha, facil de copiar
    if len(itens) > MAX_PENDENTES:
        avisar(f"O TikTok só aceita 5 rascunhos por vez. Ficaram {len(itens) - MAX_PENDENTES} só no Telegram.")
    sys.exit(1 if falhou else 0)


if __name__ == "__main__":
    main()
