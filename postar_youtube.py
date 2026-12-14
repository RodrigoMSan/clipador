"""Posta o próximo vídeo aprovado no YouTube e, com META_TOKEN, nos Reels do Instagram e do Facebook,
sem o bot ligado (usado quando o Actions está fora).

Lê o estado do ramo `estado`, escolhe o próximo aprovado (mais novos primeiro: clipe mais recente,
depois o número maior), baixa o 1080p das Releases, envia ao YouTube, grava o link no
banco (coluna youtube) e salva o estado de volta no ramo `estado`.

Precisa de YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET e YOUTUBE_REFRESH_TOKEN no ambiente.
Antes de enviar, aplica o acabamento "editado" (editar.py): corta pausas, gancho e legenda na tela.
O gancho escolhido pelo Rodrigo no Telegram (coluna gancho) vale mais que o --gancho.
Com CLIPADOR_CURTO_REDES (ex.: youtube,instagram,facebook) essas redes recebem a versão curta
(só o clipe mais forte); o TikTok recebe sempre a longa.

Uso:
  python postar_youtube.py --proximo                 mostra o próximo vídeo da fila (para escrever o gancho)
  python postar_youtube.py --gancho "TEXTO" [--video N]   edita e posta (YouTube, Instagram, Facebook)
  python postar_youtube.py --so-editar N --gancho "TEXTO"  só edita e devolve um link público (TikTok)
  python postar_youtube.py --teste                   só confere as autorizações
"""
import json
import sqlite3
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

import requests

import banco
import conferir
import ganchos
import meta
import midia
import youtube
from config import CURTO_REDES, garantir_hashtags, limpar_texto, nome, tags

REPO = "https://github.com/RodrigoMSan/clipador"
BASE = Path(__file__).resolve().parent


def git(*args, cwd):
    subprocess.run(["git", *args], cwd=cwd, check=True)


def ja_publicados():
    arq = BASE / "ja_publicados.txt"
    return {int(x) for x in arq.read_text().split() if x.isdigit()} if arq.exists() else set()


class _JaPostado(Exception):
    pass


def _ultimo_streamer(con):
    try:
        r = con.execute("SELECT valor FROM meta WHERE chave='ultimo_streamer_postado'").fetchone()
        return r[0] if r else None
    except sqlite3.Error:
        return None


def escolher(con):
    """Mais novos primeiro (pedido do Rodrigo em 28/11), alternando streamers (05/12):
    se houver fila de outro streamer, o próximo vídeo é dele, para o Paulinho (campeonato)
    e o alanzoka saírem um de cada por horário."""
    fora = ja_publicados()
    melhor = {}  # streamer -> (chave, vídeo, clipes)
    for v in con.execute("SELECT * FROM videos WHERE status='aprovado' AND (youtube IS NULL OR youtube='') ORDER BY id"):
        if v["id"] in fora:
            continue
        ids = json.loads(v["clipes"] or "[]")
        clipes = [dict(r) for r in con.execute(
            f"SELECT titulo, data, views FROM clipes WHERE id IN ({','.join('?' * len(ids))})", ids)] if ids else []
        novo = max((c["data"] or "" for c in clipes), default="")
        # data do clipe mais recente, depois o número maior
        chave = (-int(novo or 0), -v["id"])
        atual = melhor.get(v["streamer"])
        if atual is None or chave < atual[0]:
            melhor[v["streamer"]] = (chave, dict(v), clipes)
    if not melhor:
        return None
    ultimo = _ultimo_streamer(con)
    outros = [m for s, m in melhor.items() if s != ultimo]
    return min(outros or melhor.values(), key=lambda m: m[0])


def _arg(nome):
    if nome in sys.argv:
        i = sys.argv.index(nome)
        return sys.argv[i + 1] if i + 1 < len(sys.argv) else ""
    return None


def _baixar(url, destino):
    with requests.get(url, stream=True, timeout=120) as r:
        r.raise_for_status()
        with open(destino, "wb") as f:
            for pedaco in r.iter_content(1 << 20):
                f.write(pedaco)


def _editar(arquivo, gancho, streamer=None, curto=False):
    """Devolve o arquivo editado; se a edição falhar, segue com o original."""
    try:
        import editar
        saida = arquivo.with_name(arquivo.stem + ("_curto" if curto else "_editado") + ".mp4")
        info = editar.editar(arquivo, saida, gancho, streamer=streamer, curto=curto)
        print(f"Edição: {info}")
        return saida, True
    except Exception as e:
        print(f"Edição falhou, usando o original: {e}")
        return arquivo, False


def _clipes(con, v):
    """Clipes do vídeo na ordem em que aparecem (a mesma da coluna falas)."""
    ids = json.loads(v["clipes"] or "[]")
    por_id = {r["id"]: dict(r) for r in con.execute(
        f"SELECT * FROM clipes WHERE id IN ({','.join('?' * len(ids))})", ids)} if ids else {}
    return [por_id[i] for i in ids if i in por_id]


def _falas(con, v, clipes, arquivo):
    """O que é dito em cada clipe (banco ou transcrição agora); guarda no banco para a próxima vez."""
    falas = banco.falas(v)
    if falas is None or len(falas) != len(clipes):
        falas = conferir.falas_do_video(arquivo, len(clipes))
        if falas is not None:
            con.execute("UPDATE videos SET falas=? WHERE id=?", (json.dumps(falas, ensure_ascii=False), v["id"]))
            con.commit()
    return falas


def salvar_links(estado, vid):
    """Envia o banco com os links ao ramo estado. Se o bot salvou algo nesse meio-tempo,
    pega a versão dele e regrava só os links deste vídeo por cima (nada se perde)."""
    db = estado / "clipador.db"
    with sqlite3.connect(db) as con:
        con.row_factory = sqlite3.Row
        cols = [c for c in ("youtube", "instagram", "facebook")
                if c in {r[1] for r in con.execute("PRAGMA table_info(videos)")}]
        links = dict(con.execute(f"SELECT {', '.join(cols)} FROM videos WHERE id=?", (vid,)).fetchone())
    autor = ["-c", "user.name=Clipador", "-c", "user.email=clipador@users.noreply.github.com"]
    for tentativa in range(4):
        if tentativa:
            git("fetch", "-q", "origin", "estado", cwd=estado)
            git("reset", "-q", "--hard", "origin/estado", cwd=estado)
            with sqlite3.connect(db) as con:
                existentes = {r[1] for r in con.execute("PRAGMA table_info(videos)")}
                for col, valor in links.items():
                    if col not in existentes:
                        con.execute(f"ALTER TABLE videos ADD COLUMN {col} TEXT")
                    if valor:
                        con.execute(f"UPDATE videos SET {col}=? WHERE id=?", (valor, vid))
        git("add", "clipador.db", cwd=estado)
        subprocess.run(["git", *autor, "commit", "-q", "-m", f"vídeo {vid} no YouTube"], cwd=estado)
        if subprocess.run(["git", "push", "-q", "origin", "estado"], cwd=estado).returncode == 0:
            return
    raise SystemExit(f"Postei o vídeo {vid}, mas não consegui salvar os links no ramo estado: {links}")


def main():
    if not youtube.configurado():
        sys.exit("Faltam YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET e YOUTUBE_REFRESH_TOKEN no ambiente.")
    if "--teste" in sys.argv:
        tok = youtube._token_de_acesso()
        info = requests.get("https://oauth2.googleapis.com/tokeninfo", params={"access_token": tok}, timeout=30).json()
        print("YouTube OK. Escopo:", info.get("scope"))
        if meta.configurado():
            pagina, _, ig = meta.contas()
            print("Meta OK. Página:", pagina, "Instagram:", ig)
        return
    pasta = Path(tempfile.mkdtemp())
    git("clone", "-q", "--depth", "1", "-b", "estado", REPO, str(pasta / "estado"), cwd=pasta)
    db = pasta / "estado" / "clipador.db"
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    colunas = {r[1] for r in con.execute("PRAGMA table_info(videos)")}
    for col in ("instagram", "facebook", "falas"):
        if col not in colunas:
            con.execute(f"ALTER TABLE videos ADD COLUMN {col} TEXT")
    con.commit()
    gancho = (_arg("--gancho") or "").strip()
    so_editar = _arg("--so-editar")
    forcado = _arg("--video") or so_editar
    if forcado:
        linha = con.execute("SELECT * FROM videos WHERE id=?", (int(forcado),)).fetchone()
        if not linha:
            sys.exit(f"Vídeo {forcado} não existe.")
        v = dict(linha)
        clipes = _clipes(con, v)
    else:
        escolha = escolher(con)
        if not escolha:
            print("FILA_VAZIA: não há vídeo aprovado para postar.")
            return
        _, v, _ = escolha
        v = dict(con.execute("SELECT * FROM videos WHERE id=?", (v["id"],)).fetchone())
        clipes = _clipes(con, v)
    if v.get("gancho"):  # escolhido pelo Rodrigo no Telegram
        gancho = v["gancho"]
    if "--proximo" in sys.argv:
        print(f"PROXIMO: vídeo {v['id']}" + (f" (gancho já escolhido: {v['gancho']})" if v.get("gancho") else ""))
        falas = banco.falas(v)
        if falas is None and v.get("url"):
            original = pasta / f"video_{v['id']}.mp4"
            _baixar(v["url"], original)
            falas = _falas(con, v, clipes, original)
        for i, c in enumerate(clipes):
            fala = falas[i] if falas else None
            ok = "título CONFERE" if conferir.confere(c["titulo"], fala, v["streamer"]) else "título NÃO confere"
            print(f"  clipe {i + 1} ({c['data']}, {c['views']} views): {c['titulo']}  [{ok}]")
            if fala is not None:
                print(f"    fala: {fala[:400]!r}")
        print("  gancho: fale só do que aparece/é dito acima; nada de promessa ou pergunta sobre o que não está no vídeo.")
        print(f"  sugestões fiéis: {ganchos.sugerir(v['streamer'], clipes, falas)}")
        print(f"  legenda: {conferir.legenda_fiel(v['legenda'], clipes, falas, v['streamer'])!r}")
        return
    if not v.get("url"):
        sys.exit(f"O vídeo {v['id']} não tem link público.")
    outros = [r[0] for r in con.execute("SELECT id FROM videos WHERE url=? AND id<>?", (v["url"], v["id"]))]
    if outros:
        # o link guarda só o último vídeo enviado com esse nome: postar daria o vídeo de outro id
        sys.exit(f"LINK_REPETIDO: o vídeo {v['id']} tem o mesmo link dos vídeos {outros}; "
                 "gere de novo antes de postar.")
    original = pasta / f"video_{v['id']}.mp4"
    _baixar(v["url"], original)
    falas = _falas(con, v, clipes, original)
    legenda_base = conferir.legenda_fiel(v["legenda"], clipes, falas, v["streamer"])
    arquivo, editado = _editar(original, gancho, v["streamer"])
    if so_editar:
        url = midia.publicar_arquivo(arquivo, f"video_{v['id']}_editado.mp4") if editado else v["url"]
        print(f"LINK: {url}")
        # legenda do TikTok já limpa e com as hashtags obrigatórias (campeonato)
        print("LEGENDA_TIKTOK: " + garantir_hashtags(v["streamer"], (f"{gancho}\n\n" if gancho else "")
                                                     + (legenda_base or "")).replace("\n", " / "))
        return
    url_publica = midia.publicar_arquivo(arquivo, f"video_{v['id']}_editado.mp4") if editado else v["url"]
    arquivo_curto, url_curta = arquivo, url_publica
    if CURTO_REDES and editado:
        curto, ok = _editar(original, gancho, v["streamer"], curto=True)
        if ok:
            arquivo_curto = curto
            url_curta = midia.publicar_arquivo(curto, f"video_{v['id']}_curto.mp4")

    def versao(rede):  # (arquivo, link público) da versão que vai para a rede
        return (arquivo_curto, url_curta) if rede in CURTO_REDES else (arquivo, url_publica)
    # título: o clipe mais visto cujo título confere com a fala (senão, título neutro); gancho manda
    titulo, descricao = youtube.titulo_e_descricao(v, clipes, falas)
    gancho = limpar_texto(v["streamer"], gancho)
    if gancho:
        quem = nome(v["streamer"])
        titulo = f"{gancho[:100 - len(' | ' + quem + ' #shorts')]} | {quem} #shorts"
    v = dict(con.execute("SELECT * FROM videos WHERE id=?", (v["id"],)).fetchone())

    def ja_postado(rede):  # regra 14 do campeonato: nunca repetir o mesmo vídeo na mesma rede
        return str(v.get(rede) or "").startswith("http")

    resultado = []
    try:
        if ja_postado("youtube"):
            raise _JaPostado(v["youtube"])
        link, privacidade = youtube.publicar(str(versao("youtube")[0]), titulo, descricao,
                                             tags=tags(v["streamer"]))
        con.execute("UPDATE videos SET youtube=? WHERE id=?", (link, v["id"]))
        resultado.append(f"YouTube {link} ({privacidade})")
    except _JaPostado as e:
        resultado.append(f"YouTube já postado antes, não repeti: {e}")
    except Exception as e:
        con.execute("UPDATE videos SET youtube=? WHERE id=?", (f"erro: {str(e)[:200]}", v["id"]))
        resultado.append(f"YouTube ERRO: {e}")
    con.commit()
    if meta.configurado():
        legenda = garantir_hashtags(v["streamer"], (f"{gancho}\n\n" if gancho else "") + (legenda_base or titulo))
        for rede, funcao in (("instagram", meta.instagram), ("facebook", meta.facebook)):
            if ja_postado(rede):
                resultado.append(f"{rede.capitalize()} já postado antes, não repeti: {v[rede]}")
                continue
            try:
                link_rede = funcao(versao(rede)[1], legenda)
                con.execute(f"UPDATE videos SET {rede}=? WHERE id=?", (link_rede, v["id"]))
                resultado.append(f"{rede.capitalize()} {link_rede}")
            except Exception as e:
                resultado.append(f"{rede.capitalize()} ERRO: {e}")
            con.commit()
    con.execute("INSERT INTO meta (chave, valor) VALUES ('ultimo_streamer_postado', ?) "
                "ON CONFLICT(chave) DO UPDATE SET valor=excluded.valor", (v["streamer"],))
    con.commit()
    con.close()
    salvar_links(pasta / "estado", v["id"])
    print(f"POSTADO: vídeo {v['id']} | {titulo} | " + " | ".join(resultado))


if __name__ == "__main__":
    main()
