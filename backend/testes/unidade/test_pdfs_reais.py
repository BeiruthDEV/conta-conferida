"""Do PDF real ao total recalculado. Usa só as contas de desenvolvimento: as reservadas seguem fechadas.

O caminho é o mesmo do produto: ler, montar, calcular com a conta do mês anterior. O total
impresso só entra na comparação final.
"""

from collections import defaultdict
from decimal import Decimal
from functools import cache

import pytest

from auditoria.analises.montagem import montar
from auditoria.leitura import ler_arquivo
from auditoria.motor.calculo import Calculo, Situacao, calcular
from auditoria.motor.tipos import REGULADOS, Fatura, Modalidade, TipoItem
from testes.apoio import PRIVADO, tabela

# Divergências reais, conferidas no PDF: o motor não deve fechar com elas.
COBRANCA_DIVERGENTE = {
    "2021-11": "cobrou a demanda medida, abaixo da contratada impressa",
    "2021-12": "cobrou demanda abaixo da contratada impressa",
}
# Consumo dividido pela leitura na virada do mês: sem as medições, só a quantidade é conferida.
CONSUMO_DIVIDIDO = {"2020-02"}
PDFS = sorted((PRIVADO / "desenvolvimento").glob("light-*-????-??-????.pdf"))
pytestmark = [
    pytest.mark.privado,
    pytest.mark.skipif(not PDFS, reason="As contas reais não estão nesta máquina."),
]


@cache
def recalculadas() -> tuple[tuple[Fatura, Calculo], ...]:
    """Só contas que o leitor liberou inteiras: com dúvida, o produto espera a pessoa."""
    contas: dict[tuple[str, str], Fatura] = {}
    for pdf in PDFS:
        lida = ler_arquivo(pdf.read_bytes())[0]
        if any(c.revisar for x in (lida, *lida.linhas) for c in x.campos.values()):
            continue
        celulas = [(0, nome, c.valor) for nome, c in lida.campos.items()]
        celulas += [(x.numero, n, c.valor) for x in lida.linhas for n, c in x.campos.items()]
        fatura = montar(celulas, "unidade")
        contas[(fatura.modalidade, fatura.competencia)] = fatura
    saida = []
    for (modalidade, mes), fatura in contas.items():
        ano, m = int(mes[:4]), int(mes[5:])
        antes = f"{ano - (m == 1)}-{(m - 2) % 12 + 1:02d}"
        saida.append((fatura, calcular(fatura, tabela(), anterior=contas.get((modalidade, antes)))))
    return tuple(saida)


def _somas(fatura: Fatura) -> dict[tuple[TipoItem, str], Decimal]:
    somas: dict[tuple[TipoItem, str], Decimal] = defaultdict(Decimal)
    for linha in fatura.lancamentos:
        if linha.tipo in REGULADOS:
            somas[(linha.tipo, linha.posto)] += linha.valor
    return somas


def _exata(fatura: Fatura, calculo: Calculo) -> bool:
    """R$ 0,00 no total e em cada linha, para as diferenças não se anularem."""
    cobradas = {x.linha: x.valor for x in fatura.lancamentos}
    return (
        calculo.total_esperado == fatura.total_impresso
        and {i.linha for i in calculo.itens if i.linha} <= set(cobradas)
        and all(i.valor == cobradas[i.linha] for i in calculo.itens if i.linha)
        and {(i.tipo, i.posto): i.valor for i in calculo.itens if i.tipo in REGULADOS}
        == _somas(fatura)
    )


@pytest.mark.parametrize("modalidade", list(Modalidade))
def test_toda_cobranca_regulada_fecha_em_zero(modalidade: Modalidade) -> None:
    comparadas = 0
    for fatura, calculo in recalculadas():
        if fatura.modalidade != modalidade:
            continue
        esperadas = {(i.tipo, i.posto): i.valor for i in calculo.itens if i.tipo in REGULADOS}
        cobradas = _somas(fatura)
        if fatura.competencia in CONSUMO_DIVIDIDO:
            for valores in (esperadas, cobradas):
                for chave in [k for k in valores if k[0] is TipoItem.CONSUMO]:
                    del valores[chave]
        if modalidade is Modalidade.AZUL and fatura.competencia in COBRANCA_DIVERGENTE:
            diferentes = {k[0] for k, v in esperadas.items() if v != cobradas[k]}
            assert diferentes == {TipoItem.DEMANDA}
            continue
        assert esperadas == cobradas, fatura.competencia
        assert calculo.diferenca_soma == 0
        comparadas += len(esperadas)
    print(f"\n{modalidade}: {comparadas} linhas reguladas, diferença de R$ 0,00")
    assert comparadas > 0


def test_contas_azul_inteiras_fecham_em_zero() -> None:
    inteiras = [
        (f, c) for f, c in recalculadas() if not c.parcial and f.modalidade is Modalidade.AZUL
    ]
    for fatura, calculo in inteiras:
        print(f"\nAzul {fatura.competencia}: {calculo.total_esperado} = {fatura.total_impresso}")
        assert all(i.situacao is Situacao.VERIFICADO for i in calculo.itens)
    exatas = [f.competencia for f, c in inteiras if _exata(f, c)]
    assert exatas == ["2020-03", "2020-08", "2021-05", "2023-11"]
    # Nas demais, a diferença cabe na alíquota ou na retenção que a conta imprime arredondada.
    for fatura, calculo in inteiras:
        assert calculo.total_esperado is not None
        margem = sum((i.margem for i in calculo.itens), Decimal(0))
        assert abs(calculo.total_esperado - fatura.total_impresso) <= margem


def test_contas_verde_fecham_com_o_registrador_do_medidor() -> None:
    """Cada linha e o total em R$ 0,00, com o reativo vindo do registrador impresso.

    Não conta como recálculo completo: sem as medições por hora, a linha segue parcial.
    """
    exatas = []
    for fatura, calculo in recalculadas():
        falta = {i.tipo for i in calculo.itens if i.situacao is not Situacao.VERIFICADO}
        if fatura.modalidade is not Modalidade.VERDE or falta != {TipoItem.ENERGIA_REATIVA}:
            continue
        assert calculo.parcial
        assert calculo.total_esperado is not None
        margem = sum((i.margem for i in calculo.itens), Decimal(0))
        diferenca = abs(calculo.total_esperado - fatura.total_impresso)
        print(f"\nVerde {fatura.competencia}: diferença {diferenca}, margem {margem}")
        assert diferenca <= margem
        if _exata(fatura, calculo):
            exatas.append(fatura.competencia)
    assert exatas == ["2023-08", "2023-09"]
