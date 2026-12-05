"""Gerador de artes dos posts da Opera Sistema.

Lê o post.json de uma pasta da fila, desenha cada slide descrito em "arte.slides"
e salva as imagens JPEG (1080x1350, formato 4:5 do feed) na mesma pasta.

Uso:
    python gerador/gerar_post.py fila/2026-12-08_1200_exemplo
    python gerador/gerar_post.py --pendentes      # gera todos os agendados sem imagem

Modelos de slide (campo "modelo"):
    capa      eyebrow, titulo, destaque, subtitulo
    lista     eyebrow, titulo, destaque, itens[]
    problema  eyebrow, titulo, texto
    numero    numero, titulo, texto
    cta       titulo, destaque, texto
Cada slide aceita "tema": "claro" (padrão) ou "escuro".
Em "destaque" vão as palavras do título que saem em degradê azul.
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

RAIZ = Path(__file__).resolve().parent.parent
ASSETS = RAIZ / "assets"
W, H = 1080, 1350
WHATSAPP = "(11) 99223-6471"

NAVY = (10, 24, 48)
AZUL = (11, 92, 214)
CIANO = (18, 170, 220)
CINZA = (84, 98, 120)
BRANCO = (255, 255, 255)
LARANJA = (240, 122, 54)
VERDE_WPP = (37, 170, 90)


def fonte(nome, tam):
    return ImageFont.truetype(str(ASSETS / "fonts" / f"{nome}.otf"), tam)


# ---------- logo ----------
_LOGO = Image.open(ASSETS / "logo.png").convert("RGBA")
_LOGO = _LOGO.crop(_LOGO.getchannel("A").point(lambda v: 255 if v > 20 else 0).getbbox())
# o símbolo (engrenagem + O) ocupa a parte esquerda do logo
_lw = _LOGO.width
_cols = (np.array(_LOGO.getchannel("A")) > 40).sum(0)
_gap = next((x for x in range(int(_lw * 0.15), int(_lw * 0.4)) if _cols[x] == 0), int(_lw * 0.26))
SIMBOLO = _LOGO.crop((0, 0, _gap, _LOGO.height))
SIMBOLO = SIMBOLO.crop(SIMBOLO.getchannel("A").point(lambda v: 255 if v > 20 else 0).getbbox())


def redimensiona(img, largura=None, altura=None):
    if largura:
        altura = int(img.height * largura / img.width)
    else:
        largura = int(img.width * altura / img.height)
    return img.resize((largura, altura), Image.LANCZOS)


# ---------- fundos ----------
def _radial(c1, c2, cx, cy, r):
    y, x = np.mgrid[0:H, 0:W]
    d = np.clip(np.sqrt((x - cx) ** 2 + (y - cy) ** 2) / r, 0, 1)[..., None]
    a = (np.array(c1) * (1 - d) + np.array(c2) * d).astype("uint8")
    return Image.fromarray(np.dstack([a, np.full((H, W, 1), 255, "uint8")]), "RGBA")


def _grade(img, cor):
    g = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(g)
    for x in range(0, W, 60):
        d.line((x, 0, x, H), fill=cor)
    for y in range(0, H, 60):
        d.line((0, y, W, y), fill=cor)
    img.alpha_composite(g)


def fundo(tema):
    if tema == "escuro":
        img = _radial((24, 48, 92), (5, 12, 28), W * 0.3, H * 0.25, 1400)
        _grade(img, (120, 180, 255, 12))
        alfa = 0.06
    else:
        img = _radial((250, 252, 255), (224, 233, 245), W * 0.75, H * 0.3, 1400)
        _grade(img, (11, 92, 214, 14))
        alfa = 0.08
    deco = redimensiona(SIMBOLO, altura=760)
    a = np.array(deco)
    a[..., 3] = (a[..., 3] * alfa).astype("uint8")
    img.alpha_composite(Image.fromarray(a), (W - deco.width + 240, H - 640))
    return img


# ---------- texto ----------
def quebra(texto, f, larg_max):
    linhas, atual = [], ""
    for p in texto.split():
        t = (atual + " " + p).strip()
        if f.getlength(t) <= larg_max or not atual:
            atual = t
        else:
            linhas.append(atual)
            atual = p
    if atual:
        linhas.append(atual)
    return linhas


def texto_degrade(img, xy, texto, f):
    m = Image.new("L", img.size, 0)
    ImageDraw.Draw(m).text(xy, texto, font=f, fill=255)
    gx = np.linspace(0, 1, img.size[0])[None, :, None]
    gr = np.repeat(np.array(AZUL) * (1 - gx) + np.array(CIANO) * gx, img.size[1], 0).astype("uint8")
    img.alpha_composite(Image.fromarray(np.dstack([gr, np.array(m)[..., None]]), "RGBA"))


def bloco(img, texto, f, y, cor, destaque="", larg_max=920, entrelinha=None, alinhar="centro", x0=80):
    """Escreve texto quebrado em linhas; palavras de `destaque` saem em degradê. Devolve o y final."""
    entrelinha = entrelinha or int(f.size * 1.16)
    marcadas = {p.strip(".,!?:;").lower() for p in destaque.split()}
    for linha in quebra(texto, f, larg_max):
        larg = f.getlength(linha)
        x = (W - larg) / 2 if alinhar == "centro" else x0
        palavras = linha.split()
        for i, p in enumerate(palavras):
            d = ImageDraw.Draw(img)
            if p.strip(".,!?:;").lower() in marcadas:
                texto_degrade(img, (x, y), p, f)
            else:
                d.text((x, y), p, font=f, fill=cor)
            x += f.getlength(p + (" " if i < len(palavras) - 1 else ""))
        y += entrelinha
    return y


def selo(img, texto, y, escuro):
    f = fonte("Inter-Bold", 32)
    esp = 6
    larg = sum(f.getlength(c) + esp for c in texto) - esp
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(((W - larg) / 2 - 28, y, (W + larg) / 2 + 28, y + 64), radius=32,
                        fill=BRANCO if escuro else NAVY)
    x = (W - larg) / 2
    for c in texto:
        d.text((x, y + 15), c, font=f, fill=NAVY if escuro else BRANCO)
        x += f.getlength(c) + esp
    return y + 64


def rodape(img, escuro, pagina=None):
    d = ImageDraw.Draw(img)
    s = redimensiona(SIMBOLO, altura=58)
    nome_f = fonte("Inter-Bold", 30)
    larg = s.width + 14 + nome_f.getlength("Opera Sistema")
    x = 80
    img.alpha_composite(s, (x, H - 110))
    d.text((x + s.width + 14, H - 110 + 12), "Opera", font=nome_f, fill=BRANCO if escuro else NAVY)
    xo = x + s.width + 14 + nome_f.getlength("Opera ")
    texto_degrade(img, (xo, H - 110 + 12), "Sistema", nome_f)
    if pagina:
        pf = fonte("Inter-SemiBold", 28)
        d = ImageDraw.Draw(img)
        d.text((W - 80, H - 98), pagina, font=pf, fill=(150, 165, 190) if escuro else CINZA, anchor="ra")


def centraliza_vertical(camada, topo=150, base=H - 170):
    """Move o conteúdo da camada para o centro da área útil."""
    bb = camada.getchannel("A").getbbox()
    if not bb:
        return camada
    dy = int((topo + base) / 2 - (bb[1] + bb[3]) / 2)
    nova = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    nova.alpha_composite(camada, (0, dy))
    return nova


# ---------- modelos ----------
def m_capa(c, s, escuro):
    cor = BRANCO if escuro else NAVY
    y = 0
    if not escuro:
        lg = redimensiona(_LOGO, largura=460)
        c.alpha_composite(lg, ((W - lg.width) // 2, y))
        y += lg.height + 70
    if s.get("eyebrow"):
        y = selo(c, s["eyebrow"].upper(), y, escuro) + 50
    y = bloco(c, s["titulo"], fonte("InterDisplay-Black", s.get("tamanho", 108)), y, cor, s.get("destaque", ""))
    if s.get("subtitulo"):
        d = ImageDraw.Draw(c)
        d.rectangle((W / 2 - 60, y + 26, W / 2 + 60, y + 34), fill=CIANO)
        bloco(c, s["subtitulo"], fonte("Inter-Medium", 46), y + 70, (190, 205, 225) if escuro else CINZA,
              larg_max=860, entrelinha=60)


def m_lista(c, s, escuro):
    cor = BRANCO if escuro else NAVY
    y = 0
    if s.get("eyebrow"):
        y = selo(c, s["eyebrow"].upper(), y, escuro) + 44
    y = bloco(c, s["titulo"], fonte("InterDisplay-Black", s.get("tamanho", 84)), y, cor, s.get("destaque", "")) + 40
    f = fonte("Inter-SemiBold", 44)
    itens = s.get("itens", [])
    linhas = [quebra(t, f, 740) for t in itens]
    larg = max(max(f.getlength(l) for l in ls) for ls in linhas) + 70
    x0 = (W - larg) / 2
    alt = sum(len(ls) * 56 + 30 for ls in linhas) + 30
    d = ImageDraw.Draw(c)
    d.rounded_rectangle((x0 - 44, y, x0 + larg + 44, y + alt),
                        radius=28, fill=(255, 255, 255, 18) if escuro else (255, 255, 255, 235))
    y += 30
    for ls in linhas:
        d.rounded_rectangle((x0, y + 8, x0 + 34, y + 42), radius=8, fill=CIANO)
        d.line((x0 + 8, y + 25, x0 + 15, y + 33), fill=BRANCO, width=5)
        d.line((x0 + 15, y + 33, x0 + 27, y + 16), fill=BRANCO, width=5)
        for l in ls:
            d.text((x0 + 66, y), l, font=f, fill=cor)
            y += 56
        y += 30


def m_problema(c, s, escuro):
    cor = BRANCO if escuro else NAVY
    d = ImageDraw.Draw(c)
    y = 0
    f = fonte("Inter-Bold", 34)
    eb = s.get("eyebrow", "O PROBLEMA").upper()
    larg = sum(f.getlength(ch) + 8 for ch in eb) - 8
    x = (W - larg) / 2
    for ch in eb:
        d.text((x, y), ch, font=f, fill=LARANJA)
        x += f.getlength(ch) + 8
    cx, cy = W / 2, y + 170
    d.ellipse((cx - 80, cy - 80, cx + 80, cy + 80), outline=LARANJA, width=10)
    d.line((cx - 36, cy - 36, cx + 36, cy + 36), fill=LARANJA, width=12)
    d.line((cx - 36, cy + 36, cx + 36, cy - 36), fill=LARANJA, width=12)
    y = cy + 140
    y = bloco(c, s["titulo"], fonte("InterDisplay-Black", s.get("tamanho", 96)), y, cor, s.get("destaque", ""))
    if s.get("texto"):
        bloco(c, s["texto"], fonte("Inter-Medium", 48), y + 20, (190, 205, 225) if escuro else CINZA,
              larg_max=860, entrelinha=64)


def m_numero(c, s, escuro):
    cor = BRANCO if escuro else NAVY
    y = 0
    fN = fonte("InterDisplay-Black", 260)
    n = str(s["numero"])
    texto_degrade(c, ((W - fN.getlength(n)) / 2, y), n, fN)
    y += 300
    y = bloco(c, s["titulo"], fonte("InterDisplay-Black", s.get("tamanho", 80)), y, cor, s.get("destaque", ""))
    if s.get("texto"):
        bloco(c, s["texto"], fonte("Inter-Medium", 46), y + 24, (190, 205, 225) if escuro else CINZA,
              larg_max=860, entrelinha=60)


def m_cta(c, s, escuro):
    cor = BRANCO if escuro else NAVY
    y = 0
    if not escuro:
        lg = redimensiona(_LOGO, largura=600)
        c.alpha_composite(lg, ((W - lg.width) // 2, y))
        y += lg.height + 80
    y = bloco(c, s.get("titulo", "Peça uma demonstração"), fonte("InterDisplay-Black", s.get("tamanho", 88)), y,
              cor, s.get("destaque", ""))
    if s.get("texto"):
        y = bloco(c, s["texto"], fonte("Inter-Medium", 46), y + 20, (190, 205, 225) if escuro else CINZA,
                  larg_max=860, entrelinha=60)
    bw, bh = 820, 180
    bx, by = (W - bw) / 2, y + 50
    d = ImageDraw.Draw(c)
    d.rounded_rectangle((bx, by, bx + bw, by + bh), radius=90, fill=VERDE_WPP)
    d.text((W / 2, by + 34), "Chame no WhatsApp", font=fonte("Inter-Medium", 38), fill=BRANCO, anchor="mt")
    d.text((W / 2, by + 88), WHATSAPP, font=fonte("InterDisplay-Black", 66), fill=BRANCO, anchor="mt")


MODELOS = {"capa": m_capa, "lista": m_lista, "problema": m_problema, "numero": m_numero, "cta": m_cta}


def desenha_slide(slide, pagina=None):
    escuro = slide.get("tema") == "escuro"
    img = fundo("escuro" if escuro else "claro")
    camada = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    MODELOS[slide["modelo"]](camada, slide, escuro)
    img.alpha_composite(centraliza_vertical(camada))
    rodape(img, escuro, pagina)
    return img.convert("RGB")


def gera_pasta(pasta):
    pasta = Path(pasta)
    post = json.loads((pasta / "post.json").read_text(encoding="utf-8"))
    slides = post["arte"]["slides"]
    total = len(slides)
    arquivos = []
    for i, s in enumerate(slides, 1):
        nome = f"{i}.jpg"
        desenha_slide(s, f"{i}/{total}" if total > 1 else None).save(pasta / nome, "JPEG", quality=92,
                                                                       optimize=True, progressive=False)
        arquivos.append(nome)
    post["arquivos"] = arquivos
    post["tipo"] = "carrossel" if total > 1 else "imagem"
    (pasta / "post.json").write_text(json.dumps(post, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"ok  {pasta.name}: {total} imagem(ns)")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--pendentes":
        for p in sorted((RAIZ / "fila").glob("*/post.json")):
            dados = json.loads(p.read_text(encoding="utf-8"))
            if dados.get("status") == "agendado" and dados.get("tipo") != "reels" and not dados.get("arquivos"):
                gera_pasta(p.parent)
    else:
        for a in sys.argv[1:]:
            gera_pasta(a)
