"""Sugestões de gancho (o título forte em faixa amarela dos 3 primeiros segundos).

O bot mostra até 3 opções no Telegram e o Rodrigo escolhe uma ou escreve a dele. Assim o texto que
abre o vídeo é escolhido por uma pessoa (o campeonato do Paulinho proíbe corte feito só com IA).
Desde 13/12/2026 as opções só falam do que aparece no vídeo (conferir.py): o título de um clipe só
entra se bate com a fala daquele trecho, a outra opção só descreve (quem + jogo), e nada de promessa
("ESPERA ATÉ O FINAL", "NÃO ESPERAVA ISSO") nem pergunta.
"""
import conferir
from config import nome, texto_proibido

MAX = 44  # o gancho ocupa até 3 linhas na tela (com 3, a letra diminui)


def _curto(t):
    t = " ".join(t.split()).upper()
    return t if len(t) <= MAX else t[:MAX].rsplit(" ", 1)[0]


def sugerir(streamer, clipes, falas=None):
    """Até 3 ganchos fiéis ao vídeo. falas: transcrição de cada clipe (mesma ordem de `clipes`);
    sem ela (vídeos antigos) nenhum título de clipe é sugerido, porque não dá para conferir."""
    quem = nome(streamer).upper()
    opcoes = []
    # 1) título de clipe que confere com a fala, do clipe mais visto para o menos visto
    pares = sorted(zip(clipes, falas or [None] * len(clipes)), key=lambda p: -(p[0].get("views") or 0))
    fieis = conferir.titulos_fieis([c for c, _ in pares], [f for _, f in pares], streamer) if falas else []
    opcoes += [_curto(t) for t in fieis[:2]]
    # 2) descritivo: quem e o jogo
    jogo = conferir.jogo_curto(clipes)
    opcoes.append(_curto(f"{quem} NO {jogo}" if jogo else f"MELHORES MOMENTOS DO {quem}"))
    vistas = []
    for o in opcoes:
        if o and o not in vistas and not texto_proibido(o) and not conferir.promete(o):
            vistas.append(o)
    return vistas[:3]
