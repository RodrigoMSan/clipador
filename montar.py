"""Montagem: escolhe clipes, baixa, monta no padrão 9:16 e junta num vídeo só.

Padrão (29/11/2026, pesquisa de retenção): facecam maior no topo (1080x760), gameplay embaixo
(1080x1160), um assunto por vídeo (clipes da mesma live), o 1º clipe começa no pico da reação,
zoom rápido na facecam nos gritos, contador "2/3" e título curto em cada troca, efeito sonoro
leve nas trocas, nosso @ pequeno num canto e nada de tela final: o vídeo termina no auge e emenda
no começo (loop).
"""
import json
import subprocess
import tempfile
from pathlib import Path

import re

import cv2

import banco
import conferir
from progresso import SemProgresso
from config import (BASE, BRUTOS, CLIPE_MIN, DADOS, DIVISAO, DIVISAO_Y, DURACAO_MAX, DURACAO_MIN,
                    FACECAM_SO_NO_CANTO, FOLGA_CORTES, FONTE, NOSSO_ARROBA, PRONTOS, arte_divisao, campeonato,
                    credito, hashtags, info, titulo_bom)

LARG, ALT = 1080, 1920
CAM_ALT = 760  # 40% da tela: em corte de live o rosto (a reação) é o que prende
JOGO_ALT = ALT - CAM_ALT
# Sem facecam: o quadro 16:9 inteiro fica no meio (1080x608), com fundo desfocado
MEIO_ALT = LARG * 9 // 16
MEIO_TOPO = (ALT - MEIO_ALT) // 2
AMARELO = "0xFFE500"
ZOOM = 1.15        # zoom rápido na facecam nos picos de reação
ZOOM_ANTES, ZOOM_DEPOIS = 0.5, 0.9
TITULO_SEG = 2.5   # quanto tempo o título curto de cada troca fica na tela
CREDITO_SEG = 3.0
# Marca que o editar.py lê: vídeo sem tela final e onde cada clipe termina (para a versão curta)
VERSAO = "clipador:v2"
FPS = 30
VIDEO_OPTS = ["-c:v", "libx264", "-preset", "medium", "-crf", "21",
              "-maxrate", "3800k", "-bufsize", "7600k", "-pix_fmt", "yuv420p", "-r", str(FPS)]
AUDIO_OPTS = ["-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2"]


def rodar(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=BASE)
    if r.returncode != 0:
        raise RuntimeError(f"Falhou: {' '.join(cmd[:4])}...\n{r.stderr[-1500:]}")
    return r.stdout


def rodar_ffmpeg(cmd, dur, prog, etapa):
    """Roda o FFmpeg lendo o progresso real (tempo já processado / duração)."""
    cmd = [cmd[0], "-progress", "pipe:1", "-nostats", *cmd[1:]]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=BASE)
    for linha in p.stdout:
        if linha.startswith("out_time_us=") and dur:
            try:
                feito = int(linha.split("=")[1]) / 1e6
                prog(min(100, feito / dur * 100), etapa)
            except ValueError:
                pass
    err = p.stderr.read()
    if p.wait() != 0:
        raise RuntimeError(f"FFmpeg falhou:\n{err[-1500:]}")


def duracao(arquivo):
    return float(rodar(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", str(arquivo)]).strip())


# ---------- 1. escolher clipes ----------

def _juntar(lista):
    """Clipes da lista (já em ordem de views) até a soma passar do alvo, sem estourar o máximo."""
    alvo, maximo = DURACAO_MIN + FOLGA_CORTES, DURACAO_MAX + FOLGA_CORTES
    escolhidos, total = [], 0.0
    for c in lista:
        if total + c["duracao"] > maximo:
            continue
        escolhidos.append(c)
        total += c["duracao"]
        if total >= alvo:
            return escolhidos
    return None


def escolher_clipes(streamer):
    """Um assunto por vídeo: tenta juntar clipes da mesma live (mesmo dia), começando pelo dia do clipe
    mais visto. Clipes sem ligação viram um ponto de saída a cada troca. Se nenhum dia tem clipes
    que bastem, cai na mistura dos mais vistos (como antes)."""
    livres = [c for c in banco.clipes_livres(streamer) if c["duracao"] >= CLIPE_MIN]
    jogos = info(streamer).get("jogos")
    if jogos:  # só os jogos liberados para este streamer (categoria da Kick/Twitch)
        livres = [c for c in livres if c.get("jogo") in jogos]
    fora = info(streamer).get("clipes_fora", [])
    livres = [c for c in livres
              if not any(c["id"].startswith(f[:-1]) if f.endswith("*") else c["id"] == f for f in fora)]
    por_dia = {}
    for c in livres:
        if c["data"]:
            por_dia.setdefault(c["data"], []).append(c)
    escolhidos = None
    for dia in dict.fromkeys(c["data"] for c in livres if c["data"]):
        escolhidos = _juntar(por_dia[dia])
        if escolhidos:
            break
    escolhidos = escolhidos or _juntar(livres)
    if not escolhidos:
        return None
    # Mais forte primeiro, segundo mais forte por último
    if len(escolhidos) > 2:
        escolhidos = [escolhidos[0]] + escolhidos[2:] + [escolhidos[1]]
    return escolhidos


# ---------- 2. baixar ----------

def baixar(clipe, prog=None, etapa="Baixando"):
    destino = BRUTOS / f"{clipe['id']}.mp4"
    if destino.exists():
        return destino
    cmd = ["yt-dlp", "-q", "--progress", "--newline",
           "--progress-template", "download:PCT %(progress._percent_str)s",
           "-f", "best[height<=?1080]/best", "--merge-output-format", "mp4", "-o", str(destino), clipe["url"]]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=BASE)
    for linha in p.stdout:
        m = re.search(r"PCT\s+([\d.]+)%", linha)
        if m and prog:
            prog(float(m.group(1)), etapa)
    err = p.stderr.read()
    if p.wait() != 0:
        raise RuntimeError(f"Download falhou:\n{err[-800:]}")
    return destino


# ---------- 3. achar a facecam ----------

_detector = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")


def detectar_rosto(arquivo, amostras=8):
    """Procura o rosto do streamer em vários quadros e devolve a posição mais frequente."""
    cap = cv2.VideoCapture(str(arquivo))
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
    w = cap.get(cv2.CAP_PROP_FRAME_WIDTH)
    escala = 960 / w
    achados = []
    for i in range(amostras):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(n * (i + 0.5) / amostras))
        ok, quadro = cap.read()
        if not ok:
            continue
        cinza = cv2.cvtColor(cv2.resize(quadro, None, fx=escala, fy=escala), cv2.COLOR_BGR2GRAY)
        rostos = _detector.detectMultiScale(cinza, 1.1, 6, minSize=(30, 30), maxSize=(170, 170))
        for (x, y, fw, fh) in rostos:
            achados.append((x / escala, y / escala, fw / escala, fh / escala))
    cap.release()
    if not achados:
        return None
    # Agrupa por posição e fica com o grupo que aparece em mais quadros (a webcam é fixa)
    grupos = []
    for a in achados:
        cx, cy = a[0] + a[2] / 2, a[1] + a[3] / 2
        for g in grupos:
            gx, gy = g[0][0] + g[0][2] / 2, g[0][1] + g[0][3] / 2
            if abs(cx - gx) < 80 and abs(cy - gy) < 80:
                g.append(a)
                break
        else:
            grupos.append([a])
    melhor = max(grupos, key=len)
    if len(melhor) < 2:
        return None
    med = lambda k: sorted(a[k] for a in melhor)[len(melhor) // 2]
    return (med(0), med(1), med(2), med(3))


def rosto_no_canto(rosto, w):
    """Webcam sobreposta fica na borda; rosto no meio do quadro é gente na cena (live IRL)."""
    cx = rosto[0] + rosto[2] / 2
    return cx < w * 0.3 or cx > w * 0.7


def recorte_cam(rosto, w, h, area=None):
    """Retângulo da facecam em volta do rosto, na proporção da faixa de cima.
    area = (x0, y0, x1, y1) do quadro da webcam na tela da live (em 1920x1080): o recorte não sai dele,
    para não pegar o que o streamer põe em volta da cam (ex.: QR code de sorteio, que conta como link)."""
    x, y, fw, fh = rosto
    cw = min(fw * 3.4, w)
    ch = cw * CAM_ALT / LARG
    cx, cy = x + fw / 2, y + fh / 2
    lx0, ly0, lx1, ly1 = 0, 0, w, h
    if area:
        k = w / 1920
        ax0, ay0, ax1, ay1 = (v * k for v in area)
        if ax0 <= cx <= ax1 and ay0 <= cy <= ay1:  # rosto dentro do quadro da webcam
            lx0, ly0, lx1, ly1 = ax0, ay0, ax1, ay1
            cw = min(cw, lx1 - lx0, (ly1 - ly0) * LARG / CAM_ALT)
            ch = cw * CAM_ALT / LARG
    x0 = min(max(cx - cw / 2, lx0), lx1 - cw)
    y0 = min(max(cy - ch * 0.45, ly0), ly1 - ch)
    return int(x0), int(y0), int(cw) // 2 * 2, int(ch) // 2 * 2


def recorte_jogo(cam, w, h):
    """Faixa central do gameplay; desvia da facecam quando ela está no meio."""
    jw = int(h * LARG / JOGO_ALT) // 2 * 2
    x0 = (w - jw) // 2
    if cam:
        cx0, _, cw, _ = cam
        if cx0 < x0 + jw and cx0 + cw > x0:  # sobrepõe
            esquerda = cx0 - jw
            direita = cx0 + cw
            x0 = esquerda if esquerda >= 0 and cx0 > w - (cx0 + cw) else min(direita, w - jw)
            x0 = max(0, min(x0, w - jw))
    return x0, 0, jw, h


# ---------- 4. ler o áudio: onde estão as reações ----------

def volume_por_tempo(arquivo):
    """Volume (loudness momentânea, LUFS) a cada 0,1 s: [(t, volume)]. Sem áudio, lista vazia."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-loglevel", "error", "-i", str(arquivo), "-vn",
                        "-af", "ebur128=metadata=1,ametadata=print:key=lavfi.r128.M:file=-", "-f", "null", "-"],
                       capture_output=True, text=True, cwd=BASE)
    tempos = [float(x) for x in re.findall(r"pts_time:([\d.]+)", r.stdout)]
    volumes = [float(x) for x in re.findall(r"lavfi\.r128\.M=(-?[\d.]+)", r.stdout)]
    return list(zip(tempos, volumes))


def _com_som(pontos):
    return [(t, m) for t, m in pontos if m > -60]


def inicio_no_pico(pontos, dur, antes=1.0, max_frac=0.4):
    """Onde começar o clipe: ~1 s antes da primeira reação forte (grito, risada), para o vídeo abrir
    no meio da ação. Nunca corta mais que 40% do clipe; lead-in curto (< 0,5 s) fica como está."""
    validos = _com_som(pontos)
    if not validos:
        return 0.0
    teto = max(m for _, m in validos)
    for t, m in validos:
        if m >= teto - 6:
            ini = min(max(0.0, t - 0.4 - antes), dur * max_frac)  # t é o fim da janela de 0,4 s
            return round(ini, 2) if ini >= 0.5 else 0.0
    return 0.0


def picos(pontos, faixa_db=4, intervalo=3.0, maximo=3):
    """Até 3 momentos mais altos do clipe, a pelo menos 3 s um do outro (para o zoom na facecam)."""
    validos = _com_som(pontos)
    if not validos:
        return []
    teto = max(m for _, m in validos)
    escolhidos = []
    for t, m in sorted(validos, key=lambda x: -x[1]):
        if m < teto - faixa_db or len(escolhidos) >= maximo:
            break
        if all(abs(t - e) >= intervalo for e in escolhidos):
            escolhidos.append(t - 0.2)  # meio da janela
    return sorted(escolhidos)


# ---------- 5. montar cada clipe no padrão ----------

def _texto(t):
    return (t.replace("\\", "\\\\").replace(":", "\\:").replace("'", "’")
            .replace("%", ""))


def _linhas(t, largura=20, maximo=2):
    linhas, atual = [], ""
    for p in " ".join(t.split()).upper().split():
        if atual and len(atual) + 1 + len(p) > largura:
            linhas.append(atual)
            atual = p
        else:
            atual = f"{atual} {p}".strip()
    if atual:
        linhas.append(atual)
    return linhas[:maximo]


def _desenhar(texto, x, y, tamanho, cor="white", caixa=None, ate=None, alfa=1.0):
    # sem caixa amarela: fundo escuro discreto, para ler por cima de qualquer overlay da live
    extra = f":box=1:boxcolor={caixa}:boxborderw=14" if caixa else ":box=1:boxcolor=black@0.5:boxborderw=8"
    quando = f":enable='lt(t,{ate})'" if ate else ""
    return (f"drawtext=fontfile='{FONTE}':text='{_texto(texto)}':fontsize={tamanho}:fontcolor={cor}@{alfa}"
            f"{extra}:x={x}:y={y}{quando}")


def textos_do_clipe(streamer, topo_jogo, ordem=None, total=None, titulo=None):
    """Marca d'água do @, crédito curto, contador "2/3" e título curto da troca.
    Tudo fica na faixa de baixo da facecam ou no alto do jogo: longe dos botões das redes e fora da
    faixa do lower do Paulinho (y 1040 a 1240)."""
    y_faixa = topo_jogo - 62
    filtros = [_desenhar(NOSSO_ARROBA, "w-text_w-40", y_faixa, 34, alfa=0.8)]
    x_credito = 40
    if total and total > 1:
        filtros.append(_desenhar(f"{ordem}/{total}", 40, y_faixa - 4, 40, cor="black", caixa=AMARELO))
        x_credito = 160
    filtros.append(_desenhar(credito(streamer), x_credito, y_faixa, 34, ate=CREDITO_SEG, alfa=0.9))
    if titulo:
        for i, linha in enumerate(_linhas(titulo)):
            filtros.append(_desenhar(linha, "(w-text_w)/2", topo_jogo + 90 + i * 84, 58, cor="black",
                                     caixa=AMARELO, ate=TITULO_SEG))
    return ",".join(filtros)


def montar_clipe(bruto, streamer, saida, prog=None, etapa="Montando", inicio=0.0, ordem=None, total=None,
                 titulo=None, pontos=None, jogo=None):
    """Monta um clipe no 9:16. inicio: de onde começar (pico da reação); ordem/total: contador;
    titulo: texto curto da troca (do 2º clipe em diante); pontos: volume_por_tempo(bruto);
    jogo: categoria do clipe na Twitch/Kick, escolhe a arte da divisão entre a facecam e o jogo."""
    cap = cv2.VideoCapture(str(bruto))
    w, h = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cap.release()
    rosto = detectar_rosto(bruto)
    if rosto and streamer in FACECAM_SO_NO_CANTO and not rosto_no_canto(rosto, w):
        rosto = None
    dur = duracao(bruto) - inicio
    entradas = ["-i", str(bruto)]
    arte = arte_divisao(jogo) if DIVISAO else None
    if arte and not (BASE / arte).exists():
        arte = None
    if rosto:
        cam = recorte_cam(rosto, w, h, info(streamer).get("cam_area"))
        jx, jy, jw, jh = recorte_jogo(cam, w, h)
        cx, cy, cw, ch = cam
        textos = textos_do_clipe(streamer, CAM_ALT, ordem, total, titulo)
        janelas = [(max(0.0, p - inicio - ZOOM_ANTES), p - inicio + ZOOM_DEPOIS)
                   for p in picos(pontos or []) if p - inicio > 0]
        if janelas:
            quando = "+".join(f"between(t,{a:.2f},{b:.2f})" for a, b in janelas)
            zw, zh = int(LARG * ZOOM) // 2 * 2, int(CAM_ALT * ZOOM) // 2 * 2
            facecam = (f"[a]crop={cw}:{ch}:{cx}:{cy},scale={LARG}:{CAM_ALT},split=2[c1][c2];"
                       f"[c2]scale={zw}:{zh},crop={LARG}:{CAM_ALT}[cz];"
                       f"[c1][cz]overlay=0:0:enable='{quando}'[cam];")
        else:
            facecam = f"[a]crop={cw}:{ch}:{cx}:{cy},scale={LARG}:{CAM_ALT}[cam];"
        if arte:
            # Arte temática do jogo no lugar da linha preta (fica entre o @ e o gancho, y 746 a 790)
            entradas += ["-loop", "1", "-i", arte]
            divisao = f"[pilha];[1:v]format=rgba[arte];[pilha][arte]overlay=0:{DIVISAO_Y}:shortest=1,"
        else:
            divisao = f",drawbox=x=0:y={CAM_ALT - 3}:w={LARG}:h=6:color=black@0.9:t=fill,"
        filtro = (
            f"[0:v]split=2[a][b];{facecam}"
            f"[b]crop={jw}:{jh}:{jx}:{jy},scale={LARG}:{JOGO_ALT}[jogo];"
            f"[cam][jogo]vstack{divisao}"
            f"{textos},setsar=1,fps={FPS}[v]"
        )
        layout = "facecam" + (f" (zoom em {len(janelas)} picos)" if janelas else "")
        if arte:
            layout += f", arte {Path(arte).stem}"
    else:
        # Sem webcam visível: quadro inteiro no meio, fundo desfocado
        textos = textos_do_clipe(streamer, MEIO_TOPO, ordem, total, titulo)
        filtro = (
            f"[0:v]split=2[a][b];"
            f"[a]scale=-2:{ALT},crop={LARG}:{ALT},boxblur=30:3,eq=brightness=-0.15[fundo];"
            f"[b]scale={LARG}:{MEIO_ALT}[meio];"
            f"[fundo][meio]overlay=0:{MEIO_TOPO},{textos},setsar=1,fps={FPS}[v]"
        )
        layout = "sem facecam"
    rodar_ffmpeg(["ffmpeg", "-y", "-loglevel", "error", *(["-ss", f"{inicio:.2f}"] if inicio else []),
                  *entradas, "-filter_complex", filtro,
                  "-map", "[v]", "-map", "0:a?", *VIDEO_OPTS, *AUDIO_OPTS, str(saida)],
                 dur, prog or (lambda *a: None), etapa)
    return layout + (f", começa em {inicio:.1f}s" if inicio else "")


def som_de_transicao():
    """Whoosh curto e neutro, feito aqui mesmo com ruído filtrado (sem direitos autorais de ninguém)."""
    arq = DADOS / "whoosh.wav"
    if not arq.exists():
        rodar(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anoisesrc=d=0.45:c=pink:a=0.6",
               "-af", "highpass=f=500,lowpass=f=6000,afade=t=in:d=0.2,afade=t=out:st=0.2:d=0.25,volume=0.5",
               "-ar", "48000", "-ac", "2", str(arq)])
    return arq


def com_transicoes(entrada, trocas, saida, cortes):
    """Mistura o whoosh em cada troca de clipe e grava a marca VERSAO com o fim de cada clipe."""
    marca = ["-metadata", f"comment={VERSAO};cortes=" + ",".join(f"{c:.2f}" for c in cortes)]
    if not trocas:
        rodar(["ffmpeg", "-y", "-loglevel", "error", "-i", str(entrada), "-c", "copy", *marca,
               "-movflags", "+faststart", str(saida)])
        return
    n = len(trocas)
    partes = "".join(f"[w{i}]adelay={int(max(0, t - 0.2) * 1000)}:all=1[d{i}];" for i, t in enumerate(trocas))
    filtro = (f"[1:a]asplit={n}" + "".join(f"[w{i}]" for i in range(n)) + ";" + partes +
              "[0:a]" + "".join(f"[d{i}]" for i in range(n)) +
              f"amix=inputs={n + 1}:duration=first:normalize=0[a]")
    rodar(["ffmpeg", "-y", "-loglevel", "error", "-i", str(entrada), "-i", str(som_de_transicao()),
           "-filter_complex", filtro, "-map", "0:v", "-map", "[a]", "-c:v", "copy", *AUDIO_OPTS, *marca,
           "-movflags", "+faststart", str(saida)])


def _garantir_audio(arquivo, tmp):
    """Clipes sem trilha de áudio quebram a junção; adiciona silêncio."""
    tem = rodar(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
                 "-of", "csv=p=0", str(arquivo)]).strip()
    if tem:
        return arquivo
    novo = Path(tmp) / f"a_{arquivo.name}"
    rodar(["ffmpeg", "-y", "-loglevel", "error", "-i", str(arquivo), "-f", "lavfi",
           "-i", "anullsrc=r=48000:cl=stereo", "-shortest", "-c:v", "copy", *AUDIO_OPTS, str(novo)])
    return novo


def aplicar_lower(entrada, streamer, saida, prog=None, etapa="Colocando o lower"):
    """Passa a animação oficial do streamer (lower) uma vez só por cima dos clipes (sem repetir).
    Devolve False se o streamer não tem lower."""
    dados = info(streamer)
    if not dados.get("lower") or not (BASE / dados["lower"]).exists():
        return False
    y_gif, alt = dados.get("lower_faixa", (0, ALT))
    corte = f"trim=duration={dados['lower_duracao']}," if dados.get("lower_duracao") else ""
    inicio = float(dados.get("lower_inicio", 0))
    filtro = (f"[1:v]{corte}setpts=PTS-STARTPTS+{inicio}/TB,crop={LARG}:{alt}:0:{y_gif},fps={FPS},"
              f"format=rgba[lw];"
              f"[0:v][lw]overlay=0:{dados.get('lower_y', y_gif)}:eof_action=pass:format=auto,format=yuv420p[v]")
    rodar_ffmpeg(["ffmpeg", "-y", "-loglevel", "error", "-i", str(entrada),
                  "-i", str(BASE / dados["lower"]),
                  "-filter_complex", filtro, "-map", "[v]", "-map", "0:a?", *VIDEO_OPTS, "-c:a", "copy",
                  str(saida)],
                 duracao(entrada), prog or (lambda *a: None), etapa)
    return True


# ---------- 5. tudo junto ----------

def legenda_sugerida(streamer, clipes, falas=None):
    """1ª linha: só os títulos de clipe que conferem com o que é dito no trecho (conferir.py, 13/12/2026);
    nenhum confere -> título neutro (quem + jogo). Regra 10 do campeonato: ligada ao corte, em português."""
    bons = [t for t in conferir.titulos_fieis(clipes, falas, streamer) if titulo_bom(t)][:3]
    titulos = " | ".join(bons) or conferir.titulo_neutro(streamer, clipes)
    if campeonato(streamer):
        return f"{titulos}\n\nCortes das lives do {credito(streamer)}\n{hashtags(streamer)}"
    return f"{titulos}\n\nClipes de {credito(streamer)}\n{hashtags(streamer)}"


def gerar_video(streamer, prog=None):
    """prog: função(pct 0–100, etapa) para mostrar a barra de progresso."""
    prog = prog or SemProgresso().atualizar
    clipes = escolher_clipes(streamer)
    if not clipes:
        print(f"{streamer}: clipes livres insuficientes para passar de {DURACAO_MIN}s")
        return None
    n = len(clipes)
    fatia = 88 / n  # 0–88% para os clipes, o resto para lower, transições e junção
    with tempfile.TemporaryDirectory() as tmp:
        partes, layouts, cortes, falas = [], [], [], []
        for i, c in enumerate(clipes):
            ini = i * fatia
            baixar(c, lambda p, e: prog(ini + fatia * 0.3 * p / 100, e),
                   f"Baixando clipe {i + 1} de {n}")
            prog(ini + fatia * 0.3, f"Montando clipe {i + 1} de {n} no 9:16")
            bruto = BRUTOS / f"{c['id']}.mp4"
            pontos = volume_por_tempo(bruto)
            inicio = inicio_no_pico(pontos, duracao(bruto)) if i == 0 else 0.0
            # o que é dito no trecho que entra no vídeo: o título do clipe só aparece se confere com isso
            falas.append(conferir.transcrever(bruto, inicio))
            titulo = None
            if i > 0 and titulo_bom(c["titulo"]) and conferir.confere(c["titulo"], falas[-1], streamer) \
                    and not conferir.promete(c["titulo"]):
                titulo = conferir.sem_pergunta(c["titulo"])
            parte = Path(tmp) / f"{i:02d}.mp4"
            layouts.append(montar_clipe(bruto, streamer, parte,
                                        lambda p, e: prog(ini + fatia * (0.3 + 0.7 * p / 100), e),
                                        f"Montando clipe {i + 1} de {n} no 9:16", inicio=inicio,
                                        ordem=i + 1, total=n, titulo=titulo, pontos=pontos,
                                        jogo=c.get("jogo")))
            partes.append(_garantir_audio(parte, tmp))
            cortes.append((cortes[-1] if cortes else 0.0) + duracao(partes[-1]))
        prog(90, "Juntando os clipes")
        lista = Path(tmp) / "clipes.txt"
        lista.write_text("".join(f"file '{Path(p).as_posix()}'\n" for p in partes))
        juntos = Path(tmp) / "juntos.mp4"
        rodar(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lista),
               "-c", "copy", str(juntos)])
        if info(streamer).get("lower"):
            prog(92, "Colocando o lower do streamer")
            com_lower = Path(tmp) / "com_lower.mp4"
            if aplicar_lower(juntos, streamer, com_lower):
                juntos = com_lower
        prog(96, "Efeito sonoro nas trocas de clipe")
        # Final do id: os ids da Kick começam todos com "clip_0", então o começo repetia o nome
        # e um vídeo novo sobrescrevia o anterior no link público (vídeos duplicados nas redes).
        nome = f"{streamer}_{'-'.join(c['id'].removeprefix('clip_')[-8:] for c in clipes)}.mp4"
        saida = PRONTOS / nome
        com_transicoes(juntos, cortes[:-1], saida, cortes)
    dur = duracao(saida)
    falas = None if any(f is None for f in falas) else falas
    vid = banco.criar_video(streamer, clipes, saida, dur, legenda_sugerida(streamer, clipes, falas), falas)
    prog(100, f"Vídeo #{vid} pronto ({dur:.0f}s)")
    print(f"Vídeo {vid}: {saida.name} ({dur:.0f}s, {len(clipes)} clipes, layouts: {'; '.join(layouts)})")
    return vid


if __name__ == "__main__":
    import sys
    from config import STREAMERS
    from progresso import Progresso
    gerar_video(sys.argv[1] if len(sys.argv) > 1 else STREAMERS[0], Progresso("Montando").atualizar)
