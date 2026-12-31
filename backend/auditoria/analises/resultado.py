"""Resultado de uma versão da análise: uma fotografia que a tela e o PDF leem sem recalcular."""

import hashlib
import json
import uuid
from collections import defaultdict
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from auditoria import tarifas
from auditoria.analises.meses import janela_anual, meses_ausentes
from auditoria.analises.servico import analise_de, contas_prontas, medicoes_da_analise
from auditoria.analises.tabelas import (
    AchadoDaConta,
    Analise,
    Arquivo,
    CalculoDaConta,
    CampoLido,
    CenarioSimulado,
    ContaDeEnergia,
    Resultado,
)
from auditoria.motor.auditoria import Achado, Causa, auditar, nome
from auditoria.motor.calculo import (
    VERSAO_REGRAS,
    Calculo,
    Contrato,
    ItemEsperado,
    Situacao,
    calcular,
)
from auditoria.motor.numeros import CENTAVO, ZERO, Arredondamento, Numero, arredondar
from auditoria.motor.simulacao import AUMENTOS, DadosInsuficientes, Simulacao, simular
from auditoria.motor.tabela import TabelaTarifaria, TarifaIndisponivel
from auditoria.motor.tipos import REGULADOS, Composicao, Fatura, Grandeza, Lancamento, Posto
from auditoria.nucleo.erros import ErroDeUso, nao_encontrado

FORMATO = 1


class Parte(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Evidencia(Parte):
    """Onde a linha está no PDF. Conta digitada não tem página."""

    linha: int
    pagina: int | None
    trecho: str | None
    caixa: tuple[float, float, float, float] | None


class LinhaConferida(Parte):
    linha: int | None
    nome: str
    descricao: str | None
    cobrado: Numero
    esperado: Numero
    diferenca: Numero
    situacao: Situacao
    motivo: str | None
    memoria: tuple[str, ...]
    fontes: tuple[str, ...]


class AchadoNaConta(Parte):
    id: str
    competencia: str
    fatura_id: uuid.UUID
    divergencia: bool
    achado: Achado
    evidencias: tuple[Evidencia, ...]


class ContaConferida(Parte):
    fatura_id: uuid.UUID
    arquivo_id: uuid.UUID | None
    arquivo: str | None
    versao: int
    competencia: str
    leitura_anterior: str
    leitura_atual: str
    total_impresso: Numero
    soma_lancamentos: Numero
    diferenca_soma: Numero
    total_esperado: Numero
    verificado: Numero
    transcrito: Numero
    parcial: bool
    # Maior demanda medida e contratada em cada horário, em kW. Explica a comparação de contratos.
    demanda_medida: dict[Posto, Numero]
    demanda_contratada: dict[Posto, Numero]
    linhas: tuple[LinhaConferida, ...]


class Resumo(Parte):
    divergencias: int
    a_mais: Numero
    a_menos: Numero
    # Só falta de dado. Nunca entra no valor em análise.
    sem_verificacao: int
    valor_sem_verificacao: Numero
    total_impresso: Numero
    verificado_percentual: Numero
    proximo_passo: str


class Pendente(Parte):
    fatura_id: uuid.UUID
    competencia: str | None
    situacao: str
    motivo: str | None


class TarifasUsadas(Parte):
    versao_id: uuid.UUID
    hash_tarifas: str
    hash_bandeiras: str
    gerado_em: str | None
    vigente_ate: str


class Conteudo(Parte):
    formato: int
    gerado_em: str
    nome: str
    distribuidora: str
    subgrupo: str | None
    modalidade: str | None
    versao_regras: str
    tarifas: TarifasUsadas
    meses_conferidos: tuple[str, ...]
    meses_ausentes: tuple[str, ...]
    pendentes: tuple[Pendente, ...]
    resumo: Resumo
    achados: tuple[AchadoNaConta, ...]
    contas: tuple[ContaConferida, ...]
    simulacao: Simulacao | None
    simulacao_indisponivel: str | None
    limitacoes: tuple[str, ...]


LIMITACOES = (
    "Confere contas da Light, do mercado cativo, no Grupo A, modalidades Verde e Azul.",
    "As alíquotas de ICMS, PIS e Cofins são as declaradas na conta.",
    "Uma divergência é um ponto a conferir com a Light. Não é prova de erro nem garantia de "
    "devolução.",
    "A Light arredonda cada linha em centavos. A REN 1.000/2021, art. 657, pede cálculo sem "
    "arredondar: a diferença é de até alguns centavos por linha e não foi apontada.",
)


def _linhas(
    fatura: Fatura, calculo: Calculo, achados: Sequence[Achado]
) -> tuple[LinhaConferida, ...]:
    """Cobrado e esperado de cada linha. A soma das diferenças explica a diferença do total."""
    regulados = {(i.tipo, i.posto): i for i in calculo.itens if i.tipo in REGULADOS}
    por_linha = {i.linha: i for i in calculo.itens if i.linha is not None}
    # Achado de uma linha só diz o esperado dela; duplicidade fala da última.
    apontado = {
        a.linhas[-1]: a.esperado
        for a in achados
        if a.divergencia and a.linhas and (len(a.linhas) == 1 or a.causa is Causa.DUPLICIDADE)
    }
    somadas = [i for i in fatura.lancamentos if i.composicao is Composicao.SOMA]
    repetidos: dict[tuple[object, object], int] = defaultdict(int)
    for i in somadas:
        if apontado.get(i.linha) != ZERO:
            repetidos[(i.tipo, i.posto)] += 1
    saida: list[LinhaConferida] = []
    for i in somadas:
        item: ItemEsperado | None
        if i.tipo in REGULADOS:
            chave = (i.tipo, i.posto)
            dividido = repetidos[chave] > 1
            item = None if dividido else regulados.get(chave)
            if apontado.get(i.linha) != ZERO:
                regulados.pop(chave, None)
        else:
            item = por_linha.get(i.linha)
        saida.append(_linha(i, item, apontado.get(i.linha), _motivo(i.linha, achados)))
    for item in regulados.values():
        if item.valor:
            saida.append(
                LinhaConferida(
                    linha=None,
                    nome=nome(item.tipo, item.posto),
                    descricao=None,
                    cobrado=ZERO,
                    esperado=item.valor,
                    diferenca=-item.valor,
                    situacao=item.situacao,
                    motivo="Não aparece na conta.",
                    memoria=item.memoria,
                    fontes=item.fontes,
                )
            )
    return tuple(saida)


def _motivo(linha: int, achados: Sequence[Achado]) -> str | None:
    return next((a.explicacao for a in achados if linha in a.linhas and not a.divergencia), None)


def _linha(
    i: Lancamento, item: ItemEsperado | None, apontado: Decimal | None, motivo: str | None
) -> LinhaConferida:
    situacao = item.situacao if item else Situacao.NAO_VERIFICAVEL
    esperado = item.valor if item else None
    if apontado is not None:
        esperado, situacao = apontado, Situacao.VERIFICADO
    elif esperado is None:
        # Sem cálculo próprio, o valor entra como transcrito e a conta fica parcial.
        esperado = i.valor
    return LinhaConferida(
        linha=i.linha,
        nome=nome(i.tipo, i.posto),
        descricao=i.descricao,
        cobrado=i.valor,
        esperado=esperado,
        diferenca=i.valor - esperado,
        situacao=situacao,
        motivo=motivo or (item.motivo if item else None),
        memoria=item.memoria if item else (),
        fontes=item.fontes if item else (),
    )


def _conferir(
    conta: ContaDeEnergia, arquivo: str | None, fatura: Fatura, calculo: Calculo,
    achados: Sequence[Achado],
) -> ContaConferida:  # fmt: skip
    linhas = _linhas(fatura, calculo, achados)
    provadas = sum((x.esperado for x in linhas if x.situacao is Situacao.VERIFICADO), ZERO)
    outras = sum((x.esperado for x in linhas if x.situacao is not Situacao.VERIFICADO), ZERO)
    return ContaConferida(
        fatura_id=conta.id,
        arquivo_id=conta.arquivo_id,
        arquivo=arquivo,
        versao=conta.versao,
        competencia=fatura.competencia,
        leitura_anterior=fatura.leitura_anterior.isoformat(),
        leitura_atual=fatura.leitura_atual.isoformat(),
        total_impresso=calculo.total_impresso,
        soma_lancamentos=calculo.soma_lancamentos,
        diferenca_soma=calculo.diferenca_soma,
        total_esperado=provadas + outras,
        verificado=provadas,
        transcrito=outras,
        parcial=any(x.situacao is not Situacao.VERIFICADO for x in linhas),
        demanda_medida={
            m.posto: m.valor for m in fatura.medicoes if m.grandeza is Grandeza.DEMANDA_ATIVA
        },
        demanda_contratada=fatura.demanda_contratada,
        linhas=linhas,
    )


def _resumir(contas: Sequence[ContaConferida], achados: Sequence[AchadoNaConta]) -> Resumo:
    diferencas = [a.achado.diferenca or ZERO for a in achados if a.divergencia]
    falta = [a.achado.cobrado or ZERO for a in achados if not a.divergencia]
    linhas = [x for c in contas for x in c.linhas]
    total = sum((abs(x.cobrado) for x in linhas), ZERO)
    provado = sum((abs(x.cobrado) for x in linhas if x.situacao is Situacao.VERIFICADO), ZERO)
    if diferencas:
        passo = (
            "Abra cada item, compare com o PDF e leve à Light os que continuarem sem explicação. "
            "O relatório traz o cálculo pronto para anexar."
        )
    elif falta:
        passo = (
            "Nenhuma divergência no que deu para conferir. Veja abaixo os documentos que faltam."
        )
    else:
        passo = "Nenhuma divergência encontrada. Guarde o relatório com as contas."
    return Resumo(
        divergencias=len(diferencas),
        a_mais=sum((d for d in diferencas if d > 0), ZERO),
        a_menos=sum((d for d in diferencas if d < 0), ZERO),
        sem_verificacao=len(falta),
        valor_sem_verificacao=sum((abs(v) for v in falta), ZERO),
        total_impresso=sum((c.total_impresso for c in contas), ZERO),
        verificado_percentual=arredondar(
            provado / total * 100 if total else ZERO, Arredondamento.TRUNCAR, CENTAVO
        ),
        proximo_passo=passo,
    )


def _por_posto(analise: Analise) -> dict[str, dict[Posto, Decimal]]:
    return {
        mes: {Posto(p): Decimal(v) for p, v in postos.items()}
        for mes, postos in analise.demandas_por_posto.items()
    }


def _simular(
    analise: Analise, faturas: Sequence[Fatura], tabela: TabelaTarifaria,
    escolhido: Contrato | None = None, aumentos: Sequence[Decimal] = AUMENTOS,
) -> Simulacao:  # fmt: skip
    ano = janela_anual([f.competencia for f in faturas])
    usadas = [f for f in faturas if f.competencia in ano] if ano else list(faturas)
    return simular(usadas, tabela, _por_posto(analise), escolhido, aumentos)


def gerar(s: Session, usuario: uuid.UUID, analise_id: uuid.UUID) -> Resultado:
    """Devolve o resultado da versão atual. Só calcula se ainda não existir."""
    analise = analise_de(s, usuario, analise_id, travar=True)
    pronto = s.scalar(
        select(Resultado).where(
            Resultado.analise_id == analise.id,
            Resultado.versao_analise == analise.versao,
            Resultado.versao_regras == VERSAO_REGRAS,
        )
    )
    if pronto:
        return pronto
    contas = contas_prontas(s, analise)
    if not contas:
        raise ErroDeUso("sem_contas", "Confira pelo menos uma conta antes de ver o resultado.", 409)

    tabela = tarifas.carregar(s, analise.versao_tarifaria_id)
    usada = tarifas.descrever(s, analise.versao_tarifaria_id)
    medicoes = medicoes_da_analise(s, analise.id)
    nomes = {
        a.id: a.nome
        for a in s.execute(select(Arquivo.id, Arquivo.nome).where(Arquivo.analise_id == analise.id))
    }
    evidencias = _evidencias(s, [c.id for c, _ in contas])
    por_mes = {f.competencia: f for _, f in contas}

    conferidas: list[ContaConferida] = []
    achados: list[AchadoNaConta] = []
    calculos: list[tuple[ContaConferida, list[AchadoNaConta]]] = []
    for conta, fatura in contas:
        calculo = calcular(
            fatura, tabela, medicoes.do_periodo(fatura), por_mes.get(_anterior(fatura.competencia))
        )
        achou = auditar(fatura, calculo, tabela)
        arquivo = nomes.get(conta.arquivo_id) if conta.arquivo_id else None
        conferida = _conferir(conta, arquivo, fatura, calculo, achou)
        da_conta = [
            AchadoNaConta(
                id=f"{fatura.competencia}-{n}",
                competencia=fatura.competencia,
                fatura_id=conta.id,
                divergencia=a.divergencia,
                achado=a,
                evidencias=tuple(
                    evidencias[(conta.id, x)] for x in a.linhas if (conta.id, x) in evidencias
                ),
            )
            for n, a in enumerate(achou, 1)
        ]
        conferidas.append(conferida)
        achados += da_conta
        calculos.append((conferida, da_conta))

    # Primeiro o que diverge, do maior valor para o menor. Depois o que não deu para verificar.
    achados.sort(
        key=lambda a: (
            not a.divergencia,
            -abs(a.achado.diferenca or ZERO),
            -abs(a.achado.cobrado or ZERO),
            a.id,
        )
    )
    faturas = [f for _, f in contas]
    simulacao, motivo = None, None
    try:
        simulacao = _simular(analise, faturas, tabela)
    except (DadosInsuficientes, TarifaIndisponivel) as erro:
        motivo = str(erro)
    pendentes = s.scalars(
        select(ContaDeEnergia)
        .where(ContaDeEnergia.analise_id == analise.id, ContaDeEnergia.situacao != "PRONTA")
        .order_by(ContaDeEnergia.competencia, ContaDeEnergia.criada_em)
    ).all()
    meses = [f.competencia for f in faturas]
    ultima = faturas[-1]
    agora = datetime.now(UTC)
    conteudo = Conteudo(
        formato=FORMATO,
        gerado_em=agora.isoformat(timespec="seconds"),
        nome=analise.nome,
        distribuidora="Light",
        subgrupo=ultima.subgrupo.value,
        modalidade=ultima.modalidade.value,
        versao_regras=VERSAO_REGRAS,
        tarifas=TarifasUsadas(
            versao_id=usada.id,
            hash_tarifas=usada.hash_tarifas,
            hash_bandeiras=usada.hash_bandeiras,
            gerado_em=usada.gerado_em,
            vigente_ate=usada.vigente_ate,
        ),
        meses_conferidos=tuple(meses),
        meses_ausentes=meses_ausentes(meses),
        pendentes=tuple(
            Pendente(fatura_id=p.id, competencia=p.competencia, situacao=p.situacao,
                     motivo=p.motivo)
            for p in pendentes
        ),
        resumo=_resumir(conferidas, achados),
        achados=tuple(achados),
        contas=tuple(conferidas),
        simulacao=simulacao,
        simulacao_indisponivel=motivo,
        limitacoes=LIMITACOES,
    )  # fmt: skip
    dados = conteudo.model_dump(mode="json")
    ultimo = s.scalar(select(func.max(Resultado.numero)).where(Resultado.analise_id == analise.id))
    resultado = Resultado(
        id=uuid.uuid4(),
        analise_id=analise.id,
        numero=(ultimo or 0) + 1,
        versao_analise=analise.versao,
        versao_regras=VERSAO_REGRAS,
        versao_tarifaria_id=analise.versao_tarifaria_id,
        hash=_hash(dados),
        conteudo=dados,
        criado_em=agora,
    )
    s.add(resultado)
    s.flush()
    for conferida, da_conta in calculos:
        _guardar_calculo(s, resultado.id, conferida, da_conta)
    if simulacao:
        _guardar_simulacao(s, resultado.id, {}, simulacao)
    return resultado


def _hash(dados: dict[str, object]) -> str:
    """Impressão digital do conteúdo, sem a hora: mesmos dados, mesmo código."""
    base = {k: v for k, v in dados.items() if k != "gerado_em"}
    return hashlib.sha256(
        json.dumps(base, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()


def _anterior(competencia: str) -> str:
    ano, mes = int(competencia[:4]), int(competencia[5:])
    return f"{ano - 1}-12" if mes == 1 else f"{ano}-{mes - 1:02d}"


def _evidencias(s: Session, faturas: Sequence[uuid.UUID]) -> dict[tuple[uuid.UUID, int], Evidencia]:
    saida: dict[tuple[uuid.UUID, int], Evidencia] = {}
    caixas: dict[tuple[uuid.UUID, int], list[list[float]]] = defaultdict(list)
    for c in s.scalars(
        select(CampoLido).where(CampoLido.fatura_id.in_(faturas), CampoLido.linha > 0)
    ):
        chave = (c.fatura_id, c.linha)
        if c.caixa:
            caixas[chave].append(c.caixa)
        if c.nome == "descricao":
            saida[chave] = Evidencia(
                linha=c.linha, pagina=c.pagina, trecho=c.trecho or c.valor, caixa=None
            )
    for chave, lista in caixas.items():
        if chave in saida:
            x0, y0, x1, y1 = zip(*lista, strict=True)
            saida[chave].caixa = (min(x0), min(y0), max(x1), max(y1))
    return saida


def _guardar_calculo(
    s: Session, resultado: uuid.UUID, conta: ContaConferida, achados: Sequence[AchadoNaConta]
) -> None:
    calculo = CalculoDaConta(
        id=uuid.uuid4(),
        resultado_id=resultado,
        fatura_id=conta.fatura_id,
        versao_fatura=conta.versao,
        competencia=conta.competencia,
        total_impresso=conta.total_impresso,
        soma_lancamentos=conta.soma_lancamentos,
        total_esperado=conta.total_esperado,
        parcial=conta.parcial,
        itens=[x.model_dump(mode="json") for x in conta.linhas],
    )
    s.add(calculo)
    s.flush()
    s.add_all(
        AchadoDaConta(
            calculo_id=calculo.id,
            categoria=a.achado.categoria.value,
            causa=a.achado.causa.value,
            cobrado=a.achado.cobrado,
            esperado=a.achado.esperado,
            diferenca=a.achado.diferenca,
            detalhes=a.model_dump(mode="json"),
        )
        for a in achados
    )


def _guardar_simulacao(
    s: Session, resultado: uuid.UUID, parametros: dict[str, Any], simulacao: Simulacao
) -> None:
    s.add(
        CenarioSimulado(
            resultado_id=resultado,
            parametros=parametros,
            conteudo=simulacao.model_dump(mode="json"),
        )
    )


def resultado_de(s: Session, usuario: uuid.UUID, resultado_id: uuid.UUID) -> Resultado:
    achado = s.scalar(
        select(Resultado)
        .join(Analise, Resultado.analise_id == Analise.id)
        .where(Resultado.id == resultado_id, Analise.usuario_id == usuario)
    )
    if achado is None:
        raise nao_encontrado()
    return achado


def simular_cenario(
    s: Session,
    usuario: uuid.UUID,
    resultado_id: uuid.UUID,
    contrato: Contrato | None,
    aumentos: Sequence[Decimal],
) -> Simulacao:
    """Cenário escolhido pela pessoa, sobre os mesmos dados do resultado."""
    resultado = resultado_de(s, usuario, resultado_id)
    analise = analise_de(s, usuario, resultado.analise_id, travar=True)
    if resultado.versao_analise != analise.versao:
        raise ErroDeUso(
            "resultado_antigo", "Os dados mudaram. Atualize o resultado antes de simular.", 409
        )
    faturas = [f for _, f in contas_prontas(s, analise)]
    tabela = tarifas.carregar(s, resultado.versao_tarifaria_id)
    try:
        simulacao = _simular(analise, faturas, tabela, contrato, aumentos)
    except (DadosInsuficientes, TarifaIndisponivel) as erro:
        raise ErroDeUso("simulacao_indisponivel", str(erro), 409) from erro
    parametros = {
        "contrato": contrato.model_dump(mode="json") if contrato else None,
        "aumentos": [str(a) for a in aumentos],
    }
    _guardar_simulacao(s, resultado.id, parametros, simulacao)
    return simulacao
