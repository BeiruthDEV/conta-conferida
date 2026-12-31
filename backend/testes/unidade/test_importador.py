from decimal import Decimal as D

import pytest

from auditoria.tarifas.importador import ArquivoInvalido, hash_de, importar
from testes.apoio import OFICIAL

TARIFAS = (OFICIAL / "tarifas_light.csv").read_bytes()
BANDEIRAS = (OFICIAL / "bandeiras.csv").read_bytes()


def linha_da_demanda() -> str:
    return next(
        x
        for x in TARIFAS.decode("utf-8-sig").splitlines()
        if '"2024-03-15"' in x and '"A4"' in x and '"Verde"' in x
        and '"27,02"' in x and "Tarifa de Aplicação" in x
        and x.count('"Não se aplica"') >= 5
    )  # fmt: skip


def test_importacao_repetida_da_o_mesmo_resultado() -> None:
    a, b = (importar(TARIFAS, BANDEIRAS, "LIGHT SESA") for _ in range(2))
    assert a == b
    assert a.hash_tarifas == hash_de(TARIFAS)
    assert a.conflitos == ()
    assert {t.unidade for t in a.tarifas} == {"kW", "MWh"}


def test_valores_oficiais_sem_perda_de_precisao() -> None:
    dados = importar(TARIFAS, BANDEIRAS, "LIGHT SESA")
    achada = next(
        t
        for t in dados.tarifas
        if (t.subgrupo, t.modalidade, t.posto, t.unidade) == ("A4", "Verde", "Ponta", "MWh")
        and t.resolucao == "REH ANEEL 3.310/2024"
    )
    assert (achada.tusd, achada.te) == (D("1080.79"), D("532.33"))


def test_linha_repetida_e_contada_uma_vez() -> None:
    extra = TARIFAS + (linha_da_demanda() + "\r\n").encode()
    dados = importar(extra, BANDEIRAS, "LIGHT SESA")
    assert dados.repetidas == 1
    assert dados.conflitos == ()


def test_sobreposicao_com_valor_diferente_vira_conflito() -> None:
    outra = linha_da_demanda().replace('"27,02"', '"30,00"')
    dados = importar(TARIFAS + (outra + "\r\n").encode(), BANDEIRAS, "LIGHT SESA")
    assert len(dados.conflitos) == 1
    assert "Verde" in dados.conflitos[0].chave


@pytest.mark.parametrize(
    ("de", "para", "trecho"),
    [
        (b"VlrTUSD", b"Tarifa", "colunas"),
        (b'"27,02"', b'"vinte"', "valor inv"),
        (b'"kW"', b'"kVA"', "unidade"),
        (b'"2024-03-15"', b'"15-03-24xx"', "data"),
        (b"LIGHT SESA", b"OUTRA", "Nenhuma tarifa"),
    ],
)
def test_arquivo_alterado_e_recusado(de: bytes, para: bytes, trecho: str) -> None:
    assert de in TARIFAS
    with pytest.raises(ArquivoInvalido, match=trecho):
        importar(TARIFAS.replace(de, para), BANDEIRAS, "LIGHT SESA")
