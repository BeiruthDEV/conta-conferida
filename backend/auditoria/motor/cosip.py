"""Contribuição de iluminação pública do Município do Rio de Janeiro.

Lei 5.132/2009, art. 4º, com o anexo da Lei 6.311/2017: valor fixo + coeficiente x TEIP.
TEIP é a tarifa B4a em R$/MWh com tributos e bandeira do mês de referência. O mês usado é o
anterior ao da conta e o valor fixo é corrigido todo ano pelo IPCA-E, com corte em centavos
(prática confirmada em contas reais; ver docs/regras.md).
"""

from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal
from typing import NamedTuple

from auditoria.motor.numeros import CENTAVO, UM, ZERO

FONTES = (
    "Lei municipal 5.132/2009, art. 4º, e Lei municipal 6.311/2017, anexo",
    "IBGE, IPCA-E acumulado em dezembro",
)
PRIMEIRO_MES, ULTIMO_MES = "2020-03", "2025-12"

# Limite superior em kWh; (fixo, coeficiente) de 2018 a 2022; (fixo, coeficiente) desde 2023.
_FAIXAS = (
    ("100", ("0", "0"), ("0", "0")),
    ("140", ("1.41", "0.00702"), ("1.88", "0.00602")),
    ("200", ("2.01", "0.00999"), ("2.68", "0.00857")),
    ("300", ("2.96", "0.01465"), ("3.94", "0.01257")),
    ("400", ("4.13", "0.02052"), ("5.51", "0.01758")),
    ("500", ("5.32", "0.02637"), ("7.09", "0.02260")),
    ("600", ("6.50", "0.03221"), ("8.66", "0.02762")),
    ("1000", ("7.22", "0.03583"), ("9.63", "0.03071")),
    ("3000", ("13.55", "0.06720"), ("18.06", "0.05761")),
    ("4000", ("22.07", "0.10946"), ("29.42", "0.09383")),
    ("5000", ("34.05", "0.16891"), ("45.40", "0.14478")),
    ("6000", ("64.90", "0.32201"), ("86.54", "0.27600")),
    ("7000", ("84.37", "0.41860"), ("112.49", "0.35881")),
    ("8000", ("97.35", "0.48299"), ("129.80", "0.41399")),
    ("9000", ("110.33", "0.54738"), ("147.11", "0.46918")),
    ("10000", ("123.31", "0.61180"), ("164.41", "0.52441")),
    ("15000", ("194.71", "0.96603"), ("259.61", "0.82804")),
    ("25000", ("221.26", "1.09777"), ("295.02", "0.94093")),
    ("40000", ("230.11", "1.14168"), ("306.82", "0.97857")),
    ("50000", ("238.96", "1.18559"), ("318.62", "1.01621")),
    ("100000", ("292.06", "1.44906"), ("389.42", "1.24204")),
    ("200000", ("354.02", "1.75642"), ("472.02", "1.50552")),
    ("Infinity", ("442.52", "2.19554"), ("590.03", "1.88189")),
)
# Exercício: IPCA-E de janeiro a dezembro do ano anterior, em %.
_IPCA_E = {
    2018: "2.94", 2019: "3.86", 2020: "3.91", 2021: "4.23",
    2022: "10.42", 2023: "5.90", 2024: "4.72", 2025: "4.71",
}  # fmt: skip
# Meses em que o ICMS da iluminação pública mudou em data sem fonte oficial confirmada.
_ICMS_INCERTO = (("2020-03", "2020-06"), ("2023-04", "2023-04"), ("2024-03", "2024-09"))


class Cosip(NamedTuple):
    valor: Decimal
    # Quanto o resultado pode variar porque a conta imprime PIS e Cofins com duas casas.
    margem: Decimal
    fixo: Decimal
    coeficiente: Decimal
    teip: Decimal


def icms_confirmado(referencia: str) -> bool:
    return not any(a <= referencia <= b for a, b in _ICMS_INCERTO)


def contribuicao(ano: int, kwh: Decimal, b4a_mwh: Decimal, divisor: Decimal) -> Cosip:
    """`divisor` é a parcela que sobra depois dos tributos, ex.: (1-0,22)(1-0,0626)."""
    _, ate_2022, desde_2023 = next(f for f in _FAIXAS if kwh <= Decimal(f[0]))
    fixo, coeficiente = (Decimal(v) for v in (desde_2023 if ano >= 2023 else ate_2022))
    for exercicio, indice in _IPCA_E.items():
        if exercicio <= ano:
            fixo = (fixo * (UM + Decimal(indice) / 100)).quantize(CENTAVO, ROUND_DOWN)
    teip = (b4a_mwh / divisor).quantize(CENTAVO, ROUND_HALF_UP)
    valor = (fixo + coeficiente * teip).quantize(CENTAVO, ROUND_HALF_UP)
    margem = (coeficiente * teip * Decimal("0.0001") / divisor).quantize(CENTAVO, ROUND_HALF_UP)
    return Cosip(valor, margem if coeficiente else ZERO, fixo, coeficiente, teip)
