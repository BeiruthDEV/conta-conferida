"""Relatório em PDF a partir da fotografia do resultado. Texto determinístico, sem modelo."""

import io
from collections import defaultdict
from collections.abc import Sequence
from decimal import Decimal
from functools import cache
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (
    BaseDocTemplate,
    CondPageBreak,
    Flowable,
    Frame,
    KeepTogether,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

from auditoria.analises import AchadoNaConta, Conteudo
from auditoria.relatorio.texto import com_sinal, data, mes, numero, plural, reais

GRAFITE, SUAVE, LINHA, CANETA = (HexColor(c) for c in ("#26292C", "#5B6166", "#D3D7D5", "#2340C7"))
MARGEM = 20 * mm
LARGURA = A4[0] - 2 * MARGEM
SITUACOES = {
    "VERIFICADO": "Verificado",
    "PARCIAL": "Quantidade não verificada",
    "TRANSCRITO": "Só transcrito",
    "NAO_VERIFICAVEL": "Só transcrito",
}
CERTEZAS = {"ALTA": "alta", "MEDIA": "média", "BAIXA": "baixa"}
POSTOS = {"UNICO": "", "PONTA": " na ponta", "FORA_PONTA": " fora de ponta"}


@cache
def _fontes() -> None:
    pasta = Path(__file__).parent / "fontes"
    for nome in ("Texto", "Forte", "Titulo"):
        pdfmetrics.registerFont(TTFont(nome, pasta / f"{nome}.ttf"))
    pdfmetrics.registerFontFamily("Texto", normal="Texto", bold="Forte")


def _estilo(nome: str, tamanho: float, entre: float, **extra: Any) -> ParagraphStyle:
    base: dict[str, Any] = {"fontName": "Texto", "textColor": GRAFITE}
    return ParagraphStyle(nome, fontSize=tamanho, leading=entre, **(base | extra))


CORPO = _estilo("corpo", 10, 14.5, spaceAfter=4)
MIUDO = _estilo("miudo", 8, 11, textColor=SUAVE)
CELULA = _estilo("celula", 8.5, 11)
VALOR = _estilo("valor", 8.5, 11, alignment=TA_RIGHT)
TITULO = _estilo("titulo", 24, 28, fontName="Titulo", spaceAfter=4)
PERGUNTA = _estilo("pergunta", 14, 18, fontName="Titulo", spaceBefore=18, spaceAfter=6)
SECAO = _estilo("secao", 16, 20, fontName="Titulo", spaceAfter=8, keepWithNext=1)
ITEM = _estilo("item", 11, 15, fontName="Forte", spaceBefore=10, keepWithNext=1)
RESPOSTA = _estilo("resposta", 20, 25, fontName="Titulo", textColor=CANETA, spaceAfter=4)


def _p(texto: str, estilo: ParagraphStyle = CORPO) -> Paragraph:
    """Todo texto passa por escape: nada vindo de um PDF vira marcação."""
    return Paragraph(escape(texto), estilo)


def _rotulo(rotulo: str, texto: str) -> Paragraph:
    return Paragraph(f"<b>{escape(rotulo)}</b> {escape(texto)}", CORPO)


def _tabela(
    cabeca: Sequence[str], linhas: Sequence[Sequence[str]], larguras: Sequence[float], textos: int
) -> Table:
    """As primeiras `textos` colunas ficam à esquerda; as demais são valores, à direita."""
    corpo = [
        [_p(c, CELULA if i < textos else VALOR) for i, c in enumerate(linha)]
        for linha in (cabeca, *linhas)
    ]
    corpo[0] = [
        Paragraph(f"<b>{escape(c)}</b>", CELULA if i < textos else VALOR)
        for i, c in enumerate(cabeca)
    ]
    tabela = Table(corpo, colWidths=[LARGURA * x for x in larguras], repeatRows=1, hAlign="LEFT")
    tabela.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LINEBELOW", (0, 0), (-1, 0), 1, GRAFITE),
                ("LINEBELOW", (0, 1), (-1, -1), 0.4, LINHA),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return tabela


class _Paginado(Canvas):  # type: ignore[misc]
    """Guarda as páginas para escrever “página X de Y”."""

    rodape = ""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._prontas: list[dict[str, Any]] = []

    def showPage(self) -> None:
        self._prontas.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        for n, pagina in enumerate(self._prontas, 1):
            self.__dict__.update(pagina)
            self.setFont("Texto", 8)
            self.setFillColor(SUAVE)
            self.drawString(MARGEM, 11 * mm, self.rodape)
            self.drawRightString(A4[0] - MARGEM, 11 * mm, f"Página {n} de {len(self._prontas)}")
            super().showPage()
        super().save()


def _primeira_pagina(c: Conteudo) -> list[Flowable]:
    r = c.resumo
    divergem = [a for a in c.achados if a.divergencia]
    periodo = mes(c.meses_conferidos[0])
    if len(c.meses_conferidos) > 1:
        periodo += f" a {mes(c.meses_conferidos[-1])}"
    partes: list[Flowable] = [
        _p("Conferência da conta de energia", TITULO),
        _p(f"{c.nome}. {plural(len(c.meses_conferidos), 'conta', 'contas')} da {c.distribuidora}, "
           f"{periodo}."),
        _p("O que preciso conferir?", PERGUNTA),
    ]  # fmt: skip
    if divergem:
        partes.append(_p(plural(len(divergem), "ponto diverge", "pontos divergem"), RESPOSTA))
        partes.append(
            _tabela(
                ("Mês", "Item", "Diferença"),
                [
                    (
                        mes(a.competencia),
                        a.achado.titulo,
                        com_sinal(a.achado.diferenca or Decimal(0)),
                    )
                    for a in divergem[:10]
                ],
                (0.14, 0.64, 0.22),
                2,
            )
        )
        if len(divergem) > 10:
            partes.append(_p(f"Mais {len(divergem) - 10} nas páginas seguintes.", MIUDO))
    else:
        partes.append(_p("Nenhuma divergência no que deu para verificar", RESPOSTA))
    partes.append(_p("Quanto está em análise?", PERGUNTA))
    if r.a_mais or r.a_menos:
        if r.a_mais:
            partes.append(_p(f"{reais(r.a_mais)} cobrados acima do esperado", RESPOSTA))
        if r.a_menos:
            partes.append(_p(f"{reais(-r.a_menos)} cobrados abaixo do esperado", RESPOSTA))
    else:
        partes.append(_p("R$ 0,00", RESPOSTA))
    falta = ""
    if r.sem_verificacao:
        falta = (
            f" Outros {reais(r.valor_sem_verificacao)}, em "
            f"{plural(r.sem_verificacao, 'cobrança', 'cobranças')}, dependem de documentos que "
            "não temos. Não são divergência."
        )
    partes += [
        _p(f"Verificamos por completo {numero(r.verificado_percentual)}% do valor das linhas."
           + falta),
        _p("Qual é o próximo passo?", PERGUNTA),
        _p(r.proximo_passo),
    ]  # fmt: skip
    if c.meses_ausentes:
        faltam = ", ".join(mes(m) for m in c.meses_ausentes)
        partes.append(_p(f"Falta enviar: {faltam}."))
    if c.pendentes:
        partes.append(
            _p(f"{plural(len(c.pendentes), 'conta ficou', 'contas ficaram')} de fora. "
               "Veja a seção de cobertura.")
        )  # fmt: skip
    return partes


def _onde(a: AchadoNaConta, arquivo: str | None) -> str:
    if not a.evidencias:
        return ""
    linhas = " e ".join(str(e.linha) for e in a.evidencias)
    trechos = "; ".join(dict.fromkeys(f"“{e.trecho}”" for e in a.evidencias if e.trecho))
    pagina = a.evidencias[0].pagina
    lugar = f"página {pagina} de “{arquivo}”, " if pagina else ""
    return f"{lugar}{'linha' if len(a.evidencias) == 1 else 'linhas'} {linhas}: {trechos}."


def _pontos(c: Conteudo) -> list[Flowable]:
    divergem = [a for a in c.achados if a.divergencia]
    arquivos = {x.fatura_id: x.arquivo for x in c.contas}
    if not divergem:
        return []
    partes: list[Flowable] = [PageBreak(), _p("Pontos a conferir", SECAO)]
    for a in divergem:
        x = a.achado
        onde = _onde(a, arquivos[a.fatura_id])
        valores = _tabela(
            ("Cobrado", "Esperado", "Diferença"),
            [
                (
                    reais(x.cobrado) if x.cobrado is not None else "-",
                    reais(x.esperado) if x.esperado is not None else "-",
                    com_sinal(x.diferenca) if x.diferenca is not None else "-",
                )
            ],
            (0.25, 0.25, 0.25),
            0,
        )
        partes.append(
            KeepTogether(
                [
                    _p(f"{mes(a.competencia)}: {x.titulo}", ITEM),
                    _p(x.explicacao),
                    valores,
                    Spacer(1, 6),
                    *([_rotulo("Na conta:", onde)] if onde else []),
                    *([_rotulo("Cálculo:", "")] if x.memoria else []),
                    *(_p(m, MIUDO) for m in x.memoria),
                    Spacer(1, 4),
                    *([_rotulo("Base:", "; ".join(x.fontes) + ".")] if x.fontes else []),
                    _rotulo("Certeza:", f"{CERTEZAS[x.certeza]}. {x.por_que}"),
                    _rotulo("O que fazer:", x.proximo_passo),
                ]
            )
        )
    return partes


def _cobertura(c: Conteudo) -> list[Flowable]:
    partes: list[Flowable] = [
        PageBreak(),
        _p("O que foi verificado", SECAO),
        _p(
            "Para cada conta há três valores: o total impresso, a soma das linhas e o total "
            "esperado, calculado por nós. “Só transcrito” é a parte do esperado que copiamos da "
            "conta por falta de dado: ela não foi verificada."
        ),
        Spacer(1, 4),
        _tabela(
            ("Mês", "Impresso", "Soma das linhas", "Esperado", "Só transcrito"),
            [
                (mes(x.competencia), reais(x.total_impresso), reais(x.soma_lancamentos),
                 reais(x.total_esperado) + (" (parcial)" if x.parcial else ""),
                 reais(x.transcrito))
                for x in c.contas
            ],
            (0.14, 0.2, 0.2, 0.28, 0.18),
            1,
        ),
    ]  # fmt: skip
    sem = [a for a in c.achados if not a.divergencia]
    if sem:
        partes += [Spacer(1, 12), _p("Não foi possível verificar", ITEM)]
        grupos: dict[tuple[str, str, str], list[Any]] = defaultdict(list)
        for a in sem:
            titulo = a.achado.titulo.split(":")[0]
            grupos[(titulo, a.achado.explicacao, a.achado.proximo_passo)].append(a)
        partes.append(
            _tabela(
                ("Item e meses", "Motivo e documento necessário", "Valor"),
                [
                    (
                        f"{titulo} ({', '.join(mes(a.competencia) for a in grupo)})",
                        f"{motivo} {passo}",
                        reais(sum((a.achado.cobrado or Decimal(0) for a in grupo), Decimal(0))),
                    )
                    for (titulo, motivo, passo), grupo in grupos.items()
                ],
                (0.32, 0.5, 0.18),
                2,
            )
        )
    if c.meses_ausentes:
        partes += [
            _p("Meses que faltam", ITEM),
            _p(", ".join(mes(m) for m in c.meses_ausentes) + "."),
        ]
    if c.pendentes:
        partes += [
            _p("Contas fora do resultado", ITEM),
            *(
                _p(
                    f"{mes(p.competencia) if p.competencia else 'Sem mês'}: "
                    f"{p.motivo or 'há campos esperando conferência.'}"
                )
                for p in c.pendentes
            ),
        ]
    return partes


def _contrato(contrato: Any) -> str:
    demanda = ", ".join(
        f"{numero(v.normalize())} kW{POSTOS[p.value]}" for p, v in contrato.demanda.items()
    )
    return f"{contrato.modalidade.value.capitalize()}, {demanda}"


def _aumento(valor: Decimal) -> str:
    return f"+{numero(valor)}%" if valor else "igual"


def _simulacao(c: Conteudo) -> list[Flowable]:
    partes: list[Flowable] = [PageBreak(), _p("Comparação de contratos (estimativa)", SECAO)]
    s = c.simulacao
    if s is None:
        partes.append(_p(f"Não foi possível comparar. {c.simulacao_indisponivel or ''}"))
        return partes
    if s.melhor:
        m = s.melhor
        partes += [
            _p(f"{_contrato(m.contrato)}: {reais(m.diferenca_anual)} a menos no ano", RESPOSTA),
            _p(
                "É uma estimativa com os 12 meses enviados. Uma cobrança em conferência não entra "
                "como economia."
                + (
                    " Deixa de compensar se o pico de demanda subir "
                    f"{numero(m.deixa_de_compensar_em)}%."
                    if m.deixa_de_compensar_em is not None
                    else " Continua compensando com o pico de demanda até 100% maior."
                )
            ),
        ]
    else:
        partes.append(_p("O contrato atual tem o menor custo entre os simulados", RESPOSTA))
    opcoes = (("Atual: ", s.referencia), *(("", a) for a in s.alternativas))
    partes.append(
        _tabela(
            ("Contrato", "Meses com ultrapassagem", "Custo no ano", "Diferença", "%"),
            [
                (
                    nome + _contrato(a.contrato),
                    ", ".join(mes(m) for m in a.meses_com_ultrapassagem) or "Nenhum",
                    reais(a.custo_anual),
                    reais(a.diferenca_anual),
                    numero(a.diferenca_percentual) if a.diferenca_percentual is not None else "-",
                )
                for nome, a in opcoes
            ],
            (0.3, 0.26, 0.17, 0.17, 0.1),
            2,
        )
    )
    comparada = s.comparada
    if comparada:
        partes += [
            _p("Mês a mês", ITEM),
            _tabela(
                ("Mês", "Atual", _contrato(comparada.contrato), "Ultrapassagem"),
                [
                    (mes(a.competencia), reais(a.custo), reais(b.custo), reais(b.ultrapassagem))
                    for a, b in zip(s.referencia.meses, comparada.meses, strict=True)
                ],
                (0.16, 0.24, 0.36, 0.24),
                1,
            ),
            _p("Se o uso aumentar", ITEM),
            _tabela(
                ("Consumo", "Pico de demanda", "Atual", _contrato(comparada.contrato),
                 "Diferença"),
                [
                    (_aumento(x.aumento_consumo), _aumento(x.aumento_demanda),
                     reais(x.custo_atual), reais(x.custo_alternativa), reais(x.diferenca))
                    for x in s.cenarios
                ],
                (0.14, 0.2, 0.2, 0.26, 0.2),
                2,
            ),
        ]  # fmt: skip
    partes.append(_p("Premissas", ITEM))
    partes += [_p(x) for x in (*s.modalidades_nao_simuladas, *s.premissas)]
    return partes


def _anexo(c: Conteudo, numero_do_resultado: int, codigo: str) -> list[Flowable]:
    partes: list[Flowable] = [
        CondPageBreak(110 * mm),
        Spacer(1, 14),
        _p("Limites desta conferência", SECAO),
        *(_p(x) for x in c.limitacoes),
        Spacer(1, 10),
        _p("Anexo técnico", SECAO),
        _p("Com estes dados, qualquer pessoa pode refazer as contas e chegar ao mesmo resultado."),
        _rotulo("Resultado:", f"número {numero_do_resultado}, código {codigo}."),
        _rotulo("Regras de cálculo:", f"versão {c.versao_regras}."),
        _rotulo(
            "Tarifas da ANEEL:",
            f"arquivo gerado em {data(c.tarifas.gerado_em or '')}, válido até "
            f"{data(c.tarifas.vigente_ate)}. SHA-256 {c.tarifas.hash_tarifas}.",
        ),
        _rotulo("Bandeiras da ANEEL:", f"SHA-256 {c.tarifas.hash_bandeiras}."),
        _rotulo("Sinal:", "a diferença é sempre o cobrado menos o esperado."),
    ]
    for x in c.contas:
        partes += [
            _p(f"{mes(x.competencia)}, leituras de {data(x.leitura_anterior)} a "
               f"{data(x.leitura_atual)}", ITEM),
            _tabela(
                ("Linha", "Item", "Situação", "Cobrado", "Esperado", "Diferença"),
                [
                    (str(i.linha or "-"), i.nome, SITUACOES[i.situacao], reais(i.cobrado),
                     reais(i.esperado), reais(i.diferenca))
                    for i in x.linhas
                ],
                (0.07, 0.3, 0.18, 0.16, 0.16, 0.13),
                3,
            ),
            Spacer(1, 4),
            *(
                _p(f"{i.nome}: {'. '.join(i.memoria)}. Base: {'; '.join(i.fontes)}.", MIUDO)
                for i in x.linhas
                if i.memoria
            ),
        ]  # fmt: skip
    return partes


def desenhar(conteudo: Conteudo, numero_do_resultado: int, codigo: str) -> bytes:
    _fontes()
    memoria = io.BytesIO()
    documento = BaseDocTemplate(
        memoria,
        pagesize=A4,
        title="Conferência da conta de energia",
        author="Auditoria de energia",
        lang="pt-BR",
        leftMargin=MARGEM,
        rightMargin=MARGEM,
        topMargin=MARGEM,
        bottomMargin=MARGEM,
        invariant=1,
    )
    quadro = Frame(MARGEM, MARGEM, LARGURA, A4[1] - 2 * MARGEM, 0, 0, 0, 0)
    documento.addPageTemplates(PageTemplate(frames=[quadro]))
    gerado = data(conteudo.gerado_em)

    class Folha(_Paginado):
        rodape = f"Resultado {numero_do_resultado}, código {codigo}, gerado em {gerado}"

    documento.build(
        [
            *_primeira_pagina(conteudo),
            *_pontos(conteudo),
            *_cobertura(conteudo),
            *_simulacao(conteudo),
            *_anexo(conteudo, numero_do_resultado, codigo),
        ],
        canvasmaker=Folha,
    )
    return memoria.getvalue()
