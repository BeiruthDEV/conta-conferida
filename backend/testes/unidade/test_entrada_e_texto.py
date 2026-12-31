from decimal import Decimal as D

import pytest

from auditoria.analises.medicoes import COLUNAS, ler_medicoes
from auditoria.analises.meses import janela_anual, meses_ausentes
from auditoria.nucleo.erros import ErroDeUso
from auditoria.relatorio import texto

CABECALHO = ";".join(COLUNAS)
HORA = "2025-01-01T01:00;fora_ponta;nao;10,5;3.2;12"


def test_medicoes_aceitam_virgula_ponto_e_a_hora_24() -> None:
    lidas = ler_medicoes(
        f"\ufeff{CABECALHO}\n{HORA}\n\n2025-01-01T24:00;ponta;sim;1;2;3\n".encode()
    )
    assert [(h.ativa_kwh, h.reativa_kvarh) for h in lidas] == [(D("10.5"), D("3.2")), (D(1), D(2))]


@pytest.mark.parametrize(
    ("conteudo", "motivo"),
    [
        ("", "primeira linha"),
        (CABECALHO, "nenhuma medição"),
        (f"{CABECALHO}\n{HORA}\n{HORA}", "duas vezes"),
        (f"{CABECALHO}\n2025-02-30T01:00;ponta;nao;1;1;1", "Linha 2"),
        (f"{CABECALHO}\n2025-01-01T25:00;ponta;nao;1;1;1", "Linha 2"),
        (f"{CABECALHO}\n2025-01-01T01:00;manha;nao;1;1;1", "Linha 2"),
        (f"{CABECALHO}\n2025-01-01T01:00;ponta;nao;NaN;1;1", "Linha 2"),
        (f"{CABECALHO}\n2025-01-01T01:00;ponta;nao;1", "Linha 2"),
    ],
)
def test_medicoes_com_defeito_dizem_onde(conteudo: str, motivo: str) -> None:
    with pytest.raises(ErroDeUso, match=motivo):
        ler_medicoes(conteudo.encode())


def test_medicoes_fora_de_utf8() -> None:
    with pytest.raises(ErroDeUso, match="UTF-8"):
        ler_medicoes("posição".encode("latin-1"))


def test_meses_que_faltam_na_virada_do_ano() -> None:
    assert meses_ausentes(["2025-02", "2024-11"]) == ("2024-12", "2025-01")
    assert meses_ausentes(["2025-02"]) == meses_ausentes([]) == ()


def test_a_janela_e_a_mais_recente_e_nao_pula_mes() -> None:
    treze = [f"2024-{m:02d}" for m in range(1, 13)] + ["2025-01"]
    assert min(janela_anual(treze)) == "2024-02"
    assert janela_anual([m for m in treze if m != "2024-06"]) == frozenset()


def test_formato_brasileiro_sem_perder_casas() -> None:
    assert texto.reais(D("-1234567.8")) == "-R$ 1.234.567,80"
    assert texto.com_sinal(D("0.01")) == "+R$ 0,01"
    assert texto.numero(D("0.49187000")) == "0,49187000"
    assert (texto.mes("2025-03"), texto.data("2025-06-23")) == ("mar/2025", "23/06/2025")
    assert (texto.plural(1, "conta", "contas"), texto.plural(2, "conta", "contas")) == (
        "1 conta",
        "2 contas",
    )


def test_data_do_relatorio_e_a_do_rio() -> None:
    assert texto.data("2026-12-31T01:55:00+00:00") == "30/12/2026"
    assert texto.data("2026-12-31T03:00:00+00:00") == "31/12/2026"
    assert texto.data("2026-12-28") == "28/12/2026"
