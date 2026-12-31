"""Arquivos privados em disco. O nome é um código aleatório, nunca o nome enviado."""

import logging
import os
import uuid
from collections.abc import Sequence
from pathlib import Path

from sqlalchemy import event
from sqlalchemy.orm import Session

from auditoria.nucleo.config import config

registro = logging.getLogger(__name__)


def _lugar(arquivo_id: uuid.UUID) -> Path:
    return config().pasta_arquivos / arquivo_id.hex[:2] / arquivo_id.hex


def gravar(s: Session, arquivo_id: uuid.UUID, dados: bytes) -> None:
    lugar = _lugar(arquivo_id)
    lugar.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    provisorio = lugar.with_suffix(".parte")
    with provisorio.open("wb") as f:
        f.write(dados)
        f.flush()
        os.fsync(f.fileno())
    provisorio.replace(lugar)

    @event.listens_for(s, "after_rollback", once=True)
    def _desfazer(_: Session) -> None:
        lugar.unlink(missing_ok=True)


def ler(arquivo_id: uuid.UUID) -> bytes:
    return _lugar(arquivo_id).read_bytes()


def lugar_da_pagina(arquivo_id: uuid.UUID, pagina: int) -> Path:
    """Imagem que o worker desenhou. A API nunca abre o PDF."""
    return _lugar(arquivo_id).with_suffix(f".{pagina}.png")


def gravar_paginas(arquivo_id: uuid.UUID, paginas: dict[int, bytes]) -> None:
    for pagina, png in paginas.items():
        lugar_da_pagina(arquivo_id, pagina).write_bytes(png)


def _apagar(arquivo_id: uuid.UUID) -> None:
    lugar = _lugar(arquivo_id)
    for derivado in (lugar, *lugar.parent.glob(f"{lugar.name}.*")):
        derivado.unlink(missing_ok=True)


def apagar_ao_confirmar(s: Session, arquivos: Sequence[uuid.UUID]) -> None:
    """Só apaga do disco depois que o banco confirmou a exclusão."""

    @event.listens_for(s, "after_commit", once=True)
    def _confirmado(_: Session) -> None:
        for arquivo_id in arquivos:
            _apagar(arquivo_id)


def recolher_orfaos(conhecidos: set[str], idade_minima_s: float, agora: float) -> int:
    """Remove arquivos sem registro no banco, deixados por uma queda no meio do envio."""
    total = 0
    for lugar in config().pasta_arquivos.glob("??/*"):
        if (
            lugar.name.split(".")[0] not in conhecidos
            and agora - lugar.stat().st_mtime > idade_minima_s
        ):
            lugar.unlink(missing_ok=True)
            total += 1
    return total
