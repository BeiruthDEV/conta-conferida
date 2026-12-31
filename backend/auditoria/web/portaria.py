"""Camada por onde passa toda requisição: identificação, origem, tamanho, cabeçalhos e medição."""

import logging
import re
import time
import uuid
from collections.abc import Awaitable, Callable, MutableMapping
from typing import Any

from prometheus_client import Histogram
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse

from auditoria.nucleo.config import config
from auditoria.nucleo.registro import requisicao

Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
App = Callable[[Scope, Receive, Send], Awaitable[None]]

registro = logging.getLogger(__name__)
# Rota é o modelo do caminho, nunca o caminho com ids.
DURACAO = Histogram(
    "http_requisicao_segundos",
    "Duração das requisições",
    ["metodo", "rota", "status"],
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10),
)
SEGUROS = {"GET", "HEAD", "OPTIONS"}
CABECALHOS = {
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "Strict-Transport-Security": "max-age=31536000",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Cache-Control": "no-store",
}
SOBRA_DO_FORMULARIO = 64 * 1024


def resposta_de_erro(
    codigo: str, mensagem: str, status: int, espera_s: int | None = None
) -> JSONResponse:
    cabecalhos = {"Retry-After": str(espera_s)} if espera_s else None
    corpo = {"codigo": codigo, "mensagem": mensagem, "request_id": requisicao.get()}
    return JSONResponse({"erro": corpo}, status, cabecalhos)


class CorpoGrande(Exception):
    pass


class Portaria:
    def __init__(self, app: App) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        recebidos = Headers(scope=scope)
        pedido = recebidos.get("x-request-id", "")
        if not re.fullmatch(r"[A-Za-z0-9-]{8,64}", pedido):
            pedido = str(uuid.uuid4())
        marca = requisicao.set(pedido)
        inicio = time.perf_counter()
        status = 500
        comecou = False

        async def enviar(mensagem: Message) -> None:
            nonlocal status, comecou
            comecou = True
            if mensagem["type"] == "http.response.start":
                status = mensagem["status"]
                cabecalhos = MutableHeaders(scope=mensagem)
                cabecalhos["X-Request-ID"] = pedido
                for nome, valor in CABECALHOS.items():
                    cabecalhos.setdefault(nome, valor)
            await send(mensagem)

        maximo = config().limite_arquivo_mb * 1024 * 1024 + SOBRA_DO_FORMULARIO
        lidos = 0

        async def receber() -> Message:
            nonlocal lidos
            mensagem = await receive()
            lidos += len(mensagem.get("body", b""))
            if lidos > maximo:
                raise CorpoGrande
            return mensagem

        try:
            declarado = recebidos.get("content-length", "0")
            if scope["method"] not in SEGUROS and recebidos.get("origin") != (
                config().origem_publica
            ):
                # Outro site não pode agir em nome da pessoa.
                recusa = resposta_de_erro("origem_recusada", "Pedido recusado.", 403)
                await recusa(scope, receive, enviar)
            elif not declarado.isdigit() or int(declarado) > maximo:
                raise CorpoGrande
            else:
                await self.app(scope, receber, enviar)
        except CorpoGrande:
            grande = resposta_de_erro("arquivo_grande", "O envio passou do tamanho máximo.", 413)
            await grande(scope, receive, enviar)
        except Exception:
            registro.exception("falha_inesperada")
            if comecou:
                raise
            falha = resposta_de_erro(
                "erro_interno", "Algo deu errado do nosso lado. Tente de novo em instantes.", 500
            )
            await falha(scope, receive, enviar)
        finally:
            duracao = time.perf_counter() - inicio
            rota = getattr(scope.get("route"), "path", "desconhecida")
            DURACAO.labels(scope["method"], rota, str(status)).observe(duracao)
            if not rota.startswith("/saude"):
                registro.info(
                    "requisicao",
                    extra={"dados": {"metodo": scope["method"], "rota": rota, "codigo": status,
                                     "duracao_ms": int(duracao * 1000)}},
                )  # fmt: skip
            requisicao.reset(marca)
