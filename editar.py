"""Acabamento "editado" para o vídeo final (pedido do Rodrigo em 24/11, por causa do TikTok):

- cortes mais rápidos: tira os silêncios e pausas (> 0,5 s) do meio dos clipes;
- título forte nos primeiros segundos;
- legenda falada na tela, 2 a 3 palavras por vez (transcrição local com faster-whisper), com a
  palavra mais forte em amarelo, mais alta que antes (fora da área dos botões e da descrição das
  redes) e, nos vídeos do Paulinho, logo abaixo do lower oficial;
- sem tela final (29/11/2026): o vídeo termina no auge e emenda no começo. Nos vídeos montados
  antes disso a tela preta do fim é cortada e o @ entra pequeno num canto;
- versão curta (curto=True): só até o fim do clipe mais forte, entre 20 e 45 s, para testar no
  Shorts e nos Reels.

Uso: python editar.py entrada.mp4 saida.mp4 "Título do gancho" [streamer] [--curto]
"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from config import BASE, NOSSO_ARROBA, TELA_FINAL_ANTIGA_SEG, faixa_lower

FONTE_DIR = "assets"
FONTE_NOME = "Inter Display"
SILENCIO_DB = -30
SILENCIO_MIN = 0.5
FOLGA = 0.12
GANCHO_SEG = 3.0
GANCHO_Y = 810         # topo da faixa amarela: logo abaixo da facecam, acima do lower (y 1040)
LEGENDA_Y = 1100       # topo da legenda falada (sobra ~650 px livres embaixo, onde ficam os botões)
CURTO_MIN, CURTO_MAX = 20, 50  # a versão curta termina no fim de um clipe dentro desse intervalo
AMARELO_ASS = "&H0000E5FF&"
BRANCO_ASS = "&H00FFFFFF&"
PALAVRAS_FRACAS = set("""a o as os um uma uns umas de da do das dos em na no nas nos por pra pro para com sem
que se e é ou mas mais muito muita isso esse essa este esta aqui ali lá ele ela eles elas eu tu você vocês
nós me te lhe meu minha seu sua já não sim tá tô vai vou foi era ser ter tem tinha como quando onde porque
então tipo assim aí né cara mano""".split())
VIDEO = ["-c:v", "libx264", "-preset", "medium", "-crf", "21", "-maxrate", "3800k", "-bufsize", "7600k",
         "-pix_fmt", "yuv420p", "-r", "30"]
AUDIO = ["-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2"]
_modelo = None


def _rodar(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=BASE)
    if r.returncode != 0:
        raise RuntimeError(f"Falhou: {' '.join(map(str, cmd[:4]))}...\n{r.stderr[-1500:]}")
    return r.stdout + r.stderr


def _duracao(arq):
    return float(_rodar(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(arq)]).split()[0])


def trechos_com_som(arq, fim):
    """Partes do vídeo (até `fim`) sem os silêncios longos."""
    saida = _rodar(["ffmpeg", "-hide_banner", "-t", f"{fim:.3f}", "-i", str(arq), "-af",
                    f"silencedetect=noise={SILENCIO_DB}dB:d={SILENCIO_MIN}", "-f", "null", "-"])
    inicios = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", saida)]
    finais = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", saida)]
    trechos, pos = [], 0.0
    for i, ini in enumerate(inicios):
        fim_sil = finais[i] if i < len(finais) else fim
        if ini - pos > 0.05:
            trechos.append((pos, min(fim, ini + FOLGA)))
        pos = max(pos, fim_sil - FOLGA)
    if fim - pos > 0.05:
        trechos.append((pos, fim))
    return [(a, b) for a, b in trechos if b - a > 0.25] or [(0.0, fim)]


def _modelo_whisper():
    global _modelo
    if _modelo is None:
        from faster_whisper import WhisperModel
        _modelo = WhisperModel("small", device="cpu", compute_type="int8")
    return _modelo


def _audio16k(arq):
    import numpy as np
    bruto = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(arq), "-f", "s16le", "-ac", "1", "-ar", "16000", "-"],
                           capture_output=True, check=True, cwd=BASE).stdout
    return np.frombuffer(bruto, np.int16).astype(np.float32) / 32768.0


def palavras(arq):
    segs, _ = _modelo_whisper().transcribe(_audio16k(arq), language="pt", word_timestamps=True, vad_filter=True)
    return [(w.start, w.end, w.word.strip()) for s in segs for w in (s.words or []) if w.word.strip()]


def _t(seg):
    h, r = divmod(max(0, seg), 3600)
    m, s = divmod(r, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def _limpa(txt):
    return txt.replace("{", "(").replace("}", ")").replace("\\", "")


def marca(arq):
    """Lê a marca que o montar.py grava: (vídeo novo sem tela final?, [fim de cada clipe em s])."""
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format_tags=comment", "-of", "default=nw=1:nk=1", str(arq)],
                       capture_output=True, text=True, cwd=BASE).stdout.strip()
    if not r.startswith("clipador:v2"):
        return False, []
    m = re.search(r"cortes=([\d.,]+)", r)
    return True, [float(x) for x in m.group(1).split(",") if x] if m else []


def _destacar(palavras_grupo):
    """Pinta de amarelo a palavra mais forte do grupo (a mais longa que não é palavra de ligação)."""
    candidatas = [(len(re.sub(r"\W", "", p)), i) for i, p in enumerate(palavras_grupo)
                  if re.sub(r"\W", "", p).lower() not in PALAVRAS_FRACAS and len(re.sub(r"\W", "", p)) >= 4]
    if not candidatas:
        return _quebrar(" ".join(palavras_grupo))
    _, alvo = max(candidatas)
    linhas, atual, tam = [], [], 0
    for i, p in enumerate(palavras_grupo):  # quebra em linhas de até 16 letras (a legenda não pode vazar)
        if atual and tam + 1 + len(p) > 16:
            linhas.append(" ".join(atual))
            atual, tam = [], 0
        atual.append(f"{{\\c{AMARELO_ASS}}}{p}{{\\c{BRANCO_ASS}}}" if i == alvo else p)
        tam += len(p) + (1 if tam else 0)
    linhas.append(" ".join(atual))
    return "\\N".join(linhas)


def _quebrar(txt, largura=16):
    linhas, atual = [], ""
    for p in txt.split():
        if atual and len(atual) + 1 + len(p) > largura:
            linhas.append(atual)
            atual = p
        else:
            atual = f"{atual} {p}".strip()
    if atual:
        linhas.append(atual)
    return "\\N".join(linhas[:3])


def legenda_ass(lista, gancho, dur, streamer=None, antigo=False):
    """antigo: vídeo montado antes de 29/11/2026 (facecam de 640 px, sem o @ no canto)."""
    faixa = faixa_lower(streamer) if streamer else None
    legenda_y = faixa[1] + 20 if faixa else LEGENDA_Y  # Paulinho: logo abaixo do lower
    estilos = (
        "[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\nWrapStyle: 2\n\n"
        "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: Fala,{FONTE_NOME},84,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,7,3,8,110,110,{legenda_y},1\n"
        f"Style: Gancho,{FONTE_NOME},76,&H00000000,&H00000000,&H0000E5FF,&H0000E5FF,-1,0,0,0,100,100,0,0,3,18,0,8,70,70,{GANCHO_Y},1\n"
        f"Style: Marca,{FONTE_NOME},34,&H33FFFFFF,&H33FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,0,2,9,40,40,582,1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    ev = []
    if antigo and NOSSO_ARROBA:  # os vídeos novos já trazem o @ no canto desde a montagem
        ev.append(f"Dialogue: 0,{_t(0)},{_t(dur)},Marca,,0,0,0,,{_limpa(NOSSO_ARROBA)}")
    if gancho:
        texto = _quebrar(_limpa(gancho.upper()), largura=18)
        menor = "\\fs56" if texto.count("\\N") >= 2 else ""  # 3 linhas: letra menor para não chegar no lower
        ev.append(f"Dialogue: 1,{_t(0)},{_t(min(GANCHO_SEG, dur))},Gancho,,0,0,0,,"
                  f"{{\\fad(0,200){menor}\\t(0,150,\\fscx108\\fscy108)\\t(150,300,\\fscx100\\fscy100)}}"
                  f"{texto}")
    grupo = []
    for i, (ini, fim, w) in enumerate(lista):
        grupo.append((ini, fim, w))
        prox = lista[i + 1][0] if i + 1 < len(lista) else None
        if len(grupo) == 3 or prox is None or prox - fim > 0.35 or w[-1:] in ".?!,":
            a = grupo[0][0]
            b = min(prox, grupo[-1][1] + 0.25) if prox else grupo[-1][1] + 0.25
            txt = _destacar([_limpa(x[2]).upper() for x in grupo])
            ev.append(f"Dialogue: 0,{_t(a)},{_t(b)},Fala,,0,0,0,,{{\\fscx90\\fscy90\\t(0,90,\\fscx100\\fscy100)}}{txt}")
            grupo = []
    return estilos + "\n".join(ev) + "\n"


def editar(entrada, saida, gancho="", com_legenda=True, streamer=None, curto=False):
    entrada, saida = Path(entrada), Path(saida)
    total = _duracao(entrada)
    novo, cortes = marca(entrada)
    # vídeo antigo: a tela preta do fim sai (o @ volta como marca pequena no canto)
    fim_conteudo = total if novo else max(1.0, total - TELA_FINAL_ANTIGA_SEG)
    foi_curto = False
    if curto:
        opcoes = [c for c in cortes if CURTO_MIN <= c <= CURTO_MAX and c < fim_conteudo - 1]
        if opcoes:
            fim_conteudo, foi_curto = max(opcoes), True
    trechos = trechos_com_som(entrada, fim_conteudo)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        # 1) corta as pausas
        sel = "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in trechos)
        cortado = tmp / "cortado.mp4"
        _rodar(["ffmpeg", "-y", "-loglevel", "error", "-t", f"{fim_conteudo:.3f}", "-i", str(entrada),
                "-vf", f"select='{sel}',setpts=N/FRAME_RATE/TB", "-af", f"aselect='{sel}',asetpts=N/SR/TB",
                *VIDEO, *AUDIO, str(cortado)])
        dur = _duracao(cortado)
        # 2) legenda, gancho e (nos antigos) o @ no canto; sem tela final: termina no auge e emenda (loop)
        lista = palavras(cortado) if com_legenda else []
        ass = tmp / "legenda.ass"
        ass.write_text(legenda_ass(lista, gancho, dur, streamer, antigo=not novo), encoding="utf-8")
        filtro = f"subtitles=filename='{ass.as_posix()}':fontsdir='{FONTE_DIR}'"
        _rodar(["ffmpeg", "-y", "-loglevel", "error", "-i", str(cortado), "-vf", filtro, *VIDEO, "-c:a", "copy",
                "-movflags", "+faststart", str(saida)])
    return {"antes": round(total, 1), "depois": round(_duracao(saida), 1), "cortes": len(trechos) - 1,
            "palavras": len(lista), "curto": foi_curto, "tela_final_tirada": not novo}


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--curto"]
    print(editar(args[0], args[1], args[2] if len(args) > 2 else "", streamer=args[3] if len(args) > 3 else None,
                 curto="--curto" in sys.argv))
