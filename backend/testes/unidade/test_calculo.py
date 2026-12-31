import json
from datetime import date
from decimal import Decimal as D
from typing import Any

import pytest
from pydantic import ValidationError

from auditoria.motor.calculo import (
    FALTA_HORARIA,
    Aliquotas,
    Situacao,
    calcular,
    com_tributos,
    excedente_de_demanda,
    fator_perdas,
    motivos_fora_do_escopo,
    reativos_excedentes,
)
from auditoria.motor.numeros import Arredondamento, arredondar, dec, texto
from auditoria.motor.tabela import TarifaIndisponivel
from auditoria.motor.tipos import Fatura, IntervaloHorario, Posto, Subgrupo, TipoItem
from testes.apoio import OFICIAL, tabela
from testes.dados.gerar_casos import conta

UNICO = {"UNICO": 200}


def fatura(**mudancas: Any) -> Fatura:
    base = conta("2025-01", "VERDE", 30000, 3000, {"UNICO": 150}, UNICO)
    return Fatura.model_validate({**json.loads(json.dumps(base)), **mudancas})


@pytest.mark.parametrize("valor", [1.1, True, "NaN", "Infinity", "1" * 41, "", "abc", None])
def test_numero_recusa_float_e_valor_invalido(valor: Any) -> None:
    with pytest.raises(ValueError, match=r"número|Número"):
        dec(valor)


def test_texto_sem_notacao_cientifica() -> None:
    assert texto(D("1E+3")) == "1000"
    assert texto(D("0.00000001")) == "0.00000001"


def test_arredondamento_na_metade_do_centavo() -> None:
    assert arredondar(D("2.675"), Arredondamento.MEIO_ACIMA) == D("2.68")
    assert arredondar(D("2.679"), Arredondamento.TRUNCAR) == D("2.67")


@pytest.mark.parametrize(
    ("medida", "excesso"),
    [("99", "0"), ("104.99", "0"), ("105.00", "0"), ("105.01", "5.01"), ("150", "50")],
)
def test_ultrapassagem_na_fronteira_de_5_por_cento(medida: str, excesso: str) -> None:
    assert excedente_de_demanda(D(medida), D(100)) == D(excesso)


def test_ultrapassagem_por_posto_na_azul_a_duas_vezes_a_tarifa() -> None:
    base = conta(
        "2025-01",
        "AZUL",
        50000,
        5000,
        {"PONTA": 120, "FORA_PONTA": 300},
        {"PONTA": 100, "FORA_PONTA": 300},
    )
    itens = calcular(Fatura.model_validate(base), tabela()).itens
    extras = [i for i in itens if i.tipo is TipoItem.ULTRAPASSAGEM]
    assert [(i.posto, i.quantidade, i.tarifa) for i in extras] == [
        (Posto.PONTA, D(20), D("77.30000"))
    ]
    regular = next(i for i in itens if i.tipo is TipoItem.DEMANDA and i.posto is Posto.PONTA)
    assert regular.quantidade == D(120)


def test_tributos_por_dentro_arredondados_um_a_um() -> None:
    # Demanda de outubro de 2024 em uma conta real: 200 kW a R$ 27,02.
    valor = com_tributos(D("5404.00"), Aliquotas(icms="24", pis="1.05", cofins="4.86"))
    assert (valor.icms, valor.pis + valor.cofins, valor.total) == (
        D("1813.72"),
        D("339.44"),
        D("7557.16"),
    )


def test_perda_de_transformacao_por_tensao() -> None:
    assert fator_perdas(Subgrupo.A4, True) == D("1.025")
    assert fator_perdas(Subgrupo.A2, True) == D("1.01")
    assert fator_perdas(Subgrupo.A4, False) == D(1)


def test_tarifa_proporcional_aos_dias() -> None:
    media = tabela().media(
        "A4", "Verde", "Não se aplica", "kW", date(2025, 6, 1), date(2025, 6, 30)
    )
    assert [t.dias for t in media.trechos] == [22, 8]
    assert arredondar(media.tusd, Arredondamento.MEIO_ACIMA, D("0.00001")) == D("27.29467")


def test_periodo_sem_tarifa_nao_e_estimado() -> None:
    with pytest.raises(TarifaIndisponivel, match="Sem tarifa oficial"):
        tabela().media("A4", "Verde", "Ponta", "MWh", date(2030, 1, 1), date(2030, 1, 31))


def test_sobreposicao_de_tarifas_nao_e_resolvida_por_palpite() -> None:
    t = tabela()
    original = next(x for x in t.tarifas if x.subgrupo == "A4" and x.fim >= date(2025, 1, 1))
    dobrada = t.model_copy(
        update={"tarifas": (*t.tarifas, original.model_copy(update={"tusd": D("99")}))}
    )
    with pytest.raises(TarifaIndisponivel, match="Mais de uma tarifa"):
        dobrada.media(
            original.subgrupo,
            original.modalidade,
            original.posto,
            original.unidade,
            original.inicio,
            original.inicio,
        )


def test_sem_tarifa_o_total_esperado_fica_vazio() -> None:
    vazia = tabela().model_copy(update={"tarifas": ()})
    calculo = calcular(fatura(), vazia)
    assert calculo.total_esperado is None
    assert all(i.situacao is Situacao.NAO_VERIFICAVEL and i.valor is None for i in calculo.itens)


def test_soma_diferente_do_total_por_um_centavo() -> None:
    normal = fatura()
    outra = fatura(total_impresso=str(normal.total_impresso + D("0.01")))
    assert calcular(normal, tabela()).diferenca_soma == 0
    assert calcular(outra, tabela()).diferenca_soma == D("-0.01")


def test_total_impresso_nao_influencia_o_esperado() -> None:
    a = calcular(fatura(), tabela())
    b = calcular(fatura(total_impresso="1.00"), tabela())
    assert a.total_esperado == b.total_esperado


def _hora(ativa: str, reativa: str, capacitiva: bool = False, fim: int = 12) -> IntervaloHorario:
    return IntervaloHorario(
        fim=f"2025-01-10T{fim:02d}:00",
        posto=Posto.FORA_PONTA,
        janela_capacitiva=capacitiva,
        ativa_kwh=ativa,
        reativa_kvarh=reativa,
        demanda_kw=ativa,
    )


def test_reativo_na_fronteira_de_092() -> None:
    # fp = 0,92 exato: 92 kWh ativos e 100 aparentes (reativo = √(100² − 92²)).
    reativo = (D(100) ** 2 - D(92) ** 2).sqrt()
    igual, _ = reativos_excedentes((_hora("92", str(reativo)[:20]),), {})
    acima, _ = reativos_excedentes((_hora("92", "39.3"),), {})
    assert sum(igual.values()) < D("0.0000001")
    assert acima[Posto.FORA_PONTA] > 0


def test_reativo_conta_so_o_tipo_da_janela() -> None:
    horas = (
        _hora("60", "80"),  # indutivo fora da janela: 0,92 × 100 − 60 = 32
        _hora("60", "-80"),  # capacitivo fora da janela: não conta
        _hora("60", "80", capacitiva=True, fim=3),  # indutivo na janela: não conta
        _hora("60", "-80", capacitiva=True, fim=3),  # capacitivo na janela: 32
    )
    energia, demanda = reativos_excedentes(horas, {Posto.FORA_PONTA: D(90)})
    assert energia == {Posto.FORA_PONTA: D("64.00")}
    # 60 × 0,92 ÷ 0,60 = 92 kW, menos 90 kW faturáveis.
    assert arredondar(demanda[Posto.FORA_PONTA], Arredondamento.MEIO_ACIMA) == D("2.00")


def test_reativo_sem_consumo_ativo_ainda_conta() -> None:
    energia, _ = reativos_excedentes((_hora("0", "50"),), {})
    assert energia == {Posto.FORA_PONTA: D("46.00")}


def test_reativo_sem_serie_horaria_fica_parcial() -> None:
    base = conta("2025-01", "VERDE", 30000, 3000, {"UNICO": 150}, UNICO, reativo=500)
    calculo = calcular(Fatura.model_validate(base), tabela())
    item = next(i for i in calculo.itens if i.tipo is TipoItem.ENERGIA_REATIVA)
    assert item.situacao is Situacao.PARCIAL
    assert item.motivo == FALTA_HORARIA
    assert calculo.parcial


def test_reativo_com_serie_horaria_fica_verificado() -> None:
    base = conta("2025-01", "VERDE", 30000, 3000, {"UNICO": 150}, UNICO, reativo=32)
    calculo = calcular(Fatura.model_validate(base), tabela(), (_hora("60", "80"),))
    item = next(i for i in calculo.itens if i.tipo is TipoItem.ENERGIA_REATIVA)
    assert item.situacao is Situacao.VERIFICADO
    assert item.quantidade == D(32)
    assert not calculo.parcial


def test_periodo_de_testes_nao_aplica_regra_geral() -> None:
    calculo = calcular(fatura(periodo_de_testes=True), tabela())
    demanda = next(i for i in calculo.itens if i.tipo is TipoItem.DEMANDA)
    assert demanda.situacao is Situacao.NAO_VERIFICAVEL
    assert calculo.total_esperado is None


@pytest.mark.parametrize(
    ("mudanca", "trecho"),
    [
        ({"distribuidora": "ENEL RJ"}, "Light"),
        ({"mercado_livre": True}, "mercado livre"),
        ({"compensacao": True}, "solar"),
        ({"subgrupo": "A2"}, "Azul"),
    ],
)
def test_fora_do_escopo_antes_de_calcular(mudanca: dict[str, Any], trecho: str) -> None:
    assert trecho in motivos_fora_do_escopo(fatura(**mudanca))[0]


@pytest.mark.parametrize(
    "mudanca",
    [
        {"subgrupo": "B3"},
        {"leitura_atual": "2024-12-31"},
        {"demanda_contratada": {"PONTA": "100"}},
        {"campo_extra": 1},
        {"total_impresso": 10.5},
        {"competencia": "2025-13"},
    ],
)
def test_fatura_invalida_e_recusada(mudanca: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        fatura(**mudanca)


def test_recorte_oficial_dos_testes_existe() -> None:
    assert (OFICIAL / "tarifas_light.csv").stat().st_size > 1000
