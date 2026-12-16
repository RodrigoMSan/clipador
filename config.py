"""Configuração do Clipador. Ajuste aqui; segredos ficam no arquivo .env."""
from pathlib import Path
import os
import re

BASE = Path(__file__).resolve().parent
try:  # o youtube.py importa este arquivo em lugares que só têm o requests instalado
    from dotenv import load_dotenv
    load_dotenv(BASE / ".env")
except ImportError:
    pass

# Streamers autorizados. A chave é o canal (login) na plataforma.
#   plataforma: "twitch" ou "kick"
#   nome:       como o streamer aparece no título e na legenda
#   hashtags:   entram em toda legenda (campeonatos de cortes exigem a hashtag deles)
#   desde:      ignora clipes criados antes desta data (AAAA-MM-DD), opcional
#   periodos:   períodos de busca só deste streamer (mesmo formato de CLIPADOR_PERIODOS), opcional
#   limite:     quantos clipes olhar por período (padrão CLIPES_POR_BUSCA), opcional
#   jogos:      só usa clipes dessas categorias da plataforma, opcional
#   clipes_fora: ids de clipes que nunca entram num vídeo (com * no fim vale como prefixo), opcional
#   campeonato: segue as regras do campeonato de cortes (sem links nem nome de plataforma na legenda,
#               crédito na tela só com o nome, nada de apostas, aviso extra na aprovação), opcional
#   lower:      animação oficial do streamer (GIF 1080x1920 sem fundo) que passa UMA vez por cima do vídeo
#               (pedido do Rodrigo em 29/11: sem repetir). lower_inicio = segundo em que entra;
#               lower_duracao = quanto do GIF usar (corta a repetição que já vem dentro do arquivo),
#               opcional. lower_faixa = (y, altura) da faixa animada dentro do GIF; lower_y = onde ela fica
#               no nosso vídeo (entre o gancho, que termina por volta de y=950, e a legenda falada, ~1250)
STREAMERS_INFO = {
    "alanzoka": {"plataforma": "twitch", "nome": "alanzoka", "hashtags": ["alanzoka"]},
    # Campeonato de Cortes do Paulinho o Loko na Viewx: só valem lives e vídeos a partir de 17/10/2026,
    # com #paulinhooloko em todo post. "all" traz os de 17 a 30/10 (os anteriores são descartados pelo "desde");
    # o mês tem centenas de clipes (muitos de outros participantes do campeonato), por isso o limite maior.
    "paulinholokobr": {"plataforma": "kick", "nome": "Paulinho o Loko", "hashtags": ["paulinhooloko"],
                       "desde": "2026-10-17", "periodos": ["all", "30d", "7d", "24hr"], "limite": 300, "campeonato": True,
                       "lower": "assets/lower_paulinho.gif", "lower_faixa": (860, 200), "lower_y": 1040,
                       # o GIF tem a animação 2 vezes (8,8 s cada); passa só a primeira, uma vez, a partir de 1 s
                       "lower_duracao": 8.8, "lower_inicio": 1.0,
                       # quadro da webcam na tela da live (1920x1080). Logo abaixo dele a live mostra um QR code
                       # de sorteio ("3X MAIS CHANCES DE GANHAR"), e a regra 17 proíbe link: a cam não sai daqui
                       "cam_area": (18, 18, 498, 286),
                       # Só GTA VI: no GTA V RP o HUD do servidor mostra "loja com 70% de desconto" com cupom
                       # (regra 16 do campeonato proíbe divulgar marcas/lojas não autorizadas)
                       "jogos": ["Grand Theft Auto VI (GTA)"],
                       # clipes que não podem entrar (ex.: nudez do jogo, que derruba o post nas redes).
                       # "clip_01M887*" = todos os clipes desse trecho da live (missão da filmagem na piscina, 25/11)
                       "clipes_fora": ["clip_01M887*"]},
}
STREAMERS = list(STREAMERS_INFO)

# Streamers que fazem muita live IRL (câmera na rua, bar, carro). Neles a detecção de rosto acha
# gente na cena; só vale como facecam um rosto fixo perto da borda (webcam sobreposta no canto).
# Nos outros clipes desses streamers sai o layout de quadro inteiro com fundo desfocado.
# O bisteconee saiu da lista, mas fica aqui para os vídeos antigos dele saírem iguais se forem remontados.
FACECAM_SO_NO_CANTO = {"paulinholokobr", "bisteconee"}

DOMINIOS = {"twitch": "twitch.tv", "kick": "kick.com"}


def info(streamer):
    """Dados do streamer; quem saiu da lista (vídeos antigos no banco) cai no padrão da Twitch."""
    return STREAMERS_INFO.get(streamer, {"plataforma": "twitch", "nome": streamer, "hashtags": [streamer]})


def nome(streamer):
    return info(streamer)["nome"]


def campeonato(streamer):
    return bool(info(streamer).get("campeonato"))


def credito(streamer):
    """Texto do crédito na tela e na legenda. No campeonato vai só o nome: a regra 17 proíbe links e a
    16 proíbe marcas sobrepostas no vídeo (a Kick é ligada a casa de apostas)."""
    return nome(streamer) if campeonato(streamer) else canal_url(streamer)


def canal_url(streamer):
    """Endereço curto do canal para o crédito na tela e na legenda (twitch.tv/x, kick.com/x)."""
    return f"{DOMINIOS[info(streamer)['plataforma']]}/{streamer}"


def hashtags(streamer):
    """Hashtags do streamer + da plataforma, sem repetir, já com #."""
    plataforma = [] if campeonato(streamer) else [info(streamer)["plataforma"]]
    tags = [*info(streamer).get("hashtags", [streamer]), *plataforma, "cortes" if campeonato(streamer) else "clipes",
            "shorts"]
    vistas = []
    for t in tags:
        if t.lower() not in [v.lower() for v in vistas]:
            vistas.append(t)
    return " ".join(f"#{t}" for t in vistas)


def tags(streamer):
    """Tags do YouTube (sem #), sem repetir."""
    plataforma = [] if campeonato(streamer) else [info(streamer)["plataforma"]]
    lista = [*info(streamer).get("hashtags", [streamer]), nome(streamer), *plataforma,
             "cortes" if campeonato(streamer) else "clipes", "shorts"]
    return list(dict.fromkeys(lista))


# Regras 16 e 17 do campeonato: nada de casas de apostas, jogos de azar, links ou divulgação de terceiros.
PROIBIDAS = re.compile(
    r"\b(bet(s|\d+)?|\w+bet|apost\w*|cassino\w*|casino\w*|stake|blaze|tigrinho|fortune\s*tiger|"
    r"roleta|slots?|jogo\s+do\s+bicho|cupom|c[oó]digo\s+promo\w*|afiliad\w*|link\s+na\s+bio)\b",
    re.IGNORECASE)
LINK = re.compile(r"(https?://\S+|www\.\S+|\b[\w-]+\.(com|tv|gg|bet|net|io|me|ly|br)(/\S*)?\b)", re.IGNORECASE)


def texto_proibido(texto):
    """True se o texto cita aposta/jogo de azar/divulgação ou tem link."""
    return bool(PROIBIDAS.search(texto or "") or LINK.search(texto or ""))


def titulo_bom(texto):
    """Título de clipe que dá para usar: legível (8+ letras/números) e sem nada proibido."""
    return sum(ch.isalnum() for ch in (texto or "")) >= 8 and not texto_proibido(texto)


def limpar_texto(streamer, texto):
    """No campeonato, tira da legenda/título as linhas com link ou menção a apostas/divulgação."""
    if not campeonato(streamer):
        return texto or ""
    linhas = [ln for ln in (texto or "").splitlines() if not texto_proibido(ln)]
    return "\n".join(linhas).strip()


def garantir_hashtags(streamer, texto):
    """Limpa o que o campeonato proíbe e acrescenta no fim as hashtags obrigatórias que sumiram
    (ex.: legenda editada no Telegram)."""
    texto = limpar_texto(streamer, texto)
    faltam = [t for t in info(streamer).get("hashtags", []) if f"#{t}".lower() not in texto.lower()]
    return (texto.rstrip() + "\n" + " ".join(f"#{t}" for t in faltam)).strip() if faltam else texto

# Períodos de clipes buscados na Twitch e na Kick ("24hr", "7d", "30d", "all"), separados por vírgula.
# "all" dá o estoque dos melhores de sempre; "7d" e "24hr" trazem os clipes novos das lives.
PERIODOS = [p.strip() for p in os.getenv("CLIPADOR_PERIODOS", "all,7d,24hr").split(",") if p.strip()]
# Quantos clipes olhar por streamer a cada busca
CLIPES_POR_BUSCA = 100

# Duração do vídeo final
DURACAO_MIN = 65
DURACAO_MAX = 90
# Clipes muito curtos raramente seguram atenção
CLIPE_MIN = 8

# Nosso @, que aparece pequeno num canto o vídeo todo (marca d'água). Não há mais tela final:
# o vídeo termina no auge e emenda no começo (loop), porque no Shorts cada replay conta como view.
NOSSO_ARROBA = os.getenv("CLIPADOR_ARROBA", "@playclips")

# Arte na faixa que divide a facecam e o jogo (pedido do Rodrigo em 29/11/2026), escolhida pelo jogo do
# clipe (categoria da Twitch/Kick). Só cores e símbolos genéricos, sem logo oficial (regra 16 do campeonato).
# As imagens saem do gerar_divisoes.py; jogo sem arte própria usa a "padrao" (cores da Playclips).
# CLIPADOR_DIVISAO=0 volta para a linha preta simples.
DIVISAO = os.getenv("CLIPADOR_DIVISAO", "1") != "0"
DIVISAO_ALT = 44
# A faixa vai de y 746 a 790: abaixo do @ e do crédito (que terminam ~740) e acima do gancho (792)
DIVISAO_Y = 746
# Trecho do nome da categoria (minúsculo) -> arte. A primeira que bater vale, por isso GTA VI antes de GTA V.
DIVISOES = {
    "grand theft auto vi": "gta6", "gta vi": "gta6", "gta 6": "gta6",
    "grand theft auto v": "gta5", "gta v": "gta5", "gta 5": "gta5", "gta rp": "gta5",
    "just chatting": "papo", "conversando": "papo", "irl": "papo", "talk shows": "papo",
    "zelda": "aventura",
    "phantom blade": "lamina",
}


def arte_divisao(jogo):
    """Caminho (relativo à pasta do projeto) da arte da divisão para a categoria do clipe."""
    j = f" {(jogo or '').lower()} "
    for trecho, arte in DIVISOES.items():
        if re.search(rf"(?<![a-z]){re.escape(trecho)}(?![a-z])", j):
            return f"assets/divisoes/{arte}.png"
    return "assets/divisoes/padrao.png"
# Vídeos montados antes de 29/11/2026 terminam numa tela preta deste tamanho; a edição a corta fora.
TELA_FINAL_ANTIGA_SEG = 2.5
# Folga na soma dos clipes: o começo no pico e o corte de pausas tiram alguns segundos,
# e o vídeo final ainda precisa passar de DURACAO_MIN.
FOLGA_CORTES = 10
# Redes que recebem a versão curta (só o clipe mais forte, 20 a 45 s) em vez da longa, separadas
# por vírgula: youtube, instagram, facebook. Vazio = todas recebem a longa (o TikTok é sempre a longa).
CURTO_REDES = [r.strip() for r in os.getenv("CLIPADOR_CURTO_REDES", "").split(",") if r.strip()]

# Horários em que o bot monta e envia vídeos sozinho (horário do computador), separados por vírgula.
# Deixe vazio para só gerar quando você mandar /gerar.
HORARIOS = [h.strip() for h in os.getenv("CLIPADOR_HORARIOS", "18:00").split(",") if h.strip()]
# Horários em que o bot publica sozinho os próximos vídeos aprovados (POSTAR_POR_HORARIO por horário).
# Vazio: publica logo depois do Aprovar (comportamento antigo).
POSTAR_HORARIOS = [h.strip() for h in os.getenv("CLIPADOR_POSTAR", "12:00,18:00").split(",") if h.strip()]
# Quantos vídeos postar em cada horário (Rodrigo, 02/12: 4 por dia, 2 às 12h e 2 às 18h).
POSTAR_POR_HORARIO = int(os.getenv("CLIPADOR_POSTAR_POR_HORARIO", "2") or 2)
# Só começa a postar a partir desta data (AAAA-MM-DD); antes disso o Metricool cuida.
POSTAR_DESDE = os.getenv("CLIPADOR_POSTAR_DESDE", "")
# Quantos vídeos de CADA streamer montar em cada horário (pedido do Rodrigo em 29/11: todo dia às 18h,
# dois do alanzoka e dois do Paulinho no Telegram).
POR_STREAMER = int(os.getenv("CLIPADOR_POR_STREAMER", "2") or 2)

# Caminho relativo à pasta do projeto (evita o "C:" do Windows quebrar o filtro do FFmpeg)
FONTE = "assets/InterDisplay-Bold.otf"

# Pastas de trabalho
DADOS = Path(os.getenv("CLIPADOR_DADOS", BASE / "dados"))
BRUTOS = DADOS / "brutos"
PRONTOS = DADOS / "prontos"
APROVADOS = DADOS / "aprovados"
DB = DADOS / "clipador.db"
for p in (DADOS, BRUTOS, PRONTOS, APROVADOS):
    p.mkdir(parents=True, exist_ok=True)

# Na nuvem (GitHub Actions) o bot roda por um tempo limitado e salva o estado no próprio repositório
# CLIPADOR_NUVEM=true faz o mesmo fora do GitHub (ex.: tarefa agendada na nuvem do projeto, rodar_nuvem.sh)
NO_GITHUB_ACTIONS = os.getenv("GITHUB_ACTIONS") == "true"
NA_NUVEM = NO_GITHUB_ACTIONS or os.getenv("CLIPADOR_NUVEM", "").lower() == "true"
MAX_MINUTOS = float(os.getenv("CLIPADOR_MAX_MINUTOS", "0"))  # 0 = sem limite
# Depois de mandar um vídeo, o bot fica escutando os botões mais este tempo (minutos) antes de desligar
JANELA_MIN = float(os.getenv("CLIPADOR_JANELA_MIN", "0"))

# Telegram (crie o bot no @BotFather e coloque o token no .env)
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")


def faixa_lower(streamer):
    """(topo, base) em pixels da faixa onde o lower oficial do streamer passa no vídeo, ou None.
    Legenda, títulos e marca d'água ficam fora dela."""
    dados = info(streamer)
    if not dados.get("lower"):
        return None
    y_gif, alt = dados.get("lower_faixa", (0, 0))
    topo = dados.get("lower_y", y_gif)
    return topo, topo + alt
