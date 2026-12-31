"""Monta a API. Uso: uvicorn auditoria.web.app:criar_app --factory"""

import logging

from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException

from auditoria import analises, contas, relatorio
from auditoria.contas import Banco, UsuarioAtual
from auditoria.nucleo.config import config
from auditoria.nucleo.erros import ErroDeUso
from auditoria.nucleo.limite import consumir
from auditoria.nucleo.registro import configurar
from auditoria.web.portaria import Portaria, resposta_de_erro

registro = logging.getLogger(__name__)
geral = APIRouter()


class Exclusao(BaseModel):
    model_config = ConfigDict(extra="forbid")

    senha: str = Field(max_length=200)


@geral.post("/api/eu/exclusao", status_code=204, tags=["Acesso"])
def excluir_conta(dados: Exclusao, s: Banco, usuario: UsuarioAtual, resposta: Response) -> None:
    """Apaga a conta da pessoa e tudo o que é dela: PDFs, dados lidos e relatórios."""
    consumir("exclusao", str(usuario), 5, 900)
    contas.exigir_senha(s, usuario, dados.senha)
    analises.apagar_do_usuario(s, usuario)
    contas.apagar_usuario(s, usuario)
    resposta.delete_cookie("sessao", path="/", secure=True, httponly=True, samesite="strict")


@geral.get("/saude/vivo", tags=["Saúde"])
def vivo() -> dict[str, str]:
    return {"situacao": "ok"}


@geral.get("/saude/pronto", tags=["Saúde"])
def pronto(s: Banco) -> dict[str, str]:
    """Só responde ok se o banco atende."""
    s.execute(text("SELECT 1"))
    return {"situacao": "ok"}


@geral.get("/metricas", include_in_schema=False)
def metricas() -> Response:
    """Acesso interno: o proxy não encaminha este caminho."""
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


async def _erro_de_uso(_: Request, erro: Exception) -> Response:
    if not isinstance(erro, ErroDeUso):
        raise erro
    return resposta_de_erro(erro.codigo, erro.mensagem, erro.status, erro.espera_s)


async def _dados_invalidos(_: Request, erro: Exception) -> Response:
    return resposta_de_erro("dados_invalidos", "Confira os dados enviados.", 422)


async def _http(_: Request, erro: Exception) -> Response:
    status = erro.status_code if isinstance(erro, HTTPException) else 500
    mensagem = "Não encontramos o que você pediu." if status == 404 else "Pedido recusado."
    return resposta_de_erro("nao_encontrado" if status == 404 else "recusado", mensagem, status)


async def _banco_fora(_: Request, erro: Exception) -> Response:
    registro.error("falha_no_banco", exc_info=erro)
    return resposta_de_erro(
        "indisponivel", "O serviço está indisponível agora. Tente de novo em instantes.", 503, 5
    )


def criar_app() -> FastAPI:
    configurar("api")
    config()  # configuração inválida impede a partida
    app = FastAPI(
        title="Auditoria de energia",
        version="1.0.0",
        description="Confere contas da Light, Grupo A. Valores sempre em texto decimal.",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        exception_handlers={
            ErroDeUso: _erro_de_uso,
            RequestValidationError: _dados_invalidos,
            HTTPException: _http,
            SQLAlchemyError: _banco_fora,
        },
    )
    for roteador in (geral, contas.roteador, analises.roteador, relatorio.roteador):
        app.include_router(roteador)
    app.add_middleware(Portaria)
    return app
