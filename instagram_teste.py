"""Confere a ligacao com o Instagram SEM publicar nada."""
import os, subprocess, time
import requests
import instagram_postar as ig

T = ig.seg("IG_TOKEN")
print("chave presente:", bool(T), "| tem espaco ou quebra no meio:", len(T.split()) != 1)
for host in ("https://graph.facebook.com", "https://graph.instagram.com"):
    try:
        r = requests.get(f"{host}/{ig.CONTA}", params={"fields": "username"}, timeout=60,
                         headers={"Authorization": f"Bearer {T}"}).json()
        e = r.get("error")
        print(host, "->", f"erro {e.get('code')}: {e.get('message')}"[:250] if e else r.get("username"))
    except (requests.RequestException, ValueError) as x:
        print(host, "-> falhou", type(x).__name__)
r = requests.get("https://graph.facebook.com/me/permissions", headers={"Authorization": f"Bearer {T}"}, timeout=60).json()
print("permissoes:", [p["permission"] for p in r.get("data", []) if p.get("status") == "granted"] or r.get("error", {}).get("code"))
subprocess.run("ffmpeg -loglevel error -y -f lavfi -i color=c=navy:s=1080x1920:r=30:d=6 -f lavfi -i anullsrc=r=44100:cl=stereo "
               "-shortest -c:v libx264 -pix_fmt yuv420p -c:a aac -movflags +faststart /tmp/t.mp4", shell=True, check=True)
try:
    print("resultado:", ig.publicar("/tmp/t.mp4", "teste", so_teste=True))
except ig.Erro as x:
    print("resultado: FALHOU ->", x); raise SystemExit(1)
