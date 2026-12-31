"""Auditoria linha a linha. Convenção única: cobrado menos esperado.

Cada linha gera no máximo um achado, com a causa mais específica que explica a diferença.
Assim o mesmo dinheiro não é contado na linha, no imposto derivado e no total.
"""

from collections import defaultdict
from decimal import Decimal
from enum import StrEnum

from auditoria.motor.calculo import (
    CEM,
    FALTA_HORARIA,
    Aliquotas,
    Calculo,
    DadoAusente,
    ItemEsperado,
    Situacao,
    aliquotas_declaradas,
    fator_perdas,
)
from auditoria.motor.numeros import CENTAVO, UM, ZERO, Numero, texto
from auditoria.motor.tabela import TabelaTarifaria
from auditoria.motor.tipos import (
    REGULADOS,
    Composicao,
    Fatura,
    Lancamento,
    Modalidade,
    Modelo,
    Posto,
    TipoItem,
)


class Categoria(StrEnum):
    LEITURA = "LEITURA"
    SOMA = "SOMA"
    TARIFA = "TARIFA"
    COBRANCA = "COBRANCA"
    DADO_INSUFICIENTE = "DADO_INSUFICIENTE"
    FORA_DO_ESCOPO = "FORA_DO_ESCOPO"


class Causa(StrEnum):
    SOMA_DIFERENTE = "SOMA_DIFERENTE"
    DUPLICIDADE = "DUPLICIDADE"
    POSTO_TROCADO = "POSTO_TROCADO"
    VIGENCIA_ERRADA = "VIGENCIA_ERRADA"
    TARIFA_ERRADA = "TARIFA_ERRADA"
    QUANTIDADE_ERRADA = "QUANTIDADE_ERRADA"
    ULTRAPASSAGEM_INDEVIDA = "ULTRAPASSAGEM_INDEVIDA"
    ULTRAPASSAGEM_ERRADA = "ULTRAPASSAGEM_ERRADA"
    IMPOSTO_EM_DOBRO = "IMPOSTO_EM_DOBRO"
    IMPOSTO_ERRADO = "IMPOSTO_ERRADO"
    CREDITO_INVERTIDO = "CREDITO_INVERTIDO"
    VALOR_ERRADO = "VALOR_ERRADO"
    ITEM_SEM_BASE = "ITEM_SEM_BASE"
    ITEM_AUSENTE = "ITEM_AUSENTE"
    SEM_VERIFICACAO = "SEM_VERIFICACAO"


class Certeza(StrEnum):
    ALTA = "ALTA"
    MEDIA = "MEDIA"
    BAIXA = "BAIXA"


class Achado(Modelo):
    categoria: Categoria
    causa: Causa
    titulo: str
    explicacao: str
    linhas: tuple[int, ...]
    cobrado: Numero | None
    esperado: Numero | None
    # None quando não dá para calcular. Nunca vira zero.
    diferenca: Numero | None
    certeza: Certeza
    por_que: str
    memoria: tuple[str, ...]
    fontes: tuple[str, ...]
    proximo_passo: str

    @property
    def divergencia(self) -> bool:
        return self.categoria is not Categoria.DADO_INSUFICIENTE


NOMES = {
    TipoItem.CONSUMO: "Energia consumida",
    TipoItem.DEMANDA: "Demanda",
    TipoItem.ULTRAPASSAGEM: "Ultrapassagem de demanda",
    TipoItem.ENERGIA_REATIVA: "Energia reativa excedente",
    TipoItem.DEMANDA_REATIVA: "Demanda reativa excedente",
    TipoItem.BANDEIRA: "Bandeira tarifária",
    TipoItem.TRIBUTO: "Tributo",
    TipoItem.ILUMINACAO_PUBLICA: "Iluminação pública",
    TipoItem.MULTA: "Multa por atraso",
    TipoItem.JUROS: "Juros por atraso",
    TipoItem.ATUALIZACAO: "Atualização monetária",
    TipoItem.CREDITO: "Crédito",
    TipoItem.RETENCAO: "Retenção de tributos",
    TipoItem.OUTRO: "Outro lançamento",
}
DIVIDIDO = (
    "O consumo foi dividido entre duas bandeiras pela leitura do medidor. "
    "Esta versão confere a quantidade somada, mas não o preço de cada parte."
)
_POSTOS = {Posto.PONTA: " na ponta", Posto.FORA_PONTA: " fora de ponta", Posto.UNICO: ""}
_PEDIR = (
    "Peça à Light a memória de cálculo deste item, com o número do protocolo, "
    "e anexe este relatório."
)
# Tipos que só podem aparecer uma vez por posto em uma conta.
_UNICOS = REGULADOS | {TipoItem.ILUMINACAO_PUBLICA, TipoItem.MULTA, TipoItem.JUROS}


def nome(tipo: TipoItem, posto: Posto) -> str:
    return NOMES[tipo] + _POSTOS[posto]


def _reais(valor: Decimal) -> str:
    sinal = "-" if valor < 0 else ""
    return f"{sinal}R$ " + f"{abs(valor):,.2f}".translate(str.maketrans(",.", ".,"))


def _valor_esperado_errado(
    linha: Lancamento, item: ItemEsperado, aliquotas: Aliquotas
) -> tuple[Causa, Categoria, str, str] | None:
    """Explica por que o valor não bate quando quantidade e tarifa estão certas."""
    if item.liquido is None:
        return None
    dobrados = {
        "ICMS": aliquotas.icms,
        "PIS e Cofins": aliquotas.pis + aliquotas.cofins,
        "ICMS, PIS e Cofins": None,
    }
    normal = item.liquido / aliquotas.divisor
    for imposto, percentual in dobrados.items():
        divisor = item.liquido / normal if percentual is None else UM - percentual / CEM
        if abs(normal / divisor - linha.valor) <= 3 * CENTAVO:
            return (
                Causa.IMPOSTO_EM_DOBRO,
                Categoria.COBRANCA,
                f"{imposto} contado duas vezes",
                f"O valor cobrado só aparece quando {imposto} entra duas vezes no preço.",
            )
    return None


def _diagnostico_da_tarifa(
    linha: Lancamento, impressa: Decimal, fatura: Fatura, tabela: TabelaTarifaria
) -> tuple[Causa, str]:
    """Procura na tabela oficial de onde pode ter vindo a tarifa impressa."""
    por = UM if linha.unidade == "kW" else Decimal(1000)
    if linha.tipo is TipoItem.ENERGIA_REATIVA:
        candidatas = [(t, t.te) for t in tabela.tarifas if t.subgrupo == "B1"]
    else:
        fator = 2 if linha.tipo is TipoItem.ULTRAPASSAGEM else 1
        unidade = "kW" if linha.unidade == "kW" else "MWh"
        candidatas = [
            (t, fator * (t.tusd + t.te))
            for t in tabela.tarifas
            if t.unidade == unidade and t.subgrupo == fatura.subgrupo.value
        ]
    adicionais = {ZERO}
    if linha.tipo is TipoItem.CONSUMO:
        adicionais |= {b.adicional for b in tabela.bandeiras}
    meia = Decimal("0.000005")
    modalidade = "Verde" if fatura.modalidade is Modalidade.VERDE else "Azul"
    postos = {Posto.PONTA: "Ponta", Posto.FORA_PONTA: "Fora ponta", Posto.UNICO: "Não se aplica"}
    achadas = []
    for tarifa, valor in candidatas:
        for adicional in adicionais:
            if abs((valor + adicional) / por - impressa) <= meia:
                fora = not (tarifa.inicio <= fatura.leitura_atual and tarifa.fim >= fatura.inicio)
                mesma = linha.tipo is TipoItem.ENERGIA_REATIVA or (
                    tarifa.modalidade == modalidade and tarifa.posto == postos[linha.posto]
                )
                achadas.append((not mesma, not fora, tarifa, adicional))
    if not achadas:
        return Causa.TARIFA_ERRADA, "A tarifa impressa não aparece na tabela oficial da ANEEL."
    outra, vigente, tarifa, _ = min(achadas, key=lambda a: (a[0], not a[1], a[2].inicio))
    quando = f"{tarifa.inicio:%d/%m/%Y} a {tarifa.fim:%d/%m/%Y}"
    if not outra and not vigente:
        return (
            Causa.VIGENCIA_ERRADA,
            f"A tarifa impressa é da {tarifa.resolucao}, que valeu de {quando}, "
            "fora do período desta conta.",
        )
    if not outra:
        return (
            Causa.VIGENCIA_ERRADA,
            f"A tarifa impressa usa só a {tarifa.resolucao} ({quando}) ou outra bandeira. "
            "O período desta conta pede outra combinação.",
        )
    if tarifa.modalidade == modalidade:
        return Causa.POSTO_TROCADO, f"A tarifa impressa é a do posto “{tarifa.posto}”."
    return Causa.TARIFA_ERRADA, f"A tarifa impressa é da modalidade {tarifa.modalidade}."


def auditar(fatura: Fatura, calculo: Calculo, tabela: TabelaTarifaria) -> tuple[Achado, ...]:
    achados: list[Achado] = []
    try:
        aliquotas = aliquotas_declaradas(fatura)
    except DadoAusente:  # o cálculo já marcou as linhas como não verificáveis
        aliquotas = None
    somadas = [i for i in fatura.lancamentos if i.composicao is Composicao.SOMA]
    tratadas: set[int] = set()

    esperados = {(i.tipo, i.posto): i for i in calculo.itens if i.tipo in REGULADOS}

    # 0. Consumo dividido por bandeira: linhas diferentes que somam o consumo medido.
    for posto in Posto:
        partes = [i for i in somadas if (i.tipo, i.posto) == (TipoItem.CONSUMO, posto)]
        esperado_ = esperados.get((TipoItem.CONSUMO, posto))
        if (
            len(partes) > 1
            and esperado_ is not None
            and len({i.tarifa for i in partes}) == len(partes)
            and sum((i.quantidade or ZERO for i in partes), ZERO) == esperado_.quantidade
        ):
            esperados.pop((TipoItem.CONSUMO, posto))
            tratadas |= {i.linha for i in partes}
            achados += [_nao_verificado(i, DIVIDIDO) for i in partes]

    # 1. Duplicidade: a segunda linha do mesmo item não tem contrapartida esperada.
    grupos: dict[tuple[object, ...], list[Lancamento]] = defaultdict(list)
    for linha in somadas:
        if linha.linha in tratadas:
            continue
        chave: tuple[object, ...] = (
            (linha.tipo, linha.posto)
            if linha.tipo in _UNICOS
            else (linha.tipo, linha.posto, linha.descricao.casefold(), linha.valor)
        )
        grupos[chave].append(linha)
    for repetidas in grupos.values():
        primeira, *demais = repetidas
        for linha in demais:
            tratadas.add(linha.linha)
            igual = (linha.valor, linha.quantidade) == (primeira.valor, primeira.quantidade)
            achados.append(
                Achado(
                    categoria=Categoria.COBRANCA,
                    causa=Causa.DUPLICIDADE,
                    titulo=f"{nome(linha.tipo, linha.posto)} aparece mais de uma vez",
                    explicacao=(
                        f"As linhas {primeira.linha} e {linha.linha} cobram o mesmo item. "
                        "Uma conta traz esse item uma única vez por período."
                        if linha.tipo in _UNICOS
                        else f"As linhas {primeira.linha} e {linha.linha} têm a mesma descrição "
                        "e o mesmo valor. Pode ser uma repetição."
                    ),
                    linhas=(primeira.linha, linha.linha),
                    cobrado=linha.valor,
                    esperado=ZERO,
                    diferenca=linha.valor,
                    certeza=Certeza.ALTA if igual and linha.tipo in _UNICOS else Certeza.MEDIA,
                    por_que="As duas linhas têm mesma descrição, quantidade e valor."
                    if igual
                    else "O item se repete, mas com valores diferentes.",
                    memoria=(
                        f"Linha {primeira.linha}: {_reais(primeira.valor)}",
                        f"Linha {linha.linha}: {_reais(linha.valor)}",
                    ),
                    fontes=("Lançamentos da própria conta",),
                    proximo_passo=_PEDIR,
                )
            )

    # 2. Tributo cobrado à parte quando já está embutido no preço das linhas.
    embutido = any(i.icms for i in somadas if i.tipo in REGULADOS)
    for linha in somadas:
        if linha.linha in tratadas or linha.tipo is not TipoItem.TRIBUTO or not embutido:
            continue
        iguais = {
            v
            for v in (
                fatura.tributos.valor_icms,
                fatura.tributos.valor_pis,
                fatura.tributos.valor_cofins,
                *(i.icms for i in somadas),
                *(i.pis_cofins for i in somadas),
            )
            if v
        }
        if linha.valor in iguais:
            tratadas.add(linha.linha)
            achados.append(
                Achado(
                    categoria=Categoria.COBRANCA,
                    causa=Causa.IMPOSTO_EM_DOBRO,
                    titulo="Imposto somado duas vezes",
                    explicacao="Este imposto já está dentro do preço das linhas de energia "
                    "e aparece de novo como cobrança separada.",
                    linhas=(linha.linha,),
                    cobrado=linha.valor,
                    esperado=ZERO,
                    diferenca=linha.valor,
                    certeza=Certeza.ALTA,
                    por_que="O valor é idêntico ao imposto já embutido na conta.",
                    memoria=(f"Linha {linha.linha}: {_reais(linha.valor)}",),
                    fontes=("Quadro de tributos da própria conta",),
                    proximo_passo=_PEDIR,
                )
            )

    # 3. Crédito que aumentou a conta.
    for linha in somadas:
        if linha.linha in tratadas:
            continue
        if linha.tipo is TipoItem.CREDITO and linha.valor > 0:
            tratadas.add(linha.linha)
            achados.append(
                Achado(
                    categoria=Categoria.COBRANCA,
                    causa=Causa.CREDITO_INVERTIDO,
                    titulo="Crédito somado em vez de descontado",
                    explicacao="A linha é um crédito, mas entrou na conta como cobrança.",
                    linhas=(linha.linha,),
                    cobrado=linha.valor,
                    esperado=-linha.valor,
                    diferenca=2 * linha.valor,
                    certeza=Certeza.ALTA,
                    por_que="A descrição indica devolução e o sinal impresso é positivo.",
                    memoria=(f"Cobrado {_reais(linha.valor)}; esperado {_reais(-linha.valor)}",),
                    fontes=("REN 1.000/2021, art. 323", "Lançamentos da própria conta"),
                    proximo_passo=_PEDIR,
                )
            )

    cobradas = {
        (i.tipo, i.posto): i for i in somadas if i.tipo in REGULADOS and i.linha not in tratadas
    }

    # 4. Quantidades de ponta e fora de ponta trocadas entre si.
    for tipo in (TipoItem.CONSUMO, TipoItem.DEMANDA):
        chaves = (tipo, Posto.PONTA), (tipo, Posto.FORA_PONTA)
        if not all(c in cobradas and c in esperados for c in chaves):
            continue
        a, b = (cobradas[c] for c in chaves)
        x, y = (esperados[c] for c in chaves)
        if (
            a.quantidade is not None
            and x.quantidade != y.quantidade
            and (a.quantidade, b.quantidade) == (y.quantidade, x.quantidade)
            and x.valor is not None
            and y.valor is not None
        ):
            tratadas |= {a.linha, b.linha}
            cobrado, esperado = a.valor + b.valor, x.valor + y.valor
            achados.append(
                Achado(
                    categoria=Categoria.COBRANCA,
                    causa=Causa.POSTO_TROCADO,
                    titulo=f"{NOMES[tipo]}: ponta e fora de ponta trocadas",
                    explicacao="A quantidade medida em um horário foi cobrada no preço do outro.",
                    linhas=(a.linha, b.linha),
                    cobrado=cobrado,
                    esperado=esperado,
                    diferenca=cobrado - esperado,
                    certeza=Certeza.ALTA,
                    por_que="As duas quantidades impressas são exatamente as medidas, invertidas.",
                    memoria=(*x.memoria, *y.memoria),
                    fontes=tuple(dict.fromkeys((*x.fontes, *y.fontes))),
                    proximo_passo=_PEDIR,
                )
            )

    # 5. Demais linhas reguladas, uma a uma.
    for chave_item, linha in cobradas.items():
        if linha.linha in tratadas:
            continue
        item = esperados.pop(chave_item, None)
        achado = (
            _sem_contrapartida(linha, fatura)
            if item is None
            else _comparar(linha, item, fatura, tabela, aliquotas)
        )
        if achado:
            tratadas.add(linha.linha)
            achados.append(achado)
    for chave_item, item in esperados.items():
        if chave_item not in cobradas and item.valor:
            achados.append(
                Achado(
                    categoria=Categoria.COBRANCA,
                    causa=Causa.ITEM_AUSENTE,
                    titulo=f"{nome(item.tipo, item.posto)} não aparece na conta",
                    explicacao="Pelas medições e pelo contrato, este item deveria ter sido cobrado.",
                    linhas=(),
                    cobrado=ZERO,
                    esperado=item.valor,
                    diferenca=-item.valor,
                    certeza=Certeza.MEDIA,
                    por_que="Pode ter sido cobrado em outra conta ou não ter sido lido.",
                    memoria=item.memoria,
                    fontes=item.fontes,
                    proximo_passo="Confira no PDF se a linha existe. Se não existir, "
                    "guarde a conta: a Light pode cobrar depois.",
                )
            )

    # 6. Encargos com regra: multa e juros.
    por_linha = {i.linha: i for i in calculo.itens if i.linha is not None}
    for linha in somadas:
        item = por_linha.get(linha.linha)
        if linha.linha in tratadas or item is None:
            continue
        if (
            item.situacao is Situacao.VERIFICADO
            and item.valor is not None
            and ZERO < abs(linha.valor - item.valor) <= item.margem
        ):
            diferenca = _reais(linha.valor - item.valor)
            achados.append(
                _nao_verificado(
                    linha,
                    f"O cálculo dá {_reais(item.valor)}, diferença de {diferenca}. Ela cabe no "
                    "arredondamento que a conta não detalha, por isso não apontamos divergência.",
                )
            )
        elif item.situacao is Situacao.VERIFICADO and item.valor != linha.valor:
            tratadas.add(linha.linha)
            achados.append(_encargo(linha, item))
        elif item.situacao is not Situacao.VERIFICADO:
            achados.append(_nao_verificado(linha, item.motivo or ""))

    # 7. Soma: diferença própria, separada das linhas.
    if calculo.diferenca_soma:
        achados.append(
            Achado(
                categoria=Categoria.SOMA,
                causa=Causa.SOMA_DIFERENTE,
                titulo="As linhas não somam o total impresso",
                explicacao="Pode haver uma linha não lida, um subtotal contado ou um erro na conta.",
                linhas=(),
                cobrado=calculo.total_impresso,
                esperado=calculo.soma_lancamentos,
                diferenca=-calculo.diferenca_soma,
                certeza=Certeza.ALTA,
                por_que="É uma soma direta dos lançamentos conferidos.",
                memoria=(
                    f"Soma das linhas: {_reais(calculo.soma_lancamentos)}",
                    f"Total impresso: {_reais(calculo.total_impresso)}",
                ),
                fontes=("Lançamentos da própria conta",),
                proximo_passo="Compare as linhas com o PDF. Se estiverem certas, "
                "peça à Light a composição do total.",
            )
        )
    return tuple(achados)


def _divergencia(
    linha: Lancamento,
    item: ItemEsperado,
    categoria: Categoria,
    causa: Causa,
    explicacao: str,
    certeza: Certeza,
    por_que: str,
    titulo: str | None = None,
) -> Achado:
    esperado = item.valor if item.valor is not None else ZERO
    return Achado(
        categoria=categoria,
        causa=causa,
        titulo=titulo or f"{nome(linha.tipo, linha.posto)}: valor diferente do esperado",
        explicacao=explicacao,
        linhas=(linha.linha,),
        cobrado=linha.valor,
        esperado=esperado,
        diferenca=linha.valor - esperado,
        certeza=certeza,
        por_que=por_que,
        memoria=item.memoria,
        fontes=item.fontes,
        proximo_passo=_PEDIR,
    )


def _encargo(linha: Lancamento, item: ItemEsperado) -> Achado:
    explicacao, certeza, por_que = {
        TipoItem.RETENCAO: (
            "O valor retido não corresponde à alíquota oficial sobre o que foi cobrado.",
            Certeza.MEDIA,
            "A alíquota depende do enquadramento fiscal do cliente.",
        ),
        TipoItem.ILUMINACAO_PUBLICA: (
            "O valor não corresponde à lei municipal para este consumo.",
            Certeza.MEDIA,
            "O mês de referência da tarifa segue a prática observada em outras contas.",
        ),
    }.get(
        linha.tipo,
        (
            "O valor não corresponde à regra aplicada sobre a conta anterior.",
            Certeza.ALTA,
            "A base e os dias de atraso estão impressos na própria conta.",
        ),
    )
    return _divergencia(
        linha, item, Categoria.COBRANCA, Causa.VALOR_ERRADO, explicacao, certeza, por_que
    )


def _nao_verificado(linha: Lancamento, motivo: str) -> Achado:
    passo = {
        FALTA_HORARIA: "Peça à Light a memória de massa do período, com ativa e reativa por hora.",
    }.get(motivo, "Guarde o documento que comprova esta cobrança para uma conferência manual.")
    if linha.tipo in (TipoItem.MULTA, TipoItem.JUROS) or motivo.startswith("Falta a conta"):
        passo = "Envie a conta do mês anterior para conferir este valor no centavo."
    return Achado(
        categoria=Categoria.DADO_INSUFICIENTE,
        causa=Causa.SEM_VERIFICACAO,
        titulo=f"{nome(linha.tipo, linha.posto)}: não foi possível verificar",
        explicacao=motivo,
        linhas=(linha.linha,),
        cobrado=linha.valor,
        esperado=None,
        diferenca=None,
        certeza=Certeza.BAIXA,
        por_que="Falta informação para calcular o valor esperado.",
        memoria=(),
        fontes=(),
        proximo_passo=passo,
    )


def _sem_contrapartida(linha: Lancamento, fatura: Fatura) -> Achado:
    ultrapassagem = linha.tipo is TipoItem.ULTRAPASSAGEM
    return Achado(
        categoria=Categoria.COBRANCA,
        causa=Causa.ULTRAPASSAGEM_INDEVIDA if ultrapassagem else Causa.ITEM_SEM_BASE,
        titulo="Ultrapassagem cobrada dentro da tolerância"
        if ultrapassagem
        else f"{nome(linha.tipo, linha.posto)} sem base nas medições",
        explicacao="A demanda medida não passou de 105% da contratada. "
        "Dentro desse limite não há adicional."
        if ultrapassagem
        else "As medições e o contrato informados não geram esta cobrança.",
        linhas=(linha.linha,),
        cobrado=linha.valor,
        esperado=ZERO,
        diferenca=linha.valor,
        certeza=Certeza.ALTA if ultrapassagem else Certeza.MEDIA,
        por_que="A medição e o contrato estão na própria conta."
        if ultrapassagem
        else "Depende de as medições lidas estarem completas.",
        memoria=tuple(
            f"Contratada{_POSTOS[p]}: {texto(v)} kW" for p, v in fatura.demanda_contratada.items()
        )
        + tuple(
            f"Medida{_POSTOS[m.posto]}: {texto(m.valor)} kW"
            for m in fatura.medicoes
            if m.grandeza == "DEMANDA_ATIVA"
        ),
        fontes=("REN 1.000/2021, art. 301",) if ultrapassagem else ("REN 1.000/2021, art. 294",),
        proximo_passo=_PEDIR,
    )


def _percentual(fator: Decimal) -> str:
    return f"{(fator - 1) * 100:f}".rstrip("0").rstrip(".").replace(".", ",") + "%"


def _parece_perda(linha: Lancamento, item: ItemEsperado, fatura: Fatura) -> bool:
    """A cobrança bate com a medição mais a perda do transformador, que a conta não avisou."""
    if (
        fatura.medicao_no_secundario
        or linha.tipo not in (TipoItem.CONSUMO, TipoItem.DEMANDA)
        or linha.quantidade is None
        or item.quantidade is None
        # Em número pequeno, uma unidade a mais já pareceria 2,5%.
        or item.quantidade < 100
    ):
        return False
    com_perda = item.quantidade * fator_perdas(fatura.subgrupo, True)
    return linha.quantidade > item.quantidade and abs(linha.quantidade - com_perda) <= 1


def _comparar(
    linha: Lancamento,
    item: ItemEsperado,
    fatura: Fatura,
    tabela: TabelaTarifaria,
    aliquotas: Aliquotas | None,
) -> Achado | None:
    if item.valor is None or aliquotas is None:
        return _nao_verificado(linha, item.motivo or "Falta informação para calcular.")
    limite = (
        "As alíquotas de impostos são as declaradas na conta. "
        "Medições, contrato e tarifa foram conferidos em separado."
    )
    if linha.tarifa is not None and linha.tarifa != item.tarifa:
        causa, motivo = _diagnostico_da_tarifa(linha, linha.tarifa, fatura, tabela)
        categoria = Categoria.COBRANCA if causa is Causa.POSTO_TROCADO else Categoria.TARIFA
        return _divergencia(
            linha,
            item,
            categoria,
            causa,
            motivo,
            Certeza.ALTA,
            limite,
            f"{nome(linha.tipo, linha.posto)}: tarifa diferente da oficial",
        )
    if linha.quantidade is not None and linha.quantidade != item.quantidade:
        if _parece_perda(linha, item, fatura):
            fator = fator_perdas(fatura.subgrupo, True)
            return _divergencia(
                linha,
                item,
                Categoria.COBRANCA,
                Causa.QUANTIDADE_ERRADA,
                f"A quantidade cobrada é {_percentual(fator)} maior que a medida. Isso só vale quando "
                "a Light mede depois do transformador do cliente, e a conta costuma avisar: "
                "“Perda de transformação”.",
                Certeza.MEDIA,
                "Os dados desta conta não trazem esse aviso. Se ele existir, a cobrança pode estar "
                "certa: corrija em “Conferir dados”.",
                f"{nome(linha.tipo, linha.posto)}: acréscimo de perdas sem aviso",
            )
        ultrapassagem = linha.tipo is TipoItem.ULTRAPASSAGEM
        return _divergencia(
            linha,
            item,
            Categoria.COBRANCA,
            Causa.ULTRAPASSAGEM_ERRADA if ultrapassagem else Causa.QUANTIDADE_ERRADA,
            "A quantidade cobrada não corresponde às medições e ao contrato.",
            Certeza.ALTA,
            limite,
            f"{nome(linha.tipo, linha.posto)}: quantidade diferente da medida",
        )
    if linha.aliquota_icms is not None and linha.aliquota_icms != aliquotas.icms:
        return _divergencia(
            linha,
            item,
            Categoria.COBRANCA,
            Causa.IMPOSTO_ERRADO,
            "Esta linha usa uma alíquota de ICMS diferente das demais.",
            Certeza.MEDIA,
            "A alíquota correta depende da legislação estadual.",
        )
    if linha.valor != item.valor:
        dobro = _valor_esperado_errado(linha, item, aliquotas)
        if dobro:
            causa, categoria, titulo, motivo = dobro
            return _divergencia(
                linha,
                item,
                categoria,
                causa,
                motivo,
                Certeza.ALTA,
                limite,
                f"{nome(linha.tipo, linha.posto)}: {titulo}",
            )
        return _divergencia(
            linha,
            item,
            Categoria.COBRANCA,
            Causa.VALOR_ERRADO,
            "Quantidade e tarifa estão certas, mas o valor não corresponde à conta.",
            Certeza.ALTA,
            limite,
        )
    if linha.icms is not None and linha.icms != item.icms:
        return _divergencia(
            linha,
            item,
            Categoria.COBRANCA,
            Causa.IMPOSTO_ERRADO,
            f"O ICMS informado ({_reais(linha.icms)}) não corresponde à alíquota "
            f"declarada ({_reais(item.icms or ZERO)}). O valor da linha não muda.",
            Certeza.ALTA,
            limite,
        )
    if item.situacao is Situacao.PARCIAL:
        return _nao_verificado(linha, item.motivo or "")
    return None
