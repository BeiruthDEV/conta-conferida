"""Contas FICTÍCIAS no desenho da conta da Light, para testes, demonstração e capturas.

Cliente, medidor, consumo e contrato são inventados. As tarifas são as oficiais da ANEEL.
Nunca servem como prova de desempenho com contas reais.

Uso: python -m testes.conta_ficticia <pasta>
"""

import io
import sys
from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal as D
from pathlib import Path
from typing import NamedTuple

from reportlab.lib.pagesizes import A4
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas

from auditoria.leitura.light import ANCORAS, COLUNAS, MESES
from auditoria.motor import cosip
from auditoria.motor.calculo import Aliquotas, Ciclo, Contrato, Uso, faturar
from auditoria.motor.tipos import Modalidade, Posto, Subgrupo, TipoItem
from testes.apoio import tabela

LARGURA, ALTURA = A4
ICMS, PIS, COFINS = D(24), D("1.10"), D("5.05")
NOMES = {
    TipoItem.CONSUMO: "Energia Ativa kWh",
    TipoItem.DEMANDA: "Demanda Ativa kW",
    TipoItem.ULTRAPASSAGEM: "Ultrapassagem Dem kW",
    TipoItem.ENERGIA_REATIVA: "Energia Reativa kWh",
}
POSTOS = {Posto.PONTA: "HP", Posto.FORA_PONTA: "HFP/Único", Posto.UNICO: "HFP/Único"}


class Mes(NamedTuple):
    competencia: str
    ponta: int
    fora: int
    demanda: dict[Posto, int]
    contratada: dict[Posto, int]
    # Erro plantado: soma ao valor da linha indicada, ou troca a tarifa dela.
    adulterar: dict[TipoItem, D] = {}  # noqa: RUF012
    extras: tuple[tuple[str, D], ...] = ()
    instalacao: str = "0410000001"
    aviso: str = ""


def br(valor: D | int, casas: int = 2) -> str:
    return f"{valor:,.{casas}f}".translate(str.maketrans(",.", ".,"))


def _dias(competencia: str) -> tuple[date, date]:
    ano, mes = (int(x) for x in competencia.split("-"))
    return date(ano, mes, 1) - timedelta(days=1), date(ano, mes, monthrange(ano, mes)[1])


def desenhar(mes: Mes) -> bytes:
    anterior, atual = _dias(mes.competencia)
    azul = Posto.PONTA in mes.contratada
    modalidade = Modalidade.AZUL if azul else Modalidade.VERDE
    aliquotas = Aliquotas(icms=ICMS, pis=PIS, cofins=COFINS)
    itens = faturar(
        Uso(
            consumo={Posto.PONTA: mes.ponta, Posto.FORA_PONTA: mes.fora},
            demanda=mes.demanda,
            reativa={},
        ),
        Contrato(modalidade=modalidade, demanda=mes.contratada),
        Ciclo(
            inicio=anterior + timedelta(days=1),
            fim=atual,
            subgrupo=Subgrupo.A4,
            aliquotas=aliquotas,
        ),
        tabela(),
    )
    b4a = tabela().media("B4a", "Convencional", "Não se aplica", "MWh", anterior, anterior)
    adicional = tabela().bandeira(anterior, anterior).adicional
    iluminacao = cosip.contribuicao(
        atual.year, D(mes.ponta + mes.fora), b4a.tusd + b4a.te + adicional, aliquotas.divisor
    ).valor

    memoria = io.BytesIO()
    c = Canvas(memoria, pagesize=A4, invariant=1)
    c.setTitle(f"Conta fictícia {mes.competencia}")

    def texto(x: float, y: float, t: str, corpo: float = 6, fonte: str = "Helvetica") -> None:
        c.setFont(fonte, corpo)
        c.drawString(x * LARGURA, (1 - y) * ALTURA - corpo * 0.35, t)

    def direita(x: float, y: float, t: str, corpo: float = 6) -> None:
        texto(x - stringWidth(t, "Helvetica", corpo) / LARGURA, y, t, corpo)

    texto(0.07, 0.045, "CONTA FICTÍCIA PARA DEMONSTRAÇÃO", 13, "Helvetica-Bold")
    texto(0.07, 0.065, "Cliente, medições e contrato inventados. Sem valor fiscal.", 8)
    for rotulo, x, y in ANCORAS:
        largo = stringWidth(rotulo, "Helvetica-Bold", 5.5) / LARGURA
        texto(x - largo / 2, y, rotulo, 5.5, "Helvetica-Bold")
    nome = modalidade.value.capitalize()
    texto(0.072, 0.112, f"Grupo A4 / A4 - {nome} / Comercial / Comercio TRIFASICO", 6)
    for x, dia in ((0.54, anterior), (0.65, atual), (0.835, atual + timedelta(days=30))):
        texto(x, 0.1267, f"{dia:%d/%m/%Y}")
    texto(0.76, 0.1267, str((atual - anterior).days))
    texto(0.36, 0.1495, mes.instalacao)
    texto(0.072, 0.158, "PADARIA EXEMPLO LTDA")
    texto(0.072, 0.1778, "CENTRO - RIO DE JANEIRO, RJ")
    ano, numero = mes.competencia.split("-")
    texto(0.10, 0.256, f"{MESES[int(numero) - 1]}/{ano}", 7)
    vence = f"{atual + timedelta(days=12):%d/%m/%Y}"
    texto(0.19, 0.256, vence, 7)
    if mes.aviso:
        texto(0.072, 0.29, mes.aviso)

    total = federais = icms = D(0)
    y = 0.3662
    linhas: list[tuple[str, dict[str, str]]] = []
    for item in itens:
        assert item.valor is not None
        assert item.icms is not None
        assert item.pis is not None
        assert item.cofins is not None
        valor = item.valor + mes.adulterar.get(item.tipo, D(0))
        pc = item.pis + item.cofins
        total, federais, icms = total + valor, federais + pc, icms + item.icms
        linhas.append(
            (
                f"{NOMES[item.tipo]} {POSTOS[item.posto]}",
                {
                    "unidade": item.unidade or "",
                    "quantidade": br(item.quantidade or 0, 0),
                    "preco": br(item.preco or 0, 8),
                    "valor": br(valor),
                    "pis_cofins": br(pc),
                    "base_icms": br(valor),
                    "aliquota_icms": br(ICMS, 3),
                    "icms": br(item.icms),
                    "tarifa": br(item.tarifa or 0, 5),
                },
            )
        )
    nota = total
    for descricao, valor in (("Contrib Ilum Pública Municipal", iluminacao), *mes.extras):
        linhas.append((descricao, {"valor": br(valor)}))
        total += valor
    for descricao, celulas in linhas:
        texto(0.072, y, descricao)
        for coluna, t in celulas.items():
            direita(COLUNAS[coluna][1] - 0.004, y, t, 5.6)
        y += 0.0091
    for coluna, valor in (("pis_cofins", federais), ("base_icms", nota), ("icms", icms)):
        direita(COLUNAS[coluna][1] - 0.004, 0.5315, br(valor), 5.6)
    direita(0.42, 0.256, br(total), 8)
    direita(0.92, 0.749, br(total), 8)
    texto(0.70, 0.749, vence, 7)

    base = nota - icms
    for y, imposto, taxa in ((0.3662, "PIS/PASEP", PIS), (0.3753, "COFINS", COFINS)):
        texto(0.768, y, imposto, 5.6)
        direita(0.849, y, br(base), 5.6)
        direita(0.883, y, br(taxa) + "%", 5.6)
        valor = sum((i.pis if taxa is PIS else i.cofins) or D(0) for i in itens)
        direita(0.929, y, br(D(valor)), 5.6)
    y = 0.42
    for posto, contratada in mes.contratada.items():
        rotulo = {Posto.PONTA: "Demanda Ponta", Posto.FORA_PONTA: "Demanda Fora Ponta"}
        texto(0.768, y, rotulo.get(posto, "Demanda Única"), 5.6)
        direita(0.922, y, br(contratada), 5.6)
        y += 0.012

    y = 0.5790
    marca = 1000 * int(numero)
    medidas = [
        ("Energia Ativa-Kwh", Posto.PONTA, mes.ponta),
        ("Energia Ativa-Kwh", Posto.FORA_PONTA, mes.fora),
        *(("Demanda Ativa-Kw", p, v) for p, v in mes.demanda.items()),
        ("Energia Reativa-Kwh", Posto.PONTA, 0),
        ("Energia Reativa-Kwh", Posto.FORA_PONTA, 0),
        *(("Demanda Reativa-Kw", p, v // 4) for p, v in mes.demanda.items()),
    ]
    for grandeza, posto, medida in medidas:
        texto(0.072, y, "9000001")
        texto(0.120, y, grandeza)
        texto(0.233, y, {Posto.PONTA: "Ponta", Posto.FORA_PONTA: "Fora Ponta"}.get(posto, "Único"))
        direita(0.318, y, br(marca, 0))
        direita(0.362, y, br(marca + medida, 0))
        direita(0.404, y, "1,0000")
        direita(0.458, y, br(medida, 0))
        y += 0.0088
    c.showPage()
    c.save()
    return memoria.getvalue()


def verde(competencia: str, ponta: int = 2400, fora: int = 31000, demanda: int = 172) -> Mes:
    return Mes(competencia, ponta, fora, {Posto.UNICO: demanda}, {Posto.UNICO: 200})


def azul(competencia: str) -> Mes:
    return Mes(
        competencia,
        3100,
        42000,
        {Posto.PONTA: 118, Posto.FORA_PONTA: 251},
        {Posto.PONTA: 120, Posto.FORA_PONTA: 260},
    )


def ano_de_demonstracao() -> list[Mes]:
    """Doze meses Verde com dois problemas plantados, em maio e em setembro."""
    fora = (33800, 34600, 33100, 30200, 28100, 26300, 25900, 26700, 28900, 31500, 32700, 34100)
    pico = (128, 131, 126, 119, 112, 104, 101, 107, 115, 122, 127, 133)
    meses = [
        verde(f"2025-{m:02d}", 2100 + 40 * (m % 5), f, p)
        for m, (f, p) in enumerate(zip(fora, pico, strict=True), 1)
    ]
    meses[4] = meses[4]._replace(adulterar={TipoItem.DEMANDA: D("312.40")})
    meses[8] = meses[8]._replace(
        extras=(("Contrib Ilum Pública Municipal", D("184.20")),),
    )
    return meses


def main() -> None:
    pasta = Path(sys.argv[1])
    pasta.mkdir(parents=True, exist_ok=True)
    for mes in ano_de_demonstracao():
        (pasta / f"conta-ficticia-{mes.competencia}.pdf").write_bytes(desenhar(mes))
    (pasta / "conta-ficticia-azul-2025-06.pdf").write_bytes(desenhar(azul("2025-06")))


if __name__ == "__main__":
    main()
