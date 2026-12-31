from collections.abc import Iterator
from functools import cache

from sqlalchemy import Engine, MetaData, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from auditoria.nucleo.config import config


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


@cache
def motor_do_banco() -> Engine:
    return create_engine(
        config().banco_url.get_secret_value(),
        pool_pre_ping=True,
        pool_size=10,
        max_overflow=5,
        pool_timeout=10,
        connect_args={"options": "-c statement_timeout=30000 -c lock_timeout=10000"},
    )


@cache
def fabrica() -> sessionmaker[Session]:
    return sessionmaker(motor_do_banco(), expire_on_commit=False)


def sessao() -> Iterator[Session]:
    """Uma transação por requisição: confirma no fim, desfaz em qualquer erro."""
    with fabrica()() as s, s.begin():
        yield s
