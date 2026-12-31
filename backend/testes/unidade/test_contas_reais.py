"""Prova com contas reais. Os documentos ficam em privado/, fora do repositório."""

from decimal import Decimal

import pytest

from auditoria.motor.calculo import Situacao, calcular
from auditoria.motor.tipos import REGULADOS, Fatura
from testes.apoio import tabela, transcricoes

CONTAS = [*transcricoes("desenvolvimento"), *transcricoes("avaliacao")]

pytestmark = [
    pytest.mark.privado,
    pytest.mark.skipif(not CONTAS, reason="As contas reais não estão nesta máquina."),
]


@pytest.mark.parametrize("fatura", CONTAS, ids=lambda f: f.competencia)
def test_cada_linha_regulada_fecha_no_centavo(fatura: Fatura) -> None:
    calculo = calcular(fatura, tabela())
    esperados = {(i.tipo, i.posto): i for i in calculo.itens if i.tipo in REGULADOS}
    cobrados = [i for i in fatura.lancamentos if i.tipo in REGULADOS]
    assert len(esperados) == len(cobrados)
    for linha in cobrados:
        item = esperados[(linha.tipo, linha.posto)]
        assert item.valor is not None
        assert item.icms is not None
        assert item.pis is not None
        assert item.cofins is not None
        assert (item.quantidade, item.tarifa) == (linha.quantidade, linha.tarifa), linha
        assert (item.valor, item.icms, item.pis + item.cofins) == (
            linha.valor,
            linha.icms,
            linha.pis_cofins,
        ), linha


@pytest.mark.parametrize("fatura", CONTAS, ids=lambda f: f.competencia)
def test_soma_dos_lancamentos_igual_ao_total(fatura: Fatura) -> None:
    calculo = calcular(fatura, tabela())
    assert calculo.diferenca_soma == Decimal(0)
    assert (
        sum(
            (i.valor for i in calculo.itens if i.tipo in REGULADOS and i.valor is not None),
            Decimal(0),
        )
        == fatura.total_nota
    )


def test_multa_e_juros_fecham_com_a_conta_anterior() -> None:
    por_mes = {f.competencia: f for f in CONTAS}
    for mes, anterior in (("2025-01", "2024-12"), ("2025-04", "2025-03")):
        calculo = calcular(por_mes[mes], tabela(), anterior=por_mes[anterior])
        encargos = [i for i in calculo.itens if i.tipo in ("MULTA", "JUROS")]
        assert len(encargos) == 2
        for item in encargos:
            cobrado = next(x for x in por_mes[mes].lancamentos if x.linha == item.linha)
            assert item.situacao is Situacao.VERIFICADO
            assert item.valor == cobrado.valor
