"""PDF para palavras posicionadas. Tudo local: texto nativo ou OCR com Tesseract."""

import csv
import io
import shutil
import subprocess
from collections.abc import Iterator
from typing import Any

import numpy as np
import numpy.typing as npt
import pypdfium2 as pdfium
from PIL import Image, ImageFilter

from auditoria.leitura.tipos import ErroDeLeitura, Origem, Palavra, Problema

MINIMO_DE_TEXTO = 200
PONTOS_OCR = 400
TEMPO_OCR = 90
Image.MAX_IMAGE_PIXELS = 60_000_000

Matriz = npt.NDArray[np.bool_]


def abrir(dados: bytes, limite_paginas: int) -> pdfium.PdfDocument:
    if not dados.startswith(b"%PDF-"):
        raise ErroDeLeitura(Problema.CORROMPIDO, "O arquivo não é um PDF válido.")
    try:
        documento = pdfium.PdfDocument(dados)
        paginas = len(documento)
        if paginas:
            documento[0].get_size()
    except pdfium.PdfiumError as erro:
        if "password" in str(erro).lower():
            raise ErroDeLeitura(
                Problema.PROTEGIDO, "O PDF pede senha. Salve uma cópia sem senha e envie de novo."
            ) from erro
        raise ErroDeLeitura(
            Problema.CORROMPIDO, "Não foi possível abrir o PDF. Baixe a conta outra vez."
        ) from erro
    if not paginas:
        raise ErroDeLeitura(Problema.CORROMPIDO, "O PDF não tem páginas.")
    if paginas > limite_paginas:
        raise ErroDeLeitura(
            Problema.PAGINAS_DEMAIS, f"O PDF tem {paginas} páginas. O limite é {limite_paginas}."
        )
    return documento


def palavras(
    documento: pdfium.PdfDocument, indice: int
) -> tuple[Origem, list[Palavra], Image.Image | None]:
    """Texto nativo quando existe. Senão, OCR, e devolve também a imagem limpa."""
    nativas = list(_nativas(documento[indice], indice + 1))
    if sum(len(p.texto) for p in nativas) >= MINIMO_DE_TEXTO:
        return Origem.TEXTO, nativas, None
    limpa = limpar(imagem(documento, indice, PONTOS_OCR))
    return Origem.OCR, reconhecer(limpa, indice + 1), limpa


def imagem(documento: pdfium.PdfDocument, indice: int, pontos: int) -> Image.Image:
    pagina = documento[indice]
    largura, altura = pagina.get_size()
    # Teto de pixels: uma página gigante não pode esgotar a memória.
    escala = min(pontos / 72, 7000 / max(largura, altura, 1))
    pronta: Image.Image = pagina.render(scale=escala).to_pil().convert("RGB")
    return pronta


def _nativas(pagina: pdfium.PdfPage, numero: int) -> Iterator[Palavra]:
    """Agrupa caracteres em palavras pela distância real entre eles."""
    texto = pagina.get_textpage()
    largura, altura = pagina.get_size()
    letras: list[tuple[str, float, float, float, float]] = []

    def fechar() -> Iterator[Palavra]:
        if letras:
            yield Palavra(
                texto="".join(x[0] for x in letras),
                pagina=numero,
                x0=min(x[1] for x in letras) / largura,
                x1=max(x[3] for x in letras) / largura,
                y0=1 - max(x[4] for x in letras) / altura,
                y1=1 - min(x[2] for x in letras) / altura,
            )
        letras.clear()

    for i in range(texto.count_chars()):
        letra = texto.get_text_range(i, 1)
        if not letra.strip():
            yield from fechar()
            continue
        x0, y0, x1, y1 = texto.get_charbox(i, loose=True)
        if letras:
            _, _, fundo, fim, topo = letras[-1]
            corpo = topo - fundo
            if abs(y0 - fundo) > corpo * 0.5 or not -corpo * 0.6 < x0 - fim < corpo * 0.25:
                yield from fechar()
        letras.append((letra, x0, y0, x1, y1))
    yield from fechar()


def limpar(origem: Image.Image) -> Image.Image:
    """Cinza, reto e sem os fios da tabela, que encostam nos números e confundem o OCR.

    O maior canal de cor apaga traços laranja e verdes e mantém o texto preto. Os fios que
    sobram, em cópias em cinza, saem por serem longos e contínuos.
    """
    pontos = np.asarray(origem.convert("RGB")).max(axis=2).astype(np.int16)
    claro, escuro = np.percentile(pontos, 90), np.percentile(pontos, 0.5)
    pontos = np.clip((pontos - escuro) * 255.0 / max(claro - escuro, 60), 0, 255).astype(np.uint8)
    imagem_cinza = Image.fromarray(pontos)
    angulo = inclinacao(imagem_cinza)
    if abs(angulo) >= 0.05:
        imagem_cinza = imagem_cinza.rotate(angulo, Image.Resampling.BICUBIC, fillcolor=255)
    pontos = np.asarray(imagem_cinza).copy()
    suave = np.asarray(imagem_cinza.filter(ImageFilter.BoxBlur(2)))
    altura, largura = pontos.shape
    fios = _continuo(suave < 215, 0, altura // 36) | _continuo(suave < 215, 1, largura // 14)
    # Onde o número cruza o fio, a tinta bem mais escura que o fio fica.
    tom = np.where(fios, suave, 255)
    fundo = np.minimum(_mediana_do_fio(tom, 0), _mediana_do_fio(tom, 1))
    pontos[fios & (pontos > np.minimum(fundo * 0.6, 120))] = 255
    return Image.fromarray(pontos)


def inclinacao(cinza: Image.Image) -> float:
    """Ângulo, em graus, que deixa as linhas de texto mais nítidas na projeção horizontal."""
    pequena = cinza.resize((cinza.width // 4, cinza.height // 4), Image.Resampling.BOX)

    def nitidez(angulo: float) -> float:
        girada = np.asarray(
            pequena.rotate(angulo, Image.Resampling.BILINEAR, fillcolor=255), dtype=np.float32
        )
        return float(np.square(np.diff(girada.mean(axis=1))).sum())

    melhor = max((a / 4 for a in range(-12, 13)), key=nitidez)
    return max((melhor + a / 20 for a in range(-5, 6)), key=nitidez)


def _continuo(tinta: Matriz, eixo: int, tamanho: int) -> Matriz:
    """Pontos dentro de uma janela de `tamanho` quase toda preenchida, no eixo dado."""
    m = (tinta if eixo == 0 else tinta.T).astype(np.int32)
    soma = np.pad(np.cumsum(m, axis=0), ((1, 0), (0, 0)))
    cheia = (soma[tamanho:] - soma[:-tamanho]) >= tamanho * 0.93
    # Espalha cada janela cheia por todo o trecho que ela cobre.
    marca = np.zeros((m.shape[0] + 1, m.shape[1]), dtype=np.int32)
    marca[: cheia.shape[0]] += cheia
    marca[tamanho : tamanho + cheia.shape[0]] -= cheia
    saida: Matriz = np.cumsum(marca[:-1], axis=0) > 0
    return saida if eixo == 0 else saida.T


def _mediana_do_fio(tom: npt.NDArray[Any], eixo: int) -> npt.NDArray[Any]:
    """Tom típico do fio em blocos, para separar o fio da tinta que passa por cima."""
    m = tom if eixo == 0 else tom.T
    bloco = 200
    saida = np.full(m.shape, 255.0)
    for inicio in range(0, m.shape[0], bloco):
        parte = np.where(m[inicio : inicio + bloco] < 255, m[inicio : inicio + bloco], np.nan)
        com_fio = ~np.isnan(parte).all(axis=0)
        if com_fio.any():
            saida[inicio : inicio + bloco, com_fio] = np.nanmedian(parte[:, com_fio], axis=0)
    return saida if eixo == 0 else saida.T


def _tesseract(
    origem: Image.Image, modo: int, extras: tuple[str, ...] = ()
) -> list[dict[str, str]]:
    executavel = shutil.which("tesseract")
    if executavel is None:
        raise RuntimeError("Tesseract não está instalado neste ambiente.")
    memoria = io.BytesIO()
    origem.save(memoria, "PNG", compress_level=1)
    saida = subprocess.run(  # noqa: S603 - executável fixo e argumentos nossos
        [executavel, "stdin", "stdout", "-l", "por", "--psm", str(modo), "--dpi", "400",
         *extras, "tsv"],
        input=memoria.getvalue(),
        capture_output=True,
        timeout=TEMPO_OCR,
        check=True,
    )  # fmt: skip
    leitor = csv.DictReader(
        io.StringIO(saida.stdout.decode("utf-8")), delimiter="\t", quoting=csv.QUOTE_NONE
    )
    return [r for r in leitor if r["level"] == "5" and (r["text"] or "").strip()]


def reconhecer(limpa: Image.Image, numero: int) -> list[Palavra]:
    """OCR local da página inteira, em modo de texto esparso (--psm 11)."""
    return _palavras_de(_tesseract(limpa, 11), numero, limpa.size, (0, 0), 1)


def reler_bloco(
    limpa: Image.Image, caixa: tuple[float, float, float, float], numero: int
) -> list[Palavra]:
    """OCR de uma área pequena, ampliada, como bloco único de texto."""
    largura, altura = limpa.size
    x0, y0 = int(caixa[0] * largura), int(caixa[1] * altura)
    r = limpa.crop((x0, y0, int(caixa[2] * largura), int(caixa[3] * altura)))
    ampliada = r.resize((r.width * 3 // 2, r.height * 3 // 2), Image.Resampling.LANCZOS)
    com_borda = Image.new("L", (ampliada.width + 40, ampliada.height + 40), 255)
    com_borda.paste(ampliada, (20, 20))
    return _palavras_de(_tesseract(com_borda, 6), numero, limpa.size, (x0 - 13, y0 - 13), 1.5)


def _palavras_de(
    linhas: list[dict[str, str]],
    numero: int,
    tamanho: tuple[int, int],
    canto: tuple[int, int],
    escala: float,
) -> list[Palavra]:
    achadas: list[Palavra] = []
    for r in linhas:
        x, y, w, h = (int(r[c]) / escala for c in ("left", "top", "width", "height"))
        achadas.append(
            Palavra(
                texto=r["text"].strip(),
                pagina=numero,
                x0=(x + canto[0]) / tamanho[0],
                y0=(y + canto[1]) / tamanho[1],
                x1=(x + w + canto[0]) / tamanho[0],
                y1=(y + h + canto[1]) / tamanho[1],
                confianca=max(0, round(float(r["conf"]))),
            )
        )
    return achadas


def reler_celulas(
    limpa: Image.Image, caixas: list[tuple[float, float, float, float]], altura_linha: int
) -> list[str]:
    """Segunda leitura: recorta cada célula e monta uma folha com uma célula por linha."""
    if not caixas:
        return []
    largura, altura = limpa.size
    passo, margem = altura_linha * 2, altura_linha
    recortes = []
    for x0, y0, x1, y1 in caixas:
        r = limpa.crop((int(x0 * largura), int(y0 * altura), int(x1 * largura), int(y1 * altura)))
        escala = altura_linha / max(r.height, 1)
        recortes.append(
            r.resize((max(1, int(r.width * escala)), altura_linha), Image.Resampling.LANCZOS)
        )
    textos = [""] * len(caixas)
    # Folhas pequenas: o Tesseract se perde em imagens muito altas.
    for inicio in range(0, len(recortes), 45):
        parte = recortes[inicio : inicio + 45]
        folha = Image.new(
            "L", (max(r.width for r in parte) + 2 * margem, passo * len(parte) + margem), 255
        )
        for i, r in enumerate(parte):
            folha.paste(r, (margem, margem // 2 + i * passo))
        filtro = ("-c", "tessedit_char_whitelist=0123456789.,/-%")
        for achada in _tesseract(folha, 6, filtro):
            meio = int(achada["top"]) + int(achada["height"]) / 2
            i = int((meio - margem / 2) // passo)
            if 0 <= i < len(parte):
                textos[inicio + i] += achada["text"].strip()
    return textos
