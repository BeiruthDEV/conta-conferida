"""Interface pública da leitura: PDF para contas com campos, origem e motivos de revisão."""

import io
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal

from PIL import Image

from auditoria.leitura import light
from auditoria.leitura.conferencia import conferir, resolver
from auditoria.leitura.documento import abrir, imagem, palavras, reler_bloco, reler_celulas
from auditoria.leitura.tipos import (
    Campo,
    ContaLida,
    ErroDeLeitura,
    LinhaLida,
    Origem,
    Palavra,
    Problema,
)

__all__ = [
    "VERSAO_LEITURA",
    "Campo",
    "ContaLida",
    "ErroDeLeitura",
    "LinhaLida",
    "Origem",
    "Palavra",
    "Problema",
    "ler_arquivo",
    "pagina_em_png",
]  # fmt: skip

VERSAO_LEITURA = "1"
DATAS = {"leitura_anterior", "leitura_atual", "proxima_leitura", "vencimento"}
# Altura de cada célula, em pontos, nas releituras. Tamanhos diferentes erram diferente.
ALTURAS = (46, 60)


def ler_arquivo(dados: bytes, limite_paginas: int = 40) -> list[ContaLida]:
    """Uma conta por página reconhecida. Um PDF pode trazer várias contas."""
    documento = abrir(dados, limite_paginas)
    contas: list[ContaLida] = []
    outras: list[str] = []
    for indice in range(len(documento)):
        _, achadas, limpa = palavras(documento, indice)
        if light.parece_light(achadas):
            contas.append(_ler_conta(achadas, limpa))
        else:
            outras.append(" ".join(p.texto for p in achadas))
    if contas:
        return contas
    motivos = light.impedimentos(" ".join(outras))
    if motivos:
        raise ErroDeLeitura(Problema.FORA_DO_ESCOPO, motivos[0])
    raise ErroDeLeitura(
        Problema.SEM_CONTA,
        "Não reconhecemos uma conta da Light do Grupo A neste arquivo. Você pode digitar a conta.",
    )


def _ler_conta(achadas: list[Palavra], limpa: Image.Image | None) -> ContaLida:
    contador = _contador(achadas)
    if limpa is None:
        return conferir(light.ler(achadas, Origem.TEXTO), contador)
    conta = light.ler(_com_blocos(achadas, limpa), Origem.OCR)
    nomeados = [
        *conta.campos.items(),
        *(par for linha in conta.linhas for par in linha.campos.items()),
    ]
    alvos = [(n, c) for n, c in nomeados if c.celula is not None and n != "unidade"]
    caixas = [c.celula for _, c in alvos if c.celula is not None]
    with ThreadPoolExecutor(len(ALTURAS)) as fila:
        leituras = list(fila.map(lambda a: reler_celulas(limpa, caixas, a), ALTURAS))
    for i, (nome, campo) in enumerate(alvos):
        textos = [campo.trecho if nome != "total_impresso" else None, *(x[i] for x in leituras)]
        if nome in DATAS:
            campo.outras = tuple(light.data(t) for t in textos[1:])
        else:
            casas = light.casas(nome)
            campo.valor = light.numero_exato(textos[0], casas)
            campo.outras = tuple(light.numero_exato(t, casas) for t in textos[1:])
            campo.palpites = tuple(
                p for p in (light.sem_virgula(t, casas) for t in textos) if p is not None
            )
        if campo.valor is None:
            campo.valor = next((o for o in campo.outras if o is not None), None)
            campo.trecho = campo.trecho or leituras[0][i] or None
    for linha in conta.linhas:
        if linha.campos["tipo"].valor == "RETENCAO":
            # Retenção sempre é impressa com menos, e o OCR perde esse traço. Se a linha for
            # positiva de verdade, a soma não fecha e o total vai à revisão.
            valor = linha.campos["valor"]
            valor.valor = _negativo(valor.valor)
            valor.outras = tuple(_negativo(o) for o in valor.outras)
            valor.palpites = tuple(p for p in map(_negativo, valor.palpites) if p is not None)
    return resolver(conta, contador)


def _negativo(valor: str | None) -> str | None:
    return None if valor is None else "-" + valor.removeprefix("-")


def _com_blocos(achadas: list[Palavra], limpa: Image.Image) -> list[Palavra]:
    """Troca as palavras das áreas de letra miúda pela leitura ampliada de cada área."""
    caixas = light.blocos(achadas)
    with ThreadPoolExecutor(len(caixas)) as fila:
        blocos = list(fila.map(lambda c: reler_bloco(limpa, c, achadas[0].pagina), caixas))

    def fora(p: Palavra) -> bool:
        x = (p.x0 + p.x1) / 2
        return not any(
            lidas and c[0] <= x <= c[2] and c[1] <= p.meio <= c[3]
            for c, lidas in zip(caixas, blocos, strict=True)
        )

    return [*(p for p in achadas if fora(p)), *(p for bloco in blocos for p in bloco)]


def _contador(achadas: list[Palavra]) -> Callable[[str, str], int]:
    """Conta quantas vezes um valor aparece impresso. A linha digitável também vale."""
    textos = [p.texto for p in achadas]
    datas = [light.data(t) for t in textos]
    numeros = [Decimal(n) for n in map(light.numero, textos) if n is not None]
    digitavel = next((t for t in textos if re.fullmatch(r"[\d.]{40,60}", t)), "")

    def contar(valor: str, tipo: str) -> int:
        if tipo == "data":
            return datas.count(date.fromisoformat(valor).isoformat())
        centavos = int(Decimal(valor) * 100)
        final = re.sub(r"\D", "", digitavel)[-10:]
        return numeros.count(Decimal(valor)) + (len(final) == 10 and int(final) == centavos)

    return contar


def pagina_em_png(dados: bytes, pagina: int, pontos: int = 150) -> bytes:
    documento = abrir(dados, 200)
    memoria = io.BytesIO()
    imagem(documento, pagina - 1, pontos).save(memoria, "PNG", optimize=True)
    return memoria.getvalue()
