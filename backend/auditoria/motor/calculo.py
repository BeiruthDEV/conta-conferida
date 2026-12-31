"""Cálculo puro da fatura. O mesmo código atende à conferência e às simulações.

Arredondamento da Light, observado em contas reais e registrado em docs/regras.md:
o valor sem tributos é cortado em centavos; ICMS, PIS e Cofins são calculados sobre o
valor bruto exato e arredondados um a um; o valor da linha é a soma dos quatro.
Até outubro de 2023 a Light cortava os tributos e arredondava a quantidade: ver `Pratica`.
Nada aqui usa o total impresso.
"""

from datetime import date, timedelta
from decimal import Decimal
from enum import StrEnum

from pydantic import Field

from auditoria.motor import cosip
from auditoria.motor.numeros import CENTAVO, UM, ZERO, Arredondamento, Numero, arredondar
from auditoria.motor.tabela import TabelaTarifaria, TarifaIndisponivel, TarifaMedia
from auditoria.motor.tipos import (
    REGULADOS,
    SO_AZUL,
    Composicao,
    Fatura,
    Grandeza,
    IntervaloHorario,
    Lancamento,
    Modalidade,
    Modelo,
    Posto,
    Subgrupo,
    TipoItem,
)

VERSAO_REGRAS = "2026.12.5"
DISTRIBUIDORA_V1 = "LIGHT"

CEM = Decimal(100)
MIL = Decimal(1000)
FP_REFERENCIA = Decimal("0.92")
TOLERANCIA_DEMANDA = Decimal("1.05")
DEMANDA_MINIMA = Decimal(30)
PERDA_ALTA = Decimal("1.01")
PERDA_MEDIA = Decimal("1.025")
INTEIRO = Decimal(1)
CASAS_TARIFA = Decimal("0.00001")
CASAS_PRECO = Decimal("0.00000001")

FALTA_HORARIA = "Precisamos das medições por hora para verificar esta cobrança"

_POSTO_ANEEL = {Posto.PONTA: "Ponta", Posto.FORA_PONTA: "Fora ponta", Posto.UNICO: "Não se aplica"}
_MODALIDADE_ANEEL = {Modalidade.VERDE: "Verde", Modalidade.AZUL: "Azul"}


class Pratica(StrEnum):
    """Arredondamento usado pela Light em cada época, observado em contas reais."""

    # Quantidade com perdas arredondada; valor bruto, ICMS, PIS e Cofins cortados em centavos.
    ATE_2023_10 = "ATE_2023_10"
    # Quantidade com perdas cortada; ICMS, PIS e Cofins arredondados.
    DESDE_2023_11 = "DESDE_2023_11"


def pratica_de(competencia: str) -> Pratica:
    return Pratica.ATE_2023_10 if competencia <= "2023-10" else Pratica.DESDE_2023_11


class Situacao(StrEnum):
    VERIFICADO = "VERIFICADO"
    # Tarifa e tributos conferidos, mas a quantidade veio da própria conta.
    PARCIAL = "PARCIAL"
    TRANSCRITO = "TRANSCRITO"
    NAO_VERIFICAVEL = "NAO_VERIFICAVEL"


class Aliquotas(Modelo):
    """Percentuais declarados na conta."""

    icms: Numero
    pis: Numero
    cofins: Numero
    # Contas antigas cobravam PIS e Cofins também sobre o ICMS (antes do Tema 69 do STF).
    icms_na_base: bool = False

    @property
    def divisor(self) -> Decimal:
        icms, federais = self.icms / CEM, (self.pis + self.cofins) / CEM
        return UM - icms - federais if self.icms_na_base else (UM - icms) * (UM - federais)


class ValorComTributos(Modelo):
    liquido: Numero
    icms: Numero
    pis: Numero
    cofins: Numero

    @property
    def total(self) -> Decimal:
        return self.liquido + self.icms + self.pis + self.cofins


class Contrato(Modelo):
    modalidade: Modalidade
    demanda: dict[Posto, Numero]


class Uso(Modelo):
    """Medições do ciclo já com a compensação de perdas do art. 305."""

    consumo: dict[Posto, Numero]
    demanda: dict[Posto, Numero]
    reativa: dict[Posto, Numero]
    demanda_reativa: dict[Posto, Numero] = Field(default_factory=dict)
    reativa_por_hora: bool = False


class Ciclo(Modelo):
    inicio: date
    fim: date
    subgrupo: Subgrupo
    aliquotas: Aliquotas
    pratica: Pratica = Pratica.DESDE_2023_11


class ItemEsperado(Modelo):
    tipo: TipoItem
    posto: Posto
    situacao: Situacao
    valor: Numero | None
    quantidade: Numero | None = None
    unidade: str | None = None
    tarifa: Numero | None = None
    preco: Numero | None = None
    liquido: Numero | None = None
    icms: Numero | None = None
    pis: Numero | None = None
    cofins: Numero | None = None
    linha: int | None = None
    resolucoes: tuple[str, ...] = ()
    memoria: tuple[str, ...] = ()
    fontes: tuple[str, ...] = ()
    motivo: str | None = None
    # Imprecisão conhecida do próprio esperado, quando a conta imprime a alíquota arredondada.
    margem: Numero = ZERO


class Calculo(Modelo):
    versao_regras: str
    versao_tarifas: str
    total_impresso: Numero
    soma_lancamentos: Numero
    diferenca_soma: Numero
    total_esperado: Numero | None
    verificado: Numero
    nao_verificado: Numero
    parcial: bool
    itens: tuple[ItemEsperado, ...]


def fator_perdas(subgrupo: Subgrupo, no_secundario: bool) -> Decimal:
    if not no_secundario:
        return UM
    return PERDA_ALTA if subgrupo in SO_AZUL else PERDA_MEDIA


def com_tributos(
    liquido: Decimal, aliquotas: Aliquotas, pratica: Pratica = Pratica.DESDE_2023_11
) -> ValorComTributos:
    antiga = pratica is Pratica.ATE_2023_10
    modo = Arredondamento.TRUNCAR if antiga else Arredondamento.MEIO_ACIMA
    bruto = liquido / aliquotas.divisor
    if antiga:
        bruto = arredondar(bruto, modo)
    icms = aliquotas.icms / CEM
    base = bruto if aliquotas.icms_na_base else bruto * (UM - icms)
    return ValorComTributos(
        liquido=liquido,
        icms=arredondar(bruto * icms, modo),
        pis=arredondar(base * aliquotas.pis / CEM, modo),
        cofins=arredondar(base * aliquotas.cofins / CEM, modo),
    )


def excedente_de_demanda(medida: Decimal, contratada: Decimal) -> Decimal:
    """Art. 301: até 5% acima não há adicional; acima disso, a base é todo o excesso."""
    return medida - contratada if medida > contratada * TOLERANCIA_DEMANDA else ZERO


def reativos_excedentes(
    intervalos: tuple[IntervaloHorario, ...], demanda_faturavel: dict[Posto, Decimal]
) -> tuple[dict[Posto, Decimal], dict[Posto, Decimal]]:
    """Art. 304: energia (kWh) e demanda (kW) reativas excedentes, hora a hora.

    Na janela capacitiva só conta o fator de potência capacitivo; fora dela, só o indutivo.
    EEAM × (fR/fT − 1) equivale a fR × aparente − ativa, que também vale sem consumo ativo.
    """
    energia: dict[Posto, Decimal] = {}
    demanda: dict[Posto, Decimal] = {}
    for hora in intervalos:
        if hora.reativa_kvarh == 0 or (hora.reativa_kvarh < 0) != hora.janela_capacitiva:
            continue
        aparente = (hora.ativa_kwh**2 + hora.reativa_kvarh**2).sqrt()
        excedente = FP_REFERENCIA * aparente - hora.ativa_kwh
        if excedente <= 0:
            continue
        energia[hora.posto] = energia.get(hora.posto, ZERO) + excedente
        if hora.ativa_kwh:
            ajustada = hora.demanda_kw * FP_REFERENCIA * aparente / hora.ativa_kwh
            demanda[hora.posto] = max(demanda.get(hora.posto, ZERO), ajustada)
    excesso = {
        posto: max(ZERO, valor - demanda_faturavel.get(posto, ZERO))
        for posto, valor in demanda.items()
    }
    return energia, excesso


def _numero(valor: Decimal, casas: int = 0) -> str:
    """Número exato em português, com no mínimo `casas` decimais. Só para a memória de cálculo."""
    exato = -int(valor.normalize().as_tuple().exponent)
    return f"{valor:,.{max(casas, exato, 0)}f}".translate(str.maketrans(",.", ".,"))


def _reais(valor: Decimal) -> str:
    return ("-" if valor < 0 else "") + f"R$ {_numero(abs(valor), 2)}"


def _trechos(media: TarifaMedia, por: Decimal) -> list[str]:
    return [
        f"{t.resolucao}, {t.dias} dia(s) desde {t.inicio:%d/%m/%Y}: "
        f"TUSD {_numero(t.tusd / por)} e TE {_numero(t.te / por)}"
        for t in media.trechos
    ]


def _linha(
    tipo: TipoItem,
    posto: Posto,
    quantidade: Decimal,
    unidade: str,
    media: TarifaMedia,
    unitario: Decimal,
    por: Decimal,
    ciclo: Ciclo,
    fontes: tuple[str, ...],
    passos: tuple[str, ...] = (),
    situacao: Situacao = Situacao.VERIFICADO,
    motivo: str | None = None,
    dias: tuple[int, ...] = (1,),
) -> ItemEsperado:
    """`dias`: trechos do ciclo calculados e cortados em separado, um para cada bandeira."""
    aliquotas = ciclo.aliquotas
    partes = [
        com_tributos(
            arredondar(quantidade * unitario * n / sum(dias), Arredondamento.TRUNCAR),
            aliquotas,
            ciclo.pratica,
        )
        for n in dias
    ]
    valor = ValorComTributos(
        liquido=sum((p.liquido for p in partes), ZERO),
        icms=sum((p.icms for p in partes), ZERO),
        pis=sum((p.pis for p in partes), ZERO),
        cofins=sum((p.cofins for p in partes), ZERO),
    )
    liquido = valor.liquido
    if len(dias) > 1:
        passos += (f"Calculado em trechos de {' e '.join(map(str, dias))} dias, um por bandeira",)
    tarifa = arredondar(unitario, Arredondamento.MEIO_ACIMA, CASAS_TARIFA)
    memoria = (
        *passos,
        *_trechos(media, por),
        f"{_numero(quantidade)} {unidade} × {_reais(tarifa)} = {_reais(liquido)} sem tributos",
        f"ICMS {_numero(aliquotas.icms)}% = {_reais(valor.icms)}; "
        f"PIS {_numero(aliquotas.pis)}% = {_reais(valor.pis)}; "
        f"Cofins {_numero(aliquotas.cofins)}% = {_reais(valor.cofins)}",
        f"Total da linha: {_reais(valor.total)}",
    )
    return ItemEsperado(
        tipo=tipo,
        posto=posto,
        situacao=situacao,
        valor=valor.total,
        quantidade=quantidade,
        unidade=unidade,
        tarifa=tarifa,
        preco=arredondar(tarifa / aliquotas.divisor, Arredondamento.MEIO_ACIMA, CASAS_PRECO),
        liquido=liquido,
        icms=valor.icms,
        pis=valor.pis,
        cofins=valor.cofins,
        resolucoes=tuple(dict.fromkeys(t.resolucao for t in media.trechos)),
        memoria=memoria,
        fontes=fontes,
        motivo=motivo,
    )


def demanda_faturavel(medida: Decimal, contratada: Decimal) -> Decimal:
    """Art. 294, II: o maior valor entre a demanda medida e a contratada."""
    return max(medida, contratada)


def faturar(
    uso: Uso, contrato: Contrato, ciclo: Ciclo, tabela: TabelaTarifaria
) -> tuple[ItemEsperado, ...]:
    """Linhas reguladas do ciclo para um contrato. Usada na conferência e nas simulações."""
    modalidade = _MODALIDADE_ANEEL[contrato.modalidade]
    subgrupo = ciclo.subgrupo.value
    itens: list[ItemEsperado] = []

    def media(grupo: str, modo: str, posto: str, unidade: str) -> TarifaMedia:
        return tabela.media(grupo, modo, posto, unidade, ciclo.inicio, ciclo.fim)

    bandeira = tabela.bandeira(ciclo.inicio, ciclo.fim)
    # Prática antiga: quando a bandeira mudava no meio do ciclo, a demanda saía em trechos.
    trechos = bandeira.dias if ciclo.pratica is Pratica.ATE_2023_10 else (1,)

    for posto, contratada in contrato.demanda.items():
        medida = uso.demanda[posto]
        tarifa = media(subgrupo, modalidade, _POSTO_ANEEL[posto], "kW")
        faturavel = demanda_faturavel(medida, contratada)
        passos = (
            f"Demanda contratada {_numero(contratada)} kW, medida {_numero(medida)} kW: "
            f"fatura-se a maior, {_numero(faturavel)} kW",
        )
        itens.append(
            _linha(
                TipoItem.DEMANDA,
                posto,
                faturavel,
                "kW",
                tarifa,
                tarifa.tusd + tarifa.te,
                UM,
                ciclo,
                ("REN 1.000/2021, art. 294, II", "REN 1.000/2021, art. 173, § 2º"),
                passos,
                dias=trechos,
            )
        )
        excesso = excedente_de_demanda(medida, contratada)
        if excesso:
            itens.append(
                _linha(
                    TipoItem.ULTRAPASSAGEM,
                    posto,
                    excesso,
                    "kW",
                    tarifa,
                    2 * (tarifa.tusd + tarifa.te),
                    UM,
                    ciclo,
                    ("REN 1.000/2021, art. 301",),
                    (
                        f"{_numero(medida)} kW passa de 105% de {_numero(contratada)} kW: "
                        f"o adicional incide sobre {_numero(excesso)} kW a 2 vezes a tarifa",
                    ),
                    dias=trechos,
                )
            )

    for posto, kwh in uso.consumo.items():
        tarifa = media(subgrupo, modalidade, _POSTO_ANEEL[posto], "MWh")
        itens.append(
            _linha(
                TipoItem.CONSUMO,
                posto,
                kwh,
                "kWh",
                tarifa,
                (tarifa.tusd + tarifa.te + bandeira.adicional) / MIL,
                MIL,
                ciclo,
                ("REN 1.000/2021, arts. 173 e 307", "Bandeiras acionadas pela ANEEL"),
                (
                    f"Bandeira {', '.join(bandeira.nomes)}: "
                    f"{_reais(bandeira.adicional / MIL)} por kWh",
                ),
            )
        )

    situacao = Situacao.VERIFICADO if uso.reativa_por_hora else Situacao.PARCIAL
    motivo = None if uso.reativa_por_hora else FALTA_HORARIA
    if any(uso.reativa.values()):
        # VRERE: TE da bandeira verde do subgrupo B1 (art. 304), sem adicional de bandeira.
        referencia = media("B1", "Convencional", "Não se aplica", "MWh")
        for posto, kwh in uso.reativa.items():
            if kwh:
                itens.append(
                    _linha(
                        TipoItem.ENERGIA_REATIVA,
                        posto,
                        kwh,
                        "kWh",
                        referencia,
                        referencia.te / MIL,
                        MIL,
                        ciclo,
                        ("REN 1.000/2021, arts. 302 e 304",),
                        ("Tarifa de referência: TE do subgrupo B1 na bandeira verde",),
                        situacao,
                        motivo,
                    )
                )
    for posto, kw in uso.demanda_reativa.items():
        if kw:
            # VRDRE: tarifa de demanda fora de ponta da modalidade Azul (art. 304).
            referencia = media(subgrupo, "Azul", "Fora ponta", "kW")
            itens.append(
                _linha(
                    TipoItem.DEMANDA_REATIVA,
                    posto,
                    kw,
                    "kW",
                    referencia,
                    referencia.tusd + referencia.te,
                    UM,
                    ciclo,
                    ("REN 1.000/2021, arts. 302 e 304",),
                    ("Tarifa de referência: demanda fora de ponta da modalidade Azul",),
                    situacao,
                    motivo,
                )
            )
    return tuple(itens)


def aliquotas_declaradas(fatura: Fatura) -> Aliquotas:
    """ICMS mais frequente entre as linhas reguladas. Linha divergente vira achado."""
    vistas = [
        item.aliquota_icms
        for item in fatura.lancamentos
        if item.tipo in REGULADOS and item.aliquota_icms is not None
    ]
    if not vistas:
        raise DadoAusente("A conta não informa a alíquota de ICMS.")
    t = fatura.tributos
    # A própria conta mostra a base de PIS e Cofins: com o ICMS dentro, ela é a da nota inteira.
    na_base = t.base_pis_cofins is not None and t.base_pis_cofins == t.base_icms
    return Aliquotas(
        icms=max(vistas, key=vistas.count),
        pis=t.aliquota_pis,
        cofins=t.aliquota_cofins,
        icms_na_base=na_base,
    )


class DadoAusente(Exception):
    """Falta um dado indispensável para calcular."""


def uso_da_fatura(fatura: Fatura, intervalos: tuple[IntervaloHorario, ...] | None = None) -> Uso:
    fator = fator_perdas(fatura.subgrupo, fatura.medicao_no_secundario)

    antiga = pratica_de(fatura.competencia) is Pratica.ATE_2023_10

    def faturado(valor: Decimal) -> Decimal:
        # A Light fatura kWh e kW inteiros.
        modo = Arredondamento.MEIO_ACIMA if antiga else Arredondamento.TRUNCAR
        return arredondar(valor * fator, modo, INTEIRO)

    consumo: dict[Posto, Decimal] = {}
    for posto in (Posto.FORA_PONTA, Posto.PONTA):
        medido = fatura.medida(Grandeza.ENERGIA_ATIVA, posto)
        if medido is None:
            raise DadoAusente(f"Falta o consumo medido: {posto.value}.")
        consumo[posto] = faturado(medido)

    demanda: dict[Posto, Decimal] = {}
    for posto in fatura.demanda_contratada:
        medida = fatura.medida(Grandeza.DEMANDA_ATIVA, posto)
        if medida is None:
            raise DadoAusente(f"Falta a demanda medida: {posto.value}.")
        demanda[posto] = faturado(medida)

    if intervalos is not None:
        faturaveis = {
            posto: demanda_faturavel(
                demanda.get(posto, demanda.get(Posto.UNICO, ZERO)),
                fatura.demanda_contratada.get(
                    posto, fatura.demanda_contratada.get(Posto.UNICO, ZERO)
                ),
            )
            for posto in (Posto.PONTA, Posto.FORA_PONTA)
        }
        energia, excesso = reativos_excedentes(intervalos, faturaveis)
        return Uso(
            consumo=consumo,
            demanda=demanda,
            reativa={posto: faturado(valor) for posto, valor in energia.items()},
            demanda_reativa={posto: faturado(valor) for posto, valor in excesso.items()},
            reativa_por_hora=True,
        )

    def cobrada(tipo: TipoItem) -> dict[Posto, Decimal]:
        return {
            item.posto: item.quantidade
            for item in fatura.lancamentos
            if item.tipo is tipo and item.quantidade is not None
        }

    # O registrador impresso já traz o excedente somado pelo medidor. Ele pega cobrança
    # diferente da medida, mas não prova a soma hora a hora: a linha continua parcial.
    reativa = cobrada(TipoItem.ENERGIA_REATIVA)
    for posto in (Posto.FORA_PONTA, Posto.PONTA):
        medido = fatura.medida(Grandeza.ENERGIA_REATIVA, posto)
        if medido is not None:
            reativa[posto] = faturado(medido)

    return Uso(
        consumo=consumo,
        demanda=demanda,
        reativa=reativa,
        demanda_reativa=cobrada(TipoItem.DEMANDA_REATIVA),
    )


def motivos_fora_do_escopo(fatura: Fatura) -> tuple[str, ...]:
    """Casos que a V1 recusa antes de calcular."""
    motivos: list[str] = []
    if fatura.distribuidora != DISTRIBUIDORA_V1:
        motivos.append("Esta versão confere apenas contas da Light.")
    if fatura.mercado_livre:
        motivos.append("Conta do mercado livre de energia.")
    if fatura.compensacao:
        motivos.append("Conta com geração solar ou compensação de energia.")
    if fatura.modalidade is Modalidade.VERDE and fatura.subgrupo in SO_AZUL:
        motivos.append("Conexão em 69 kV ou mais só admite a modalidade Azul (art. 220).")
    return tuple(motivos)


def _multa_ou_juros(item: Lancamento, anterior: Fatura | None) -> ItemEsperado:
    """Art. 343. A Light calcula por grupo (demanda e demais linhas) e arredonda cada parte."""
    fontes = ("REN 1.000/2021, art. 343",)
    if item.tipo is TipoItem.MULTA:
        taxa, regra = Decimal("0.02"), "Multa de 2%"
    elif item.dias:
        taxa = Decimal(item.dias) / Decimal(3000)
        regra = f"Juros de 1% ao mês por {item.dias} dia(s)"
    else:
        return _transcrito(item, "A conta não informa os dias de atraso.")
    if item.referencia is None:
        return _transcrito(item, "A conta não informa a base da cobrança.")
    if anterior is None or anterior.total_nota != item.referencia:
        return _transcrito(
            item,
            "Falta a conta anterior, que serve de base. "
            f"Conferência aproximada: {regra.lower()} de {_reais(item.referencia)} dá "
            f"{_reais(arredondar(item.referencia * taxa, Arredondamento.MEIO_ACIMA))}.",
        )
    demanda = sum((i.valor for i in anterior.lancamentos if i.tipo is TipoItem.DEMANDA), ZERO)
    partes = (demanda, item.referencia - demanda)
    valores = [arredondar(p * taxa, Arredondamento.MEIO_ACIMA) for p in partes]
    return ItemEsperado(
        tipo=item.tipo,
        posto=item.posto,
        situacao=Situacao.VERIFICADO,
        valor=sum(valores, ZERO),
        linha=item.linha,
        memoria=(
            f"{regra} sobre a conta de {anterior.competencia}",
            *(f"Sobre {_reais(p)}: {_reais(v)}" for p, v in zip(partes, valores, strict=True)),
        ),
        fontes=fontes,
    )


# IN RFB 1.234/2012, Anexo I: mercadorias e energia elétrica (código 6147) e demais
# serviços (código 6190). A Light trata a demanda como serviço.
_RETENCOES = {
    "IRPJ": (Decimal("1.2"), Decimal("4.8")),
    "CSLL": (Decimal(1), Decimal(1)),
    "COFINS": (Decimal(3), Decimal(3)),
    "PIS": (Decimal("0.65"), Decimal("0.65")),
}
_DE_DEMANDA = {TipoItem.DEMANDA, TipoItem.ULTRAPASSAGEM, TipoItem.DEMANDA_REATIVA}


def _retencao(item: Lancamento, fatura: Fatura) -> ItemEsperado:
    """Tributo federal retido por órgão público. Incide sobre o que foi cobrado."""
    descricao = item.descricao.upper()
    tributo = next((t for t in _RETENCOES if t in descricao), None)
    demanda = "DEMANDA" in descricao
    if tributo is None or not (demanda or "ENERGIA" in descricao):
        return _transcrito(item, _MOTIVO_TRANSCRITO[TipoItem.RETENCAO])
    separada = any(
        i.tipo is TipoItem.RETENCAO and "DEMANDA" in i.descricao.upper() for i in fatura.lancamentos
    )
    if not separada:
        return _transcrito(item, "A conta não separa a retenção de energia e de demanda.")
    base = sum(
        (
            i.valor
            for i in fatura.lancamentos
            if i.tipo in REGULADOS and (i.tipo in _DE_DEMANDA) is demanda
        ),
        ZERO,
    )
    taxa = _RETENCOES[tributo][demanda]
    antiga = pratica_de(fatura.competencia) is Pratica.ATE_2023_10
    modo = Arredondamento.TRUNCAR if antiga else Arredondamento.MEIO_ACIMA
    valor = -arredondar(base * taxa / CEM, modo)
    return ItemEsperado(
        tipo=item.tipo,
        posto=item.posto,
        situacao=Situacao.VERIFICADO,
        valor=valor,
        linha=item.linha,
        # A norma não diz como arredondar: contas reais variam 1 centavo.
        margem=CENTAVO,
        memoria=(
            f"{tributo}: {_numero(taxa)}% de {_reais(base)} "
            f"({'demanda' if demanda else 'energia'}) = {_reais(valor)}",
        ),
        fontes=("IN RFB 1.234/2012, Anexo I",),
    )


def _iluminacao(
    item: Lancamento,
    fatura: Fatura,
    kwh: Decimal | None,
    anterior: Fatura | None,
    tabela: TabelaTarifaria,
) -> ItemEsperado:
    """Contribuição municipal. Só há regra cadastrada para a cidade do Rio de Janeiro."""
    if fatura.municipio != "RIO DE JANEIRO":
        return _transcrito(item, _MOTIVO_TRANSCRITO[TipoItem.ILUMINACAO_PUBLICA])
    if not cosip.PRIMEIRO_MES <= fatura.competencia <= cosip.ULTIMO_MES:
        return _transcrito(item, "A lei municipal deste ano ainda não está cadastrada.")
    ano, mes = (int(x) for x in fatura.competencia.split("-"))
    ultimo = date(ano, mes, 1) - timedelta(days=1)
    referencia = f"{ultimo:%Y-%m}"
    if anterior is None or anterior.competencia != referencia or kwh is None:
        return _transcrito(
            item, f"Falta a conta de {ultimo:%m/%Y}, que traz os tributos usados neste cálculo."
        )
    if not cosip.icms_confirmado(referencia):
        return _transcrito(
            item, "O ICMS da iluminação pública mudou neste período e a data não foi confirmada."
        )
    try:
        b4a = tabela.media("B4a", "Convencional", "Não se aplica", "MWh", ultimo, ultimo)
        bandeira = tabela.bandeira(ultimo, ultimo)
        aliquotas = aliquotas_declaradas(anterior)
    except (TarifaIndisponivel, DadoAusente) as erro:
        return _transcrito(item, str(erro))
    tarifa = b4a.tusd + b4a.te + bandeira.adicional
    conta = cosip.contribuicao(ano, kwh, tarifa, aliquotas.divisor)
    return ItemEsperado(
        tipo=item.tipo,
        posto=item.posto,
        situacao=Situacao.VERIFICADO,
        valor=conta.valor,
        margem=conta.margem,
        linha=item.linha,
        resolucoes=tuple(t.resolucao for t in b4a.trechos),
        memoria=(
            f"Tarifa B4a de {ultimo:%m/%Y} com bandeira: {_reais(tarifa)}/MWh; "
            f"com tributos: {_reais(conta.teip)}/MWh",
            f"Faixa de {_numero(kwh)} kWh: {_reais(conta.fixo)} + "
            f"{_numero(conta.coeficiente)} x {_numero(conta.teip)} = {_reais(conta.valor)}",
        ),
        fontes=cosip.FONTES,
    )


def _transcrito(item: Lancamento, motivo: str) -> ItemEsperado:
    return ItemEsperado(
        tipo=item.tipo,
        posto=item.posto,
        situacao=Situacao.TRANSCRITO,
        valor=item.valor,
        linha=item.linha,
        motivo=motivo,
    )


_MOTIVO_TRANSCRITO = {
    TipoItem.ILUMINACAO_PUBLICA: "Depende da lei municipal, que não faz parte da tabela da ANEEL.",
    TipoItem.ATUALIZACAO: "A conta não informa o índice nem o período da atualização.",
    TipoItem.CREDITO: "A conta não traz a origem do crédito.",
    TipoItem.RETENCAO: "Depende do enquadramento fiscal do cliente.",
}


def calcular(
    fatura: Fatura,
    tabela: TabelaTarifaria,
    intervalos: tuple[IntervaloHorario, ...] | None = None,
    anterior: Fatura | None = None,
) -> Calculo:
    """Os três resultados da fatura: impresso, soma dos lançamentos e esperado."""
    soma = sum((i.valor for i in fatura.lancamentos if i.composicao is Composicao.SOMA), ZERO)
    itens: list[ItemEsperado] = []
    especial = fatura.periodo_de_testes or fatura.rural_ou_sazonal
    try:
        contrato = Contrato(modalidade=fatura.modalidade, demanda=fatura.demanda_contratada)
        ciclo = Ciclo(
            inicio=fatura.inicio,
            fim=fatura.leitura_atual,
            subgrupo=fatura.subgrupo,
            aliquotas=aliquotas_declaradas(fatura),
            pratica=pratica_de(fatura.competencia),
        )
        for item in faturar(uso_da_fatura(fatura, intervalos), contrato, ciclo, tabela):
            if especial and item.tipo in (TipoItem.DEMANDA, TipoItem.ULTRAPASSAGEM):
                item = item.model_copy(
                    update={
                        "situacao": Situacao.NAO_VERIFICAVEL,
                        "valor": None,
                        "motivo": "Período de testes, unidade rural ou sazonal tem regra própria "
                        "(arts. 294 e 311 a 313). Precisamos do contrato e das demandas anteriores.",
                    }
                )
            itens.append(item)
    except (TarifaIndisponivel, DadoAusente) as erro:
        itens = [
            ItemEsperado(
                tipo=i.tipo,
                posto=i.posto,
                situacao=Situacao.NAO_VERIFICAVEL,
                valor=None,
                linha=i.linha,
                motivo=str(erro),
            )
            for i in fatura.lancamentos
            if i.tipo in REGULADOS
        ]

    consumos = [i.quantidade for i in itens if i.tipo is TipoItem.CONSUMO]
    medidos = [q for q in consumos if q is not None]
    kwh = sum(medidos, ZERO) if medidos and len(medidos) == len(consumos) else None
    for lancamento in fatura.lancamentos:
        if lancamento.tipo in REGULADOS or lancamento.composicao is Composicao.INFORMATIVO:
            continue
        if lancamento.tipo in (TipoItem.MULTA, TipoItem.JUROS):
            itens.append(_multa_ou_juros(lancamento, anterior))
        elif lancamento.tipo is TipoItem.ILUMINACAO_PUBLICA:
            primeira = _iluminacao(lancamento, fatura, kwh, anterior, tabela)
            if any(i.tipo is TipoItem.ILUMINACAO_PUBLICA for i in itens):
                # Só há uma contribuição por mês. A repetição não entra no esperado.
                primeira = primeira.model_copy(
                    update={"situacao": Situacao.VERIFICADO, "valor": ZERO, "margem": ZERO,
                            "motivo": None, "memoria": ("Cobrança repetida no mesmo mês.",)}
                )  # fmt: skip
            itens.append(primeira)
        elif lancamento.tipo is TipoItem.RETENCAO:
            itens.append(_retencao(lancamento, fatura))
        else:
            itens.append(
                _transcrito(
                    lancamento,
                    _MOTIVO_TRANSCRITO.get(
                        lancamento.tipo, "Não há regra oficial cadastrada para este item."
                    ),
                )
            )

    verificado = sum(
        (i.valor for i in itens if i.situacao is Situacao.VERIFICADO and i.valor is not None), ZERO
    )
    outros = sum(
        (i.valor for i in itens if i.situacao is not Situacao.VERIFICADO and i.valor is not None),
        ZERO,
    )
    completo = all(i.valor is not None for i in itens)
    return Calculo(
        versao_regras=VERSAO_REGRAS,
        versao_tarifas=tabela.versao,
        total_impresso=fatura.total_impresso,
        soma_lancamentos=soma,
        diferenca_soma=soma - fatura.total_impresso,
        total_esperado=verificado + outros if completo else None,
        verificado=verificado,
        nao_verificado=outros,
        parcial=any(i.situacao is not Situacao.VERIFICADO for i in itens),
        itens=tuple(itens),
    )
