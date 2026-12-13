"""Título, gancho e legenda só falam do que aparece no vídeo (pedido do Rodrigo em 13/12/2026).

O título de um clipe da Twitch/Kick é escrito por quem clipou e muitas vezes fala de algo que não
está no trecho (ex.: o vídeo #57 levou o título "davy jones na tv?", mas a TV não aparecia: foi
apagado por parecer clickbait). Por isso:

- cada clipe é transcrito (faster-whisper, o mesmo da legenda falada) só no trecho que entra no vídeo;
- o título de um clipe só vira título/gancho/legenda se pelo menos metade das palavras importantes
  dele aparece na fala daquele trecho; título só de risada ("KKKKK") não conta;
- texto automático não promete nada ("ESPERA ATÉ O FINAL", "NÃO ESPERAVA ISSO") nem faz pergunta.
"""
import re
import unicodedata

from config import nome

# palavras que não dizem do que é o clipe (não servem para conferir)
_FRACAS = set("""a o as os um uma uns umas de da do das dos em na no nas nos por pra pro para com sem
que se e é ou mas mais muito muita isso esse essa este esta aqui ali la ele ela eles elas eu tu voce voces
nos me te lhe meu minha seu sua ja nao sim ta to vai vou foi era ser ter tem tinha como quando onde porque
entao tipo assim ai ne cara mano live clipe clip ao vivo the and of you que qual quem hein mesmo
alan paulo""".split())

# promessa/curiosidade sobre algo que pode não estar no vídeo
PROMESSA = re.compile(
    r"(espera\w*\s+at[eé]\s+o\s+final|assista\s+at[eé]|at[eé]\s+o\s+final|n[aã]o\s+esperava|ningu[eé]m\s+esperava|"
    r"olha\s+o\s+que\s+aconteceu|voc[eê]\s+n[aã]o\s+vai\s+acreditar|n[aã]o\s+vai\s+acreditar|"
    r"veja\s+o\s+que|olha\s+isso|chocante|inacredit[aá]vel)", re.I)


def _norm(texto):
    t = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]+", " ", t)


def _risada(p):
    return len(set(p)) <= 2 or re.fullmatch(r"(k|ha|hu|he|rs|ja|a)+", p) is not None


def chaves(titulo, streamer=None):
    """Palavras do título que dizem do que é o clipe."""
    fora = set(_FRACAS)
    if streamer:
        fora |= set(_norm(streamer).split()) | set(_norm(nome(streamer)).split())
    return [p for p in _norm(titulo).split() if len(p) >= 3 and p not in fora and not _risada(p)]


def _dita(p, ditas):
    for d in ditas:
        if d == p or (len(p) >= 4 and d.startswith(p)) or (len(p) >= 5 and len(d) >= 5 and d[:5] == p[:5]):
            return True
    return False


def confere(titulo, fala, streamer=None):
    """True se o título fala do que se ouve no trecho (pelo menos metade das palavras importantes)."""
    ch = chaves(titulo, streamer)
    if not ch or not fala:
        return False
    ditas = set(_norm(fala).split())
    return 2 * sum(_dita(p, ditas) for p in ch) >= len(ch)


def promete(texto):
    return bool(PROMESSA.search(texto or ""))


def sem_pergunta(texto):
    """'davy jones na tv?' -> 'davy jones na tv' (pergunta no título soa como promessa)."""
    return re.sub(r"\s*[?¿]+", "", texto or "").strip()


def titulos_fieis(clipes, falas, streamer):
    """Títulos dos clipes que aparecem de verdade no vídeo, na ordem dos clipes.
    falas: lista com a transcrição de cada clipe (mesma ordem), ou None quando não se sabe."""
    if not falas:
        return []
    bons = []
    for c, fala in zip(clipes, falas):
        t = (c.get("titulo") or "").strip()
        if confere(t, fala, streamer) and not promete(t):
            bons.append(sem_pergunta(t))
    return bons


def jogo_curto(clipes):
    """'Grand Theft Auto VI (GTA)' -> 'Grand Theft Auto VI' (do clipe que mais aparece)."""
    jogos = [c.get("jogo") for c in clipes if c.get("jogo")]
    if not jogos:
        return ""
    j = max(set(jogos), key=jogos.count)
    return re.sub(r"\s*\(.*?\)", "", j).strip()


def titulo_neutro(streamer, clipes):
    """Título descritivo, sem promessa, quando nenhum título de clipe confere."""
    quem, jogo = nome(streamer), jogo_curto(clipes)
    return f"Melhores momentos de {quem} no {jogo}" if jogo else f"Melhores momentos de {quem}"


def legenda_fiel(legenda, clipes, falas, streamer):
    """Tira da 1ª linha da legenda os títulos de clipe que não conferem com a fala.
    Linhas escritas pelo Rodrigo (que não são títulos de clipe) ficam como estão."""
    if not legenda or falas is None:
        return legenda
    linhas = legenda.split("\n")
    titulos = {(c.get("titulo") or "").strip() for c in clipes}
    partes = [p.strip() for p in linhas[0].split(" | ")]
    if not any(p in titulos for p in partes):
        return legenda
    fieis = set(titulos_fieis(clipes, falas, streamer))
    novas = [sem_pergunta(p) for p in partes if p not in titulos or sem_pergunta(p) in fieis]
    linhas[0] = " | ".join(novas) or titulo_neutro(streamer, clipes)
    return "\n".join(linhas)


# ---------- transcrição ----------

def transcrever(arquivo, inicio=0.0, fim=None):
    """Texto falado no trecho [inicio, fim] do arquivo. Devolve None se o whisper não estiver instalado."""
    try:
        import editar
        import numpy as np  # noqa: F401  (vem com o faster-whisper)
    except ImportError:
        return None
    try:
        import subprocess
        cmd = ["ffmpeg", "-loglevel", "error", *(["-ss", f"{inicio:.2f}"] if inicio else []), "-i", str(arquivo),
               *(["-t", f"{fim - inicio:.2f}"] if fim else []), "-f", "s16le", "-ac", "1", "-ar", "16000", "-"]
        bruto = subprocess.run(cmd, capture_output=True, check=True).stdout
        audio = np.frombuffer(bruto, np.int16).astype(np.float32) / 32768.0
        if not len(audio):
            return ""
        segs, _ = editar._modelo_whisper().transcribe(audio, language="pt", vad_filter=True)
        return " ".join(s.text.strip() for s in segs).strip()
    except Exception as e:  # sem fala conferida: os títulos de clipe simplesmente não são usados
        print(f"Transcrição falhou ({arquivo}): {e}")
        return None


def falas_do_video(arquivo, n_clipes):
    """Fala de cada clipe de um vídeo pronto. Vídeos novos têm a marca com o fim de cada clipe;
    nos antigos (sem marca) cada clipe recebe a fala do vídeo inteiro (conferência mais frouxa)."""
    try:
        import editar
        _, cortes = editar.marca(arquivo)
    except Exception:
        cortes = []
    if len(cortes) == n_clipes:
        falas, ini = [], 0.0
        for fim in cortes:
            falas.append(transcrever(arquivo, ini, fim))
            ini = fim
        return None if any(f is None for f in falas) else falas
    tudo = transcrever(arquivo)
    return None if tudo is None else [tudo] * n_clipes
