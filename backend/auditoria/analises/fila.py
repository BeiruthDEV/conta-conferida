"""Um passo da fila: reservar, ler em processo separado e gravar. Um arquivo ruim não para os demais."""

import logging
import multiprocessing as mp
import time
import uuid
from collections.abc import Callable
from functools import cache
from multiprocessing.connection import Connection
from typing import Any

from sqlalchemy import select

from auditoria.analises import guarda
from auditoria.analises.servico import marcar_falha, registrar_leitura, reservar_arquivo
from auditoria.analises.tabelas import Arquivo
from auditoria.leitura import ContaLida, ErroDeLeitura, Problema, ler_arquivo, pagina_em_png
from auditoria.leitura.assistida import completar, incompleta, texto_da_pagina
from auditoria.leitura.modelo import ModeloIndisponivel, ModeloLocal, sugerir_tipos
from auditoria.nucleo.banco import fabrica
from auditoria.nucleo.config import config

registro = logging.getLogger(__name__)
TENTATIVAS = 3
TEMPO_DE_LEITURA_S = 240
RESERVA_S = 900
MENSAGEM_FALHA = "Não conseguimos ler este arquivo. Tente de novo ou digite a conta."

# Contas, imagens das páginas e, só onde as regras deixaram falta, o texto para o modelo.
Leitura = (
    tuple[list[ContaLida], dict[int, bytes], dict[int, str]]
    | tuple[list[ContaLida], dict[int, bytes]]
)
Leitor = Callable[[bytes, int], Leitura]


class LeituraInterrompida(Exception):
    """O processo de leitura caiu ou passou do tempo."""


def ler_com_imagens(dados: bytes, limite: int) -> Leitura:
    contas = ler_arquivo(dados, limite)
    paginas = {p for c in contas for p in c.paginas}
    faltando = [c.paginas[0] for c in contas if config().modelo_url and incompleta(c)]
    textos = {p: texto_da_pagina(dados, p) for p in faltando}
    imagens = {p: pagina_em_png(dados, p) for p in paginas}
    return (contas, imagens, textos) if textos else (contas, imagens)


def _completar(contas: list[ContaLida], textos: dict[int, str], modelo: ModeloLocal | None) -> None:
    """Chama o modelo fora do processo isolado: ele só recebe texto, nunca o PDF."""
    for conta in contas:
        texto = textos.get(conta.paginas[0])
        if modelo is None or texto is None:
            continue
        try:
            completar(conta, texto, modelo)
        except ModeloIndisponivel as erro:
            registro.warning("modelo_indisponivel", extra={"dados": {"causa": str(erro)}})


def _filho(saida: Connection, dados: bytes, limite: int) -> None:
    try:
        saida.send(("ok", ler_com_imagens(dados, limite)))
    except ErroDeLeitura as erro:
        saida.send(("recusa", (erro.problema.value, erro.mensagem)))


@cache
def _processos() -> Any:  # o tipo muda com o sistema
    """No Linux, um processo limpo e já aquecido gera cada filho; abrir do zero custa segundos."""
    if "forkserver" not in mp.get_all_start_methods():
        return mp.get_context("spawn")
    contexto = mp.get_context("forkserver")
    contexto.set_forkserver_preload([__name__])
    return contexto


def ler_isolado(dados: bytes, limite: int) -> Leitura:
    """PDF é dado não confiável: se travar ou derrubar a leitura, só o processo filho morre."""
    contexto = _processos()
    entrada, saida = contexto.Pipe(duplex=False)
    filho = contexto.Process(target=_filho, args=(saida, dados, limite), daemon=True)
    filho.start()
    saida.close()
    try:
        if not entrada.poll(TEMPO_DE_LEITURA_S):
            raise LeituraInterrompida("tempo")
        tipo, valor = entrada.recv()
    except EOFError as erro:
        raise LeituraInterrompida("queda") from erro
    finally:
        filho.kill()
        filho.join()
        entrada.close()
    if tipo == "recusa":
        raise ErroDeLeitura(Problema(valor[0]), valor[1])
    lido: Leitura = valor
    return lido


def _modelo() -> ModeloLocal | None:
    c = config()
    return ModeloLocal(c.modelo_url, c.modelo_nome, c.modelo_tempo_s) if c.modelo_url else None


def processar_um(leitor: Leitor = ler_isolado) -> str | None:
    """Processa o próximo arquivo. Devolve a situação final, ou None se a fila está vazia."""
    with fabrica()() as s, s.begin():
        arquivo = reservar_arquivo(s, RESERVA_S)
        if arquivo is None:
            return None
        arquivo_id, tentativa = arquivo.id, arquivo.tentativas
    inicio = time.monotonic()
    situacao = _tentar(arquivo_id, tentativa, leitor)
    registro.info(
        "arquivo_processado",
        extra={"dados": {"arquivo_id": str(arquivo_id), "tentativa": tentativa,
                         "situacao": situacao,
                         "duracao_ms": int((time.monotonic() - inicio) * 1000)}},
    )  # fmt: skip
    return situacao


def _tentar(arquivo_id: uuid.UUID, tentativa: int, leitor: Leitor) -> str:
    if tentativa > TENTATIVAS:
        # Só chega aqui quem derrubou o worker em todas as tentativas.
        return _falhar(arquivo_id, "ERRO", MENSAGEM_FALHA)
    inicio = time.monotonic()
    try:
        contas, paginas, *resto = leitor(guarda.ler(arquivo_id), config().limite_paginas)
        _completar(contas, resto[0] if resto else {}, _modelo())
        sugerir_tipos(contas, _modelo())
        with fabrica()() as s, s.begin():
            arquivo = s.scalar(select(Arquivo).where(Arquivo.id == arquivo_id).with_for_update())
            if arquivo is None or arquivo.tentativas != tentativa or arquivo.situacao != "LENDO":
                return "DESCARTADO"
            guarda.gravar_paginas(arquivo_id, paginas)
            registrar_leitura(s, arquivo, contas)
            arquivo.situacao = "LIDO"
            arquivo.duracao_ms = int((time.monotonic() - inicio) * 1000)
        return "LIDO"
    except ErroDeLeitura as erro:
        return _falhar(arquivo_id, erro.problema.value, erro.mensagem)
    except Exception:
        registro.exception("falha_ao_ler", extra={"dados": {"arquivo_id": str(arquivo_id)}})
        if tentativa >= TENTATIVAS:
            return _falhar(arquivo_id, "ERRO", MENSAGEM_FALHA)
        with fabrica()() as s, s.begin():
            arquivo = s.get(Arquivo, arquivo_id, with_for_update=True)
            if arquivo and arquivo.situacao == "LENDO":
                arquivo.situacao = "NA_FILA"
        return "NA_FILA"


def _falhar(arquivo_id: uuid.UUID, problema: str, mensagem: str) -> str:
    with fabrica()() as s, s.begin():
        marcar_falha(s, arquivo_id, problema, mensagem)
    return "FALHOU"


def recolher_arquivos_orfaos() -> int:
    with fabrica()() as s:
        conhecidos = {i.hex for i in s.scalars(select(Arquivo.id))}
    return guarda.recolher_orfaos(conhecidos, 3600, time.time())
