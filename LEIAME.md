# Clipador

Busca os clipes mais vistos do streamer na Twitch ou na Kick, junta 3 a 6 clipes num vídeo de 65 a 90 segundos no padrão 9:16 (facecam em cima, gameplay embaixo, crédito do streamer e o nosso @ pequeno num canto) e envia no Telegram com os botões Aprovar, Reprovar, Editar legenda e a escolha do gancho.

Padrão visual desde 29/11/2026 (pesquisa de retenção):
- sem tela final: o vídeo termina no auge e emenda no começo (loop); o @ fica pequeno no canto;
- um assunto por vídeo: clipes da mesma live (mesmo dia), com contador "2/3" e o título do clipe em faixa amarela em cada troca;
- o 1º clipe começa ~1 s antes do primeiro pico de reação; zoom rápido na facecam nos gritos; facecam maior (760 px);
- whoosh curto nas trocas (gerado com ruído, sem direitos autorais);
- legenda falada mais alta, com a palavra mais forte em amarelo; nos vídeos do Paulinho, logo abaixo do lower;
- gancho: até 3 sugestões no Telegram (ou escreva o seu); o escolhido entra na postagem;
- títulos fiéis (conferir.py): título, gancho sugerido e legenda só usam o nome de um clipe se ele bate com o que é dito naquele trecho (transcrição); senão vai um título neutro (streamer + jogo). Nada de promessa ("espera até o final") nem pergunta;
- versão curta opcional (CLIPADOR_CURTO_REDES=youtube,instagram,facebook): só até o fim do clipe mais forte, 20 a 50 s.

## Rodar na nuvem (GitHub Actions, sem PC ligado)

O arquivo `.github/workflows/clipador.yml` liga o bot nos servidores do GitHub uma vez por hora, por poucos minutos. A cada execução ele restaura o que já foi feito (ramo `estado` do repositório), atende os botões do Telegram apertados desde a última vez, monta os vídeos às 18h, posta no YouTube às 12h e 18h, salva e desliga. Os botões podem levar até 1 hora para responder. Os vídeos em 1080p ficam nas Releases do repositório, com link para baixar e postar.

Configuração (uma vez):

1. No repositório, vá em **Settings > Secrets and variables > Actions > New repository secret** e crie:
   - `TELEGRAM_TOKEN`: o token do BotFather
   - `TELEGRAM_CHAT_ID`: o número do seu chat
2. Na aba **Variables** (mesma tela), opcional: `CLIPADOR_ARROBA` (ex.: `@clipador`) e `CLIPADOR_HORARIOS` (padrão `18:00`, horário de Brasília) e `CLIPADOR_POR_STREAMER` (padrão `2`: toda noite às 18h ele manda no Telegram 2 vídeos de cada streamer, para os posts do dia seguinte).
3. Na aba **Actions**, abra "Clipador" e clique em **Run workflow** para ligar na hora. Depois ele se religa sozinho a cada 6 horas.

Não deixe o bot ligado no PC ao mesmo tempo: dois bots com o mesmo token brigam pelas mensagens.

## Publicar nas redes pelo Metricool (recomendado)

Quando você aperta **Aprovar**, o bot agenda o vídeo no Metricool para dali a 5 minutos, no YouTube Shorts, TikTok, Instagram Reels e Facebook Reels ao mesmo tempo. Requer o plano **Advanced** do Metricool (é o que libera a API).

Configuração (uma vez):

1. No Metricool, conecte as redes da marca.
2. Em **Configurações da conta > API**, copie o token de acesso.
3. Com a marca aberta no Metricool, olhe o endereço do navegador: o número depois de `userId=` é o seu ID de usuário.
4. No GitHub, em Secrets, crie `METRICOOL_TOKEN` (o token) e `METRICOOL_USER_ID` (o número).
5. Opcional, em Variables: `METRICOOL_REDES` para escolher as redes (ex.: `youtube,tiktok`).

Se der erro, `/publicar 3` tenta de novo.

## YouTube direto (sem Metricool)

O bot publica 2 vídeos aprovados em cada horário de `CLIPADOR_POSTAR` (padrão `12:00,18:00`, ou seja, 4 por dia; mude com `CLIPADOR_POSTAR_POR_HORARIO`): sempre os aprovados mais novos primeiro. O link chega no Telegram. Vídeos listados em `ja_publicados.txt` são pulados. Se der erro, `/publicar 3` tenta de novo (3 = número do vídeo). Sem senha: usa uma autorização do Google.

Configuração (uma vez, ~15 min), tudo no navegador:

1. Em [console.cloud.google.com](https://console.cloud.google.com), crie um projeto chamado `clipador`.
2. Em **APIs e serviços > Biblioteca**, ative a **YouTube Data API v3**.
3. Em **Tela de permissão OAuth**: tipo **Externo**, nome `Clipador`, seu e-mail. Em **Usuários de teste**, adicione o e-mail da conta do YouTube. Depois clique em **Publicar app** (para a autorização não vencer em 7 dias).
4. Em **Credenciais > Criar credenciais > ID do cliente OAuth**: tipo **Aplicativo da Web**; em URIs de redirecionamento autorizados, adicione `https://developers.google.com/oauthplayground`. Guarde o **ID do cliente** e a **Chave secreta**.
5. Abra [OAuth Playground](https://developers.google.com/oauthplayground): na engrenagem, marque **Use your own OAuth credentials** e cole o ID e a chave. À esquerda, digite `https://www.googleapis.com/auth/youtube.upload`, clique em **Authorize APIs**, entre com a conta do canal e permita. Clique em **Exchange authorization code for tokens** e copie o **Refresh token**.
6. No GitHub, em Secrets, crie `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET` e `YOUTUBE_REFRESH_TOKEN`.

Aviso do Google: projetos novos só podem subir vídeos como privados até passarem pela [auditoria gratuita da API](https://support.google.com/youtube/contact/yt_api_form). Até lá, o bot avisa e você muda para Público com um clique.

## Rodar no PC (dois cliques)

Dê dois cliques em **Abrir Clipador.bat**. Na primeira vez ele:

1. instala o Python e o FFmpeg, se faltarem (depois pede para abrir de novo);
2. instala os componentes do Clipador;
3. pede o token do BotFather e o nosso @, e descobre o seu chat quando você manda /start para o bot.

Das próximas vezes ele só liga o bot. A janela mostra a barra de progresso; pode minimizar. Para desligar, feche a janela.

Para mudar token, @ ou horários depois: abra o arquivo `.env` com o Bloco de Notas, ou apague o `.env` e abra o Clipador de novo para refazer a configuração.

## Usar

No chat do bot:

- `/gerar` monta um vídeo novo do alanzoka e envia para aprovação. Uma mensagem com barra de progresso mostra cada etapa.
- `/gerar paulinholokobr` monta um vídeo do Paulinho o Loko (clipes da Kick). Sem nome, sai do alanzoka.
- `/gerar todos` monta todos os vídeos que o estoque de clipes permite (portfólio); `/gerar 5` monta 5. Se o turno acabar no meio, o próximo continua.
- **Aprovar** move o vídeo para `dados/aprovados/`, de onde ele vai para a publicação.
- **Reprovar** pede o motivo. "Corte ruim" devolve os clipes para uma nova montagem; os outros motivos descartam os clipes.
- **Editar legenda**: a próxima mensagem que você mandar vira a legenda.
- `/publicar 3` publica (ou tenta de novo) o vídeo 3 no YouTube.
- `/pendentes` reenvia o que ainda não foi decidido; `/status` mostra o resumo.

- `/pausar` e `/retomar` desligam e ligam a geração automática.

O bot só responde ao chat do `TELEGRAM_CHAT_ID`.

## Streamers

A lista fica em `STREAMERS_INFO`, no `config.py`. A chave é o canal (login) na plataforma, e cada streamer tem:

- `plataforma`: `"twitch"` (busca pelo yt-dlp) ou `"kick"` (busca pela API pública da Kick);
- `nome`: como aparece no título ("… | Paulinho o Loko #shorts");
- `hashtags`: entram em toda legenda, em todas as redes;
- `desde` (opcional): ignora clipes criados antes dessa data;
- `periodos` (opcional): períodos de busca só desse streamer.

Hoje são o **alanzoka** (Twitch) e o **Paulinho o Loko** (Kick, canal `paulinholokobr`). O bisteconee saiu da lista, mas os vídeos dele que já estão no banco continuam publicando normalmente.

O Paulinho o Loko entra pelo **Campeonato de Cortes da Viewx**. Por isso só são usados clipes a partir de **17/10/2026** e toda publicação leva **#paulinhooloko**. Se a hashtag sumir da legenda (por exemplo, numa legenda editada no Telegram), o bot coloca de volta antes de postar. O que o bot faz sozinho para seguir as regras do campeonato (`"campeonato": True` no streamer):

- Legenda e título vêm dos títulos dos clipes, em português. Títulos ruins ("pp", "fff") ou com aposta ou link ficam de fora.
- Antes de postar, tira da legenda e do título qualquer linha com link ou menção a casas de apostas, jogos de azar, cupom ou afiliado (regras 16 e 17), e recoloca a `#paulinhooloko` (regra 8).
- Hashtags ligadas ao corte: `#paulinhooloko #cortes #shorts`, sem o nome da plataforma.
- Nunca posta o mesmo vídeo duas vezes na mesma rede (regra 14). Cada clipe entra em um vídeo só.
- O lower oficial do Paulinho (`assets/lower_paulinho.gif`) passa em loop por cima dos clipes, entre o gancho e a legenda falada.
- Na aprovação, o Telegram mostra um lembrete do que só dá para conferir olhando: logo de casa de aposta na tela, corte fora de contexto e repost de vídeo do próprio Paulinho.

A API da Kick fica atrás do Cloudflare. O bot usa o `curl_cffi` (já no `requirements.txt`) para o pedido sair como um Chrome de verdade; sem ele, tenta com o `requests`. O vídeo de cada clipe vem direto da CDN da Kick, sem passar pelo site. Se a busca de um streamer falhar, os outros continuam.

## Rodar sozinho no seu PC

1. Teste antes com o **Abrir Clipador.bat**: mande `/gerar` e veja o vídeo chegar.
2. Feche essa janela e dê dois cliques em `instalar_inicio_automatico.bat`. A partir daí o Clipador liga sozinho, sem janela, sempre que o Windows iniciar, e religa sozinho se cair.
3. Nos horários de `CLIPADOR_HORARIOS` no `.env` (padrão 18:00, 2 vídeos de cada streamer) ele monta os vídeos e manda no Telegram. Você só aprova.
4. Para o PC não dormir: Configurações > Sistema > Energia > Suspensão: "Nunca" quando ligado na tomada.

O que acontece fica registrado em `clipador.log`. Para parar de vez, apague o arquivo `Clipador.vbs` da pasta de inicialização (o instalador mostra onde ele fica) e reinicie o PC.

Mais tarde, para rodar 24 horas sem o PC, o mesmo código vai para um servidor na nuvem.

## Arquivos

| Arquivo | O que faz |
| --- | --- |
| `config.py` | Streamers autorizados, duração, @, pastas |
| `coletar.py` | Lista os clipes mais vistos na Twitch e na Kick |
| `montar.py` | Escolhe, baixa, acha a facecam, monta o 9:16 e junta |
| `telegram_bot.py` | Envia para aprovação e registra a decisão |
| `Abrir Clipador.bat` | Dois cliques: configura, instala e liga o bot com janela |
| `configurar.ps1` | Configuração inicial (token, @, chat) |
| `progresso.py` | Barra de progresso na janela e no Telegram |
| `iniciar_clipador.bat` | Liga o bot e religa se cair |
| `instalar_inicio_automatico.bat` | Faz o bot ligar junto com o Windows |
| `nuvem.py` | Salva o estado e guarda os vídeos quando roda no GitHub |
| `.github/workflows/clipador.yml` | Agenda os turnos do bot no GitHub Actions |
| `metricool.py` | Agenda o vídeo aprovado nas 4 redes pelo Metricool |
| `youtube.py` | Publica o vídeo aprovado no YouTube Shorts |
| `banco.py` | Guarda clipes usados e status dos vídeos (`dados/clipador.db`) |

## Limites desta versão

- A facecam é achada pelo rosto do streamer. Quando não há rosto visível (ou é uma live só de conversa), o clipe sai com o quadro inteiro no meio e fundo desfocado.
- Ainda sem legenda falada na tela (precisa de transcrição) e sem corte de silêncios.
- Publicação (Metricool) é o próximo passo: hoje o aprovado vai para a pasta `dados/aprovados/`.

## Sem o GitHub Actions (tarefa agendada na nuvem do projeto)

Enquanto o Actions estiver fora, uma tarefa agendada roda `./rodar_nuvem.sh` de hora em hora. Ele faz o mesmo
que o workflow (restaura o estado, atende os botões do Telegram, gera os vídeos às 18h e salva), mas não posta em
rede nenhuma: a postagem tem a tarefa própria das 12h e 18h. Precisa de `TELEGRAM_TOKEN` e `TELEGRAM_CHAT_ID`
nas variáveis do ambiente. Os vídeos novos ficam cada um num ramo `video-...` (link raw.githubusercontent),
porque as Releases não aceitam envio de fora do Actions. Se a postagem e o bot salvarem o estado ao mesmo
tempo, os dois lados são juntados (links de YouTube/Instagram/Facebook não se perdem).
Quando o Actions voltar, desligue essa tarefa para não ter dois bots.
