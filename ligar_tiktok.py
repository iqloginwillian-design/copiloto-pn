"""Roda UMA vez no notebook: liga a conta do TikTok ao robo. So usa o Python puro.
No app do TikTok, cadastrar o endereco: http://127.0.0.1:3455/callback/"""
import hashlib, http.server, json, os, re, secrets, urllib.error, urllib.parse, urllib.request, webbrowser

VOLTA = "http://127.0.0.1:3455/callback/"


def e_key(t):
    return re.fullmatch(r"(sb)?aw[a-z0-9]{12,18}", t) is not None


def perguntar(nome, serve, dica):
    """Ignora linha em branco (vem junto quando copia do site) e chave trocada."""
    print(f"Cola a {nome} e aperta Enter:")
    while True:
        t = input("> ").strip()
        if not t:
            continue
        if serve(t):
            return t
        print(f"   Essa nao e a {nome}. {dica} Tenta de novo:")


def achar_pasta():
    """A pasta do proprio programa; se o Windows nao deixar gravar, a pasta do usuario."""
    casa = os.path.expanduser("~")
    for d in (os.path.dirname(os.path.abspath(__file__)), os.path.join(casa, "Downloads"),
              os.path.join(casa, "Documents"), casa):
        try:
            teste = os.path.join(d, "teste_robo.tmp")
            with open(teste, "w") as f:
                f.write("ok")
            os.remove(teste)
            return d
        except OSError:
            continue
    raise SystemExit("O Windows nao deixou gravar em nenhuma pasta. Me fala isso no chat.")


def main():
    arquivo = os.path.join(achar_pasta(), "chave_tiktok.txt")   # confere ANTES de pedir as chaves
    print("PASSO 1 de 3")
    key = perguntar("CLIENT KEY", e_key, "Ela comeca com sbaw.")
    print("\nCerto! PASSO 2 de 3")
    secret = perguntar("CLIENT SECRET", lambda t: not e_key(t) and re.fullmatch(r"[A-Za-z0-9]{20,}", t),
                       "Copia a de baixo, a Client secret.")
    os.system("cls" if os.name == "nt" else "clear")     # some com a chave da tela
    print("As duas chaves entraram. PASSO 3 de 3")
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
            elif u.path == "/":          # se a pagina se perder, abre a autorizacao de novo
                self.send_response(302)
                self.send_header("Location", url)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write("Pronto! Pode voltar pra janela preta.".encode())

        def log_message(self, *a):
            pass

    with http.server.HTTPServer(("127.0.0.1", 3455), Porta) as s:
        print("\nAbrindo o TikTok. Entra na conta cortes.negcio e autoriza.")
        print("Se a pagina fechar ou a internet cair, NAO feche esta janela.")
        print("Abre no navegador:  127.0.0.1:3455\n")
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
    with open(arquivo, "w") as f:
        f.write(f"TIKTOK_CLIENT_KEY\n{key}\n\nTIKTOK_CLIENT_SECRET\n{secret}\n\nTIKTOK_REFRESH_TOKEN\n{r['refresh_token']}\n")
    print("\nDeu certo! Salvei aqui:\n   " + arquivo + "\nEle vale como senha: nao mande pra ninguem.")


if __name__ == "__main__":
    try:
        main()
    except urllib.error.HTTPError as e:
        print("\nO TikTok recusou:", e.read().decode("utf-8", "replace")[:300])
    except Exception as e:
        print("\nDeu erro:", type(e).__name__, e)
    input("\nAperta Enter pra fechar.")
