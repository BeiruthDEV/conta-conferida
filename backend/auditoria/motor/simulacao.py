"""Simulação de contrato sobre 12 ciclos reais, com o mesmo motor da conferência.

Um único contrato vale para os 12 meses. Só entram as linhas reguladas: iluminação pública,
multa, juros e créditos não mudam com o contrato e ficam fora da comparação.
"""

from collections.abc import Sequence
from decimal import Decimal
from itertools import pairwise

from auditoria.motor.calculo import (
    CEM,
    DEMANDA_MINIMA,
    TOLERANCIA_DEMANDA,
    Ciclo,
    Contrato,
    Uso,
    aliquotas_declaradas,
    faturar,
    motivos_fora_do_escopo,
    pratica_de,
    uso_da_fatura,
)
from auditoria.motor.numeros import CENTAVO, UM, ZERO, Arredondamento, Numero, arredondar
from auditoria.motor.tabela import TabelaTarifaria
from auditoria.motor.tipos import (
    SO_AZUL,
    Fatura,
    Modalidade,
    Modelo,
    Posto,
    Subgrupo,
    TipoItem,
)

INTEIRO = Decimal(1)
MESES = 12
FALTA_DEMANDA_POR_POSTO = (
    "Para simular a modalidade Azul, precisamos da maior demanda na ponta e fora de ponta "
    "de cada mês. A conta Verde traz só a maior do mês."
)


class DadosInsuficientes(Exception):
    """A base não permite a comparação anual. A mensagem diz o que falta."""


class Mes(Modelo):
    competencia: str
    ciclo: Ciclo
    uso: Uso
    # Máximas por posto, quando informadas. Necessárias para simular a Azul.
    demanda_por_posto: dict[Posto, Numero] | None = None


class CustoMensal(Modelo):
    competencia: str
    custo: Numero
    ultrapassagem: Numero


class Alternativa(Modelo):
    contrato: Contrato
    meses: tuple[CustoMensal, ...]
    custo_anual: Numero
    # Atual menos alternativa: positivo indica custo estimado menor que o atual.
    diferenca_anual: Numero
    diferenca_percentual: Numero | None
    meses_com_ultrapassagem: tuple[str, ...]
    pior_mes: str
    # Aumento do pico de demanda (em %) a partir do qual deixa de compensar.
    deixa_de_compensar_em: Numero | None


class Cenario(Modelo):
    aumento_consumo: Numero
    aumento_demanda: Numero
    custo_atual: Numero
    custo_alternativa: Numero
    diferenca: Numero


class Simulacao(Modelo):
    referencia: Alternativa
    alternativas: tuple[Alternativa, ...]
    melhor: Alternativa | None
    # A que aparece nos cenários de aumento: a escolhida pela pessoa ou, sem escolha, a melhor.
    comparada: Alternativa | None
    cenarios: tuple[Cenario, ...]
    modalidades_nao_simuladas: tuple[str, ...]
    premissas: tuple[str, ...]


PREMISSAS = (
    "Estimativa baseada nos 12 meses enviados. O uso futuro pode ser diferente.",
    "O mesmo contrato vale para os 12 meses, com as tarifas e bandeiras que vigoraram.",
    "Os impostos são os declarados em cada conta.",
    "Reativo excedente mantido como na conta, porque depende das medições por hora.",
    "Iluminação pública, multa, juros e créditos ficam fora, pois não mudam com o contrato.",
    "Cobranças em conferência não entram como economia.",
    "Reduzir a demanda exige pedido com 90 dias (A4 e AS) ou 180 dias (demais), "
    "no máximo uma vez a cada 12 meses (REN 1.000/2021, art. 155).",
    "A troca de modalidade depende de 12 ciclos sem alteração ou de pedido em até 3 ciclos "
    "após a revisão tarifária (REN 1.000/2021, art. 221).",
)


def meses_consecutivos(competencias: Sequence[str]) -> bool:
    numeros = sorted(int(c[:4]) * 12 + int(c[5:]) for c in competencias)
    return all(b - a == 1 for a, b in pairwise(numeros))


def mes_da_fatura(fatura: Fatura, por_posto: dict[Posto, Decimal] | None = None) -> Mes:
    return Mes(
        competencia=fatura.competencia,
        ciclo=Ciclo(
            inicio=fatura.inicio,
            fim=fatura.leitura_atual,
            subgrupo=fatura.subgrupo,
            aliquotas=aliquotas_declaradas(fatura),
            pratica=pratica_de(fatura.competencia),
        ),
        uso=uso_da_fatura(fatura),
        demanda_por_posto=por_posto
        or (dict(uso_da_fatura(fatura).demanda) if fatura.modalidade is Modalidade.AZUL else None),
    )


def _uso_para(mes: Mes, modalidade: Modalidade, consumo: Decimal, pico: Decimal) -> Uso:
    if modalidade is Modalidade.AZUL:
        if mes.demanda_por_posto is None:
            raise DadosInsuficientes(FALTA_DEMANDA_POR_POSTO)
        demanda = dict(mes.demanda_por_posto)
    elif Posto.UNICO in mes.uso.demanda:
        demanda = {Posto.UNICO: mes.uso.demanda[Posto.UNICO]}
    else:
        demanda = {Posto.UNICO: max(mes.uso.demanda.values())}

    def ajustar(valor: Decimal, aumento: Decimal) -> Decimal:
        return arredondar(valor * (UM + aumento / CEM), Arredondamento.TRUNCAR, INTEIRO)

    return mes.uso.model_copy(
        update={
            "consumo": {p: ajustar(v, consumo) for p, v in mes.uso.consumo.items()},
            "demanda": {p: ajustar(v, pico) for p, v in demanda.items()},
            # A demanda reativa depende da demanda faturável; sem série horária, fica fora.
            "demanda_reativa": {},
        }
    )


class Simulador:
    def __init__(self, meses: Sequence[Mes], tabela: TabelaTarifaria) -> None:
        self.meses = sorted(meses, key=lambda m: m.competencia)
        self.tabela = tabela
        self._memo: dict[tuple[object, ...], tuple[CustoMensal, ...]] = {}

    def custos(
        self, contrato: Contrato, consumo: Decimal = ZERO, pico: Decimal = ZERO
    ) -> tuple[CustoMensal, ...]:
        chave = (contrato.modalidade, tuple(sorted(contrato.demanda.items())), consumo, pico)
        if chave not in self._memo:
            self._memo[chave] = tuple(self._mes(m, contrato, consumo, pico) for m in self.meses)
        return self._memo[chave]

    def _mes(self, mes: Mes, contrato: Contrato, consumo: Decimal, pico: Decimal) -> CustoMensal:
        uso = _uso_para(mes, contrato.modalidade, consumo, pico)
        itens = faturar(uso, contrato, mes.ciclo, self.tabela)
        return CustoMensal(
            competencia=mes.competencia,
            custo=sum((i.valor for i in itens if i.valor is not None), ZERO),
            ultrapassagem=sum(
                (i.valor for i in itens if i.tipo is TipoItem.ULTRAPASSAGEM and i.valor), ZERO
            ),
        )

    def anual(self, contrato: Contrato, consumo: Decimal = ZERO, pico: Decimal = ZERO) -> Decimal:
        return sum((m.custo for m in self.custos(contrato, consumo, pico)), ZERO)

    def candidatas(
        self, posto: Posto, modalidade: Modalidade, atual: Decimal | None
    ) -> set[Decimal]:
        """Pontos em que o custo muda de inclinação. O mínimo anual está em um deles."""
        opcoes = {DEMANDA_MINIMA} if atual is None else {DEMANDA_MINIMA, atual}
        for mes in self.meses:
            medida = _uso_para(mes, modalidade, ZERO, ZERO).demanda[posto]
            for ponto in (medida, medida / TOLERANCIA_DEMANDA):
                teto = ponto.to_integral_value(rounding="ROUND_CEILING")
                opcoes.add(max(DEMANDA_MINIMA, teto))
        return opcoes

    def melhor_de(self, modalidade: Modalidade, atual: Contrato) -> Contrato:
        """Como cada posto tem demanda própria, dá para otimizar um de cada vez."""
        postos = (
            (Posto.UNICO,) if modalidade is Modalidade.VERDE else (Posto.PONTA, Posto.FORA_PONTA)
        )
        opcoes = {p: sorted(self.candidatas(p, modalidade, atual.demanda.get(p))) for p in postos}
        escolha = {p: valores[-1] for p, valores in opcoes.items()}
        for posto in postos:
            escolha[posto] = min(
                opcoes[posto],
                key=lambda kw, posto=posto: (  # type: ignore[misc]
                    self.anual(Contrato(modalidade=modalidade, demanda={**escolha, posto: kw})),
                    kw,
                ),
            )
        return Contrato(modalidade=modalidade, demanda=escolha)

    def limite(self, contrato: Contrato, atual: Contrato) -> Decimal | None:
        """Primeiro aumento de pico, de 0,1% em 0,1% até 100%, em que deixa de compensar."""

        def perde(pico: Decimal) -> bool:
            return self.anual(contrato, pico=pico) >= self.anual(atual, pico=pico)

        inteiro = next((n for n in range(101) if perde(Decimal(n))), None)
        if inteiro is None or inteiro == 0:
            return None if inteiro is None else ZERO
        decimos = (Decimal(inteiro - 1) + Decimal(d) / 10 for d in range(1, 11))
        return next(p for p in decimos if perde(p))

    def alternativa(self, contrato: Contrato, atual: Contrato) -> Alternativa:
        meses = self.custos(contrato)
        total, referencia = self.anual(contrato), self.anual(atual)
        diferenca = referencia - total
        return Alternativa(
            contrato=contrato,
            meses=meses,
            custo_anual=total,
            diferenca_anual=diferenca,
            diferenca_percentual=(
                arredondar(diferenca / referencia * CEM, Arredondamento.MEIO_ACIMA, CENTAVO)
                if referencia
                else None
            ),
            meses_com_ultrapassagem=tuple(m.competencia for m in meses if m.ultrapassagem),
            pior_mes=max(meses, key=lambda m: m.custo).competencia,
            deixa_de_compensar_em=self.limite(contrato, atual) if diferenca > 0 else None,
        )


AUMENTOS = (Decimal(5), Decimal(10), Decimal(20))


def validar(faturas: Sequence[Fatura]) -> None:
    if len(faturas) != MESES:
        raise DadosInsuficientes(
            f"Para comparar contratos, faltam contas: já temos {len(faturas)} de 12 meses conferidos."
        )
    if len({f.competencia for f in faturas}) != MESES or not meses_consecutivos(
        [f.competencia for f in faturas]
    ):
        raise DadosInsuficientes("Os 12 meses precisam ser seguidos, sem falta nem repetição.")
    if len({f.unidade for f in faturas}) != 1:
        raise DadosInsuficientes("As contas são de unidades diferentes.")
    if len({(f.subgrupo, f.modalidade) for f in faturas}) != 1:
        raise DadosInsuficientes("O enquadramento mudou no período. Confira o contrato.")
    if any(f.periodo_de_testes or f.rural_ou_sazonal for f in faturas):
        raise DadosInsuficientes(
            "Há meses em período de testes ou de unidade rural ou sazonal, com regra própria."
        )
    if any(motivos_fora_do_escopo(f) for f in faturas):
        raise DadosInsuficientes("Há contas fora do que esta versão confere.")


def simular(
    faturas: Sequence[Fatura],
    tabela: TabelaTarifaria,
    demandas_por_posto: dict[str, dict[Posto, Decimal]] | None = None,
    demanda_escolhida: Contrato | None = None,
    aumentos: Sequence[Decimal] = AUMENTOS,
) -> Simulacao:
    validar(faturas)
    ordenadas = sorted(faturas, key=lambda f: f.competencia)
    por_posto = demandas_por_posto or {}
    simulador = Simulador(
        [mes_da_fatura(f, por_posto.get(f.competencia)) for f in ordenadas], tabela
    )
    ultima = ordenadas[-1]
    atual = Contrato(modalidade=ultima.modalidade, demanda=ultima.demanda_contratada)
    referencia = simulador.alternativa(atual, atual)

    contratos: list[Contrato] = []
    recusadas: list[str] = []
    for modalidade in Modalidade:
        motivo = _impedimento(modalidade, ultima.subgrupo, simulador.meses)
        if motivo:
            recusadas.append(motivo)
        else:
            contratos.append(simulador.melhor_de(modalidade, atual))
    if demanda_escolhida is not None:
        motivo = _impedimento(demanda_escolhida.modalidade, ultima.subgrupo, simulador.meses)
        if motivo:
            raise DadosInsuficientes(motivo)
        if max(demanda_escolhida.demanda.values()) < DEMANDA_MINIMA:
            raise DadosInsuficientes("A demanda contratada mínima é de 30 kW (art. 148).")
        contratos.append(demanda_escolhida)
    unicos = {(c.modalidade, tuple(sorted(c.demanda.items()))): c for c in contratos if c != atual}
    alternativas = tuple(
        sorted(
            (simulador.alternativa(c, atual) for c in unicos.values()),
            key=lambda a: a.custo_anual,
        )
    )
    melhor = next((a for a in alternativas if a.diferenca_anual > 0), None)
    escolhida = next((a for a in alternativas if a.contrato == demanda_escolhida), None)
    comparada = escolhida or melhor or next(iter(alternativas), None)
    cenarios: list[Cenario] = []
    if comparada:
        for percentual in aumentos:
            for consumo, pico in ((percentual, ZERO), (ZERO, percentual), (percentual, percentual)):
                antes = simulador.anual(atual, consumo, pico)
                depois = simulador.anual(comparada.contrato, consumo, pico)
                cenarios.append(
                    Cenario(
                        aumento_consumo=consumo,
                        aumento_demanda=pico,
                        custo_atual=antes,
                        custo_alternativa=depois,
                        diferenca=antes - depois,
                    )
                )
    return Simulacao(
        referencia=referencia,
        alternativas=alternativas,
        melhor=melhor,
        comparada=comparada,
        cenarios=tuple(cenarios),
        modalidades_nao_simuladas=tuple(recusadas),
        premissas=PREMISSAS,
    )


def _impedimento(modalidade: Modalidade, subgrupo: Subgrupo, meses: Sequence[Mes]) -> str | None:
    if modalidade is Modalidade.VERDE and subgrupo in SO_AZUL:
        return "A modalidade Verde não é permitida para conexão em 69 kV ou mais (art. 220)."
    if modalidade is Modalidade.AZUL and any(m.demanda_por_posto is None for m in meses):
        return FALTA_DEMANDA_POR_POSTO
    return None
