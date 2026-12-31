"""Log em JSON, uma linha por evento. Só entram os campos permitidos."""

import json
import logging
import sys
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

requisicao: ContextVar[str | None] = ContextVar("requisicao", default=None)

# Lista fechada: nada de conteúdo de conta, e-mail, nome de arquivo, valor ou credencial.
PERMITIDOS = frozenset(
    {
        "causa", "codigo", "duracao_ms", "metodo", "rota", "usuario_id", "arquivo_id",
        "analise_id", "situacao", "paginas", "contas", "tentativa", "versao", "quantidade",
    }
)  # fmt: skip


class Formato(logging.Formatter):
    def __init__(self, servico: str) -> None:
        super().__init__()
        self.servico = servico

    def format(self, record: logging.LogRecord) -> str:
        saida: dict[str, Any] = {
            "ts": datetime.now(UTC).isoformat(timespec="milliseconds"),
            "nivel": record.levelname,
            "servico": self.servico,
            "evento": record.getMessage(),
            "request_id": requisicao.get(),
        }
        dados = getattr(record, "dados", None)
        if isinstance(dados, dict):
            saida |= {k: v for k, v in dados.items() if k in PERMITIDOS}
        if record.exc_info and record.exc_info[0]:
            # Só o tipo e o lugar: a mensagem de uma exceção pode carregar dados da conta.
            tb = record.exc_info[2]
            while tb and tb.tb_next:
                tb = tb.tb_next
            saida["erro"] = record.exc_info[0].__name__
            if tb:
                saida["onde"] = f"{tb.tb_frame.f_globals.get('__name__')}:{tb.tb_lineno}"
        return json.dumps(saida, ensure_ascii=False)


def configurar(servico: str) -> None:
    saida = logging.StreamHandler(sys.stdout)
    saida.setFormatter(Formato(servico))
    logging.basicConfig(level=logging.INFO, handlers=[saida], force=True)
    for ruidoso in ("httpx", "httpcore", "uvicorn.access", "alembic", "pdfminer"):
        logging.getLogger(ruidoso).setLevel(logging.WARNING)
