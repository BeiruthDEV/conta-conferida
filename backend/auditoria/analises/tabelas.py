"""Tabelas de análises. `usuario_id` não tem chave estrangeira: contas é outro módulo."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    func,
)
from sqlalchemy import UniqueConstraint as Unico
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from auditoria.nucleo.banco import Base

DINHEIRO = Numeric(16, 2)
MEDIDA = Numeric(16, 5)


def _id() -> Mapped[uuid.UUID]:
    return mapped_column(primary_key=True, default=uuid.uuid4)


def _agora() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


def _da_analise() -> Mapped[uuid.UUID]:
    return mapped_column(ForeignKey("analise.id", ondelete="CASCADE"), index=True)


def _da_fatura() -> Mapped[uuid.UUID]:
    return mapped_column(ForeignKey("fatura.id", ondelete="CASCADE"), index=True)


def _em(coluna: str, *valores: str) -> CheckConstraint:
    lista = ",".join(f"'{v}'" for v in valores)
    return CheckConstraint(f"{coluna} IN ({lista})", name=coluna)


class Unidade(Base):
    __tablename__ = "unidade"
    __table_args__ = (Unico("usuario_id", "codigo_hash"),)

    id: Mapped[uuid.UUID] = _id()
    usuario_id: Mapped[uuid.UUID] = mapped_column(index=True)
    # HMAC do número da instalação. O número em si não é guardado.
    codigo_hash: Mapped[str] = mapped_column(String(64))
    criada_em: Mapped[datetime] = _agora()


class Analise(Base):
    __tablename__ = "analise"
    __table_args__ = (Index("ix_analise_usuario_criada", "usuario_id", "criada_em"),)

    id: Mapped[uuid.UUID] = _id()
    usuario_id: Mapped[uuid.UUID]
    unidade_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("unidade.id", ondelete="SET NULL"), index=True
    )
    nome: Mapped[str] = mapped_column(String(80))
    # Sobe a cada correção. Um resultado vale só para a versão em que foi feito.
    versao: Mapped[int] = mapped_column(default=1)
    versao_tarifaria_id: Mapped[uuid.UUID]
    demandas_por_posto: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    criada_em: Mapped[datetime] = _agora()


class Arquivo(Base):
    __tablename__ = "arquivo"
    __table_args__ = (
        Unico("analise_id", "hash"),
        _em("situacao", "NA_FILA", "LENDO", "LIDO", "FALHOU"),
        Index("ix_arquivo_fila", "criado_em", postgresql_where="situacao IN ('NA_FILA','LENDO')"),
    )

    id: Mapped[uuid.UUID] = _id()
    analise_id: Mapped[uuid.UUID] = _da_analise()
    nome: Mapped[str] = mapped_column(String(120))
    hash: Mapped[str] = mapped_column(String(64))
    tamanho: Mapped[int]
    situacao: Mapped[str] = mapped_column(String(10), default="NA_FILA")
    problema: Mapped[str | None] = mapped_column(String(30))
    mensagem: Mapped[str | None] = mapped_column(String(300))
    tentativas: Mapped[int] = mapped_column(default=0)
    reservado_ate: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duracao_ms: Mapped[int | None]
    versao_leitura: Mapped[str | None] = mapped_column(String(10))
    criado_em: Mapped[datetime] = _agora()


class ContaDeEnergia(Base):
    __tablename__ = "fatura"
    __table_args__ = (
        _em("situacao", "REVISAR", "PRONTA", "REPETIDA", "OUTRA_UNIDADE", "FORA_DO_ESCOPO"),
        # Só uma conta válida por mês em cada análise.
        Index(
            "uq_fatura_mes_valido",
            "analise_id",
            "competencia",
            unique=True,
            postgresql_where="situacao IN ('REVISAR','PRONTA')",
        ),
    )

    id: Mapped[uuid.UUID] = _id()
    analise_id: Mapped[uuid.UUID] = _da_analise()
    arquivo_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("arquivo.id", ondelete="CASCADE"), index=True
    )
    pagina: Mapped[int | None]
    competencia: Mapped[str | None] = mapped_column(String(7))
    situacao: Mapped[str] = mapped_column(String(15))
    motivo: Mapped[str | None] = mapped_column(String(300))
    origem: Mapped[str] = mapped_column(String(10))
    layout: Mapped[str | None] = mapped_column(String(30))
    chave_hash: Mapped[str | None] = mapped_column(String(64))
    versao: Mapped[int] = mapped_column(default=1)
    criada_em: Mapped[datetime] = _agora()


class CampoLido(Base):
    __tablename__ = "campo"
    __table_args__ = (Unico("fatura_id", "linha", "nome"),)

    id: Mapped[uuid.UUID] = _id()
    fatura_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("fatura.id", ondelete="CASCADE"))
    linha: Mapped[int]  # 0 é o cabeçalho
    nome: Mapped[str] = mapped_column(String(60))
    valor_lido: Mapped[str | None] = mapped_column(String(200))
    valor: Mapped[str | None] = mapped_column(String(200))
    origem: Mapped[str] = mapped_column(String(10))
    pagina: Mapped[int | None]
    trecho: Mapped[str | None] = mapped_column(String(200))
    caixa: Mapped[list[float] | None] = mapped_column(JSONB)
    revisar: Mapped[bool] = mapped_column(Boolean)
    motivo: Mapped[str | None] = mapped_column(String(300))


class Revisao(Base):
    """Histórico de correções. Só cresce."""

    __tablename__ = "revisao"

    id: Mapped[uuid.UUID] = _id()
    fatura_id: Mapped[uuid.UUID] = _da_fatura()
    linha: Mapped[int]
    nome: Mapped[str] = mapped_column(String(60))
    valor_anterior: Mapped[str | None] = mapped_column(String(200))
    valor_novo: Mapped[str | None] = mapped_column(String(200))
    autor_id: Mapped[uuid.UUID]
    feita_em: Mapped[datetime] = _agora()


class MedicaoHoraria(Base):
    __tablename__ = "medicao_horaria"

    analise_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("analise.id", ondelete="CASCADE"), primary_key=True
    )
    fim: Mapped[str] = mapped_column(String(16), primary_key=True)
    posto: Mapped[str] = mapped_column(String(12))
    janela_capacitiva: Mapped[bool]
    ativa_kwh: Mapped[Decimal] = mapped_column(MEDIDA)
    reativa_kvarh: Mapped[Decimal] = mapped_column(MEDIDA)
    demanda_kw: Mapped[Decimal] = mapped_column(MEDIDA)


class Resultado(Base):
    """Fotografia imutável de uma versão da análise. A tela e o PDF leem daqui."""

    __tablename__ = "resultado"
    __table_args__ = (Unico("analise_id", "numero"),)

    id: Mapped[uuid.UUID] = _id()
    analise_id: Mapped[uuid.UUID] = _da_analise()
    numero: Mapped[int]
    versao_analise: Mapped[int]
    versao_regras: Mapped[str] = mapped_column(String(20))
    versao_tarifaria_id: Mapped[uuid.UUID]
    hash: Mapped[str] = mapped_column(String(64))
    conteudo: Mapped[dict[str, Any]] = mapped_column(JSONB)
    criado_em: Mapped[datetime] = _agora()


class CalculoDaConta(Base):
    __tablename__ = "calculo"
    __table_args__ = (Unico("resultado_id", "fatura_id"),)

    id: Mapped[uuid.UUID] = _id()
    resultado_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("resultado.id", ondelete="CASCADE"))
    # Reler um arquivo refaz as contas dele, mas o resultado antigo continua existindo.
    fatura_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("fatura.id", ondelete="SET NULL"), index=True
    )
    versao_fatura: Mapped[int]
    competencia: Mapped[str] = mapped_column(String(7))
    total_impresso: Mapped[Decimal] = mapped_column(DINHEIRO)
    soma_lancamentos: Mapped[Decimal] = mapped_column(DINHEIRO)
    total_esperado: Mapped[Decimal | None] = mapped_column(DINHEIRO)
    parcial: Mapped[bool]
    itens: Mapped[list[Any]] = mapped_column(JSONB)


class AchadoDaConta(Base):
    __tablename__ = "achado"

    id: Mapped[uuid.UUID] = _id()
    calculo_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("calculo.id", ondelete="CASCADE"), index=True
    )
    categoria: Mapped[str] = mapped_column(String(30))
    causa: Mapped[str] = mapped_column(String(40))
    cobrado: Mapped[Decimal | None] = mapped_column(DINHEIRO)
    esperado: Mapped[Decimal | None] = mapped_column(DINHEIRO)
    diferenca: Mapped[Decimal | None] = mapped_column(DINHEIRO)
    detalhes: Mapped[dict[str, Any]] = mapped_column(JSONB)


class CenarioSimulado(Base):
    __tablename__ = "simulacao"

    id: Mapped[uuid.UUID] = _id()
    resultado_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("resultado.id", ondelete="CASCADE"), index=True
    )
    parametros: Mapped[dict[str, Any]] = mapped_column(JSONB)
    conteudo: Mapped[dict[str, Any]] = mapped_column(JSONB)
    texto: Mapped[str | None] = mapped_column(Text)
    criada_em: Mapped[datetime] = _agora()
