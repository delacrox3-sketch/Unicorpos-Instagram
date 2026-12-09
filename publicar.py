#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Publica o post do dia no Instagram da UNICORPOS (@unicorposclinica).

Roda no GitHub Actions, um disparo por dia util. Nao usa IA: as legendas ja estao
escritas no calendario.json. O robo so escolhe a linha certa e publica.

Decisoes que ele toma sozinho:
  - dia nao util ou feriado  -> nao faz nada
  - peca de odontologia      -> nao publica, manda e-mail para aprovacao (CFO)
  - dia sem peca no calendario -> manda e-mail avisando
  - passou do dia 30         -> manda e-mail de fim de mes

Formatos de post:
  - imagem unica: campo "imagem" ("img/XXX.jpg"), como sempre foi
  - carrossel:    campo "imagens" (lista de 2 a 10 "img/XXX-01.jpg", na ordem
                  das telas). Opcional "alt_texts" (um texto por tela, mesma
                  ordem). Sem "alt_texts", o "alt_text" vai so na tela 1.

Modo de teste, sem tocar na rede:
    python3 publicar.py --dry-run --data 2026-09-08
    python3 publicar.py --dry-run --dia 20 --calendario /tmp/calendario-teste.json
"""

import argparse
import datetime
import json
import os
import random
import smtplib
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from email.message import EmailMessage

AQUI = os.path.dirname(os.path.abspath(__file__))
API = "https://graph.facebook.com/v21.0"

# Feriados nacionais e do DF. So precisam cobrir a janela do calendario, mas
# deixei o ano inteiro para nao dar trabalho em 2027.
FERIADOS = {
    # 2026
    "2026-01-01", "2026-02-16", "2026-02-17", "2026-04-03", "2026-04-21",
    "2026-05-01", "2026-06-04", "2026-09-07", "2026-10-12", "2026-11-02",
    "2026-11-15", "2026-11-20", "2026-11-30", "2026-12-25",
    # 2027
    "2027-01-01", "2027-02-08", "2027-02-09", "2027-03-26", "2027-04-21",
    "2027-05-01", "2027-05-27", "2027-09-07", "2027-10-12", "2027-11-02",
    "2027-11-15", "2027-11-20", "2027-11-30", "2027-12-25",
}


# ---------------------------------------------------------------------------
# Calendario
# ---------------------------------------------------------------------------

def eh_dia_util(d):
    return d.weekday() < 5 and d.isoformat() not in FERIADOS


def numero_do_dia(hoje, dia_1):
    """
    Quantos dias uteis se passaram desde o Dia 1, contando o proprio Dia 1.
    Devolve None se hoje nao for dia util.
    """
    if not eh_dia_util(hoje) or hoje < dia_1:
        return None
    n = 0
    d = dia_1
    while d <= hoje:
        if eh_dia_util(d):
            n += 1
        d += datetime.timedelta(days=1)
    return n


# ---------------------------------------------------------------------------
# Instagram
# ---------------------------------------------------------------------------

def chamar(url, dados=None, tentativas=3):
    """POST ou GET na Graph API, com uma repeticao curta em erro de rede."""
    corpo = urllib.parse.urlencode(dados).encode() if dados else None
    ultimo = None
    for tentativa in range(tentativas):
        try:
            req = urllib.request.Request(url, data=corpo, method="POST" if dados else "GET")
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            detalhe = e.read().decode(errors="replace")
            # 4xx e' erro nosso (token, permissao, parametro). Repetir nao ajuda.
            if 400 <= e.code < 500:
                raise RuntimeError("API respondeu %s: %s" % (e.code, detalhe))
            ultimo = RuntimeError("API respondeu %s: %s" % (e.code, detalhe))
        except Exception as e:  # rede instavel
            ultimo = e
        if tentativa < tentativas - 1:
            time.sleep(5 * (tentativa + 1))
    raise ultimo


# ---------------------------------------------------------------------------
# Trava contra post repetido (09/12/2026)
# ---------------------------------------------------------------------------
# O agendamento do GitHub atrasa horas e as vezes pula o dia. Para recuperar
# um dia perdido roda-se o disparo manual, e o agendado atrasado pode chegar
# depois e publicar o mesmo post de novo. Antes de publicar, o robo olha os
# ultimos posts do perfil: se ja existe um com o mesmo comeco de legenda, nao
# publica. Se a consulta falhar, segue e publica (perder o dia e' pior).

def _norm(texto):
    return " ".join((texto or "").split()).lower()[:80]


def ja_no_ar(ig_user_id, token, legenda):
    url = "%s/%s/media?fields=caption,timestamp,permalink&limit=15&access_token=%s" % (
        API, ig_user_id, urllib.parse.quote(token))
    try:
        dados = chamar(url)
    except Exception as e:
        print("AVISO: nao consegui conferir os ultimos posts (%s). Sigo." % e)
        return None
    alvo = _norm(legenda)
    for m in dados.get("data", []):
        if alvo and _norm(m.get("caption")) == alvo:
            return m
    return None


# Subcode que a Meta devolve quando o location_id nao existe, nao e' um local
# fisico ou nao pode ser visto pela conta. Ver ferramentas/achar_local.py.
SUBCODE_LOCAL_INVALIDO = 2207019


def erro_de_localizacao(e):
    # A Meta responde em ingles. Em 02, 04 e 07/12/2026 veio
    # "(#100) Param location_id is not a valid location page ID", sem o
    # subcode, e o robo nao reconheceu: perdeu 3 posts em vez de publicar sem
    # localizacao.
    texto = str(e).lower()
    return (str(SUBCODE_LOCAL_INVALIDO) in texto
            or "localiza" in texto
            or "location" in texto)


def publicar_imagem(ig_user_id, token, image_url, legenda, alt_text, location_id):
    """
    Publicacao em dois passos, como a API exige:
      1. cria o container de midia
      2. publica o container
    """
    campos = {
        "image_url": image_url,
        "caption": legenda,
        "access_token": token,
    }
    if alt_text:
        campos["alt_text"] = alt_text[:1000]
    if location_id:
        campos["location_id"] = location_id

    container = chamar("%s/%s/media" % (API, ig_user_id), campos)
    creation_id = container.get("id")
    if not creation_id:
        raise RuntimeError("A API nao devolveu id de container: %s" % container)

    esperar_container(creation_id, token)

    resultado = chamar("%s/%s/media_publish" % (API, ig_user_id), {
        "creation_id": creation_id,
        "access_token": token,
    })
    return resultado.get("id")


def esperar_container(creation_id, token):
    """
    O container leva alguns segundos para ficar pronto. Publicar cedo demais
    devolve erro 9007. Espera ate FINISHED.
    """
    for _ in range(20):
        estado = chamar("%s/%s?fields=status_code&access_token=%s" % (
            API, creation_id, urllib.parse.quote(token)))
        if estado.get("status_code") == "FINISHED":
            return
        if estado.get("status_code") == "ERROR":
            raise RuntimeError("Container falhou no processamento: %s" % estado)
        time.sleep(5)


# Limites da API para carrossel: de 2 a 10 itens, e o post inteiro conta como
# 1 publicacao no limite de 25 por 24 h.
CARROSSEL_MIN = 2
CARROSSEL_MAX = 10


def criar_item_carrossel(ig_user_id, token, image_url, alt_text):
    """
    Cria o container de UMA tela do carrossel (is_carousel_item=true).
    Item de carrossel nao leva legenda nem localizacao: isso vai no container pai.

    Devolve (creation_id, alt_recusado). Se a API recusar o alt_text no item,
    tenta de novo sem ele, em vez de perder o post, e avisa por quem chamou.
    """
    campos = {
        "image_url": image_url,
        "is_carousel_item": "true",
        "access_token": token,
    }
    if alt_text:
        campos["alt_text"] = alt_text[:1000]

    alt_recusado = False
    try:
        container = chamar("%s/%s/media" % (API, ig_user_id), campos)
    except RuntimeError as e:
        if not (alt_text and "alt_text" in str(e)):
            raise
        print("AVISO: a API recusou alt_text em item de carrossel (%s). "
              "Criando a tela sem ele." % e)
        campos.pop("alt_text")
        alt_recusado = True
        container = chamar("%s/%s/media" % (API, ig_user_id), campos)

    creation_id = container.get("id")
    if not creation_id:
        raise RuntimeError("A API nao devolveu id de container da tela: %s" % container)
    return creation_id, alt_recusado


def publicar_carrossel(ig_user_id, token, image_urls, legenda, alt_texts, location_id):
    """
    Publicacao de carrossel em tres passos, como a API exige:
      1. um container por tela, com is_carousel_item=true
      2. um container pai media_type=CAROUSEL com children, legenda e localizacao
      3. publica o container pai

    Devolve (media_id, avisos). avisos e' uma lista de textos que nao impediram
    a publicacao mas precisam chegar ao Leonardo (hoje: alt_text recusado).
    """
    if not (CARROSSEL_MIN <= len(image_urls) <= CARROSSEL_MAX):
        raise RuntimeError("Carrossel precisa de %d a %d imagens, veio %d."
                           % (CARROSSEL_MIN, CARROSSEL_MAX, len(image_urls)))

    avisos = []
    filhos = []
    api_recusa_alt = False
    for i, url in enumerate(image_urls):
        alt = alt_texts[i] if i < len(alt_texts) else ""
        if alt and api_recusa_alt:
            # Ja recusou numa tela anterior: nao insiste, para nao encher a conta
            # de chamadas com erro.
            avisos.append("Tela %d: foi sem texto alternativo (a API recusou "
                          "alt_text em item de carrossel)." % (i + 1))
            alt = ""
        creation_id, alt_recusado = criar_item_carrossel(ig_user_id, token, url, alt)
        if alt_recusado:
            api_recusa_alt = True
            avisos.append("Tela %d: a API recusou o alt_text; a tela foi sem texto "
                          "alternativo." % (i + 1))
        esperar_container(creation_id, token)
        filhos.append(creation_id)

    campos = {
        "media_type": "CAROUSEL",
        "children": ",".join(filhos),
        "caption": legenda,
        "access_token": token,
    }
    if location_id:
        campos["location_id"] = location_id

    pai = chamar("%s/%s/media" % (API, ig_user_id), campos)
    pai_id = pai.get("id")
    if not pai_id:
        raise RuntimeError("A API nao devolveu id do container do carrossel: %s" % pai)

    esperar_container(pai_id, token)

    resultado = chamar("%s/%s/media_publish" % (API, ig_user_id), {
        "creation_id": pai_id,
        "access_token": token,
    })
    return resultado.get("id"), avisos


def imagens_do_item(item):
    """
    Le o formato do post a partir da entrada do dia.

    Devolve (imagens, alt_texts, erro):
      - imagem unica: imagens = [item["imagem"]], alt_texts = [item["alt_text"]]
      - carrossel:    imagens = item["imagens"], alt_texts = item["alt_texts"]
                      ou, sem ela, [item["alt_text"]] (so a tela 1)
      - erro: texto explicando por que a entrada nao serve (nada deve ir ao ar)

    Uma lista "imagens" com 1 so imagem e' tratada como imagem unica.
    """
    lista = item.get("imagens")
    if lista is None:
        if not item.get("imagem"):
            return None, None, "a entrada nao tem 'imagem' nem 'imagens'."
        return [item["imagem"]], [item.get("alt_text", "")], None

    if not isinstance(lista, list) or not all(isinstance(x, str) and x for x in lista):
        return None, None, "'imagens' precisa ser uma lista de caminhos (\"img/XXX.jpg\")."
    if len(lista) > CARROSSEL_MAX:
        return None, None, ("'imagens' tem %d itens; a API aceita no maximo %d."
                            % (len(lista), CARROSSEL_MAX))
    if not lista:
        return None, None, "'imagens' esta vazia."

    alts = item.get("alt_texts")
    if alts is None:
        alts = [item.get("alt_text", "")]
    elif not isinstance(alts, list) or len(alts) != len(lista):
        return None, None, ("'alt_texts' precisa ser uma lista com um texto por imagem "
                            "(%d imagens)." % len(lista))
    return lista, alts, None


# ---------------------------------------------------------------------------
# E-mail
# ---------------------------------------------------------------------------

def enviar_email(assunto, corpo):
    """Avisa o Leonardo. Se o SMTP nao estiver configurado, so registra no log."""
    host = os.environ.get("SMTP_HOST")
    usuario = os.environ.get("SMTP_USER")
    senha = os.environ.get("SMTP_PASS")
    destino = os.environ.get("EMAIL_DESTINO", "suporte@unicorpos.com.br")

    if not (host and usuario and senha):
        print("[e-mail nao configurado] %s\n%s" % (assunto, corpo))
        return False

    msg = EmailMessage()
    msg["Subject"] = assunto
    msg["From"] = usuario
    msg["To"] = destino
    msg.set_content(corpo)

    porta = int(os.environ.get("SMTP_PORT", "587"))
    contexto = ssl.create_default_context()
    try:
        if porta == 465:
            with smtplib.SMTP_SSL(host, porta, context=contexto, timeout=30) as s:
                s.login(usuario, senha)
                s.send_message(msg)
        else:
            with smtplib.SMTP(host, porta, timeout=30) as s:
                s.starttls(context=contexto)
                s.login(usuario, senha)
                s.send_message(msg)
        print("E-mail enviado para %s" % destino)
        return True
    except Exception as e:
        print("Falhou o envio de e-mail: %s" % e)
        return False


# ---------------------------------------------------------------------------

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--dry-run", action="store_true",
                   help="mostra o que faria, sem chamar a API nem enviar e-mail")
    p.add_argument("--data", help="finge que hoje e' esta data (AAAA-MM-DD)")
    p.add_argument("--dia", type=int, help="forca um numero de dia do calendario")
    p.add_argument("--calendario", help="usa outro arquivo de calendario (so para teste)")
    args = p.parse_args()

    caminho_cal = args.calendario or os.path.join(AQUI, "calendario.json")
    with open(caminho_cal, encoding="utf-8") as fh:
        cal = json.load(fh)

    dia_1 = datetime.date.fromisoformat(cal["dia_1"])

    if args.data:
        hoje = datetime.date.fromisoformat(args.data)
    else:
        # O runner do GitHub roda em UTC. Brasilia e' UTC-3 o ano todo.
        agora_utc = datetime.datetime.now(datetime.timezone.utc)
        hoje = (agora_utc - datetime.timedelta(hours=3)).date()

    n = args.dia if args.dia else numero_do_dia(hoje, dia_1)

    print("Hoje: %s (%s)" % (hoje.isoformat(), hoje.strftime("%A")))
    if n is None:
        print("Nao e' dia util em Brasilia. Nada a fazer.")
        return 0
    print("Dia %d do calendario." % n)

    dias = {d["dia"]: d for d in cal["dias"]}

    # --- fim do calendario ---------------------------------------------------
    # Antes era fixo em 30. Em 08/12/2026 o calendario de dezembro passou do
    # dia 30 (16/12) e o robo ia parar em silencio no meio da campanha de
    # Natal. Agora o limite vem do calendario.json (campo "ultimo_dia").
    ultimo = int(cal.get("ultimo_dia", 30))
    if n > ultimo:
        if n == ultimo + 1 and not args.dry_run:
            enviar_email(
                "UNICORPOS Instagram: calendario encerrado",
                "O calendario acabou no dia %d.\n\n" % ultimo +
                "Hora de revisar alcance, salvamentos e conversas iniciadas, e montar "
                "o mes 2. Peca ao Claude o balanco e o novo calendario, rode\n"
                "  python3 ferramentas/gerar_calendario.py\n"
                "e faca commit do calendario.json novo.\n"
            )
        print("Passou do dia %d. Calendario encerrado." % ultimo)
        return 0

    item = dias.get(n)
    if not item:
        print("Dia %d nao esta no calendario." % n)
        return 0

    acao = item.get("acao")
    print("Acao: %s" % acao)

    # --- dias que nao publicam ---------------------------------------------
    if acao == "publicado_manualmente":
        print("Peca do dia %d ja foi publicada a mao. Nada a fazer." % n)
        return 0

    if acao == "nao_publicado":
        print("Dia %d passou sem post e nao sera republicado. %s"
              % (n, item.get("observacao", "")))
        return 0

    if acao == "balanco":
        if not args.dry_run:
            enviar_email("UNICORPOS Instagram: dia 30, balanco do mes",
                         item.get("observacao", ""))
        print("Dia de balanco.")
        return 0

    if acao == "avisar":
        corpo = ("Dia %d do calendario nao tem peca definida.\n\n%s\n\n"
                 "Nada foi publicado hoje." % (n, item.get("observacao", "")))
        if not args.dry_run:
            enviar_email("UNICORPOS Instagram: dia %d precisa de voce" % n, corpo)
        print(corpo)
        return 0

    if acao == "aprovar":
        if item.get("imagens"):
            linha_imagem = "Imagens (carrossel, nesta ordem):\n  " + "\n  ".join(item["imagens"])
        else:
            linha_imagem = "Imagem: img/%s.jpg" % item["arquivo"]
        corpo = (
            "Dia %d e' peca de ODONTOLOGIA — nao publiquei sozinho, conforme combinado.\n\n"
            "Peca: %s\n%s\n\n"
            "--- LEGENDA (copiar e colar) ---\n%s\n\n"
            "--- TEXTO ALTERNATIVO ---\n%s\n\n"
            "Lembretes: localizacao 'Sobradinho, Distrito Federal'.\n"
            "Sem tabela de precos em peca de odontologia (CFO).\n"
            "RT: Dra. Mayra Gabriela Alves Cardona — CRO-DF n CD-10122.\n"
        ) % (n, item["arquivo"], linha_imagem, item["legenda"], item.get("alt_text", ""))
        if not args.dry_run:
            enviar_email("UNICORPOS Instagram: aprovar post de odontologia (dia %d)" % n, corpo)
        print(corpo)
        return 0

    # Qualquer acao que nao seja exatamente "publicar" para aqui. Sem este
    # guarda, um valor novo ou digitado errado no calendario.json cairia no
    # trecho de publicacao abaixo e iria ao ar sozinho.
    if acao != "publicar":
        corpo = ("Dia %d tem acao desconhecida no calendario.json: %r\n\n"
                 "Nao publiquei nada, por seguranca. Corrija o calendario.json."
                 % (n, acao))
        if not args.dry_run:
            enviar_email("UNICORPOS Instagram: acao desconhecida no dia %d" % n, corpo)
        print(corpo)
        return 1

    # --- publicar -----------------------------------------------------------
    base = os.environ.get("BASE_URL_IMAGENS", "").rstrip("/")
    ig_user_id = os.environ.get("IG_USER_ID", "")
    token = os.environ.get("IG_TOKEN", "")
    location_id = os.environ.get("IG_LOCATION_ID", "")

    imagens, alt_texts, erro = imagens_do_item(item)
    if erro:
        corpo = ("Dia %d (%s) tem a entrada de imagem errada no calendario.json: %s\n\n"
                 "Nao publiquei nada, por seguranca. Corrija o calendario.json."
                 % (n, item.get("arquivo"), erro))
        if not args.dry_run:
            enviar_email("UNICORPOS Instagram: entrada errada no dia %d" % n, corpo)
        print(corpo)
        return 1
    carrossel = len(imagens) >= CARROSSEL_MIN

    if carrossel:
        # Confere que cada tela existe no repositorio antes de esperar ate 90 min
        # e chamar a API. Arquivo faltando vira URL 404 e o post morre no meio.
        faltando = [c for c in imagens if not os.path.isfile(os.path.join(AQUI, c))]
        if faltando:
            corpo = ("Dia %d (%s) e' carrossel, mas faltam imagens no repositorio:\n  %s\n\n"
                     "Nao publiquei nada. Rode ferramentas/preparar_imagens.py --carrossel "
                     "e faca commit das imagens." % (n, item["arquivo"], "\n  ".join(faltando)))
            if not args.dry_run:
                enviar_email("UNICORPOS Instagram: faltam imagens do dia %d" % n, corpo)
            print(corpo)
            return 1

    image_urls = ["%s/%s" % (base or "(BASE_URL_IMAGENS vazio)", c) for c in imagens]
    image_url = "%s/%s" % (base, imagens[0]) if base else "(BASE_URL_IMAGENS vazio)"

    print("Peca:     %s" % item["arquivo"])
    if carrossel:
        print("Formato:  carrossel com %d telas" % len(imagens))
        for i, url in enumerate(image_urls):
            alt = alt_texts[i] if i < len(alt_texts) else ""
            print("  tela %02d: %s" % (i + 1, url))
            print("           alt: %s" % (alt or "(sem alt)"))
    else:
        print("Imagem:   %s" % image_url)
    print("Categoria:%s" % item["categoria"])
    if item.get("substituido"):
        print("Nota:     %s" % item.get("observacao", ""))
    print("--- legenda ---\n%s\n---------------" % item["legenda"])
    if not carrossel:
        print("alt: %s" % item["alt_text"])

    if args.dry_run:
        print("\n[dry-run] Nada foi publicado.")
        return 0

    faltando = [k for k, v in [("BASE_URL_IMAGENS", base),
                               ("IG_USER_ID", ig_user_id),
                               ("IG_TOKEN", token)] if not v]
    if faltando:
        print("Faltam segredos: %s" % ", ".join(faltando))
        return 1

    if not location_id:
        # Nao e' fatal, mas e' exatamente o erro que ja deu retrabalho antes.
        print("AVISO: IG_LOCATION_ID vazio — o post vai sem localizacao.")

    def conferir_repetido(momento):
        m = ja_no_ar(ig_user_id, token, item["legenda"])
        if m:
            print("Dia %d (%s) ja esta no ar (%s, %s). Nao publico de novo (%s)."
                  % (n, item["arquivo"], m.get("timestamp"), m.get("permalink"), momento))
            return True
        return False

    if conferir_repetido("antes da espera"):
        return 0

    # ---- espera aleatoria -------------------------------------------------
    # O portfolio da UNICORPOS ja foi restringido pela Meta em 09/06/2026 por
    # "automacao que nao segue as regras". Publicar as 09:00:00 cravadas, todo
    # dia, e' assinatura de maquina. Um atraso aleatorio de ate 90 minutos faz
    # o horario variar como o de uma pessoa. Nao e' truque para enganar
    # ninguem: e' 1 post por dia util, pela API oficial, so sem a regularidade
    # de relogio que nenhum humano tem.
    jitter_max = int(os.environ.get("JITTER_MAX_MIN", "90"))
    if jitter_max > 0:
        espera = random.randint(0, jitter_max * 60)
        print("Esperando %d min %d s antes de publicar." % (espera // 60, espera % 60))
        time.sleep(espera)

    if conferir_repetido("depois da espera"):
        return 0

    avisos = []

    def publicar(local):
        """Publica no formato da entrada (imagem unica ou carrossel)."""
        if carrossel:
            media_id, novos = publicar_carrossel(ig_user_id, token, image_urls,
                                                 item["legenda"], alt_texts, local)
            avisos[:] = novos  # so os avisos da tentativa que foi ao ar
            return media_id
        return publicar_imagem(ig_user_id, token, image_url,
                               item["legenda"], item["alt_text"], local)

    def avisar_alt():
        """Post foi ao ar, mas alguma tela ficou sem texto alternativo."""
        if avisos:
            corpo = ("O post do dia %d (%s) foi publicado, mas:\n\n  %s\n\n"
                     "Coloque o texto alternativo a mao no app (Editar > Texto "
                     "alternativo) em cada tela citada."
                     % (n, item["arquivo"], "\n  ".join(avisos)))
            enviar_email("UNICORPOS Instagram: dia %d sem texto alternativo" % n, corpo)
            print(corpo)

    sem_local = os.environ.get("PERMITIR_SEM_LOCALIZACAO", "1") != "0"
    try:
        media_id = publicar(location_id)
    except Exception as e:
        # Localizacao recusada nao deveria custar o dia inteiro. Em 26/08/2026 o
        # post do dia 10 morreu exatamente assim, porque o IG_LOCATION_ID era um
        # id de Pagina e nao de local fisico. Melhor um post sem geotag, com
        # aviso alto, do que dia perdido em silencio.
        if location_id and sem_local and erro_de_localizacao(e):
            print("A Meta recusou o IG_LOCATION_ID. Republicando SEM localizacao.")
            try:
                media_id = publicar(None)
            except Exception as e2:
                corpo = ("Falhei ao publicar o dia %d (%s), com e sem localizacao.\n\n"
                         "Erro com localizacao: %s\n\nErro sem localizacao: %s\n\n"
                         "Publique a mao, se der tempo. A legenda esta no calendario.json."
                         % (n, item["arquivo"], e, e2))
                enviar_email("UNICORPOS Instagram: FALHOU o post do dia %d" % n, corpo)
                print(corpo)
                return 1
            corpo = (
                "O post do dia %d (%s) foi publicado, mas SEM a localizacao.\n\n"
                "A Meta recusou o IG_LOCATION_ID atual:\n%s\n\n"
                "Marque 'Sobradinho, Distrito Federal' a mao neste post e corrija o\n"
                "secret. Para achar e validar o id certo, rode na sua maquina:\n\n"
                "  IG_USER_ID=... IG_TOKEN=... BASE_URL_IMAGENS=... \\\n"
                "  python3 ferramentas/achar_local.py\n\n"
                "Enquanto o secret nao for corrigido, todo post vai sair sem geotag.\n"
                % (n, item["arquivo"], e))
            enviar_email("UNICORPOS Instagram: dia %d publicado SEM localizacao" % n, corpo)
            print(corpo)
            print("Publicado sem localizacao. media_id=%s" % media_id)
            avisar_alt()
            return 0

        corpo = ("Falhei ao publicar o dia %d (%s).\n\nErro: %s\n\n"
                 "Publique a mao, se der tempo. A legenda esta no calendario.json."
                 % (n, item["arquivo"], e))
        enviar_email("UNICORPOS Instagram: FALHOU o post do dia %d" % n, corpo)
        print(corpo)
        return 1

    print("Publicado. media_id=%s" % media_id)
    avisar_alt()
    return 0


if __name__ == "__main__":
    sys.exit(main())
