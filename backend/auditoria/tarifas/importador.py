"""Leitura e validação dos CSVs oficiais da ANEEL. Função pura: bytes entram, dados saem."""

import csv
import hashlib
import io
import re
from collections import defaultdict
from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from typing import Final

from auditoria.motor.numeros import ZERO, dec
from auditoria.motor.tipos import Bandeira, Modelo, Tarifa

COLUNAS_TARIFAS: Final = (
    "DatGeracaoConjuntoDados",
    "DscREH",
    "SigAgente",
    "NumCNPJDistribuidora",
    "DatInicioVigencia",
    "DatFimVigencia",
    "DscBaseTarifaria",
    "DscSubGrupo",
    "DscModalidadeTarifaria",
    "DscClasse",
    "DscSubClasse",
    "DscDetalhe",
    "NomPostoTarifario",
    "DscUnidadeTerciaria",
    "SigAgenteAcessante",
    "VlrTUSD",
    "VlrTE",
)
COLUNAS_BANDEIRAS: Final = (
    "DatGeracaoConjuntoDados",
    "DatCompetencia",
    "NomBandeiraAcionada",
    "VlrAdicionalBandeira",
)
NENHUM = "Não se aplica"
UNIDADES: Final = frozenset({"kW", "MWh"})


# Nome do agente no arquivo da ANEEL e o nome usado aqui.
NOMES = {"LIGHT SESA": "LIGHT"}


class ArquivoInvalido(Exception):
    """O arquivo não segue o formato oficial. Nada é gravado."""


class Conflito(Modelo):
    """Duas tarifas diferentes para a mesma chave no mesmo dia."""

    chave: str
    inicio: date
    fim: date
    valores: tuple[str, ...]


class TabelaImportada(Modelo):
    distribuidora: str
    hash_tarifas: str
    hash_bandeiras: str
    gerado_em: date
    linhas_lidas: int
    repetidas: int
    tarifas: tuple[Tarifa, ...]
    bandeiras: tuple[Bandeira, ...]
    conflitos: tuple[Conflito, ...]


def hash_de(dados: bytes) -> str:
    return hashlib.sha256(dados).hexdigest()


def _valor(bruto: str, linha: int) -> Decimal:
    limpo = bruto.strip().replace(".", "").replace(",", ".")
    if not re.fullmatch(r"-?\d*(\.\d+)?", limpo) or limpo in ("", "-", "."):
        raise ArquivoInvalido(f"Linha {linha}: valor inválido.")
    return dec(limpo)


def _data(bruto: str, linha: int) -> date:
    try:
        return date.fromisoformat(bruto.strip()[:10])
    except ValueError as erro:
        raise ArquivoInvalido(f"Linha {linha}: data inválida.") from erro


def _linhas(dados: bytes, colunas: tuple[str, ...]) -> Iterator[tuple[int, dict[str, str]]]:
    try:
        conteudo = dados.decode("utf-8-sig")
    except UnicodeDecodeError as erro:
        raise ArquivoInvalido("O arquivo não está em UTF-8.") from erro
    leitor = csv.DictReader(io.StringIO(conteudo, newline=""), delimiter=";")
    if tuple(leitor.fieldnames or ()) != colunas:
        raise ArquivoInvalido("As colunas do arquivo mudaram. Confira o dicionário da ANEEL.")
    for numero, registro in enumerate(leitor, start=2):
        if None in registro or None in registro.values():
            raise ArquivoInvalido(f"Linha {numero}: quantidade de colunas incorreta.")
        yield numero, registro


def _resolucao(texto: str) -> str:
    achado = re.search(r"N[ºO°]\s*([\d.]+).*?(\d{4})\s*$", texto.strip(), re.I)
    return f"REH ANEEL {achado[1]}/{achado[2]}" if achado else texto.strip()[:80]


def _subgrupo(r: dict[str, str]) -> str | None:
    """Grupo A horário. Do grupo B, só duas referências: B1 (reativo) e B4a (iluminação)."""
    subgrupo, modalidade = r["DscSubGrupo"].strip(), r["DscModalidadeTarifaria"]
    if subgrupo.startswith("A"):
        return subgrupo if modalidade in MODALIDADES else None
    if modalidade != "Convencional":
        return None
    if subgrupo == "B1":  # sem baixa renda
        residencial = (r["DscClasse"], r["DscSubClasse"]) == ("Residencial", "Residencial")
        return "B1" if residencial else None
    if subgrupo == "B4" and r["DscSubClasse"].strip().endswith("B4a"):
        return "B4a"
    return None


def importar(tarifas_csv: bytes, bandeiras_csv: bytes, agente: str) -> TabelaImportada:
    """Seleciona a tarifa de aplicação da distribuidora, sem descontos nem acessantes."""
    lidas = repetidas = 0
    gerado: date | None = None
    vistas: dict[tuple[object, ...], Tarifa] = {}
    for numero, r in _linhas(tarifas_csv, COLUNAS_TARIFAS):
        lidas += 1
        if r["SigAgente"].strip() != agente:
            continue
        gerado = _data(r["DatGeracaoConjuntoDados"], numero)
        if (
            r["DscBaseTarifaria"] != "Tarifa de Aplicação"
            or r["DscDetalhe"] != NENHUM
            or r["SigAgenteAcessante"] != NENHUM
        ):
            continue
        subgrupo = _subgrupo(r)
        if subgrupo is None:
            continue
        unidade = r["DscUnidadeTerciaria"].strip()
        if unidade not in UNIDADES:
            raise ArquivoInvalido(f"Linha {numero}: unidade desconhecida.")
        tarifa = Tarifa(
            subgrupo=subgrupo,
            modalidade=r["DscModalidadeTarifaria"].strip(),
            posto=r["NomPostoTarifario"].strip(),
            unidade=unidade,
            inicio=_data(r["DatInicioVigencia"], numero),
            fim=_data(r["DatFimVigencia"], numero),
            tusd=_valor(r["VlrTUSD"], numero),
            te=_valor(r["VlrTE"], numero),
            resolucao=_resolucao(r["DscREH"]),
        )
        if tarifa.fim < tarifa.inicio:
            raise ArquivoInvalido(f"Linha {numero}: vigência invertida.")
        chave = tuple(tarifa.model_dump().values())
        if chave in vistas:
            repetidas += 1
        vistas[chave] = tarifa
    if not vistas or gerado is None:
        raise ArquivoInvalido(f"Nenhuma tarifa de aplicação encontrada para {agente}.")

    tarifas = tuple(
        sorted(
            vistas.values(),
            key=lambda t: (t.subgrupo, t.modalidade, t.posto, t.unidade, t.inicio, t.tusd),
        )
    )
    return TabelaImportada(
        distribuidora=NOMES.get(agente, agente),
        hash_tarifas=hash_de(tarifas_csv),
        hash_bandeiras=hash_de(bandeiras_csv),
        gerado_em=gerado,
        linhas_lidas=lidas,
        repetidas=repetidas,
        tarifas=tarifas,
        bandeiras=_bandeiras(bandeiras_csv),
        conflitos=conflitos(tarifas),
    )


MODALIDADES: Final = frozenset({"Verde", "Azul"})


def _bandeiras(dados: bytes) -> tuple[Bandeira, ...]:
    achadas: dict[tuple[str, str, Decimal], Bandeira] = {}
    for numero, r in _linhas(dados, COLUNAS_BANDEIRAS):
        bandeira = Bandeira(
            competencia=f"{_data(r['DatCompetencia'], numero):%Y-%m}",
            nome=r["NomBandeiraAcionada"].strip(),
            adicional=_valor(r["VlrAdicionalBandeira"], numero),
        )
        if bandeira.adicional < ZERO:
            raise ArquivoInvalido(f"Linha {numero}: adicional negativo.")
        achadas[(bandeira.competencia, bandeira.nome, bandeira.adicional)] = bandeira
    return tuple(sorted(achadas.values(), key=lambda b: b.competencia))


def conflitos(tarifas: tuple[Tarifa, ...]) -> tuple[Conflito, ...]:
    grupos: dict[tuple[str, str, str, str], list[Tarifa]] = defaultdict(list)
    for t in tarifas:
        grupos[(t.subgrupo, t.modalidade, t.posto, t.unidade)].append(t)
    achados: list[Conflito] = []
    for chave, lista in grupos.items():
        for i, a in enumerate(lista):
            for b in lista[i + 1 :]:
                inicio, fim = max(a.inicio, b.inicio), min(a.fim, b.fim)
                if inicio <= fim and (a.tusd, a.te) != (b.tusd, b.te):
                    achados.append(
                        Conflito(
                            chave=" | ".join(chave),
                            inicio=inicio,
                            fim=fim,
                            valores=(f"{a.tusd}/{a.te}", f"{b.tusd}/{b.te}"),
                        )
                    )
    return tuple(achados)
