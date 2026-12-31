"""20 controles e 23 casos adulterados, com gabarito feito fora do motor."""

import json
from decimal import Decimal
from typing import Any

import pytest

from auditoria.motor.auditoria import Achado, Categoria, Causa, Certeza, auditar
from auditoria.motor.calculo import calcular
from auditoria.motor.tipos import Fatura
from testes.apoio import DADOS, tabela
from testes.dados.gerar_casos import conta

CASOS = json.loads((DADOS / "casos_auditoria.json").read_text(encoding="utf-8"))


def _achados(conta: dict[str, Any]) -> list[Achado]:
    fatura = Fatura.model_validate(conta)
    return [a for a in auditar(fatura, calcular(fatura, tabela()), tabela()) if a.divergencia]


def test_tamanho_do_conjunto() -> None:
    assert len(CASOS["controles"]) >= 20
    assert len(CASOS["adulterados"]) >= 20


@pytest.mark.parametrize(
    "conta", CASOS["controles"], ids=lambda c: f"{c['competencia']}-{c['modalidade']}"
)
def test_controle_integro_nao_gera_alerta(conta: dict[str, Any]) -> None:
    assert _achados(conta) == []


@pytest.mark.parametrize("caso", CASOS["adulterados"], ids=lambda c: c["nome"])
def test_erro_plantado_e_localizado(caso: dict[str, Any]) -> None:
    obtido = sorted(
        (a.causa.value, sorted(a.linhas)[-1:], a.diferenca) for a in _achados(caso["conta"])
    )
    esperado = sorted(
        (causa, sorted(linhas)[-1:], Decimal(valor)) for causa, linhas, valor in caso["gabarito"]
    )
    assert obtido == esperado


def test_dado_ausente_nao_vira_zero() -> None:
    conta = json.loads(json.dumps(CASOS["controles"][0]))
    fatura = Fatura.model_validate(conta)
    calculo = calcular(fatura, tabela())
    achados = auditar(fatura, calculo, tabela())
    sem_base = [a for a in achados if a.causa is Causa.SEM_VERIFICACAO]
    assert calculo.parcial
    assert [a.categoria for a in sem_base] == [Categoria.DADO_INSUFICIENTE]
    assert sem_base[0].esperado is None
    assert sem_base[0].diferenca is None


def test_perda_sem_aviso_explica_em_vez_de_acusar() -> None:
    conta = json.loads(
        json.dumps(next(c for c in CASOS["controles"] if c["medicao_no_secundario"]))
    )
    assert _achados(conta) == []
    conta["medicao_no_secundario"] = False
    achados = _achados(conta)
    assert {a.causa for a in achados} == {Causa.QUANTIDADE_ERRADA}
    assert all(a.certeza is Certeza.MEDIA and "2,5% maior" in a.explicacao for a in achados)


@pytest.mark.parametrize(("registrador", "alerta"), [("500", False), ("50", True), ("0", True)])
def test_reativo_cobrado_acima_do_registrador_e_apontado(registrador: str, alerta: bool) -> None:
    base = conta("2025-01", "VERDE", 30000, 3000, {"UNICO": 150}, {"UNICO": 200}, reativo=500)
    base["medicoes"].append(
        {"grandeza": "ENERGIA_REATIVA", "posto": "FORA_PONTA", "valor": registrador}
    )
    achados = _achados(base)
    assert bool(achados) is alerta
    if alerta:
        cobrado = next(x["valor"] for x in base["lancamentos"] if x["tipo"] == "ENERGIA_REATIVA")
        assert achados[0].cobrado == Decimal(str(cobrado))
        assert 0 < achados[0].diferenca <= achados[0].cobrado
