"""Guarda e recupera versões da tabela oficial. Uma versão gravada nunca muda."""

import uuid
from dataclasses import dataclass

from sqlalchemy import insert, select
from sqlalchemy.orm import Session

from auditoria.motor.tabela import TabelaTarifaria
from auditoria.motor.tipos import Bandeira, Tarifa
from auditoria.tarifas.importador import TabelaImportada
from auditoria.tarifas.tabelas import LinhaBandeira, LinhaTarifa, VersaoTarifaria


@dataclass(frozen=True)
class Versao:
    id: uuid.UUID
    distribuidora: str
    hash_tarifas: str
    hash_bandeiras: str
    gerado_em: str | None
    situacao: str
    vigente_ate: str


def gravar(s: Session, dados: TabelaImportada) -> tuple[uuid.UUID, bool]:
    """Devolve (versão, é nova). Repetir a importação do mesmo arquivo não cria nada."""
    igual = s.scalar(
        select(VersaoTarifaria.id).where(
            VersaoTarifaria.distribuidora == dados.distribuidora,
            VersaoTarifaria.hash_tarifas == dados.hash_tarifas,
            VersaoTarifaria.hash_bandeiras == dados.hash_bandeiras,
        )
    )
    if igual is not None:
        return igual, False
    versao = VersaoTarifaria(
        id=uuid.uuid4(),
        distribuidora=dados.distribuidora,
        hash_tarifas=dados.hash_tarifas,
        hash_bandeiras=dados.hash_bandeiras,
        gerado_em=dados.gerado_em.isoformat(),
        # Sobreposição ambígua não entra em uso sem uma pessoa olhar.
        situacao="EM_REVISAO" if dados.conflitos else "VALIDA",
        linhas_lidas=dados.linhas_lidas,
        repetidas=dados.repetidas,
        conflitos=[c.model_dump(mode="json") for c in dados.conflitos],
    )
    s.add(versao)
    s.flush()
    s.execute(
        insert(LinhaTarifa),
        [{"id": uuid.uuid4(), "versao_id": versao.id, **t.model_dump()} for t in dados.tarifas],
    )
    s.execute(
        insert(LinhaBandeira),
        [{"versao_id": versao.id, **b.model_dump()} for b in dados.bandeiras],
    )
    return versao.id, True


def versao_atual(s: Session, distribuidora: str) -> uuid.UUID | None:
    return s.scalar(
        select(VersaoTarifaria.id)
        .where(VersaoTarifaria.distribuidora == distribuidora, VersaoTarifaria.situacao == "VALIDA")
        .order_by(VersaoTarifaria.importada_em.desc())
        .limit(1)
    )


def descrever(s: Session, versao_id: uuid.UUID) -> Versao:
    v = s.get_one(VersaoTarifaria, versao_id)
    fim = s.scalars(
        select(LinhaTarifa.fim)
        .where(LinhaTarifa.versao_id == versao_id)
        .order_by(LinhaTarifa.fim.desc())
        .limit(1)
    ).one()
    return Versao(
        id=v.id,
        distribuidora=v.distribuidora,
        hash_tarifas=v.hash_tarifas,
        hash_bandeiras=v.hash_bandeiras,
        gerado_em=v.gerado_em,
        situacao=v.situacao,
        vigente_ate=fim.isoformat(),
    )


def carregar(s: Session, versao_id: uuid.UUID) -> TabelaTarifaria:
    v = s.get_one(VersaoTarifaria, versao_id)
    campos = ("subgrupo", "modalidade", "posto", "unidade", "inicio", "fim", "tusd", "te",
              "resolucao")  # fmt: skip
    tarifas = s.scalars(
        select(LinhaTarifa)
        .where(LinhaTarifa.versao_id == versao_id)
        .order_by(LinhaTarifa.inicio, LinhaTarifa.id)
    )
    bandeiras = s.scalars(
        select(LinhaBandeira)
        .where(LinhaBandeira.versao_id == versao_id)
        .order_by(LinhaBandeira.competencia)
    )
    return TabelaTarifaria(
        distribuidora=v.distribuidora,
        versao=v.hash_tarifas,
        tarifas=tuple(Tarifa(**{c: getattr(t, c) for c in campos}) for t in tarifas),
        bandeiras=tuple(
            Bandeira(competencia=b.competencia, nome=b.nome, adicional=b.adicional)
            for b in bandeiras
        ),
    )
