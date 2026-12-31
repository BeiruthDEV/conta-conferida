"""Limite de uso por janela fixa, guardado no banco para valer em todos os processos."""

import hashlib
import time

from sqlalchemy import BigInteger, String, delete, func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Mapped, mapped_column

from auditoria.nucleo.banco import Base, fabrica
from auditoria.nucleo.erros import ErroDeUso


class Limite(Base):
    __tablename__ = "limite_de_uso"

    chave: Mapped[str] = mapped_column(String(64), primary_key=True)
    janela: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    contagem: Mapped[int]
    expira: Mapped[int] = mapped_column(BigInteger, index=True)


def consumir(acao: str, quem: str, maximo: int, segundos: int, quantidade: int = 1) -> None:
    """Conta em transação própria: uma tentativa que falha também gasta o limite."""
    agora = int(time.time())
    janela = agora // segundos
    chave = hashlib.sha256(f"{acao}|{quem}".encode()).hexdigest()
    with fabrica()() as s, s.begin():
        total = s.scalar(
            insert(Limite)
            .values(chave=chave, janela=janela, contagem=quantidade, expira=(janela + 1) * segundos)
            .on_conflict_do_update(
                index_elements=[Limite.chave, Limite.janela],
                set_={"contagem": Limite.contagem + quantidade},
            )
            .returning(Limite.contagem)
        )
    if total is not None and total > maximo:
        raise ErroDeUso(
            "muitas_tentativas",
            "Muitas tentativas em pouco tempo. Espere um pouco e tente de novo.",
            429,
            espera_s=(janela + 1) * segundos - agora,
        )


def limpar() -> None:
    with fabrica()() as s, s.begin():
        s.execute(delete(Limite).where(Limite.expira < func.extract("epoch", func.now())))
