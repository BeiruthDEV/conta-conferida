import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Numeric, String, func
from sqlalchemy import UniqueConstraint as Unico
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from auditoria.nucleo.banco import Base

VALOR = Numeric(14, 5)


class VersaoTarifaria(Base):
    """Uma importação. Nunca é alterada: atualizar cria outra versão."""

    __tablename__ = "versao_tarifaria"
    __table_args__ = (
        Unico("distribuidora", "hash_tarifas", "hash_bandeiras"),
        CheckConstraint("situacao IN ('VALIDA','EM_REVISAO')", name="situacao"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    distribuidora: Mapped[str] = mapped_column(String(40))
    hash_tarifas: Mapped[str] = mapped_column(String(64))
    hash_bandeiras: Mapped[str] = mapped_column(String(64))
    gerado_em: Mapped[str | None] = mapped_column(String(20))
    importada_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    situacao: Mapped[str] = mapped_column(String(12))
    linhas_lidas: Mapped[int]
    repetidas: Mapped[int]
    conflitos: Mapped[list[Any]] = mapped_column(JSONB)


class LinhaTarifa(Base):
    __tablename__ = "tarifa"
    __table_args__ = (
        Unico("versao_id", "subgrupo", "modalidade", "posto", "unidade", "inicio", "resolucao"),
        CheckConstraint("fim >= inicio", name="vigencia"),
        CheckConstraint("unidade IN ('kW','MWh')", name="unidade"),
        CheckConstraint("tusd >= 0 AND te >= 0", name="valores"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    versao_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("versao_tarifaria.id", ondelete="RESTRICT")
    )
    subgrupo: Mapped[str] = mapped_column(String(4))
    modalidade: Mapped[str] = mapped_column(String(20))
    posto: Mapped[str] = mapped_column(String(20))
    unidade: Mapped[str] = mapped_column(String(4))
    inicio: Mapped[date] = mapped_column(Date)
    fim: Mapped[date] = mapped_column(Date)
    tusd: Mapped[Decimal] = mapped_column(VALOR)
    te: Mapped[Decimal] = mapped_column(VALOR)
    resolucao: Mapped[str] = mapped_column(String(120))


class LinhaBandeira(Base):
    __tablename__ = "bandeira"
    __table_args__ = (CheckConstraint("adicional >= 0", name="valor"),)

    versao_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("versao_tarifaria.id", ondelete="RESTRICT"), primary_key=True
    )
    competencia: Mapped[str] = mapped_column(String(7), primary_key=True)
    nome: Mapped[str] = mapped_column(String(40))
    adicional: Mapped[Decimal] = mapped_column(VALOR)
