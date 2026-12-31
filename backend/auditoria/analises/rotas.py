"""API das análises. Números sempre em texto decimal; nenhuma resposta usa ponto flutuante."""

import base64
import binascii
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, File, Query, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import case, func, select, tuple_
from sqlalchemy.orm import Session

from auditoria import tarifas
from auditoria.analises import guarda, servico
from auditoria.analises.medicoes import ler_medicoes
from auditoria.analises.meses import janela_anual, meses_ausentes
from auditoria.analises.resultado import Conteudo, gerar, resultado_de, simular_cenario
from auditoria.analises.tabelas import (
    Analise,
    Arquivo,
    CampoLido,
    ContaDeEnergia,
    MedicaoHoraria,
    Resultado,
    Revisao,
)
from auditoria.contas import Banco, UsuarioAtual
from auditoria.motor.calculo import DISTRIBUIDORA_V1, Contrato
from auditoria.motor.numeros import ZERO, Numero
from auditoria.motor.simulacao import MESES, Simulacao
from auditoria.motor.tipos import Competencia, Modalidade, Posto
from auditoria.nucleo.config import config
from auditoria.nucleo.erros import ErroDeUso, nao_encontrado
from auditoria.nucleo.limite import consumir

roteador = APIRouter(prefix="/api")


class Entrada(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --- Análises ---


class NovaAnalise(Entrada):
    nome: str = Field(default="Minhas contas", min_length=1, max_length=80)


class AnaliseResumida(BaseModel):
    id: uuid.UUID
    nome: str
    criada_em: datetime
    meses: int


class PaginaDeAnalises(BaseModel):
    itens: list[AnaliseResumida]
    proximo: str | None


class ArquivoNaTela(BaseModel):
    id: uuid.UUID
    nome: str
    situacao: str
    problema: str | None
    mensagem: str | None


class FaturaNaLista(BaseModel):
    id: uuid.UUID
    arquivo_id: uuid.UUID | None
    competencia: str | None
    situacao: str
    motivo: str | None
    origem: str
    a_conferir: int


class ResultadoNaLista(BaseModel):
    id: uuid.UUID
    numero: int
    criado_em: datetime
    atual: bool


class Progresso(BaseModel):
    recebidos: int
    necessarios: int
    ausentes: list[str]
    ano_completo: bool


class AnaliseNaTela(BaseModel):
    id: uuid.UUID
    nome: str
    criada_em: datetime
    versao: int
    modalidade: str | None
    arquivos: list[ArquivoNaTela]
    faturas: list[FaturaNaLista]
    progresso: Progresso
    resultados: list[ResultadoNaLista]
    horas_de_medicao: int
    demandas_por_posto: dict[str, dict[str, str]]
    tarifas_desatualizadas: bool
    tarifas_ate: str


def _cursor(a: Analise) -> str:
    return base64.urlsafe_b64encode(f"{a.criada_em.isoformat()}|{a.id}".encode()).decode()


def _abrir_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        quando, qual = base64.urlsafe_b64decode(cursor.encode()).decode().split("|")
        return datetime.fromisoformat(quando), uuid.UUID(qual)
    except (binascii.Error, ValueError) as erro:
        raise ErroDeUso("cursor_invalido", "Recarregue a lista.", 422) from erro


@roteador.get("/analises", tags=["Análises"])
def listar(
    s: Banco,
    usuario: UsuarioAtual,
    limite: Annotated[int, Query(ge=1, le=50)] = 20,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
) -> PaginaDeAnalises:
    consulta = select(Analise).where(Analise.usuario_id == usuario)
    if cursor:
        consulta = consulta.where(tuple_(Analise.criada_em, Analise.id) < _abrir_cursor(cursor))
    achadas = s.scalars(
        consulta.order_by(Analise.criada_em.desc(), Analise.id.desc()).limit(limite + 1)
    ).all()
    pagina = achadas[:limite]
    meses = dict(
        s.execute(
            select(ContaDeEnergia.analise_id, func.count())
            .where(
                ContaDeEnergia.analise_id.in_([a.id for a in pagina]),
                ContaDeEnergia.situacao.in_(servico.VALIDAS),
            )
            .group_by(ContaDeEnergia.analise_id)
        ).all()
    )
    return PaginaDeAnalises(
        itens=[
            AnaliseResumida(id=a.id, nome=a.nome, criada_em=a.criada_em, meses=meses.get(a.id, 0))
            for a in pagina
        ],
        proximo=_cursor(pagina[-1]) if len(achadas) > limite else None,
    )


@roteador.post("/analises", status_code=201, tags=["Análises"])
def criar(dados: NovaAnalise, s: Banco, usuario: UsuarioAtual) -> AnaliseNaTela:
    consumir("analise", str(usuario), 30, 3600)
    return _na_tela(s, servico.criar_analise(s, usuario, dados.nome))


@roteador.get("/analises/{analise_id}", tags=["Análises"])
def ver(analise_id: uuid.UUID, s: Banco, usuario: UsuarioAtual) -> AnaliseNaTela:
    return _na_tela(s, servico.analise_de(s, usuario, analise_id))


@roteador.patch("/analises/{analise_id}", tags=["Análises"])
def renomear(
    analise_id: uuid.UUID, dados: NovaAnalise, s: Banco, usuario: UsuarioAtual
) -> AnaliseNaTela:
    analise = servico.analise_de(s, usuario, analise_id, travar=True)
    analise.nome = dados.nome.strip() or analise.nome
    return _na_tela(s, analise)


@roteador.delete("/analises/{analise_id}", status_code=204, tags=["Análises"])
def apagar(analise_id: uuid.UUID, s: Banco, usuario: UsuarioAtual) -> None:
    """Apaga a análise, os PDFs, as contas, os resultados e os relatórios."""
    servico.apagar_analise(s, usuario, analise_id)


@roteador.post("/analises/{analise_id}/tarifas", tags=["Análises"])
def usar_tarifas_novas(analise_id: uuid.UUID, s: Banco, usuario: UsuarioAtual) -> AnaliseNaTela:
    """Passa a usar a tabela mais recente. Resultados anteriores continuam como estavam."""
    servico.atualizar_tarifas(s, usuario, analise_id)
    return _na_tela(s, servico.analise_de(s, usuario, analise_id))


def _na_tela(s: Session, a: Analise) -> AnaliseNaTela:
    arquivos = s.scalars(
        select(Arquivo).where(Arquivo.analise_id == a.id).order_by(Arquivo.criado_em, Arquivo.id)
    ).all()
    contas = s.scalars(
        select(ContaDeEnergia)
        .where(ContaDeEnergia.analise_id == a.id)
        .order_by(ContaDeEnergia.competencia, ContaDeEnergia.criada_em)
    ).all()
    ids = [c.id for c in contas]
    pendentes = dict(
        s.execute(
            select(CampoLido.fatura_id, func.sum(case((CampoLido.revisar, 1), else_=0)))
            .where(CampoLido.fatura_id.in_(ids))
            .group_by(CampoLido.fatura_id)
        ).all()
    )
    modalidade = s.scalar(
        select(CampoLido.valor)
        .join(ContaDeEnergia, CampoLido.fatura_id == ContaDeEnergia.id)
        .where(
            ContaDeEnergia.analise_id == a.id,
            ContaDeEnergia.situacao.in_(servico.VALIDAS),
            CampoLido.linha == 0,
            CampoLido.nome == "modalidade",
        )
        .order_by(ContaDeEnergia.competencia.desc())
        .limit(1)
    )
    resultados = s.execute(
        select(Resultado.id, Resultado.numero, Resultado.criado_em, Resultado.versao_analise)
        .where(Resultado.analise_id == a.id)
        .order_by(Resultado.numero.desc())
        .limit(50)
    ).all()
    meses = [c.competencia for c in contas if c.situacao in servico.VALIDAS and c.competencia]
    atual = tarifas.versao_atual(s, DISTRIBUIDORA_V1)
    return AnaliseNaTela(
        id=a.id,
        nome=a.nome,
        criada_em=a.criada_em,
        versao=a.versao,
        modalidade=modalidade,
        arquivos=[
            ArquivoNaTela(
                id=x.id, nome=x.nome, situacao=x.situacao, problema=x.problema, mensagem=x.mensagem
            )
            for x in arquivos
        ],
        faturas=[
            FaturaNaLista(
                id=c.id,
                arquivo_id=c.arquivo_id,
                competencia=c.competencia,
                situacao=c.situacao,
                motivo=c.motivo,
                origem=c.origem,
                a_conferir=pendentes.get(c.id, 0),
            )
            for c in contas
        ],
        progresso=Progresso(
            recebidos=len(meses),
            necessarios=MESES,
            ausentes=list(meses_ausentes(meses)),
            ano_completo=bool(janela_anual(meses)),
        ),
        resultados=[
            ResultadoNaLista(
                id=r.id, numero=r.numero, criado_em=r.criado_em, atual=r.versao_analise == a.versao
            )
            for r in resultados
        ],
        horas_de_medicao=s.scalar(
            select(func.count()).where(MedicaoHoraria.analise_id == a.id)
        ) or 0,
        demandas_por_posto=a.demandas_por_posto,
        tarifas_desatualizadas=atual is not None and atual != a.versao_tarifaria_id,
        tarifas_ate=tarifas.descrever(s, a.versao_tarifaria_id).vigente_ate,
    )  # fmt: skip


# --- Arquivos ---


@roteador.post("/analises/{analise_id}/arquivos", status_code=202, tags=["Arquivos"])
def enviar(
    analise_id: uuid.UUID, arquivo: Annotated[UploadFile, File()], s: Banco, usuario: UsuarioAtual
) -> ArquivoNaTela:
    """Recebe um PDF e põe na fila de leitura. Envie um por vez: um ruim não afeta os outros."""
    consumir("envio", str(usuario), 300, 3600)
    maximo = config().limite_arquivo_mb * 1024 * 1024
    dados = arquivo.file.read(maximo + 1)
    if len(dados) > maximo:
        raise ErroDeUso(
            "arquivo_grande", f"O limite é de {config().limite_arquivo_mb} MB por arquivo.", 413
        )
    analise = servico.analise_de(s, usuario, analise_id, travar=True)
    novo, recusa = servico.receber_arquivo(s, analise, arquivo.filename or "conta.pdf", dados)
    if novo is None:
        raise ErroDeUso("arquivo_recusado", recusa or "Arquivo recusado.", 422)
    return ArquivoNaTela(
        id=novo.id, nome=novo.nome, situacao=novo.situacao, problema=None, mensagem=None
    )


@roteador.post("/arquivos/{arquivo_id}/reprocessar", status_code=202, tags=["Arquivos"])
def reler(arquivo_id: uuid.UUID, s: Banco, usuario: UsuarioAtual) -> None:
    """Lê de novo só este arquivo."""
    consumir("releitura", str(usuario), 60, 3600)
    servico.reprocessar(s, usuario, arquivo_id)


@roteador.delete("/arquivos/{arquivo_id}", status_code=204, tags=["Arquivos"])
def apagar_arquivo(arquivo_id: uuid.UUID, s: Banco, usuario: UsuarioAtual) -> None:
    """Apaga o PDF, as contas lidas dele e os resultados que as usaram."""
    servico.apagar_arquivo(s, usuario, arquivo_id)


_PRIVADO = {"Cache-Control": "private, no-store"}


@roteador.get("/arquivos/{arquivo_id}/original", tags=["Arquivos"])
def baixar(arquivo_id: uuid.UUID, s: Banco, usuario: UsuarioAtual) -> Response:
    arquivo = servico.arquivo_de(s, usuario, arquivo_id)
    return Response(
        guarda.ler(arquivo.id),
        media_type="application/pdf",
        headers={**_PRIVADO, "Content-Disposition": 'attachment; filename="conta.pdf"'},
    )


@roteador.get("/arquivos/{arquivo_id}/paginas/{pagina}", tags=["Arquivos"])
def ver_pagina(arquivo_id: uuid.UUID, pagina: int, s: Banco, usuario: UsuarioAtual) -> FileResponse:
    """Imagem da página, para mostrar o trecho ao lado do campo."""
    lugar = guarda.lugar_da_pagina(servico.arquivo_de(s, usuario, arquivo_id).id, pagina)
    if not 1 <= pagina <= config().limite_paginas or not lugar.is_file():
        raise nao_encontrado()
    return FileResponse(lugar, media_type="image/png", headers=_PRIVADO)


# --- Contas de energia (faturas) ---


class CampoNaTela(BaseModel):
    linha: int
    nome: str
    valor: str | None
    valor_lido: str | None
    origem: str
    pagina: int | None
    trecho: str | None
    caixa: list[float] | None
    revisar: bool
    motivo: str | None


class FaturaNaTela(BaseModel):
    id: uuid.UUID
    analise_id: uuid.UUID
    arquivo_id: uuid.UUID | None
    pagina: int | None
    competencia: str | None
    situacao: str
    motivo: str | None
    origem: str
    versao: int
    campos: list[CampoNaTela]
    problemas: list[str]
    # Soma dos lançamentos contra o total impresso, já calculada aqui.
    soma: Numero | None
    total: Numero | None
    diferenca: Numero | None


class Mudanca(Entrada):
    linha: int = Field(ge=0, le=servico.MAXIMO_LINHAS)
    nome: str = Field(max_length=60)
    valor: str | None = Field(max_length=200)


class Correcao(Entrada):
    versao: int = Field(ge=1)
    campos: list[Mudanca] = Field(min_length=1, max_length=1500)


class NovaFatura(Entrada):
    campos: list[Mudanca] = Field(min_length=1, max_length=1500)


def _fatura(s: Session, conta: ContaDeEnergia) -> FaturaNaTela:
    campos = s.scalars(
        select(CampoLido)
        .where(CampoLido.fatura_id == conta.id)
        .order_by(CampoLido.linha, CampoLido.nome)
    ).all()
    por_linha: dict[int, dict[str, str | None]] = {}
    for c in campos:
        por_linha.setdefault(c.linha, {})[c.nome] = c.valor
    soma = sum(
        (
            Decimal(v)
            for n, x in por_linha.items()
            if n and x.get("composicao") != "INFORMATIVO" and (v := x.get("valor"))
        ),
        ZERO,
    )
    impresso = por_linha.get(0, {}).get("total_impresso")
    total = Decimal(impresso) if impresso else None
    return FaturaNaTela(
        id=conta.id,
        analise_id=conta.analise_id,
        arquivo_id=conta.arquivo_id,
        pagina=conta.pagina,
        competencia=conta.competencia,
        situacao=conta.situacao,
        motivo=conta.motivo,
        origem=conta.origem,
        versao=conta.versao,
        campos=[
            CampoNaTela(
                linha=c.linha, nome=c.nome, valor=c.valor, valor_lido=c.valor_lido,
                origem=c.origem, pagina=c.pagina, trecho=c.trecho, caixa=c.caixa,
                revisar=c.revisar, motivo=c.motivo,
            )
            for c in campos
        ],
        problemas=servico.problemas_da_conta(s, conta),
        soma=soma,
        total=total,
        diferenca=soma - total if total is not None else None,
    )  # fmt: skip


@roteador.post("/analises/{analise_id}/faturas", status_code=201, tags=["Contas de energia"])
def digitar(
    analise_id: uuid.UUID, dados: NovaFatura, s: Banco, usuario: UsuarioAtual
) -> FaturaNaTela:
    """Conta digitada à mão, sem PDF."""
    consumir("fatura-digitada", str(usuario), 120, 3600)
    valores = [(c.linha, c.nome, c.valor) for c in dados.campos]
    return _fatura(s, servico.digitar_conta(s, usuario, analise_id, valores))


@roteador.get("/faturas/{fatura_id}", tags=["Contas de energia"])
def ver_fatura(fatura_id: uuid.UUID, s: Banco, usuario: UsuarioAtual) -> FaturaNaTela:
    return _fatura(s, servico.conta_de(s, usuario, fatura_id)[1])


@roteador.patch("/faturas/{fatura_id}", tags=["Contas de energia"])
def corrigir(
    fatura_id: uuid.UUID, dados: Correcao, s: Banco, usuario: UsuarioAtual
) -> FaturaNaTela:
    """Corrige ou confirma campos. Guarda valor anterior, novo, autor e data."""
    mudancas = [(c.linha, c.nome, c.valor) for c in dados.campos]
    return _fatura(s, servico.corrigir(s, usuario, fatura_id, dados.versao, mudancas))


@roteador.post("/faturas/{fatura_id}/mesma-unidade", tags=["Contas de energia"])
def confirmar_unidade(fatura_id: uuid.UUID, s: Banco, usuario: UsuarioAtual) -> FaturaNaTela:
    """Inclui uma conta que ficou de fora porque o número da instalação não bateu."""
    return _fatura(s, servico.confirmar_unidade(s, usuario, fatura_id))


@roteador.delete("/faturas/{fatura_id}", status_code=204, tags=["Contas de energia"])
def apagar_fatura(fatura_id: uuid.UUID, s: Banco, usuario: UsuarioAtual) -> None:
    servico.apagar_conta(s, usuario, fatura_id)


@roteador.delete("/faturas/{fatura_id}/linhas/{linha}", tags=["Contas de energia"])
def apagar_linha(
    fatura_id: uuid.UUID,
    linha: int,
    versao: Annotated[int, Query(ge=1)],
    s: Banco,
    usuario: UsuarioAtual,
) -> FaturaNaTela:
    return _fatura(s, servico.apagar_linha(s, usuario, fatura_id, versao, linha))


class RevisaoNaTela(BaseModel):
    linha: int
    nome: str
    valor_anterior: str | None
    valor_novo: str | None
    feita_em: datetime


@roteador.get("/faturas/{fatura_id}/revisoes", tags=["Contas de energia"])
def ver_revisoes(fatura_id: uuid.UUID, s: Banco, usuario: UsuarioAtual) -> list[RevisaoNaTela]:
    """Últimas correções desta conta. Só a pessoa dona pode corrigir, então ela é a autora."""
    _, conta = servico.conta_de(s, usuario, fatura_id)
    achadas = s.scalars(
        select(Revisao)
        .where(Revisao.fatura_id == conta.id)
        .order_by(Revisao.feita_em.desc(), Revisao.id)
        .limit(200)
    )
    return [
        RevisaoNaTela(
            linha=r.linha,
            nome=r.nome,
            valor_anterior=r.valor_anterior,
            valor_novo=r.valor_novo,
            feita_em=r.feita_em,
        )
        for r in achadas
    ]


# --- Dados complementares ---


class HorasRecebidas(BaseModel):
    horas: int


@roteador.put("/analises/{analise_id}/medicoes", tags=["Dados complementares"])
def enviar_medicoes(
    analise_id: uuid.UUID, arquivo: Annotated[UploadFile, File()], s: Banco, usuario: UsuarioAtual
) -> HorasRecebidas:
    """CSV de medições por hora, no formato de docs/medicoes.md. Substitui o anterior."""
    consumir("medicoes", str(usuario), 60, 3600)
    dados = arquivo.file.read(2 * 1024 * 1024 + 1)
    if len(dados) > 2 * 1024 * 1024:
        raise ErroDeUso("arquivo_grande", "O limite é de 2 MB para as medições.", 413)
    total = servico.guardar_medicoes(s, usuario, analise_id, ler_medicoes(dados))
    return HorasRecebidas(horas=total)


Kw = Annotated[str, Field(pattern=r"^\d{1,6}(\.\d{1,3})?$")]


class MaximasDoMes(Entrada):
    PONTA: Kw
    FORA_PONTA: Kw


class Demandas(Entrada):
    meses: dict[Competencia, MaximasDoMes] = Field(max_length=60)


@roteador.put("/analises/{analise_id}/demandas", status_code=204, tags=["Dados complementares"])
def enviar_demandas(
    analise_id: uuid.UUID, dados: Demandas, s: Banco, usuario: UsuarioAtual
) -> None:
    """Maior demanda na ponta e fora de ponta de cada mês. Serve para simular a Azul."""
    servico.guardar_demandas(
        s, usuario, analise_id, {m: v.model_dump() for m, v in dados.meses.items()}
    )


# --- Resultados ---


class ResultadoNaTela(BaseModel):
    id: uuid.UUID
    analise_id: uuid.UUID
    numero: int
    criado_em: datetime
    atual: bool
    codigo: str
    conteudo: Conteudo


def _resultado(s: Session, usuario: uuid.UUID, r: Resultado) -> ResultadoNaTela:
    analise = servico.analise_de(s, usuario, r.analise_id)
    return ResultadoNaTela(
        id=r.id,
        analise_id=r.analise_id,
        numero=r.numero,
        criado_em=r.criado_em,
        atual=r.versao_analise == analise.versao,
        codigo=r.hash[:12],
        conteudo=Conteudo.model_validate(r.conteudo),
    )


@roteador.post("/analises/{analise_id}/resultados", tags=["Resultados"])
def calcular(analise_id: uuid.UUID, s: Banco, usuario: UsuarioAtual) -> ResultadoNaTela:
    """Resultado da versão atual. Repetir o pedido devolve o mesmo resultado."""
    consumir("resultado", str(usuario), 120, 3600)
    return _resultado(s, usuario, gerar(s, usuario, analise_id))


@roteador.get("/resultados/{resultado_id}", tags=["Resultados"])
def ver_resultado(resultado_id: uuid.UUID, s: Banco, usuario: UsuarioAtual) -> ResultadoNaTela:
    return _resultado(s, usuario, resultado_de(s, usuario, resultado_id))


Percentual = Annotated[str, Field(pattern=r"^\d{1,3}(\.\d)?$")]


class PedidoDeSimulacao(Entrada):
    modalidade: Literal["VERDE", "AZUL"]
    demanda: dict[Posto, Kw] = Field(min_length=1, max_length=2)
    aumentos: list[Percentual] = Field(default=["5", "10", "20"], min_length=1, max_length=4)


@roteador.post("/resultados/{resultado_id}/simulacoes", tags=["Resultados"])
def simular(
    resultado_id: uuid.UUID, dados: PedidoDeSimulacao, s: Banco, usuario: UsuarioAtual
) -> Simulacao:
    """Testa uma demanda ou modalidade escolhida sobre os 12 meses do resultado."""
    consumir("simulacao", str(usuario), 120, 3600)
    esperados = {Posto.UNICO} if dados.modalidade == "VERDE" else {Posto.PONTA, Posto.FORA_PONTA}
    if set(dados.demanda) != esperados:
        raise ErroDeUso("demanda_invalida", "Informe a demanda de cada horário do contrato.", 422)
    contrato = Contrato(
        modalidade=Modalidade(dados.modalidade),
        demanda={p: Decimal(v) for p, v in dados.demanda.items()},
    )
    aumentos = sorted({Decimal(a) for a in dados.aumentos})
    if any(not 0 < a <= 100 for a in aumentos):
        raise ErroDeUso("aumento_invalido", "Use aumentos entre 0,1% e 100%.", 422)
    return simular_cenario(s, usuario, resultado_id, contrato, aumentos)
