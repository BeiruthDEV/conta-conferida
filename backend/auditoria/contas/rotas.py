import uuid
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from auditoria.contas import servico
from auditoria.nucleo.banco import sessao
from auditoria.nucleo.config import config
from auditoria.nucleo.erros import ErroDeUso
from auditoria.nucleo.limite import consumir

COOKIE = "sessao"
roteador = APIRouter(prefix="/api", tags=["Acesso"])
# scope="function": grava antes de responder. O padrão grava depois, e a pessoa veria sucesso
# de algo que ainda pode falhar.
Banco = Annotated[Session, Depends(sessao, scope="function")]


class Credenciais(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(max_length=254)
    senha: str = Field(max_length=200)


class Eu(BaseModel):
    email: str


def usuario_atual(s: Banco, sessao: Annotated[str | None, Cookie()] = None) -> uuid.UUID:
    usuario = servico.usuario_da_sessao(s, sessao) if sessao else None
    if usuario is None:
        raise ErroDeUso("sessao_encerrada", "Sua sessão terminou. Entre de novo.", 401)
    return usuario


UsuarioAtual = Annotated[uuid.UUID, Depends(usuario_atual)]


def _cookie(resposta: Response, token: str) -> None:
    resposta.set_cookie(
        COOKIE,
        token,
        max_age=config().sessao_horas * 3600,
        path="/",
        httponly=True,
        secure=True,
        samesite="strict",
    )


def _ip(pedido: Request) -> str:
    return pedido.client.host if pedido.client else "desconhecido"


@roteador.post("/usuarios", status_code=201)
def cadastrar(dados: Credenciais, pedido: Request, resposta: Response, s: Banco) -> Eu:
    """Cria a conta e já abre a sessão."""
    consumir("cadastro", _ip(pedido), 10, 3600)
    usuario = servico.cadastrar(s, dados.email, dados.senha)
    _cookie(resposta, servico.abrir_sessao(s, usuario))
    return Eu(email=servico.email_de(s, usuario))


@roteador.post("/sessoes", status_code=201)
def entrar(dados: Credenciais, pedido: Request, resposta: Response, s: Banco) -> Eu:
    consumir("login-ip", _ip(pedido), 30, 900)
    consumir("login-email", dados.email.strip().lower(), 10, 900)
    usuario, token = servico.entrar(s, dados.email, dados.senha)
    _cookie(resposta, token)
    return Eu(email=servico.email_de(s, usuario))


@roteador.delete("/sessoes/atual", status_code=204)
def sair(resposta: Response, s: Banco, sessao: Annotated[str | None, Cookie()] = None) -> None:
    if sessao:
        servico.sair(s, sessao)
    resposta.delete_cookie(COOKIE, path="/", secure=True, httponly=True, samesite="strict")


@roteador.get("/eu")
def eu(usuario: UsuarioAtual, s: Banco) -> Eu:
    return Eu(email=servico.email_de(s, usuario))
