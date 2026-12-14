"""Publicação no YouTube (Shorts) pela API oficial, sem senha: usa uma autorização (refresh token).

Variáveis (Secrets do GitHub ou .env):
  YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET, YOUTUBE_REFRESH_TOKEN
  YOUTUBE_PRIVACIDADE  public | unlisted | private  (padrão: public)
"""
import json
import os
from pathlib import Path

import requests

import banco
import conferir
from config import garantir_hashtags, limpar_texto, nome, titulo_bom

CLIENT_ID = os.getenv("YOUTUBE_CLIENT_ID", "")
CLIENT_SECRET = os.getenv("YOUTUBE_CLIENT_SECRET", "")
REFRESH_TOKEN = os.getenv("YOUTUBE_REFRESH_TOKEN", "")
PRIVACIDADE = os.getenv("YOUTUBE_PRIVACIDADE", "public")
CATEGORIA_JOGOS = "20"


def configurado():
    return bool(CLIENT_ID and CLIENT_SECRET and REFRESH_TOKEN)


def _token_de_acesso():
    r = requests.post("https://oauth2.googleapis.com/token", data={
        "client_id": CLIENT_ID, "client_secret": CLIENT_SECRET,
        "refresh_token": REFRESH_TOKEN, "grant_type": "refresh_token",
    }, timeout=30)
    dados = r.json()
    if "access_token" not in dados:
        raise RuntimeError(f"YouTube recusou a autorização: {dados.get('error_description') or dados.get('error')}")
    return dados["access_token"]


def titulo_e_descricao(video, clipes, falas=None):
    """Título curto (até 100 caracteres) com #shorts; a legenda vira a descrição.
    Só usa título de clipe que confere com o que é dito no vídeo (conferir.py, 13/12/2026): o do clipe
    mais visto entre os que conferem; nenhum confere -> título neutro (quem + jogo). falas: transcrição
    de cada clipe, na ordem de `clipes` (padrão: a guardada no banco)."""
    quem = nome(video["streamer"])
    falas = falas if falas is not None else banco.falas(video)
    pares = sorted(zip(clipes, falas or [None] * len(clipes)), key=lambda p: -(p[0].get("views") or 0))
    fieis = [t for t in conferir.titulos_fieis([c for c, _ in pares], [f for _, f in pares], video["streamer"])
             if titulo_bom(t)] if falas else []
    base = limpar_texto(video["streamer"], fieis[0] if fieis else "") or conferir.titulo_neutro(video["streamer"], clipes)
    titulo = f"{base.strip()} | {quem} #shorts"
    if len(titulo) > 100:
        titulo = base.strip()[: 100 - len(f" | {quem} #shorts") - 1] + f"… | {quem} #shorts"
    legenda = conferir.legenda_fiel(video["legenda"], clipes, falas, video["streamer"])
    return titulo, garantir_hashtags(video["streamer"], legenda)


def publicar(arquivo, titulo, descricao, tags=(), prog=None):
    """Envia o vídeo e devolve o link do Short. prog(pct, etapa) mostra o progresso."""
    prog = prog or (lambda *a, **k: None)
    token = _token_de_acesso()
    metadados = {
        "snippet": {"title": titulo, "description": descricao[:4900], "tags": list(tags)[:15],
                    "categoryId": CATEGORIA_JOGOS, "defaultLanguage": "pt-BR"},
        "status": {"privacyStatus": PRIVACIDADE, "selfDeclaredMadeForKids": False},
    }
    tamanho = Path(arquivo).stat().st_size
    ini = requests.post(
        "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8",
                 "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(tamanho)},
        data=json.dumps(metadados), timeout=30)
    if ini.status_code != 200 or "Location" not in ini.headers:
        raise RuntimeError(f"YouTube não aceitou o envio: {ini.text[:300]}")
    destino = ini.headers["Location"]

    # Envia em pedaços de 8 MB, retomando de onde parou se a conexão cair
    pedaco, enviado, falhas = 8 * 1024 * 1024, 0, 0
    with open(arquivo, "rb") as f:
        while enviado < tamanho:
            f.seek(enviado)
            dados = f.read(pedaco)
            fim = enviado + len(dados) - 1
            try:
                r = requests.put(destino, data=dados, timeout=300, headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Range": f"bytes {enviado}-{fim}/{tamanho}"})
            except requests.RequestException:
                falhas += 1
                if falhas > 5:
                    raise
                r = requests.put(destino, timeout=60, headers={
                    "Authorization": f"Bearer {token}", "Content-Range": f"bytes */{tamanho}"})
            if r.status_code in (200, 201):
                video_id = r.json()["id"]
                prog(100, "Publicado no YouTube", True)
                return f"https://youtube.com/shorts/{video_id}", r.json().get("status", {}).get("privacyStatus")
            if r.status_code == 308:  # recebido em parte
                faixa = r.headers.get("Range")
                enviado = int(faixa.split("-")[1]) + 1 if faixa else 0
                prog(enviado / tamanho * 99, f"Publicando no YouTube ({enviado * 100 // tamanho}%)")
                continue
            if r.status_code >= 500:
                falhas += 1
                if falhas > 5:
                    raise RuntimeError(f"YouTube instável: {r.status_code}")
                continue
            raise RuntimeError(f"YouTube recusou o vídeo: {r.text[:300]}")
    raise RuntimeError("Envio ao YouTube terminou sem confirmação.")
