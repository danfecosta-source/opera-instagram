"""Publicador automático do Instagram da Opera Sistema.

Roda no GitHub Actions a cada 15 minutos. Para cada post da fila com status
"agendado" cujo horário já chegou, publica no Instagram pela API oficial
(Instagram API com login do Instagram) e grava o resultado no post.json.

Variáveis de ambiente:
    IG_ACCESS_TOKEN    token de longa duração da conta (secret do GitHub)
    IG_USER_ID         opcional; se faltar, é descoberto pelo token
    GITHUB_REPOSITORY  "dono/repositorio" (o GitHub Actions preenche sozinho)
    BRANCH             ramo onde estão as imagens (padrão: main)

Uso:
    python publicador/publicar.py              # publica o que estiver na hora
    python publicador/publicar.py --simular    # só mostra o que faria
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
API = "https://graph.instagram.com/v21.0"
FUSO = timezone(timedelta(hours=-3))  # Brasília (sem horário de verão)
JANELA_MAX = timedelta(hours=24)      # post atrasado mais que isso não sai (evita publicar coisa velha)
MAX_TENTATIVAS = 3


class ErroAPI(Exception):
    pass


def chamar(metodo, caminho, params):
    params = {k: v for k, v in params.items() if v is not None}
    url = f"{API}/{caminho}"
    dados = None
    if metodo == "GET":
        url += "?" + urllib.parse.urlencode(params)
    else:
        dados = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request(url, data=dados, method=metodo)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        corpo = e.read().decode(errors="replace")
        try:
            msg = json.loads(corpo).get("error", {}).get("message", corpo)
        except ValueError:
            msg = corpo
        raise ErroAPI(f"HTTP {e.code}: {msg}") from None


def espera_container(cid, token, limite_s):
    """A Meta processa a mídia antes de publicar; espera ficar FINISHED."""
    inicio = time.time()
    while True:
        st = chamar("GET", cid, {"fields": "status_code,status", "access_token": token})
        codigo = st.get("status_code")
        if codigo == "FINISHED":
            return
        if codigo in ("ERROR", "EXPIRED"):
            raise ErroAPI(f"container {cid} com status {codigo}: {st.get('status')}")
        if time.time() - inicio > limite_s:
            raise ErroAPI(f"container {cid} não ficou pronto em {limite_s}s (status {codigo})")
        time.sleep(5)


def url_publica(pasta, arquivo):
    repo = os.environ["GITHUB_REPOSITORY"]
    ramo = os.environ.get("BRANCH", "main")
    return f"https://raw.githubusercontent.com/{repo}/{ramo}/fila/{urllib.parse.quote(pasta)}/{urllib.parse.quote(arquivo)}"


def publica(post, pasta, ig, token):
    legenda = post.get("legenda", "")
    arqs = post.get("arquivos") or []
    tipo = post.get("tipo")
    if not arqs:
        raise ErroAPI("post sem arquivos (rode o gerador antes)")

    if tipo == "reels":
        c = chamar("POST", f"{ig}/media", {
            "media_type": "REELS", "video_url": url_publica(pasta, arqs[0]), "caption": legenda,
            "cover_url": url_publica(pasta, post["capa"]) if post.get("capa") else None,
            "share_to_feed": "true", "access_token": token})
        espera_container(c["id"], token, 600)
        criado = c["id"]
    elif len(arqs) == 1:
        c = chamar("POST", f"{ig}/media", {
            "image_url": url_publica(pasta, arqs[0]), "caption": legenda, "access_token": token})
        espera_container(c["id"], token, 120)
        criado = c["id"]
    else:
        filhos = []
        for a in arqs[:10]:  # o Instagram aceita até 10 itens por carrossel
            f = chamar("POST", f"{ig}/media", {
                "image_url": url_publica(pasta, a), "is_carousel_item": "true", "access_token": token})
            espera_container(f["id"], token, 120)
            filhos.append(f["id"])
        c = chamar("POST", f"{ig}/media", {
            "media_type": "CAROUSEL", "children": ",".join(filhos), "caption": legenda, "access_token": token})
        espera_container(c["id"], token, 120)
        criado = c["id"]

    pub = chamar("POST", f"{ig}/media_publish", {"creation_id": criado, "access_token": token})
    mid = pub["id"]
    try:
        link = chamar("GET", mid, {"fields": "permalink", "access_token": token}).get("permalink")
    except ErroAPI:
        link = None
    return mid, link


def main():
    simular = "--simular" in sys.argv
    agora = datetime.now(FUSO)
    token = os.environ.get("IG_ACCESS_TOKEN")
    if not token and not simular:
        print("::warning::Secret IG_ACCESS_TOKEN ainda não configurado; nada foi publicado.")
        return
    ig = os.environ.get("IG_USER_ID")
    if not simular:
        eu = chamar("GET", "me", {"fields": "user_id,username", "access_token": token})
        ig = ig or eu["user_id"]
        print(f"Conta conectada: @{eu.get('username')} (id {ig})")

    mudou = False
    for arq in sorted((RAIZ / "fila").glob("*/post.json")):
        post = json.loads(arq.read_text(encoding="utf-8"))
        if post.get("status") != "agendado":
            continue
        quando = datetime.fromisoformat(post["publicar_em"])
        pasta = arq.parent.name
        if quando > agora:
            continue
        if agora - quando > JANELA_MAX:
            print(f"pulado  {pasta}: passou mais de 24h do horário")
            post["status"] = "expirado"
        elif simular:
            print(f"SIMULAR {pasta}: publicaria {post.get('tipo')} com {len(post.get('arquivos') or [])} arquivo(s)")
            continue
        else:
            try:
                mid, link = publica(post, pasta, ig, token)
                post.update(status="publicado", media_id=mid, permalink=link,
                            publicado_em=datetime.now(FUSO).isoformat(timespec="seconds"))
                post.pop("erro", None)
                print(f"ok      {pasta}: {link or mid}")
            except Exception as e:  # registra e tenta de novo no próximo ciclo
                post["tentativas"] = post.get("tentativas", 0) + 1
                post["erro"] = str(e)
                if post["tentativas"] >= MAX_TENTATIVAS:
                    post["status"] = "erro"
                print(f"ERRO    {pasta} (tentativa {post['tentativas']}): {e}")
        arq.write_text(json.dumps(post, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        mudou = True
    if not mudou:
        print("nada para publicar agora")


if __name__ == "__main__":
    main()
