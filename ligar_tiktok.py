"""Roda UMA vez no notebook: liga a conta do TikTok ao robo. So usa o Python puro.
No app do TikTok, cadastrar o endereco: http://127.0.0.1:3455/callback/"""
import hashlib, http.server, json, secrets, urllib.error, urllib.parse, urllib.request, webbrowser

VOLTA = "http://127.0.0.1:3455/callback/"


def main():
    print("As chaves ficam so neste notebook. Nao mande pra ninguem, nem no chat.\n")
    key = input("Client key: ").strip()
    secret = input("Client secret: ").strip()
    verif, estado = secrets.token_urlsafe(64)[:80], secrets.token_urlsafe(16)
    url = "https://www.tiktok.com/v2/auth/authorize/?" + urllib.parse.urlencode({
        "client_key": key, "scope": "video.upload", "response_type": "code", "redirect_uri": VOLTA,
        "state": estado, "code_challenge": hashlib.sha256(verif.encode()).hexdigest(),  # TikTok usa hex
        "code_challenge_method": "S256"})
    achado = {}

    class Porta(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            u = urllib.parse.urlparse(self.path)
            if u.path.rstrip("/") == "/callback":
                achado.update({k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()})
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write("Pronto! Pode voltar pra janela preta.".encode())

        def log_message(self, *a):
            pass

    with http.server.HTTPServer(("127.0.0.1", 3455), Porta) as s:
        print("\nAbrindo o TikTok. Entra na conta cortes.negcio e autoriza.")
        webbrowser.open(url)
        while not achado:
            s.handle_request()
    if achado.get("state") != estado or "code" not in achado:
        print("Nao deu certo:", achado.get("error", "resposta estranha")); return
    corpo = urllib.parse.urlencode({"client_key": key, "client_secret": secret, "code": achado["code"],
        "grant_type": "authorization_code", "redirect_uri": VOLTA, "code_verifier": verif}).encode()
    r = json.load(urllib.request.urlopen("https://open.tiktokapis.com/v2/oauth/token/", corpo, timeout=60))
    if "refresh_token" not in r:
        print("Nao deu certo:", r.get("error", "sem detalhe")); return
    if "video.upload" not in r.get("scope", ""):
        print("Faltou a permissao de rascunho (video.upload)."); return
    with open("chave_tiktok.txt", "w") as f:
        f.write(f"TIKTOK_CLIENT_KEY\n{key}\n\nTIKTOK_CLIENT_SECRET\n{secret}\n\nTIKTOK_REFRESH_TOKEN\n{r['refresh_token']}\n")
    print("\nDeu certo! Salvei em chave_tiktok.txt. Ele vale como senha: nao mande pra ninguem.")


if __name__ == "__main__":
    try:
        main()
    except urllib.error.HTTPError as e:
        print("\nO TikTok recusou:", e.read().decode("utf-8", "replace")[:300])
    except Exception as e:
        print("\nDeu erro:", type(e).__name__, e)
    input("\nAperta Enter pra fechar.")
