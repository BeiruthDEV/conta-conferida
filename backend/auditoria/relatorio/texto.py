"""Formato brasileiro. Só aqui um valor decimal vira texto para leitura."""

from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

BRASILIA = ZoneInfo("America/Sao_Paulo")
_MESES = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")


def numero(valor: Decimal, casas: int | None = None) -> str:
    texto = f"{valor:,f}" if casas is None else f"{valor:,.{casas}f}"
    return texto.translate(str.maketrans(",.", ".,"))


def reais(valor: Decimal) -> str:
    """Todo valor em reais do motor já tem duas casas: aqui não há arredondamento."""
    return ("-" if valor < 0 else "") + "R$ " + numero(abs(valor), 2)


def com_sinal(valor: Decimal) -> str:
    return ("+" if valor > 0 else "") + reais(valor)


def mes(competencia: str) -> str:
    return f"{_MESES[int(competencia[5:]) - 1]}/{competencia[:4]}"


def data(iso: str) -> str:
    """Dia no formato brasileiro. Quando há hora, vale o dia do Rio, não o de Londres."""
    if len(iso) > 10:
        momento = datetime.fromisoformat(iso)
        if momento.tzinfo:
            iso = momento.astimezone(BRASILIA).isoformat()
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}"


def plural(quantos: int, um: str, varios: str) -> str:
    return f"{quantos} {um if quantos == 1 else varios}"
