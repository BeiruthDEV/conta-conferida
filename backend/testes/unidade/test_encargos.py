"""Iluminação pública, retenções e arredondamento por época.

Os valores esperados foram feitos à parte, com frações exatas, e escritos aqui à mão.
"""

import json
from decimal import Decimal as D

import pytest

from auditoria.motor.calculo import (
    Aliquotas,
    Ciclo,
    Contrato,
    Pratica,
    Situacao,
    Uso,
    calcular,
    com_tributos,
    faturar,
    pratica_de,
)
from auditoria.motor.cosip import contribuicao, icms_confirmado
from auditoria.motor.tipos import Fatura, Posto, TipoItem
from testes.apoio import tabela
from testes.dados.gerar_casos import conta


@pytest.mark.parametrize(
    ("ano", "kwh", "b4a", "divisor", "fixo", "teip", "valor"),
    [
        (2025, "12000", "450.00", D("0.78") * D("0.94"), "385.41", "613.75", "893.62"),
        (2021, "3500", "300.00", D("0.75") * D("0.95"), "25.53", "421.05", "71.62"),
        (2025, "100", "450.00", D(1), "0.00", "450.00", "0.00"),
    ],
)
def test_iluminacao_do_rio(
    ano: int, kwh: str, b4a: str, divisor: D, fixo: str, teip: str, valor: str
) -> None:
    c = contribuicao(ano, D(kwh), D(b4a), divisor)
    assert (c.fixo, c.teip, c.valor) == (D(fixo), D(teip), D(valor))


def test_faixa_da_iluminacao_muda_so_depois_do_limite() -> None:
    no_limite, depois = (contribuicao(2025, D(k), D(450), D(1)) for k in ("15000", "15001"))
    assert (no_limite.coeficiente, depois.coeficiente) == (D("0.82804"), D("0.94093"))


def test_meses_com_icms_incerto_nao_sao_afirmados() -> None:
    assert not icms_confirmado("2024-05")
    assert icms_confirmado("2024-10")


@pytest.mark.parametrize(
    ("pratica", "icms_na_base", "total"),
    [
        (Pratica.ATE_2023_10, False, "1559.96"),
        (Pratica.ATE_2023_10, True, "1605.89"),
        (Pratica.DESDE_2023_11, False, "1559.97"),
        (Pratica.DESDE_2023_11, True, "1605.91"),
    ],
)
def test_arredondamento_de_cada_epoca(pratica: Pratica, icms_na_base: bool, total: str) -> None:
    aliquotas = Aliquotas(icms="32", pis="1.02", cofins="4.71", icms_na_base=icms_na_base)
    assert com_tributos(D(1000), aliquotas, pratica).total == D(total)


def test_a_epoca_vem_do_mes_da_conta() -> None:
    assert pratica_de("2023-10") is Pratica.ATE_2023_10
    assert pratica_de("2023-11") is Pratica.DESDE_2023_11


def _com_retencao(*linhas: tuple[str, str]) -> Fatura:
    base = json.loads(
        json.dumps(conta("2025-01", "VERDE", 30000, 3000, {"UNICO": 150}, {"UNICO": 200}))
    )
    for descricao, valor in linhas:
        base["lancamentos"].append(
            {
                "linha": len(base["lancamentos"]) + 1,
                "tipo": "RETENCAO",
                "descricao": descricao,
                "valor": valor,
            }
        )
    return Fatura.model_validate(base)


def test_retencao_separa_energia_e_demanda() -> None:
    conta_ = _com_retencao(
        ("Imposto Retido IRPJ - Energia", "-1"), ("Imposto Retido IRPJ - Demanda", "-1")
    )
    energia, demanda = (
        sum(i.valor for i in conta_.lancamentos if i.tipo is tipo)
        for tipo in (TipoItem.CONSUMO, TipoItem.DEMANDA)
    )
    itens = [i for i in calcular(conta_, tabela()).itens if i.tipo is TipoItem.RETENCAO]
    assert [i.valor for i in itens] == [
        -(energia * D("0.012")).quantize(D("0.01"), "ROUND_HALF_UP"),
        -(demanda * D("0.048")).quantize(D("0.01"), "ROUND_HALF_UP"),
    ]
    assert {i.margem for i in itens} == {D("0.01")}


def test_retencao_sem_separacao_fica_transcrita() -> None:
    itens = calcular(_com_retencao(("Imposto Retido IRPJ - Energia", "-10.00")), tabela()).itens
    retida = next(i for i in itens if i.tipo is TipoItem.RETENCAO)
    assert retida.situacao is Situacao.TRANSCRITO


def test_demanda_antiga_sai_em_trechos_quando_a_bandeira_muda() -> None:
    # Valores impressos em uma conta real de fevereiro de 2020 (3 dias em janeiro, 26 em fevereiro).
    ciclo = Ciclo(
        inicio="2020-01-29",
        fim="2020-02-26",
        subgrupo="A4",
        aliquotas=Aliquotas(icms="30", pis="0.34", cofins="1.56", icms_na_base=True),
        pratica=Pratica.ATE_2023_10,
    )
    postos = (Posto.PONTA, Posto.FORA_PONTA)
    uso = Uso(
        consumo=dict.fromkeys(postos, "0"),
        demanda={Posto.PONTA: "114", Posto.FORA_PONTA: "288"},
        reativa={},
    )
    contrato = Contrato(modalidade="AZUL", demanda={Posto.PONTA: "105", Posto.FORA_PONTA: "285"})
    valores = {
        (i.tipo, i.posto): i.valor
        for i in faturar(uso, contrato, ciclo, tabela())
        if i.tipo is not TipoItem.CONSUMO
    }
    assert valores == {
        (TipoItem.DEMANDA, Posto.PONTA): D("5432.11"),
        (TipoItem.ULTRAPASSAGEM, Posto.PONTA): D("857.67"),
        (TipoItem.DEMANDA, Posto.FORA_PONTA): D("7400.84"),
    }
