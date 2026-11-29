"""Sugestões de gancho (o título forte em faixa amarela dos 3 primeiros segundos).

O bot mostra 3 opções no Telegram e o Rodrigo escolhe uma ou escreve a dele. Assim o texto que
abre o vídeo é escolhido por uma pessoa (o campeonato do Paulinho proíbe corte feito só com IA).
As opções prometem o que vem, sem mentir: nada de inventar fato que não está no corte.
"""
from config import nome, texto_proibido, titulo_bom

MAX = 44  # o gancho ocupa até 3 linhas na tela (com 3, a letra diminui)


def _curto(t):
    t = " ".join(t.split()).upper()
    return t if len(t) <= MAX else t[:MAX].rsplit(" ", 1)[0]


def sugerir(streamer, clipes):
    """3 ganchos para o vídeo: o título humano do clipe mais visto (quando é bom) e 2 de curiosidade."""
    quem = nome(streamer).upper()
    por_views = sorted(clipes, key=lambda c: -(c.get("views") or 0))
    opcoes = []
    for c in por_views:
        t = (c.get("titulo") or "").strip()
        if titulo_bom(t) and t.lower() != streamer.lower():
            opcoes.append(_curto(t))
            break
    opcoes += [_curto(f"{quem} NÃO ESPERAVA ISSO"), _curto(f"OLHA O QUE ACONTECEU COM O {quem}"),
               _curto(f"ESPERA ATÉ O FINAL")]
    vistas = []
    for o in opcoes:
        if o and o not in vistas and not texto_proibido(o):
            vistas.append(o)
    return vistas[:3]
