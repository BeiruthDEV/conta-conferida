"""Apoio aos testes: tabela oficial recortada, conta fictícia e leitura das transcrições."""

import json
from datetime import date
from functools import cache
from pathlib import Path
from typing import Any

from auditoria.motor.tabela import TabelaTarifaria
from auditoria.motor.tipos import Fatura, Grandeza, Lancamento, Medicao, Posto, TipoItem, Tributos
from auditoria.tarifas.importador import importar

DADOS = Path(__file__).parent / "dados"
# Extrato do arquivo da ANEEL que acompanha o produto.
OFICIAL = Path(__file__).parent.parent / "oficial"
PRIVADO = Path(__file__).parents[2] / "privado"

_ITEM = {
    "DEMANDA": TipoItem.DEMANDA,
    "ULTRA": TipoItem.ULTRAPASSAGEM,
    "CONSUMO": TipoItem.CONSUMO,
    "ERE": TipoItem.ENERGIA_REATIVA,
}
_POSTO = {"P": Posto.PONTA, "FP": Posto.FORA_PONTA, "U": Posto.UNICO}
_GRANDEZA = {
    "ATIVA": Grandeza.ENERGIA_ATIVA,
    "DEM": Grandeza.DEMANDA_ATIVA,
    "REAT": Grandeza.ENERGIA_REATIVA,
    "DREAT": Grandeza.DEMANDA_REATIVA,
}
_OUTRO = {
    "JUROS": TipoItem.JUROS,
    "MULTA": TipoItem.MULTA,
    "IPCA": TipoItem.ATUALIZACAO,
    "COSIP": TipoItem.ILUMINACAO_PUBLICA,
    "FECP": TipoItem.TRIBUTO,
    "RET": TipoItem.RETENCAO,
    "CRED": TipoItem.CREDITO,
}
# Ordem fixa em que a Light imprime as retenções.
_RETENCOES = [
    f"Imposto Retido {t} - {g}"
    for g in ("Energia", "Demanda")
    for t in ("IRPJ", "PIS", "COFINS", "CSLL")
]


@cache
def tabela() -> TabelaTarifaria:
    dados = importar(
        (OFICIAL / "tarifas_light.csv").read_bytes(),
        (OFICIAL / "bandeiras.csv").read_bytes(),
        "LIGHT SESA",
    )
    assert not dados.conflitos
    return TabelaTarifaria(
        distribuidora="LIGHT",
        versao=dados.hash_tarifas,
        tarifas=dados.tarifas,
        bandeiras=dados.bandeiras,
    )


def transcricao(registro: dict[str, Any]) -> Fatura:
    """Converte a referência manual no tipo do motor, sem passar pelo extrator."""
    lancamentos: list[Lancamento] = []
    verde = registro.get("modalidade", "VERDE") == "VERDE"
    retencoes = iter(_RETENCOES)
    for chave, quantidade, preco, valor, pc, base, aliquota, icms, tarifa in registro["itens"]:
        tipo, posto = chave.split("|")
        lancamentos.append(
            Lancamento(
                linha=len(lancamentos) + 1,
                tipo=_ITEM[tipo],
                posto=Posto.UNICO if tipo == "DEMANDA" and verde else _POSTO[posto],
                descricao=chave,
                valor=valor,
                quantidade=quantidade,
                unidade="kW" if tipo in ("DEMANDA", "ULTRA") else "kWh",
                tarifa=tarifa,
                preco=preco,
                base_icms=base,
                aliquota_icms=aliquota,
                icms=icms,
                pis_cofins=pc,
            )
        )
    for nome, valor in registro["outros"]:
        extra = registro.get("atraso", {}).get(nome, {})
        lancamentos.append(
            Lancamento(
                linha=len(lancamentos) + 1,
                tipo=_OUTRO[nome],
                descricao=next(retencoes) if nome == "RET" else nome,
                valor=valor,
                **extra,
            )
        )
    return Fatura(
        unidade="unidade-1",
        distribuidora="LIGHT",
        uf="RJ",
        competencia=registro["competencia"],
        leitura_anterior=date.fromisoformat(registro["leitura_anterior"]),
        leitura_atual=date.fromisoformat(registro["leitura_atual"]),
        municipio=registro.get("municipio"),
        subgrupo=registro.get("subgrupo", "A4"),
        modalidade=registro.get("modalidade", "VERDE"),
        medicao_no_secundario=registro.get("secundario", True),
        demanda_contratada={
            _POSTO[p]: v for p, v in registro.get("contratada", {"U": "200"}).items()
        },
        medicoes=tuple(
            Medicao(
                grandeza=_GRANDEZA[g],
                posto=_POSTO[p],
                valor=valor,
                leitura_anterior=a.replace(".", ""),
                leitura_atual=b.replace(".", ""),
                constante=c,
            )
            for g, p, a, b, c, valor in registro["medidas"]
        ),
        tributos=Tributos(
            base_pis_cofins=registro["pis"][0],
            aliquota_pis=registro["pis"][1],
            valor_pis=registro["pis"][2],
            aliquota_cofins=registro["cofins"][1],
            valor_cofins=registro["cofins"][2],
            base_icms=registro["totais"][1],
            valor_icms=registro["totais"][2],
        ),
        lancamentos=tuple(lancamentos),
        total_nota=registro["total_nota"],
        total_impresso=registro["total"],
    )


def transcricoes(conjunto: str) -> list[Fatura]:
    arquivo = PRIVADO / "referencia" / f"{conjunto}.json"
    if not arquivo.exists():
        return []
    return [transcricao(r) for r in json.loads(arquivo.read_text(encoding="utf-8"))]
