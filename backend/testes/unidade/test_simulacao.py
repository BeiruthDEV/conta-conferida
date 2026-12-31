"""Simulação contra força bruta feita pelo gerador independente (não usa o motor)."""

from decimal import Decimal as D
from typing import Any

import pytest

from auditoria.motor.calculo import Contrato
from auditoria.motor.simulacao import DadosInsuficientes, simular
from auditoria.motor.tipos import Fatura, Modalidade, Posto
from testes.apoio import tabela
from testes.dados.gerar_casos import conta

MESES = [f"2024-{m:02d}" for m in (10, 11, 12)] + [f"2025-{m:02d}" for m in range(1, 10)]
PICOS = [112, 130, 101, 140, 155, 98, 120, 133, 160, 171, 125, 118]
FP = [30000 + 700 * i for i in range(12)]
P = [3000 + 90 * i for i in range(12)]
PONTA = [60, 70, 55, 66, 81, 50, 61, 59, 77, 90, 62, 58]


def verde(contrato: int, pico: int = 100, consumo: int = 100) -> list[dict[str, Any]]:
    return [
        conta(
            m,
            "VERDE",
            fp * consumo // 100,
            p * consumo // 100,
            {"UNICO": kw * pico // 100},
            {"UNICO": contrato},
        )
        for m, fp, p, kw in zip(MESES, FP, P, PICOS, strict=True)
    ]


def azul(ponta: int, fora: int) -> list[dict[str, Any]]:
    return [
        conta(
            m, "AZUL", fp, p, {"PONTA": kp, "FORA_PONTA": kf}, {"PONTA": ponta, "FORA_PONTA": fora}
        )
        for m, fp, p, kp, kf in zip(MESES, FP, P, PONTA, PICOS, strict=True)
    ]


def total(contas: list[dict[str, Any]]) -> D:
    return sum((D(c["total_nota"]) for c in contas), D(0))


def faturas(contas: list[dict[str, Any]]) -> list[Fatura]:
    return [Fatura.model_validate(c) for c in contas]


def test_reaplicar_o_contrato_atual_reproduz_a_referencia() -> None:
    contas = verde(200)
    resultado = simular(faturas(contas), tabela())
    assert resultado.referencia.custo_anual == total(contas)
    assert [m.custo for m in resultado.referencia.meses] == [D(c["total_nota"]) for c in contas]


def test_melhor_demanda_e_a_da_forca_bruta() -> None:
    melhor_kw, melhor_custo = min(
        ((kw, total(verde(kw))) for kw in range(30, 201)), key=lambda x: (x[1], x[0])
    )
    resultado = simular(faturas(verde(200)), tabela())
    assert resultado.melhor is not None
    assert resultado.melhor.contrato.demanda == {Posto.UNICO: D(melhor_kw)}
    assert resultado.melhor.custo_anual == melhor_custo
    assert resultado.melhor.diferenca_anual == total(verde(200)) - melhor_custo


def test_cenarios_de_aumento_iguais_ao_calculo_separado() -> None:
    resultado = simular(faturas(verde(200)), tabela())
    assert resultado.melhor is not None
    kw = int(resultado.melhor.contrato.demanda[Posto.UNICO])
    assert len(resultado.cenarios) == 9
    for c in resultado.cenarios:
        pico, consumo = 100 + int(c.aumento_demanda), 100 + int(c.aumento_consumo)
        assert c.custo_atual == total(verde(200, pico, consumo))
        assert c.custo_alternativa == total(verde(kw, pico, consumo))


def test_ponto_em_que_deixa_de_compensar() -> None:
    resultado = simular(faturas(verde(200)), tabela())
    assert resultado.melhor is not None
    limite = resultado.melhor.deixa_de_compensar_em
    assert limite is not None
    abaixo = simular(faturas(verde(200)), tabela(), aumentos=[limite - D("0.1")])
    acima = simular(faturas(verde(200)), tabela(), aumentos=[limite])
    assert abaixo.cenarios[1].diferenca > 0
    assert acima.cenarios[1].diferenca <= 0


def test_se_o_atual_vence_nao_ha_alternativa_melhor() -> None:
    otimo = simular(faturas(verde(200)), tabela()).melhor
    assert otimo is not None
    kw = int(otimo.contrato.demanda[Posto.UNICO])
    assert simular(faturas(verde(kw)), tabela()).melhor is None


def test_azul_a_partir_da_verde_exige_maximas_por_posto() -> None:
    sem = simular(faturas(verde(200)), tabela())
    assert "maior demanda na ponta" in sem.modalidades_nao_simuladas[0]
    assert all(a.contrato.modalidade is Modalidade.VERDE for a in sem.alternativas)
    por_posto = {
        m: {Posto.PONTA: D(a), Posto.FORA_PONTA: D(b)}
        for m, a, b in zip(MESES, PONTA, PICOS, strict=True)
    }
    com = simular(faturas(verde(200)), tabela(), por_posto)
    na_azul = next(a for a in com.alternativas if a.contrato.modalidade is Modalidade.AZUL)
    d = na_azul.contrato.demanda
    assert na_azul.custo_anual == total(azul(int(d[Posto.PONTA]), int(d[Posto.FORA_PONTA])))
    vizinhos = [
        total(azul(int(d[Posto.PONTA]) + i, int(d[Posto.FORA_PONTA]) + j))
        for i in (-2, -1, 0, 1, 2)
        for j in (-2, -1, 0, 1, 2)
    ]
    assert na_azul.custo_anual == min(vizinhos)


def test_azul_para_verde_usa_a_maior_demanda() -> None:
    resultado = simular(faturas(azul(100, 200)), tabela())
    na_verde = next(a for a in resultado.alternativas if a.contrato.modalidade is Modalidade.VERDE)
    assert na_verde.custo_anual == total(verde(int(na_verde.contrato.demanda[Posto.UNICO])))
    assert resultado.referencia.custo_anual == total(azul(100, 200))


def test_contrato_escolhido_respeita_o_minimo() -> None:
    baixo = Contrato(modalidade=Modalidade.VERDE, demanda={Posto.UNICO: D(29)})
    with pytest.raises(DadosInsuficientes, match="30 kW"):
        simular(faturas(verde(200)), tabela(), demanda_escolhida=baixo)


@pytest.mark.parametrize(
    ("corte", "trecho"),
    [(slice(0, 11), "12 meses"), (slice(None), "seguidos")],
)
def test_historico_incompleto_nao_simula(corte: slice, trecho: str) -> None:
    contas = faturas(verde(200))[corte]
    if len(contas) == 12:
        contas[5] = contas[4]
    with pytest.raises(DadosInsuficientes, match=trecho):
        simular(contas, tabela())
