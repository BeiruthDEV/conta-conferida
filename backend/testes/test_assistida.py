"""O que o código garante sobre a resposta do modelo, sem precisar do modelo."""

from typing import Any

from pydantic import BaseModel

from auditoria.leitura import Campo, ContaLida, Origem
from auditoria.leitura import assistida as a
from auditoria.leitura.modelo import ModeloLocal

TEXTO = "MAR/2025 10/04/2025 R$42.771,25\nDemanda Ativa kW HFP/Único kW 200 37,95519545 7.591,04"


def _cabecalho(**trocas: Any) -> a.Cabecalho:
    vazio: dict[str, Any] = dict.fromkeys(a.Cabecalho.model_fields)
    return a.Cabecalho(**vazio | trocas)


def _item(**trocas: Any) -> a.Item:
    base: dict[str, Any] = {"nome": "Demanda Ativa", "unidade": "kW", "quantidade": "200",
                            "preco": "37,95519545", "valor": "7.591,04", "tipo": "DEMANDA",
                            "posto": "FORA_PONTA"}  # fmt: skip
    return a.Item(**base | trocas)


def _montar(cabecalho: a.Cabecalho, *itens: a.Item) -> tuple[Any, int]:
    return a.montar(cabecalho, a.Medidor(linhas=[]), a.Cobrancas(itens=list(itens)), TEXTO)


def test_valor_que_nao_esta_na_pagina_e_descartado() -> None:
    conta, descartados = _montar(_cabecalho(total_a_pagar="42.771,52"), _item(valor="7.000,00"))
    assert conta.campos["total_impresso"].valor is None
    assert conta.linhas[0].campos["valor"].valor is None
    assert descartados == 2


def test_tudo_o_que_o_modelo_le_vai_para_revisao() -> None:
    conta, _ = _montar(_cabecalho(total_a_pagar="42.771,25", modalidade="VERDE"), _item())
    campos = [*conta.campos.values(), *conta.linhas[0].campos.values()]
    assert conta.campos["total_impresso"].valor == "42771.25"
    assert all(c.revisar and c.origem == "MODELO" for c in campos)


def test_na_verde_a_demanda_nao_tem_horario_e_outras_cobrancas_ficam_de_fora() -> None:
    conta, _ = _montar(_cabecalho(modalidade="VERDE"), _item(), _item(tipo="OUTRO"))
    assert [x.campos["posto"].valor for x in conta.linhas] == ["UNICO"]


def test_mes_por_nome_ou_numero() -> None:
    assert a.mes("MAR/2025") == a.mes("03/2025") == "2025-03"
    assert a.mes("13/2025") is None


class _Modelo(ModeloLocal):
    """Responde sempre a mesma coisa, sem rede."""

    def __init__(self) -> None:
        super().__init__("http://teste", "teste")

    def responder[R: BaseModel](
        self, instrucao: str, conteudo: str, formato: type[R], tokens: int = 2500
    ) -> R:
        respostas: dict[type[BaseModel], BaseModel] = {
            a.Cabecalho: _cabecalho(total_a_pagar="42.771,25", competencia="MAR/2025"),
            a.Medidor: a.Medidor(linhas=[]),
            a.Cobrancas: a.Cobrancas(itens=[_item()]),
        }
        return formato.model_validate(respostas[formato].model_dump())


def test_modelo_so_preenche_o_que_as_regras_nao_leram() -> None:
    conta = ContaLida(layout="x", origem=Origem.TEXTO, paginas=(1,), linhas=[],
                      campos={"total_impresso": Campo(valor="1.00")})  # fmt: skip
    assert a.incompleta(conta)
    a.completar(conta, TEXTO, _Modelo())
    assert conta.campos["total_impresso"].valor == "1.00"
    assert conta.campos["competencia"].valor == "2025-03"
    assert conta.campos["competencia"].revisar
    assert conta.linhas[0].campos["unidade"].valor == "kW"
