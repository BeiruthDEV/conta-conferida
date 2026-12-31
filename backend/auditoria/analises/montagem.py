"""Dos campos revisados para o tipo do motor. Nenhum valor é inventado aqui."""

import unicodedata
from collections import defaultdict
from collections.abc import Iterable
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from pydantic import ValidationError

from auditoria.motor.tipos import (
    Fatura,
    Grandeza,
    Lancamento,
    Medicao,
    Modalidade,
    Posto,
    Subgrupo,
    TipoItem,
    Tributos,
)

DATAS = {"leitura_anterior", "leitura_atual", "proxima_leitura", "vencimento"}
LOGICOS = {"medicao_no_secundario", "periodo_de_testes", "rural_ou_sazonal"}
ESCOLHAS: dict[str, frozenset[str]] = {
    "subgrupo": frozenset(Subgrupo),
    "modalidade": frozenset(Modalidade),
    "tipo": frozenset(TipoItem),
    "posto": frozenset(Posto),
    "composicao": frozenset({"SOMA", "INFORMATIVO"}),
    "unidade": frozenset({"kW", "kWh"}),
}
CABECALHO = (
    {"competencia", "dias", "total_impresso", "total_nota", "valor_icms", "soma_pis_cofins",
     "base_pis", "aliquota_pis", "valor_pis", "base_cof", "aliquota_cofins", "valor_cofins",
     "subgrupo", "modalidade", "municipio"}
    | DATAS
    | LOGICOS
    | {f"demanda_contratada_{p}" for p in Posto}
    | {f"medicao_{g}_{p}{s}" for g in Grandeza for p in Posto
       for s in ("", "_anterior", "_atual", "_constante")}
)  # fmt: skip
DE_LINHA = {"descricao", "tipo", "posto", "composicao", "unidade", "valor", "quantidade", "preco",
            "tarifa", "pis_cofins", "base_icms", "aliquota_icms", "icms", "referencia",
            "dias"}  # fmt: skip
INTEIROS = {"dias"}


class DadosIncompletos(Exception):
    def __init__(self, problemas: list[str]) -> None:
        super().__init__("; ".join(problemas))
        self.problemas = problemas


def validar_campo(linha: int, nome: str, valor: str | None) -> str | None:
    """Formato de um campo corrigido pela pessoa. Devolve o valor canônico."""
    if nome not in (DE_LINHA if linha else CABECALHO):
        raise ValueError("Campo desconhecido.")
    if valor is None or not valor.strip():
        return None
    valor = valor.strip()
    if nome == "descricao":
        return valor[:200]
    if nome == "municipio":
        # Sem acento e em maiúsculas, como a conta imprime.
        base = unicodedata.normalize("NFKD", valor)
        return "".join(c for c in base if not unicodedata.combining(c)).upper()[:60]
    if nome in ESCOLHAS:
        if valor not in ESCOLHAS[nome]:
            raise ValueError("Escolha uma das opções.")
        return valor
    if nome in LOGICOS:
        if valor not in {"true", "false"}:
            raise ValueError("Escolha sim ou não.")
        return valor
    if nome == "competencia":
        datetime.strptime(valor, "%Y-%m")  # noqa: DTZ007 - só valida o formato
        return valor
    if nome in DATAS:
        return date.fromisoformat(valor).isoformat()
    try:
        numero = Decimal(valor)
    except InvalidOperation as erro:
        raise ValueError("Digite só o número.") from erro
    if not numero.is_finite() or abs(numero) >= Decimal(10) ** 11 or len(valor) > 30:
        raise ValueError("Número fora do limite.")
    if nome in INTEIROS and numero != numero.to_integral_value():
        raise ValueError("Use um número inteiro.")
    return format(numero, "f")


Celula = tuple[int, str, str | None]  # linha, nome, valor

_ROTULOS = {
    "competencia": "mês da conta", "leitura_anterior": "data da leitura anterior",
    "leitura_atual": "data da leitura atual", "subgrupo": "subgrupo", "modalidade": "modalidade",
    "total_impresso": "total a pagar", "aliquota_pis": "alíquota do PIS",
    "aliquota_cofins": "alíquota da Cofins",
}  # fmt: skip


def montar(celulas: Iterable[Celula], unidade: str) -> Fatura:
    c: dict[str, str] = {}
    linhas: dict[int, dict[str, str]] = defaultdict(dict)
    for linha, nome, valor in celulas:
        if valor is None:
            continue
        (linhas[linha] if linha else c)[nome] = valor
    faltam = [rotulo for nome, rotulo in _ROTULOS.items() if nome not in c]
    postos = (Posto.PONTA, Posto.FORA_PONTA) if c.get("modalidade") == "AZUL" else (Posto.UNICO,)
    faltam += ["demanda contratada" for p in postos if f"demanda_contratada_{p}" not in c]
    completas = {n: x for n, x in sorted(linhas.items()) if x}
    faltam += [
        f"valor da linha {n}" for n, x in completas.items() if "valor" not in x or "tipo" not in x
    ]
    if not completas:
        faltam.append("lançamentos da conta")
    if faltam:
        raise DadosIncompletos([f"Falta: {f}." for f in dict.fromkeys(faltam)])
    medicoes = [
        Medicao(
            grandeza=g,
            posto=p,
            valor=c[base],
            leitura_anterior=c.get(base + "_anterior"),
            leitura_atual=c.get(base + "_atual"),
            constante=c.get(base + "_constante"),
        )
        for g in Grandeza
        for p in Posto
        if (base := f"medicao_{g}_{p}") in c
    ]
    try:
        return Fatura(
            unidade=unidade,
            distribuidora="LIGHT",
            uf="RJ",
            municipio=c.get("municipio"),
            competencia=c["competencia"],
            leitura_anterior=c["leitura_anterior"],
            leitura_atual=c["leitura_atual"],
            subgrupo=c["subgrupo"],
            modalidade=c["modalidade"],
            medicao_no_secundario=c.get("medicao_no_secundario") == "true",
            periodo_de_testes=c.get("periodo_de_testes") == "true",
            rural_ou_sazonal=c.get("rural_ou_sazonal") == "true",
            demanda_contratada={p: c[f"demanda_contratada_{p}"] for p in postos},
            medicoes=tuple(medicoes),
            tributos=Tributos(
                base_pis_cofins=c.get("base_pis"),
                aliquota_pis=c["aliquota_pis"],
                valor_pis=c.get("valor_pis"),
                aliquota_cofins=c["aliquota_cofins"],
                valor_cofins=c.get("valor_cofins"),
                base_icms=c.get("total_nota"),
                valor_icms=c.get("valor_icms"),
            ),
            lancamentos=tuple(_lancamento(n, x) for n, x in completas.items()),
            total_nota=c.get("total_nota"),
            total_impresso=c["total_impresso"],
        )
    except ValidationError as erro:
        raise DadosIncompletos(
            [str(e["msg"]).removeprefix("Value error, ") for e in erro.errors()][:5]
        ) from erro


def _lancamento(numero: int, x: dict[str, str]) -> Lancamento:
    extras: dict[str, Any] = {
        k: x[k]
        for k in ("quantidade", "unidade", "tarifa", "preco", "base_icms", "aliquota_icms",
                  "icms", "pis_cofins", "referencia")
        if k in x
    }  # fmt: skip
    if "dias" in x:
        extras["dias"] = int(Decimal(x["dias"]))
    return Lancamento(
        linha=numero,
        tipo=x["tipo"],
        posto=x.get("posto", "UNICO"),
        descricao=x.get("descricao", x["tipo"].capitalize()),
        composicao=x.get("composicao", "SOMA"),
        valor=x["valor"],
        **extras,
    )
