"""Leitura do CSV de medições por hora (memória de massa). Formato em docs/medicoes.md."""

import csv
import io
from datetime import datetime

from pydantic import ValidationError

from auditoria.motor.tipos import IntervaloHorario
from auditoria.nucleo.erros import ErroDeUso

COLUNAS = ("fim", "posto", "janela_capacitiva", "ativa_kwh", "reativa_kvarh", "demanda_kw")
MAXIMO = 24 * 400
_POSTOS = {"ponta": "PONTA", "fora_ponta": "FORA_PONTA"}
_SIM_NAO = {"sim": True, "nao": False}


def ler_medicoes(dados: bytes) -> list[IntervaloHorario]:
    try:
        texto = dados.decode("utf-8-sig")
    except UnicodeDecodeError as erro:
        raise _invalido("O arquivo precisa estar em UTF-8.") from erro
    linhas = csv.reader(io.StringIO(texto), delimiter=";")
    if tuple(c.strip() for c in next(linhas, [])) != COLUNAS:
        raise _invalido(f"A primeira linha precisa ser: {';'.join(COLUNAS)}")
    saida: list[IntervaloHorario] = []
    vistas: set[str] = set()
    for numero, linha in enumerate(linhas, 2):
        if not linha:
            continue
        if len(saida) >= MAXIMO:
            raise _invalido(f"O limite é de {MAXIMO} horas por arquivo.")
        try:
            fim, posto, capacitiva, *medidas = (c.strip() for c in linha)
            _data(fim)
            ativa, reativa, demanda = (m.replace(",", ".") for m in medidas)
            hora = IntervaloHorario(
                fim=fim,
                posto=_POSTOS[posto],
                janela_capacitiva=_SIM_NAO[capacitiva],
                ativa_kwh=ativa,
                reativa_kvarh=reativa,
                demanda_kw=demanda,
            )
        except (ValueError, KeyError, ValidationError) as erro:
            raise _invalido(f"Linha {numero}: confira os valores e o formato.") from erro
        if hora.fim in vistas:
            raise _invalido(f"Linha {numero}: a hora {hora.fim} aparece duas vezes.")
        vistas.add(hora.fim)
        saida.append(hora)
    if not saida:
        raise _invalido("O arquivo não tem nenhuma medição.")
    return saida


def _data(fim: str) -> None:
    dia, hora = fim.split("T")
    datetime.strptime(dia, "%Y-%m-%d")  # noqa: DTZ007 - só valida o formato
    if not 1 <= int(hora[:2]) <= 24:
        raise ValueError(hora)


def _invalido(mensagem: str) -> ErroDeUso:
    return ErroDeUso("medicoes_invalidas", mensagem, 422)
