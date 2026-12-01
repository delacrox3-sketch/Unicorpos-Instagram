# Robô de posts — Instagram UNICORPOS

Publica sozinho, todo dia útil às 9h de Brasília, no `@unicorposclinica`.

Não usa IA. As legendas já estão escritas no `calendario.json` — o robô só encontra a
linha do dia, monta o post e publica. Isso é de propósito: nada de texto inventado
indo ao ar sem ninguém ter lido antes.

---

## O que ele faz em cada dia

| Situação | O que acontece |
|---|---|
| Dia útil com peça pronta | Publica: imagem + legenda + localização + texto alternativo |
| Dia útil com **carrossel** (campo `imagens`, 2 a 10 telas) | Publica o carrossel: as telas na ordem da lista + legenda + localização + texto alternativo por tela |
| Carrossel com tela faltando em `img/`, mais de 10 telas ou `alt_texts` do tamanho errado | **Não publica.** Manda e-mail dizendo o que corrigir |
| Peça de **odontologia** (dias 7 e 28) | **Não publica.** Manda e-mail para você aprovar |
| Dia de story que dependia de conteúdo seu | Publica uma peça do banco de reserva |
| Banco de reserva esgotado (dias 21, 24, 27) | Manda e-mail pedindo uma peça |
| Sábado, domingo ou feriado | Não faz nada |
| Passou do dia 30 | Manda e-mail avisando que o mês 1 acabou |
| Deu erro na publicação | Manda e-mail com a legenda, para você publicar à mão |

### Carrossel

Uma entrada de imagem única usa `"imagem": "img/XXX.jpg"`, como sempre. Para
carrossel, use `"imagens"` com as telas **na ordem em que aparecem**:

```json
{
  "dia": 20,
  "acao": "publicar",
  "arquivo": "HARM-NATU",
  "imagens": ["img/HARM-NATU-01.jpg", "img/HARM-NATU-02.jpg", "img/HARM-NATU-03.jpg"],
  "categoria": "estetica",
  "tipo": "carrossel",
  "legenda": "...",
  "alt_text": "descrição da capa",
  "alt_texts": ["descrição da tela 1", "descrição da tela 2", "descrição da tela 3"]
}
```

- **De 2 a 10 telas.** Uma lista com 1 só imagem é publicada como imagem única.
- **`alt_texts`** é opcional: um texto por tela, mesma ordem. Sem ele, o
  `alt_text` vai só na tela 1. Se a API recusar texto alternativo em tela de
  carrossel, o robô publica a tela sem ele e manda e-mail pedindo para colocar à
  mão.
- Legenda e localização vão no post (uma vez só), não em cada tela.
- Localização recusada: igual à imagem única, refaz o carrossel sem geotag e avisa.
- Antes de esperar e publicar, o robô confere se cada tela existe em `img/`. Se
  faltar alguma, não publica nada.
- Todas as telas devem ter o mesmo tamanho (o Instagram corta tudo na proporção da
  tela 1). Use 1080 x 1350.

Para gerar as telas em JPEG a partir dos PNG:

```bash
python3 ferramentas/preparar_imagens.py --carrossel HARM-NATU tela1.png tela2.png tela3.png
```

Ele grava `img/HARM-NATU-01.jpg`, `-02`, ... (JPEG qualidade 95, cor em
resolução cheia para o texto não borrar) e imprime o trecho `"imagens"` pronto
para colar.

Teste sem publicar, com um calendário de teste:

```bash
python3 publicar.py --dry-run --dia 20 --calendario /caminho/calendario-teste.json
```

Feriados já cadastrados para 2026 e 2027, incluindo os do DF (30/11, Dia do
Evangélico). **7 de setembro de 2026 cai numa segunda** e é pulado — o calendário
anda um dia.

---

## Instalação

### Caminho curto

Junte três coisas e rode um comando:

```bash
pip install Pillow openpyxl
python3 instalar.py
```

O `instalar.py` troca o token, acha o `IG_USER_ID`, lista os "Planaltina" para você
escolher o do DF, cria o repositório, sobe o código, grava todos os secrets e
dispara um teste em dry-run. As três coisas que ele vai pedir:

1. **META_APP_ID** e **META_APP_SECRET** — de um app tipo *Business* com o produto
   *Instagram*, em [developers.facebook.com/apps](https://developers.facebook.com/apps)
2. **Token curto** do [Graph API Explorer](https://developers.facebook.com/tools/explorer),
   com `instagram_basic`, `instagram_content_publish`, `pages_read_engagement`,
   `pages_show_list` e `business_management`
3. **`gh` CLI logado** — [cli.github.com](https://cli.github.com), depois `gh auth login`

Nenhum segredo aparece na tela nem fica em arquivo: vão direto para o GitHub Secrets.

O passo a passo manual, caso prefira fazer com as próprias mãos, está abaixo.

---

### 1. Conta do Instagram

Precisa ser **Profissional** (Business ou Creator) e estar ligada a uma Página do
Facebook. Conta pessoal não publica por API.

### 2. App na Meta — já criado

**UNICORPOS Social — App ID `1572907397545576`**, criado em 25/08/2026.

Configurado com o caso de uso *Gerenciar mensagens e conteúdo no Instagram*, na rota
**"Configuração da API com login do Facebook"**. Essa rota é a que permite marcar
localização no post (`location_id`); a rota de login do Instagram não permite, e
localização é requisito fixo aqui.

O app **não está ligado a nenhum portfólio empresarial**, de propósito: o portfólio
*Unicorpos Especializacao* está restringido e recusa reivindicar apps. Veja a seção
"Postura conservadora".

Permissões já concedidas (status *Pronto para teste*):

```
instagram_basic
instagram_content_publish
pages_read_engagement
pages_show_list
business_management
```

Como a conta é sua, **não há App Review.** A própria tela de criação confirmou
"nenhum requisito identificado". Aquele processo de 2 a 4 semanas só vale para apps
que publicam em contas de terceiros.

O **App Secret** está em *Configurações do app → Básico*.

### 3. Descobrir os IDs

No [Graph API Explorer](https://developers.facebook.com/tools/explorer), selecione o
app **UNICORPOS Social** e gere um token com as cinco permissões acima.

Depois, na sua máquina:

```bash
pip install Pillow openpyxl
META_APP_ID=...  META_APP_SECRET=...  TOKEN_CURTO=...  python3 ferramentas/descobrir_ids.py
```

Ele devolve o `IG_USER_ID`, um token de 60 dias e a lista de lugares chamados
"Planaltina".

> **Escolha o do Distrito Federal.** A lista vai mostrar também *Planaltina de
> Goiás*, que é outra cidade a 10 km. Marcar a errada é o erro que já deu
> retrabalho antes — o script marca o provável, mas confira com os olhos.

### 4. Subir para o GitHub

```bash
cd automacao/instagram-bot
git init && git add . && git commit -m "robô de posts UNICORPOS"
gh repo create unicorpos-instagram --public --source=. --push
```

**Por que repositório público:** a API do Instagram exige que a imagem esteja numa
URL pública no momento da publicação. As peças são material de marketing feito para
ir ao Instagram — não há nada sigiloso nelas. O que é secreto (token, senha de
e-mail) fica em *GitHub Secrets*, que são criptografados mesmo em repositório
público e nunca aparecem no log.

Se preferir repositório privado, as imagens precisam ser hospedadas em outro lugar
com URL pública — o site da UNICORPOS serve. Aí é só apontar o `BASE_URL_IMAGENS`
para lá.

### 5. Configurar os segredos

Em **Settings → Secrets and variables → Actions**:

*Secrets:*

| Nome | O que é |
|---|---|
| `IG_TOKEN` | Token de 60 dias |
| `IG_USER_ID` | ID da conta `@unicorposclinica` |
| `IG_LOCATION_ID` | ID de Planaltina **(Distrito Federal)** |
| `META_APP_ID` | App ID |
| `META_APP_SECRET` | App Secret |
| `GH_PAT` | Token do GitHub com permissão de escrever secrets (para a renovação automática) |
| `SMTP_HOST` `SMTP_PORT` `SMTP_USER` `SMTP_PASS` | Servidor de e-mail |

*Variables:*

| Nome | Valor |
|---|---|
| `BASE_URL_IMAGENS` | `https://raw.githubusercontent.com/SEU_USUARIO/unicorpos-instagram/main` |
| `EMAIL_DESTINO` | `suporte@unicorpos.com.br` |

### 6. Testar antes de soltar

Em **Actions → Post diário UNICORPOS → Run workflow**, marque `dry_run`. Ele mostra
exatamente o que publicaria, sem publicar. Rode uma vez com `dry_run` desmarcado e
`dia = 2` para ver um post real sair.

---

## Uso no dia a dia

**Trocar a legenda de um dia:** edite o `calendario.json` e faça commit. O robô lê
o JSON, não a planilha.

**Montar o mês 2:** peça o novo calendário ao Claude, atualize a planilha e rode:

```bash
python3 ferramentas/gerar_calendario.py
python3 ferramentas/preparar_imagens.py
git add . && git commit -m "mês 2" && git push
```

**Peças novas:** salve o PNG em `deliverables/social/`, adicione o texto alternativo
e a categoria em `ferramentas/gerar_calendario.py`, e rode os dois scripts acima.

---

## O que o robô **não** faz

- **Stories.** A API não cria enquete, caixinha de pergunta nem figurinha
  interativa. Story continua manual.
- **Reels.** Dá para automatizar, mas não está montado aqui.
- **Responder comentário ou Direct.** Fora do escopo.
- **Escrever legenda.** Por decisão de projeto.

---

## Manutenção

### Localização recusada pela Meta

Se o `IG_LOCATION_ID` não for um **local físico**, a API de publicação recusa com
`OAuthException code 100, subcode 2207019`. Isso derrubou o post do dia 10 em
26/08/2026: o ID cadastrado era de uma Página do Facebook, não de um lugar.

Para achar e **validar** o ID certo:

```bash
IG_USER_ID=...  IG_TOKEN=...  \
BASE_URL_IMAGENS=https://raw.githubusercontent.com/delacrox3-sketch/Unicorpos-Instagram/main \
python3 ferramentas/achar_local.py
```

Ele busca com `type=place` num raio de 15 km de Planaltina/DF — o que já exclui
Planaltina de Goiás por distância — e testa cada candidato criando um container
de mídia real. Container criado é a única prova de que o ID serve. Nada é
publicado: containers não publicados expiram sozinhos em 24 h.

**Se a busca devolver erro #10**, é permissão: `pages/search` costuma exigir a
feature *Page Public Content Access*, que passa por App Review. Não vale a espera
só para descobrir um ID. Use o atalho — os posts já publicados têm a localização
certa marcada:

1. abra um post no Instagram e clique no nome da localização;
2. a URL vira `instagram.com/explore/locations/<ID>/planaltina-distrito-federal/`;
3. valide: `python ferramentas/achar_local.py --testar <ID>`

Para `@unicorposclinica`, o ID observado em 26/08/2026 é **104087622960687**.

Desde então, se a localização for recusada **o robô republica sem geotag** em vez
de perder o dia, e manda e-mail pedindo para você marcar o local à mão e corrigir
o secret. Para desligar esse comportamento e preferir falhar, defina a variável
`PERMITIR_SEM_LOCALIZACAO=0`.

**O token vence a cada 60 dias.** É a causa número um de robô de Instagram parar
em silêncio. O workflow `renovar-token.yml` renova todo dia 1º e manda e-mail se
falhar. Ainda assim, vale conferir o perfil de vez em quando.

**Limite da API:** 25 posts publicados por API a cada 24h. Um por dia útil não
chega perto. Carrossel conta como 1 post.

**Se o GitHub Actions ficar 60 dias sem rodar** em repositório sem atividade, o
cron é desativado. Um commit qualquer reativa.

---

## Pendências

Três dias do calendário ficaram sem peça — **21, 24 e 27** — porque eram dias de
story com conteúdo humano (Estrutura, Enquete, Bastidores) e o banco de reserva só
tinha cinco peças livres para oito dias. Nesses dias o robô manda e-mail em vez de
publicar. Para o mês ficar 100% automático, faltam três peças novas.

---

## Postura conservadora — leia antes de ligar

O portfólio **Unicorpos Especializacao (1517938625875994) foi restringido pela Meta
em 09/06/2026** por "automação que não segue nossas regras", sob os Padrões de
Publicidade de integridade da conta. O recurso foi analisado e **negado na mesma
data**. Consequências ativas: não pode criar ou veicular anúncios, nem usar ou
compartilhar públicos.

Publicar pela API oficial de Conteúdo do Instagram é uma via sancionada pela Meta e
é coisa diferente do que motivou a restrição. Mas a conta já tem um histórico, e o
robô foi ajustado para não parecer o que ela já foi acusada de ser:

- **Um post por dia útil.** Nunca em lote.
- **Horário variável.** O cron dispara 09:07 e o script espera de 0 a 90 minutos
  antes de publicar. O post cai entre 09:07 e 10:37, diferente todo dia.
  Ajuste com a variável `JITTER_MAX_MIN` (0 desliga).
- **Legendas escritas por humano**, versionadas em git. Nada gerado na hora.
- **Só publicação.** Não segue, não curte, não comenta, não manda DM.

Regras de operação que o código não consegue garantir sozinho:

- **Não rode nenhuma outra ferramenta de automação** na `@unicorposclinica` — nada
  de bot de seguidor, DM em massa ou agendador não oficial. Foi provavelmente algo
  assim que gerou a restrição de junho.
- **Se a Meta enviar qualquer aviso novo, desligue o workflow primeiro** e pergunte
  depois. Desativar é um clique; recuperar um perfil é outra história.
- O que está em risco não é o robô: é o perfil `@unicorposclinica` e a Página
  vinculada a ele.

---

## Conformidade

- Localização sempre **Planaltina (Distrito Federal)**, nunca Planaltina de Goiás.
- Texto alternativo preenchido em toda peça de feed.
- Odontologia nunca publica sozinha e nunca leva tabela de preços — vedação do
  Código de Ética Odontológica (CFO).
- RT odontologia: Dra. Mayra Gabriela Alves Cardona — CRO-DF nº CD-10122.
- RT fisioterapia: Mario Sergio Fernandes de Lima — CREFITO-11 nº 442563-F.

As regras de publicidade do CFO e do CREFITO mudam com o tempo, e publicação
automática reduz a chance de alguém revisar antes. Vale uma leitura das resoluções
vigentes junto a quem cuida da parte jurídica da clínica antes de deixar rodando
por meses.
