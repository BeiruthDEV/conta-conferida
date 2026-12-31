"""Gera as artes do README. Uso: python design/readme/gerar.py

Precisa de fontTools, brotli e Pillow (não são dependências do projeto).
Ideia: a caneta azul que circula uma linha da conta e a refaz até o centavo.
Cores e fontes são as da interface (frontend/src/estilo.css) e do relatório em PDF.
"""

import base64
import io
import pathlib

from fontTools import subset
from fontTools.ttLib import TTFont
from PIL import Image

RAIZ = pathlib.Path(__file__).resolve().parents[2]
SAIDA = RAIZ / "docs" / "readme"
FONTES = RAIZ / "backend" / "auditoria" / "relatorio" / "fontes"

GRAFITE, SUAVE, LINHA = "#26292c", "#5b6166", "#d3d7d5"
PAPEL, MESA, CANETA, CLARA = "#ffffff", "#eef1f0", "#2340c7", "#e9edfb"


def fonte(arquivo: str, texto: str) -> str:
    f = TTFont(FONTES / arquivo)
    o = subset.Options()
    o.flavor = "woff2"
    s = subset.Subsetter(o)
    s.populate(text=texto)
    s.subset(f)
    b = io.BytesIO()
    f.flavor = "woff2"
    f.save(b)
    return base64.b64encode(b.getvalue()).decode()


class Arte:
    def __init__(self, altura: int, descricao: str, fundo: str = MESA) -> None:
        self.altura, self.descricao, self.fundo = altura, descricao, fundo
        self.corpo: list[str] = []
        self.css: list[str] = []
        self.usado = ""

    def texto(self, x, y, t, tam=24, cor=GRAFITE, f="t", ancora="start", classe="", extra=""):
        self.usado += t
        e = t.replace("&", "&amp;").replace("<", "&lt;")
        self.corpo.append(
            f'<text x="{x}" y="{y}" font-family="{f}" font-size="{tam}" fill="{cor}" '
            f'text-anchor="{ancora}" class="{classe}" {extra}>{e}</text>'
        )

    def p(self, svg: str) -> None:
        self.corpo.append(svg)

    def circulo(self, x, y, w, h, classe: str) -> None:
        """O traço de caneta: a mesma curva da tela inicial do produto."""
        self.p(
            f'<g transform="translate({x} {y}) scale({w / 100} {h / 100})">'
            '<path d="M2 66C0 22 4 7 28 4c30-3 67-2 70 36 3 44-8 55-40 57C26 99 1 99 3 48" '
            f'fill="none" stroke="{CANETA}" stroke-width="3.5" stroke-linecap="round" '
            f'vector-effect="non-scaling-stroke" pathLength="1" class="traco {classe}"/></g>'
        )

    def salvar(self, nome: str) -> None:
        css = (
            f"@font-face{{font-family:t;src:url(data:font/woff2;base64,{fonte('Texto.ttf', self.usado)}) format('woff2');font-display:swap}}"
            f"@font-face{{font-family:f;src:url(data:font/woff2;base64,{fonte('Forte.ttf', self.usado)}) format('woff2');font-display:swap}}"
            f"@font-face{{font-family:d;src:url(data:font/woff2;base64,{fonte('Titulo.ttf', self.usado)}) format('woff2');font-display:swap}}"
            "text{font-variant-numeric:tabular-nums}"
            ".traco{stroke-dasharray:1 1;stroke-dashoffset:0}"
            + "".join(self.css)
            + "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"
        )
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 {self.altura}" role="img" aria-label="{self.descricao}">'
            f"<style>{css}</style>"
            f'<rect width="1000" height="{self.altura}" rx="16" fill="{self.fundo}"/>'
            + "".join(self.corpo)
            + "</svg>"
        )
        (SAIDA / nome).write_text(svg, encoding="utf-8", newline="\n")


def anima(nome: str, quadros: str, dur: float, extra: str = "") -> str:
    """Uma animação em ciclo; o estado parado (sem animação) é o quadro final, legível."""
    return f"@keyframes {nome}{{{quadros}}}.{nome}{{animation:{nome} {dur}s ease-in-out infinite;{extra}}}"


def desenho(nome: str, de: int, ate: int, dur: float) -> str:
    return anima(
        nome,
        f"0%,{de}%{{stroke-dashoffset:1;opacity:0}}{de + 1}%{{opacity:1}}{ate}%,94%{{stroke-dashoffset:0;opacity:1}}100%{{stroke-dashoffset:0;opacity:0}}",
        dur,
    )


def surge(nome: str, de: int, dur: float) -> str:
    return anima(nome, f"0%,{de}%{{opacity:.22}}{de + 6}%,94%{{opacity:1}}100%{{opacity:.22}}", dur)


def abertura() -> None:
    a = Arte(600, "Conta conferida: uma linha da conta de energia é circulada em azul e refeita ao centavo")
    a.css += [desenho("c1", 10, 26, 9), surge("s1", 28, 9), surge("s2", 44, 9)]
    a.texto(56, 170, "Conta", 92, f="d")
    a.texto(56, 270, "conferida", 92, f="d")
    a.texto(58, 335, "Cada linha da conta de energia,", 26, SUAVE)
    a.texto(58, 370, "refeita com a tarifa oficial.", 26, SUAVE)
    a.texto(58, 450, "Light, Rio de Janeiro", 24)
    a.texto(58, 486, "Grupo A, Verde e Azul", 24)
    a.p('<g transform="rotate(1.6 750 300)">')
    a.p(f'<rect x="548" y="66" width="404" height="468" rx="6" fill="#000" opacity=".07" transform="translate(6 12)"/>')
    a.p(f'<rect x="548" y="66" width="404" height="468" rx="6" fill="{PAPEL}"/>')
    a.texto(578, 118, "Maio de 2025", 26, f="f")
    a.texto(922, 118, "Conta fictícia", 24, SUAVE, ancora="end")
    a.p(f'<path d="M578 140H922" stroke="{LINHA}" stroke-width="2"/>')
    for y, nome, valor in [
        (196, "Demanda, 200 kW", "7.888,89"),
        (268, "Consumo ponta", "4.804,88"),
        (322, "Fora de ponta", "20.120,62"),
        (376, "Iluminação", "1.090,63"),
    ]:
        a.texto(578, y, nome)
        a.texto(922, y, valor, ancora="end")
    a.p(f'<path d="M578 414H922" stroke="{LINHA}" stroke-width="2"/>')
    a.texto(578, 456, "Total", 26, f="f")
    a.texto(922, 456, "33.905,02", 26, f="f", ancora="end")
    a.circulo(558, 162, 382, 48, "c1")
    a.texto(922, 238, "deveria ser 7.576,49", 24, CANETA, ancora="end", classe="s1")
    a.p('<g class="s2">')
    a.p(f'<rect x="578" y="478" width="344" height="40" rx="6" fill="{CLARA}"/>')
    a.texto(750, 506, "R$ 312,40 a conferir", 24, CANETA, f="f", ancora="middle")
    a.p("</g></g>")
    a.salvar("abertura.svg")


def botoes() -> None:
    for nome, rotulo in [("acao", "Em ação"), ("como", "Como funciona"), ("rodar", "Como rodar"), ("referencia", "Referência")]:
        a = Arte(72, rotulo, CLARA)
        a.p('<g transform="scale(1)">')
        a.texto(500, 48, rotulo, 34, CANETA, f="f", ancora="middle")
        a.p("</g>")
        svg_nome = f"nav-{nome}.svg"
        a.salvar(svg_nome)
        # Botão estreito: recorta o viewBox no centro.
        c = (SAIDA / svg_nome).read_text(encoding="utf-8")
        c = c.replace('viewBox="0 0 1000 72"', 'viewBox="370 0 260 72"').replace('<rect width="1000"', '<rect x="370" width="260"')
        (SAIDA / svg_nome).write_text(c, encoding="utf-8", newline="\n")


def por_dentro() -> None:
    a = Arte(620, "Cálculo da linha de demanda: 200 kW vezes a tarifa, mais ICMS, PIS e Cofins, dá R$ 7.576,49", PAPEL)
    for i in range(5):
        a.css.append(surge(f"l{i}", 6 + i * 13, 10))
    a.css.append(desenho("c2", 72, 84, 10))
    a.texto(56, 80, "Refazer a linha", 46, f="d")
    a.texto(56, 120, "Demanda contratada: 200 kW. Tarifa da ANEEL: R$ 27,02.", 24, SUAVE)
    linhas = [
        ("Sem tributos", "200 kW × 27,02", "5.404,00"),
        ("ICMS", "24% por dentro", "1.818,36"),
        ("PIS", "1,1%", "63,34"),
        ("Cofins", "5,05%", "290,79"),
    ]
    for i, (n, como, v) in enumerate(linhas):
        y = 196 + i * 72
        a.p(f'<g class="l{i}">')
        a.texto(56, y, n, 28, f="f")
        a.texto(330, y, como, 26, SUAVE)
        a.texto(944, y, v, 30, ancora="end")
        a.p(f'<path d="M56 {y + 26}H944" stroke="{LINHA}" stroke-width="2"/></g>')
    a.p('<g class="l4">')
    a.texto(56, 516, "Esperado", 34, f="d")
    a.texto(920, 516, "7.576,49", 40, CANETA, f="d", ancora="end")
    a.p("</g>")
    a.circulo(712, 472, 236, 62, "c2")
    a.texto(56, 584, "Na conta veio 7.888,89. Diferença: R$ 312,40.", 26)
    a.salvar("por-dentro.svg")


def ultrapassagem() -> None:
    a = Arte(520, "Ultrapassagem de demanda: até 105 kW sobre 100 kW contratados não há adicional; com 105,01 kW cobra-se todo o excesso")
    a.css.append(anima("barra", "0%{transform:scaleY(.6)}35%,100%{transform:scaleY(1)}", 7, "transform-box:fill-box;transform-origin:bottom"))
    a.css.append(surge("u1", 44, 7))
    a.texto(56, 80, "Uma fronteira de 5%", 46, f="d")
    a.texto(56, 120, "Contrato de 100 kW (REN 1.000, art. 301)", 24, SUAVE)
    a.p(f'<path d="M56 250H944" stroke="{CANETA}" stroke-width="3" stroke-dasharray="10 8"/>')
    a.texto(56, 236, "limite: 105 kW", 24, CANETA)
    for x, topo, kw, nota, cor in [(100, 253, "104,99 kW", "sem adicional", SUAVE), (380, 250, "105,00 kW", "sem adicional", SUAVE), (660, 196, "105,01 kW", "cobra 5,01 kW", CANETA)]:
        a.p(f'<rect x="{x}" y="{topo}" width="180" height="{410 - topo}" rx="6" fill="{cor}" class="barra"/>')
        a.texto(x + 90, 450, kw, 30, f="f", ancora="middle")
        a.texto(x + 90, 486, nota, 24, cor, ancora="middle", classe="u1" if cor == CANETA else "")
    a.salvar("ultrapassagem.svg")


def caminho() -> None:
    a = Arte(760, "Caminho do PDF: leitor isolado, fila no PostgreSQL, revisão pela pessoa, motor com Decimal e resultado imutável", PAPEL)
    a.texto(56, 80, "Do PDF ao resultado", 46, f="d")
    passos = [
        ("Fila no PostgreSQL", "o envio entra na fila, sem serviço extra"),
        ("Leitor isolado", "outro processo abre o PDF, sem internet"),
        ("Conferir campo a campo", "com o trecho da conta ao lado"),
        ("Motor de cálculo", "funções puras, só Decimal"),
        ("Resultado como fotografia", "tarifa nova não muda análise antiga"),
    ]
    a.p(f'<path d="M92 160V680" stroke="{LINHA}" stroke-width="4"/>')
    a.css.append(anima("ponto", "0%{transform:translateY(0)}90%,100%{transform:translateY(520px)}", 8))
    for i, (t, s) in enumerate(passos):
        y = 160 + i * 130
        a.p(f'<circle cx="92" cy="{y}" r="16" fill="{PAPEL}" stroke="{GRAFITE}" stroke-width="3"/>')
        a.texto(150, y + 2, t, 32, f="f")
        a.texto(150, y + 40, s, 24, SUAVE)
    a.p(f'<circle cx="92" cy="160" r="11" fill="{CANETA}" class="ponto"/>')
    a.salvar("caminho.svg")


def rodape() -> None:
    a = Arte(260, "Uma divergência é um ponto a conferir, não uma prova de erro")
    a.css.append(desenho("c3", 8, 40, 8))
    a.texto(500, 110, "Um ponto a conferir.", 48, f="d", ancora="middle")
    a.texto(500, 176, "Não é prova de erro nem garantia de devolução.", 26, SUAVE, ancora="middle")
    a.circulo(226, 52, 548, 84, "c3")
    a.salvar("rodape.svg")


def gravacao() -> None:
    """Sequência das telas reais (contas fictícias), capturadas no produto em execução."""
    quadros = []
    for nome in ("inicio", "conferir", "resultados", "cenarios"):
        i = Image.open(RAIZ / "docs" / "telas" / f"{nome}.png").convert("RGB")
        i = i.resize((1000, round(i.height * 1000 / i.width)), Image.LANCZOS)
        q = Image.new("RGB", (1000, 680), "white")
        q.paste(i.crop((0, 0, 1000, min(680, i.height))), (0, 0))
        quadros.append(q)
    quadros[0].save(SAIDA / "telas.webp", save_all=True, append_images=quadros[1:], duration=2600, loop=0, quality=82)


if __name__ == "__main__":
    SAIDA.mkdir(parents=True, exist_ok=True)
    for f in (abertura, botoes, por_dentro, ultrapassagem, caminho, rodape, gravacao):
        f()
    for arquivo in sorted(SAIDA.iterdir()):
        print(f"{arquivo.stat().st_size / 1024:7.1f} KB  {arquivo.name}")
