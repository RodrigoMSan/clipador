"""Coleta: lista os clipes mais vistos de cada streamer (Twitch ou Kick)."""
import json
import subprocess
import time
import traceback
from urllib.parse import quote

import requests

import banco
from config import CLIPES_POR_BUSCA, PERIODOS, STREAMERS, info

# Períodos no formato da Twitch -> parâmetro "time" da API da Kick
KICK_TEMPO = {"24hr": "day", "7d": "week", "30d": "month", "all": "all"}
KICK_API = "https://kick.com/api/v2/channels/{canal}/clips?sort=view&time={tempo}"
NAVEGADOR = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
    "Accept": "application/json",
    "Accept-Language": "pt-BR,pt;q=0.9",
}


def listar_clipes_twitch(streamer, periodo, limite=CLIPES_POR_BUSCA):
    url = f"https://www.twitch.tv/{streamer}/clips?range={periodo}"
    saida = subprocess.run(
        ["yt-dlp", "-J", "--playlist-end", str(limite), url],
        capture_output=True, text=True, check=True,
    ).stdout
    dados = json.loads(saida)
    clipes = []
    for e in dados.get("entries") or []:
        if not e:
            continue
        clipes.append({
            "id": str(e["id"]),
            "streamer": streamer,
            "titulo": e.get("title") or "",
            "url": e.get("webpage_url"),
            "duracao": float(e.get("duration") or 0),
            "views": int(e.get("view_count") or 0),
            "data": e.get("upload_date") or "",
            "jogo": (e.get("categories") or [None])[0],  # jogo/categoria do clipe (arte da divisão)
        })
    return clipes


def _get_kick(url):
    """A API da Kick fica atrás do Cloudflare. Com curl_cffi o pedido se passa por um Chrome de verdade;
    sem ele, tenta com requests e cabeçalhos de navegador."""
    try:
        from curl_cffi import requests as cffi
        r = cffi.get(url, impersonate="chrome", headers={"Accept": "application/json"}, timeout=30)
    except ImportError:
        r = requests.get(url, headers=NAVEGADOR, timeout=30)
    if r.status_code != 200:
        raise RuntimeError(f"Kick respondeu {r.status_code} em {url} "
                           f"(se for 403, instale o curl_cffi: pip install curl_cffi)")
    return r.json()


def listar_clipes_kick(canal, periodo, limite=CLIPES_POR_BUSCA):
    """Clipes mais vistos do canal na Kick. A API devolve 20 por página, com cursor para a próxima."""
    base = KICK_API.format(canal=canal, tempo=KICK_TEMPO.get(periodo, "all"))
    clipes, cursor = [], None
    while len(clipes) < limite:
        dados = _get_kick(base + (f"&cursor={quote(cursor)}" if cursor else ""))
        for c in dados.get("clips") or []:
            # video_url é o .m3u8 do próprio clipe (CDN da Kick): o yt-dlp baixa direto, sem passar
            # pelo site, então o download não depende do Cloudflare.
            url = c.get("video_url") or c.get("clip_url")
            if not url:
                continue
            clipes.append({
                "id": str(c["id"]),
                "streamer": canal,
                "titulo": c.get("title") or "",
                "url": url,
                "duracao": float(c.get("duration") or 0),
                "views": int(c.get("view_count") or c.get("views") or 0),
                "data": (c.get("created_at") or "")[:10].replace("-", ""),  # AAAAMMDD, como na Twitch
                "jogo": (c.get("category") or {}).get("name"),  # ex.: "Grand Theft Auto VI (GTA)"
            })
        cursor = dados.get("nextCursor")
        if not cursor or not dados.get("clips"):
            break
        if not isinstance(cursor, str):  # às vezes vem como objeto em vez de texto JSON
            cursor = json.dumps(cursor, separators=(",", ":"))
        time.sleep(0.5)
    return clipes[:limite]


def listar_clipes(streamer, periodo, limite=None):
    limite = limite or info(streamer).get("limite", CLIPES_POR_BUSCA)
    if info(streamer)["plataforma"] == "kick":
        clipes = listar_clipes_kick(streamer, periodo, limite)
    else:
        clipes = listar_clipes_twitch(streamer, periodo, limite)
    desde = info(streamer).get("desde", "").replace("-", "")
    if desde:  # ex.: campeonato que só aceita clipes a partir de uma data
        clipes = [c for c in clipes if c["data"] and c["data"] >= desde]
    return clipes


def coletar():
    """Busca todos os streamers. Se um falhar (site fora do ar, bloqueio), os outros seguem."""
    total = 0
    for s in STREAMERS:
        for periodo in info(s).get("periodos") or PERIODOS:
            try:
                clipes = listar_clipes(s, periodo)
            except Exception:
                print(f"{s} ({periodo}): falhou a busca\n{traceback.format_exc()[-800:]}")
                continue
            banco.salvar_clipes(clipes)
            total += len(clipes)
            print(f"{s} ({periodo}): {len(clipes)} clipes")
    return total


if __name__ == "__main__":
    coletar()
