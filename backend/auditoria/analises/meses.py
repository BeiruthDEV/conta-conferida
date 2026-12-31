"""Contas de calendário: que meses temos, quais faltam e qual janela de 12 serve."""

from collections.abc import Sequence

from auditoria.motor.simulacao import MESES, meses_consecutivos


def _numero(competencia: str) -> int:
    return int(competencia[:4]) * 12 + int(competencia[5:]) - 1


def _texto(numero: int) -> str:
    return f"{numero // 12}-{numero % 12 + 1:02d}"


def meses_ausentes(competencias: Sequence[str]) -> tuple[str, ...]:
    """Buracos entre o primeiro e o último mês, olhando no máximo 12 meses para trás do último."""
    if not competencias:
        return ()
    tem = {_numero(c) for c in competencias}
    fim = max(tem)
    inicio = max(min(tem), fim - MESES + 1)
    return tuple(_texto(n) for n in range(inicio, fim) if n not in tem)


def janela_anual(competencias: Sequence[str]) -> frozenset[str]:
    """Os 12 meses seguidos mais recentes, ou vazio."""
    ordem = sorted(set(competencias), reverse=True)
    for i in range(len(ordem) - MESES + 1):
        trecho = ordem[i : i + MESES]
        if meses_consecutivos(trecho):
            return frozenset(trecho)
    return frozenset()
