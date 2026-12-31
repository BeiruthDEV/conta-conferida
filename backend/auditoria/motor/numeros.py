"""Aritmética decimal exata. Nenhum valor do motor passa por float."""

from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal
from enum import StrEnum
from typing import Annotated, Any

from pydantic import BeforeValidator, PlainSerializer

CENTAVO = Decimal("0.01")
ZERO = Decimal(0)
UM = Decimal(1)


class Arredondamento(StrEnum):
    TRUNCAR = "TRUNCAR"
    MEIO_ACIMA = "MEIO_ACIMA"


_MODOS = {Arredondamento.TRUNCAR: ROUND_DOWN, Arredondamento.MEIO_ACIMA: ROUND_HALF_UP}


def dec(valor: Any) -> Decimal:
    """Cria Decimal a partir de texto, inteiro ou Decimal. Recusa float e não finitos."""
    if isinstance(valor, bool | float):
        raise ValueError("Use texto decimal, não número de ponto flutuante.")
    if isinstance(valor, str) and len(valor) > 40:
        raise ValueError("Número longo demais.")
    try:
        numero = Decimal(valor)
    except Exception as erro:
        raise ValueError("Número inválido.") from erro
    if not numero.is_finite():
        raise ValueError("Número inválido.")
    return numero


def arredondar(valor: Decimal, modo: Arredondamento, casas: Decimal = CENTAVO) -> Decimal:
    return valor.quantize(casas, rounding=_MODOS[modo])


def texto(valor: Decimal) -> str:
    """Texto decimal sem notação científica, para a API e para os hashes."""
    return format(valor, "f")


Numero = Annotated[
    Decimal, BeforeValidator(dec), PlainSerializer(texto, return_type=str, when_used="json")
]
