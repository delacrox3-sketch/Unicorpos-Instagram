#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Converte as pecas de deliverables/social/ (PNG) para JPEG em img/.

A API de publicacao do Instagram so aceita JPEG. PNG e' recusado no momento de
criar o container, com uma mensagem generica que custa tempo para diagnosticar.
Por isso a conversao acontece aqui, uma vez, e nao no ar.

    python3 ferramentas/preparar_imagens.py

Carrossel (uma peca com varias telas, na ordem em que aparecem):

    python3 ferramentas/preparar_imagens.py --carrossel NOME tela1.png tela2.png ...

grava img/NOME-01.jpg, img/NOME-02.jpg... e imprime o trecho "imagens" pronto
para colar na entrada do dia no calendario.json.

Regras que a API impoe e que este script respeita:
  - JPEG, sem canal alfa
  - proporcao entre 4:5 e 1.91:1
  - largura entre 320 e 1440 px
  - ate 8 MB
"""

import json
import os
import sys

try:
    from PIL import Image
except ImportError:
    sys.exit("Falta o Pillow. Rode: pip install Pillow")

AQUI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DESTINO = os.path.join(AQUI, "img")

ORIGEM_PADRAO = os.path.join(
    os.path.expanduser("~"),
    "Claude", "Projects", "UNICORPOS", "deliverables", "social",
)

LARGURA_MAX = 1440
TAMANHO_MAX = 8 * 1024 * 1024


def converter(origem, nome):
    """Le a peca, achata sobre branco e grava JPEG. Devolve o caminho ou None."""
    for ext in (".png", ".jpg", ".jpeg"):
        caminho = os.path.join(origem, nome + ext)
        if os.path.exists(caminho):
            break
    else:
        return None

    return converter_arquivo(caminho, os.path.join(DESTINO, nome + ".jpg"))


def converter_arquivo(caminho, saida, subsampling=None):
    """
    Converte um arquivo para JPEG aceito pela API. Devolve
    (saida, tamanho, bytes, aviso).

    subsampling=0 grava as cores em resolucao cheia (4:4:4). Em arte com texto
    pequeno e cor chapada, o padrao do JPEG (4:2:0) borra a borda colorida das
    letras; 4:4:4 evita isso. O carrossel usa 0.
    """
    im = Image.open(caminho)

    # PNG com transparencia vira preto ao salvar em JPEG. Achata sobre branco.
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        fundo = Image.new("RGB", im.size, (255, 255, 255))
        fundo.paste(im, mask=im.split()[-1])
        im = fundo
    else:
        im = im.convert("RGB")

    if im.width > LARGURA_MAX:
        altura = round(im.height * LARGURA_MAX / im.width)
        im = im.resize((LARGURA_MAX, altura), Image.LANCZOS)

    proporcao = im.width / im.height
    aviso = ""
    if not (0.8 <= proporcao <= 1.91):
        aviso = "  <-- proporcao %.2f fora do aceito pela API (0.80 a 1.91)" % proporcao

    extra = {} if subsampling is None else {"subsampling": subsampling}
    qualidade = 92 if subsampling is None else 95
    while True:
        im.save(saida, "JPEG", quality=qualidade, optimize=True, progressive=True, **extra)
        if os.path.getsize(saida) <= TAMANHO_MAX or qualidade <= 60:
            break
        qualidade -= 8

    return saida, im.size, os.path.getsize(saida), aviso


def preparar_carrossel(nome, arquivos):
    """Converte as telas de um carrossel, na ordem dada, para img/NOME-NN.jpg."""
    if not (2 <= len(arquivos) <= 10):
        sys.exit("Carrossel precisa de 2 a 10 telas; vieram %d." % len(arquivos))
    faltando = [a for a in arquivos if not os.path.isfile(a)]
    if faltando:
        sys.exit("Arquivo nao encontrado:\n  " + "\n  ".join(faltando))

    os.makedirs(DESTINO, exist_ok=True)
    caminhos = []
    tamanhos = set()
    for i, arq in enumerate(arquivos, 1):
        rel = "img/%s-%02d.jpg" % (nome, i)
        saida, tam, bytes_, aviso = converter_arquivo(
            arq, os.path.join(AQUI, rel), subsampling=0)
        tamanhos.add(tam)
        caminhos.append(rel)
        print("  ok  tela %02d  %-22s %dx%d  %5.0f KB%s   <- %s" % (
            i, os.path.basename(saida), tam[0], tam[1], bytes_ / 1024, aviso,
            os.path.basename(arq)))

    if len(tamanhos) > 1:
        # O Instagram corta todas as telas na proporcao da primeira.
        print("\nAVISO: as telas tem tamanhos diferentes %s. O Instagram corta "
              "todas na proporcao da tela 1." % sorted(tamanhos))

    print('\nCole na entrada do dia (calendario.json):\n')
    print('  "imagens": %s,' % json.dumps(caminhos))


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--carrossel":
        if len(sys.argv) < 5:
            sys.exit("Uso: preparar_imagens.py --carrossel NOME tela1.png tela2.png ...")
        preparar_carrossel(sys.argv[2], sys.argv[3:])
        return

    origem = sys.argv[1] if len(sys.argv) > 1 else ORIGEM_PADRAO
    if not os.path.isdir(origem):
        sys.exit("Pasta de origem nao encontrada: %s" % origem)

    os.makedirs(DESTINO, exist_ok=True)

    with open(os.path.join(AQUI, "calendario.json"), encoding="utf-8") as fh:
        cal = json.load(fh)

    # Dia de carrossel nao tem um PNG unico com o nome da peca: as telas sao
    # preparadas a parte, com --carrossel. Aqui so conferimos se elas existem.
    telas_faltando = []
    for d in cal["dias"]:
        if d.get("imagens"):
            sem = [c for c in d["imagens"] if not os.path.isfile(os.path.join(AQUI, c))]
            telas_faltando.extend(sem)
            print("  carrossel %-16s %d telas%s" % (
                d.get("arquivo"), len(d["imagens"]),
                ("  FALTAM: " + ", ".join(sem)) if sem else ""))
    nomes = sorted({d["arquivo"] for d in cal["dias"]
                    if d.get("arquivo") and not d.get("imagens")})

    faltando = []
    for nome in nomes:
        r = converter(origem, nome)
        if r is None:
            faltando.append(nome)
            print("  FALTA   %s" % nome)
            continue
        saida, tam, bytes_, aviso = r
        print("  ok      %-22s %dx%d  %5.0f KB%s" % (
            nome, tam[0], tam[1], bytes_ / 1024, aviso))

    print("\n%d pecas em %s" % (len(nomes) - len(faltando), DESTINO))
    if telas_faltando:
        print("Telas de carrossel faltando em img/ (rode --carrossel): %s"
              % ", ".join(telas_faltando))
    if faltando:
        print("Sem arquivo de origem: %s" % ", ".join(faltando))
    if faltando or telas_faltando:
        sys.exit(1)


if __name__ == "__main__":
    main()
