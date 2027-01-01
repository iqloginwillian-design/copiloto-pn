# -*- coding: utf-8 -*-
"""
Le a pasta do OneDrive que a campanha compartilha com os clipadores.
O link entra na hora de rodar (ONEDRIVE_PASTA) e fica escondido no registro publico.
So usa o acesso que o proprio link da; se pedir login, para e avisa.

  python onedrive.py listar [subpasta]
"""
import os
import sys
from urllib.parse import parse_qs, quote, unquote, urlparse

import requests

SEM_ACESSO = "O OneDrive pediu login: esse link nao da entrada pro robo."


class Pasta:
    def __init__(self, link):
        self.s = requests.Session()
        self.s.headers["User-Agent"] = "Mozilla/5.0 (X11; Linux x86_64) Chrome/130 Safari/537.36"
        r = self.s.get(link.strip(), timeout=60)
        fim = urlparse(r.url)
        if "login.microsoftonline" in fim.netloc or r.status_code in (401, 403):
            raise RuntimeError(SEM_ACESSO)
        if r.status_code >= 400:
            raise RuntimeError(f"O OneDrive respondeu {r.status_code}.")
        raiz = parse_qs(fim.query).get("id") or parse_qs(urlparse(link).query).get("id")
        if not raiz:
            raise RuntimeError("O link abriu, mas nao mostrou qual e a pasta.")
        self.raiz = unquote(raiz[0]) if "%2F" in raiz[0] else raiz[0]
        self.site = f"{fim.scheme}://{fim.netloc}" + "/".join(self.raiz.split("/")[:3])

    def api(self, caminho, tipo):
        alvo = quote((self.raiz + "/" + caminho.strip("/")).rstrip("/").replace("'", "''"))
        r = self.s.get(f"{self.site}/_api/web/GetFolderByServerRelativePath(decodedurl='{alvo}')/{tipo}",
                       params={"$select": "Name,ServerRelativeUrl" + (",Length" if tipo == "Files" else ",ItemCount"),
                               "$top": "500"},
                       headers={"Accept": "application/json;odata=nometadata"}, timeout=60)
        if r.status_code in (401, 403):
            raise RuntimeError(SEM_ACESSO)
        r.raise_for_status()
        return r.json()["value"]

    def listar(self, sub="", nivel=0):
        for p in self.api(sub, "Folders"):
            print("  " * nivel + f"[{p['Name']}] {p['ItemCount']} itens", flush=True)
            if nivel < 3:
                self.listar(f"{sub}/{p['Name']}", nivel + 1)
        for f in sorted(self.api(sub, "Files"), key=lambda x: -int(x["Length"])):
            print("  " * nivel + f"{int(f['Length']) / 1e6:8.0f} MB  {f['Name']}", flush=True)

    def baixar(self, arquivo, destino):
        """arquivo = caminho dentro da pasta da campanha"""
        alvo = self.raiz + "/" + arquivo.strip("/")
        with self.s.get(f"{self.site}/_layouts/15/download.aspx", params={"SourceUrl": alvo},
                        stream=True, timeout=120) as r:
            if r.status_code in (401, 403) or "text/html" in r.headers.get("Content-Type", ""):
                raise RuntimeError(SEM_ACESSO)
            r.raise_for_status()
            with open(destino, "wb") as f:
                for parte in r.iter_content(4 << 20):
                    f.write(parte)
        return os.path.getsize(destino)


if __name__ == "__main__":
    pasta = Pasta(os.environ["ONEDRIVE_PASTA"])
    pasta.listar(sys.argv[2] if len(sys.argv) > 2 else "")
