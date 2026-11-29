"""Gera as artes da faixa que divide a facecam e o jogo (assets/divisoes/*.png).

Pedido do Rodrigo em 29/11/2026: uma arte inspirada no jogo do clipe, só com cores e alguns símbolos
genéricos. Nada de logo, nome ou personagem oficial (regra 16 do campeonato do Paulinho proíbe marca
não autorizada por cima do vídeo). A escolha da arte pelo jogo fica em config.arte_divisao().

Uso: python gerar_divisoes.py   (regera todas; precisa só do Pillow)
"""
import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from config import DIVISAO_ALT, DIVISOES

LARG = 1080
S = 3  # desenha 3x maior e reduz no fim (bordas lisas)
W, H = LARG * S, DIVISAO_ALT * S
PASTA = Path(__file__).resolve().parent / "assets" / "divisoes"


def _cor(hexa, a=255):
    hexa = hexa.lstrip("#")
    return tuple(int(hexa[i:i + 2], 16) for i in (0, 2, 4)) + (a,)


def gradiente(cores):
    """Faixa com gradiente horizontal passando pelas cores dadas (hex)."""
    img = Image.new("RGBA", (W, H))
    px = img.load()
    cs = [_cor(c) for c in cores]
    for x in range(W):
        t = x / (W - 1) * (len(cs) - 1)
        i = min(int(t), len(cs) - 2)
        f = t - i
        c = tuple(int(cs[i][k] + (cs[i + 1][k] - cs[i][k]) * f) for k in range(4))
        for y in range(H):
            px[x, y] = c
    return img


def vinheta_vertical(img, forca=90):
    """Escurece de leve as bordas de cima e de baixo para dar volume."""
    sombra = Image.new("RGBA", (W, H))
    d = ImageDraw.Draw(sombra)
    for y in range(H):
        a = int(forca * abs(y - H / 2) / (H / 2))
        d.line([(0, y), (W, y)], fill=(0, 0, 0, min(255, a)))
    return Image.alpha_composite(img, sombra)


def bordas(img, cima, baixo=None, esp=2):
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, esp * S - 1], fill=_cor(cima))
    d.rectangle([0, H - esp * S, W, H], fill=_cor(baixo or cima))
    return img


def estrela(d, cx, cy, r, cor, contorno=None, larg=0):
    pts = []
    for i in range(10):
        ang = -math.pi / 2 + i * math.pi / 5
        rr = r if i % 2 == 0 else r * 0.45
        pts.append((cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
    d.polygon(pts, fill=cor, outline=contorno, width=larg)


def coracao(d, cx, cy, r, cor):
    d.ellipse([cx - r, cy - r * 0.8, cx, cy + r * 0.2], fill=cor)
    d.ellipse([cx, cy - r * 0.8, cx + r, cy + r * 0.2], fill=cor)
    d.polygon([(cx - r * 0.97, cy - 0.1 * r), (cx + r * 0.97, cy - 0.1 * r), (cx, cy + r)], fill=cor)


def palmeira(d, x, base, alt, cor):
    """Silhueta simples de coqueiro (tronco curvo e folhas)."""
    topo = (x + alt * 0.18, base - alt)
    for i in range(8):
        f = i / 7
        x0 = x + alt * 0.18 * f ** 1.6
        y0 = base - alt * f
        d.ellipse([x0 - 2.2 * S, y0 - 2.2 * S, x0 + 2.2 * S, y0 + 2.2 * S], fill=cor)
    for ang in (-160, -130, -100, -60, -25, 10, 175):
        a = math.radians(ang)
        comp = alt * 0.55
        meio = (topo[0] + comp * 0.55 * math.cos(a), topo[1] + comp * 0.55 * math.sin(a) - 3 * S)
        fim = (topo[0] + comp * math.cos(a), topo[1] + comp * math.sin(a) + comp * 0.35)
        d.line([topo, meio, fim], fill=cor, width=3 * S, joint="curve")


def gta6():
    """Pôr do sol de praia neon: rosa, laranja e roxo, coqueiros e sol listrado no centro."""
    img = gradiente(["#5B1E8C", "#FF2E88", "#FF7A45", "#FF2E88", "#5B1E8C"])
    img = vinheta_vertical(img, 70)
    d = ImageDraw.Draw(img)
    # sol listrado (estilo synthwave) no centro
    cx, r = W // 2, H * 0.95
    sol = Image.new("RGBA", (W, H))
    ds = ImageDraw.Draw(sol)
    for y in range(H):
        t = y / H
        ds.line([(0, y), (W, y)], fill=(255, int(230 - 120 * t), int(90 - 60 * t), 255))
    masc = Image.new("L", (W, H))
    dm = ImageDraw.Draw(masc)
    dm.ellipse([cx - r, H * 0.08, cx + r, H * 0.08 + 2 * r], fill=255)
    for i in range(4):  # listras vazadas na parte de baixo do sol
        y = H * (0.55 + i * 0.12)
        dm.rectangle([0, y, W, y + (1 + i) * S], fill=0)
    img.paste(sol, (0, 0), masc)
    roxo = _cor("#2A0B45")
    for x, alt in ((60, 0.72), (150, 0.58), (250, 0.68), (790, 0.66), (885, 0.56), (980, 0.74)):
        palmeira(d, x * S, H + 2 * S, H * alt, roxo)
    return bordas(img, "#2EF2FF", "#FF2E88")


def gta5():
    """Verde-dinheiro escuro, estrelas de "procurado" no centro e cifrões dos lados."""
    img = gradiente(["#06140B", "#123D20", "#1C5A2E", "#123D20", "#06140B"])
    img = vinheta_vertical(img, 60)
    d = ImageDraw.Draw(img)
    branco, apagada = (255, 255, 255, 255), (255, 255, 255, 60)
    cx, cy, r, passo = W / 2, H / 2, H * 0.36, H * 0.95
    for i in range(5):
        x = cx + (i - 2) * passo
        estrela(d, x + S, cy + S * 1.5, r, (0, 0, 0, 140))  # sombra
        estrela(d, x, cy, r, branco if i < 3 else apagada, contorno=branco, larg=S)
    verde = _cor("#57D26B", 150)
    for x in list(range(40, 380, 48)) + list(range(720, 1060, 48)):
        _cifrao(d, x * S, cy, H * 0.3, verde)
    return bordas(img, "#57D26B")


def _cifrao(d, cx, cy, r, cor):
    w = 2.2 * S
    d.arc([cx - r * 0.55, cy - r, cx + r * 0.55, cy], 90, 360, fill=cor, width=int(w))
    d.arc([cx - r * 0.55, cy, cx + r * 0.55, cy + r], 270, 180, fill=cor, width=int(w))
    d.line([(cx, cy - r * 1.25), (cx, cy + r * 1.25)], fill=cor, width=int(w))


def papo():
    """Conversa: roxo com balões de chat, reticências e coraçõezinhos."""
    img = gradiente(["#2B0F5C", "#6A2BD9", "#9B4DFF", "#6A2BD9", "#2B0F5C"])
    img = vinheta_vertical(img, 60)
    d = ImageDraw.Draw(img)
    random.seed(7)
    x = 30 * S
    i = 0
    while x < W - 40 * S:
        larg = random.randint(46, 80) * S
        alt = H * 0.56
        y0 = (H - alt) / 2 + (-1) ** i * 2 * S
        cor = (255, 255, 255, 235) if i % 3 else _cor("#2EF2FF", 235)
        d.rounded_rectangle([x, y0, x + larg, y0 + alt], radius=alt / 2, fill=cor)
        cauda_x = x + (8 * S if i % 2 else larg - 8 * S)
        d.polygon([(cauda_x - 4 * S, y0 + alt - 2), (cauda_x + 4 * S, y0 + alt - 2),
                   (cauda_x + (-6 if i % 2 else 6) * S, y0 + alt + 6 * S)], fill=cor)
        cy = y0 + alt / 2
        if i % 4 == 2:
            coracao(d, x + larg / 2, cy, alt * 0.3, _cor("#FF2E88"))
        else:
            for k in (-1, 0, 1):
                px = x + larg / 2 + k * 10 * S
                d.ellipse([px - 3 * S, cy - 3 * S, px + 3 * S, cy + 3 * S], fill=_cor("#6A2BD9"))
        x += larg + random.randint(28, 60) * S
        i += 1
    return bordas(img, "#C9A6FF")


def aventura():
    """Aventura de fantasia (ex.: Zelda): verde-floresta com detalhes dourados, corações de vida no
    centro e gemas dos lados."""
    img = gradiente(["#0B2414", "#1E5631", "#2F7A43", "#1E5631", "#0B2414"])
    img = vinheta_vertical(img, 60)
    d = ImageDraw.Draw(img)
    ouro = _cor("#E8C25A")
    # friso dourado em ziguezague em cima e embaixo
    for y0, sinal in ((4 * S, 1), (H - 4 * S, -1)):
        pts = [(x, y0 + sinal * (3 * S if (x // (12 * S)) % 2 else 0)) for x in range(0, W + 12 * S, 12 * S)]
        d.line(pts, fill=_cor("#E8C25A", 170), width=S)
    cy = H / 2
    for i in range(5):
        x = W / 2 + (i - 2) * H * 0.8
        coracao(d, x, cy - H * 0.05, H * 0.27, _cor("#FF3B3B") if i < 4 else (255, 255, 255, 90))
    for k, x in enumerate(list(range(60, 400, 70)) + list(range(700, 1040, 70))):
        cor = _cor("#3DE07A") if k % 3 else _cor("#3DA9FF")
        r = H * 0.3
        xs = x * S
        d.polygon([(xs, cy - r), (xs + r * 0.55, cy - r * 0.45), (xs + r * 0.55, cy + r * 0.45), (xs, cy + r),
                   (xs - r * 0.55, cy + r * 0.45), (xs - r * 0.55, cy - r * 0.45)], fill=cor, outline=ouro, width=S)
    return bordas(img, "#E8C25A")


def lamina():
    """Ação de espada/wuxia (ex.: Phantom Blade): preto, pincelada de tinta vermelha e uma lâmina."""
    img = Image.new("RGBA", (W, H), _cor("#0A0A0C"))
    tinta = Image.new("RGBA", (W, H))
    d = ImageDraw.Draw(tinta)
    random.seed(3)
    cy = H / 2
    # pincelada de tinta: faixa que afina nas pontas, com borda irregular
    cima, baixo = [], []
    for i in range(121):
        x = W * (0.04 + 0.92 * i / 120)
        larg = H * 0.34 * math.sin(math.pi * i / 120) ** 0.6 + random.uniform(-1, 1) * S
        cima.append((x, cy - larg + random.uniform(-1.5, 1.5) * S))
        baixo.append((x, cy + larg + random.uniform(-1.5, 1.5) * S))
    d.polygon(cima + baixo[::-1], fill=_cor("#B3121E", 235))
    for _ in range(30):  # fios do pincel e respingos
        x = random.uniform(W * 0.05, W * 0.95)
        y = cy + random.choice((-1, 1)) * random.uniform(H * 0.3, H * 0.45)
        d.line([(x, y), (x + random.uniform(20, 80) * S, y)], fill=_cor("#E01E2B", 160), width=S)
    for _ in range(25):
        x, y = random.uniform(0, W), random.uniform(0, H)
        r = random.uniform(0.6, 1.8) * S
        d.ellipse([x - r, y - r, x + r, y + r], fill=_cor("#E01E2B", 200))
    tinta = tinta.filter(ImageFilter.GaussianBlur(S * 0.4))
    img = Image.alpha_composite(img, tinta)
    d = ImageDraw.Draw(img)
    # lâmina no centro com brilho
    brilho = Image.new("RGBA", (W, H))
    ImageDraw.Draw(brilho).polygon([(W * 0.36, cy), (W * 0.64, cy - 5 * S), (W * 0.69, cy), (W * 0.64, cy + 5 * S)],
                                   fill=(255, 255, 255, 160))
    img = Image.alpha_composite(img, brilho.filter(ImageFilter.GaussianBlur(4 * S)))
    d = ImageDraw.Draw(img)
    d.polygon([(W * 0.36, cy - 2.4 * S), (W * 0.64, cy - 3 * S), (W * 0.69, cy), (W * 0.64, cy + 3 * S),
               (W * 0.36, cy + 2.4 * S)], fill=(240, 240, 245, 255))
    d.line([(W * 0.36, cy), (W * 0.67, cy)], fill=(170, 175, 185, 255), width=S)
    d.rectangle([W * 0.35, cy - 9 * S, W * 0.36, cy + 9 * S], fill=_cor("#C9A227"))  # guarda
    d.rectangle([W * 0.31, cy - 2.6 * S, W * 0.35, cy + 2.6 * S], fill=_cor("#2A1E14"))  # cabo
    return bordas(img, "#C1121F", "#C1121F", esp=1)


def padrao():
    """Marca Playclips: gradiente neon magenta, roxo e ciano, com setas no centro."""
    img = gradiente(["#FF2E88", "#8A2BE2", "#2EF2FF", "#8A2BE2", "#FF2E88"])
    img = vinheta_vertical(img, 60)
    d = ImageDraw.Draw(img)
    cy = H / 2
    for k in range(-3, 4):
        x = W / 2 + k * 26 * S
        a = 255 - abs(k) * 55
        d.line([(x - 6 * S, cy - 9 * S), (x + 4 * S, cy), (x - 6 * S, cy + 9 * S)], fill=(255, 255, 255, a),
               width=3 * S, joint="curve")
    return bordas(img, "#FFFFFF", "#FFFFFF", esp=1)


ARTES = {"gta6": gta6, "gta5": gta5, "papo": papo, "aventura": aventura, "lamina": lamina, "padrao": padrao}


def main():
    PASTA.mkdir(parents=True, exist_ok=True)
    assert set(ARTES) == set(DIVISOES.values()) | {"padrao"}, "ARTES e config.DIVISOES fora de sincronia"
    for nome, f in ARTES.items():
        f().resize((LARG, DIVISAO_ALT), Image.LANCZOS).save(PASTA / f"{nome}.png", optimize=True)
        print("ok", nome)


if __name__ == "__main__":
    main()
