"""Conta da Light para o Grupo A. As regras olham posição e rótulo, não a ordem do texto.

Uma página nativa e uma digitalizada passam pelo mesmo caminho. Antes de ler, a página é
alinhada ao modelo pelos rótulos fixos, o que corrige escala, deslocamento e inclinação.
"""

import re
import unicodedata
from collections.abc import Callable, Iterable, Sequence
from datetime import date
from decimal import Decimal, InvalidOperation

from auditoria.leitura.tipos import Campo, ContaLida, LinhaLida, Origem, Palavra

LAYOUT = "light-nf3e-2024"
CNPJ_LIGHT = "60444437000146"
MESES = ("JAN", "FEV", "MAR", "ABR", "MAI", "JUN", "JUL", "AGO", "SET", "OUT", "NOV", "DEZ")

# Rótulos fixos do modelo e o centro de cada um, em fração da página.
ANCORAS: tuple[tuple[str, float, float], ...] = (
    ("NOTA", 0.6627, 0.1784), ("FISCAL", 0.7005, 0.1784), ("PROTOCOLO", 0.6637, 0.2374),
    ("ITENS", 0.0902, 0.3522), ("FATURA", 0.1407, 0.3522), ("UNID.", 0.3225, 0.3537),
    ("QUANT.", 0.3644, 0.3529), ("TRIBUTO", 0.7877, 0.3543), ("TOTAL", 0.0901, 0.5315),
    ("MEDIDOR", 0.0979, 0.5637), ("GRANDEZAS", 0.1717, 0.5637), ("POSTOS", 0.2477, 0.5608),
    ("CONST", 0.3831, 0.5608), ("CONSUMO", 0.4284, 0.5608), ("BANCO", 0.0997, 0.7795),
    ("PREFERENCIALMENTE", 0.2177, 0.7990), ("SACADO.", 0.4680, 0.8787),
)  # fmt: skip

COLUNAS = {
    "unidade": (0.300, 0.335), "quantidade": (0.335, 0.397), "preco": (0.397, 0.470),
    "valor": (0.470, 0.533), "pis_cofins": (0.533, 0.588), "base_icms": (0.588, 0.632),
    "aliquota_icms": (0.632, 0.675), "icms": (0.675, 0.7175), "tarifa": (0.7175, 0.762),
}  # fmt: skip
REGULADOS = {"CONSUMO", "DEMANDA", "ULTRAPASSAGEM", "ENERGIA_REATIVA", "DEMANDA_REATIVA"}
INICIO_ITENS, FIM_ITENS = 0.3600, 0.5250

_NUMERO = re.compile(r"^-?\d{1,3}(\.\d{3})*(,\d+)?-?$|^-?\d+(,\d+)?-?$")
# Restos de fio e poeira que o OCR devolve como palavra. O hífen fica: pode ser sinal.
_SUJEIRA = re.compile(r"^[|'\"`´*.,_:;!~^°“”‘’\[\]()]+$")
_DATA = re.compile(r"^(\d{2})/(\d{2})/(20\d{2})$")


def simples(texto: str) -> str:
    """Maiúsculas sem acento, para comparar rótulos."""
    base = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in base if not unicodedata.combining(c)).upper()


def numero(texto: str | None) -> str | None:
    """Número brasileiro para texto decimal. Fora do formato, None: nunca um palpite."""
    limpo = (texto or "").strip().lstrip("*").replace("R$", "").rstrip("%").strip()
    if not _NUMERO.match(limpo):
        return None
    negativo = limpo.startswith("-") or limpo.endswith("-")
    corpo = limpo.strip("-").replace(".", "").replace(",", ".")
    try:
        return f"{'-' if negativo else ''}{Decimal(corpo)}"
    except InvalidOperation:
        return None


def casas(nome: str) -> int:
    """Casas decimais que o modelo da Light sempre imprime em cada campo."""
    if nome.startswith("medicao_"):
        return 4 if nome.endswith("_constante") else 0
    return {"preco": 8, "tarifa": 5, "aliquota_icms": 3, "quantidade": 0, "dias": 0}.get(nome, 2)


def numero_exato(texto: str | None, decimais: int) -> str | None:
    """Como `numero`, mas exige as casas do modelo: assim um dígito cortado não passa."""
    limpo = (texto or "").replace("R$", "").strip(" ,.:;|!()[]'")
    padrao = r"-?(\d{1,3}(\.\d{3})+|\d+)" + (rf",\d{{{decimais}}}" if decimais else "") + r"%?"
    return numero(limpo) if re.fullmatch(padrao, limpo) else None


def sem_virgula(texto: str | None, decimais: int) -> str | None:
    """Repõe a vírgula que o OCR perdeu ou trocou. É só um palpite a ser provado."""
    digitos = re.sub(r"\D", "", texto or "")
    if len(digitos) <= decimais:
        return None
    corte = len(digitos) - decimais
    return str(Decimal(digitos[:corte] + ("." + digitos[corte:] if decimais else "")))


def data(texto: str | None) -> str | None:
    achada = _DATA.match((texto or "").strip())
    if not achada:
        return None
    try:
        return date(int(achada[3]), int(achada[2]), int(achada[1])).isoformat()
    except ValueError:
        return None


def _rotulos(palavras: Sequence[Palavra]) -> list[tuple[float, float, float, float]]:
    """Rótulos achados perto do lugar esperado: (x lido, y lido, x do modelo, y do modelo)."""
    pares: list[tuple[float, float, float, float]] = []
    for rotulo, x, y in ANCORAS:
        perto = [
            p
            for p in palavras
            if simples(p.texto) == rotulo
            and abs((p.x0 + p.x1) / 2 - x) < 0.06
            and abs(p.meio - y) < 0.05
        ]
        if perto:
            p = min(perto, key=lambda p: abs((p.x0 + p.x1) / 2 - x) + abs(p.meio - y))
            pares.append(((p.x0 + p.x1) / 2, p.meio, x, y))
    return pares


def alinhar(palavras: Sequence[Palavra]) -> list[Palavra]:
    """Ajuste afim pelos rótulos fixos. Sem rótulos bastantes, devolve como está."""
    pares = _rotulos(palavras)
    if len(pares) < 5:
        return list(palavras)
    em_x = em_y = (0.0, 0.0, 0.0)
    for _ in range(4):
        novo_x = _minimos([(a, b, x) for a, b, x, _ in pares])
        novo_y = _minimos([(a, b, y) for a, b, _, y in pares])
        if novo_x is None or novo_y is None:
            return list(palavras)
        em_x, em_y = novo_x, novo_y
        erros = [
            abs(_aplica(em_x, a, b) - x) + abs(_aplica(em_y, a, b) - y) for a, b, x, y in pares
        ]
        if max(erros) < 0.004 or len(pares) <= 5:
            break
        pares.pop(erros.index(max(erros)))
    return [
        p.model_copy(
            update={
                "x0": _aplica(em_x, p.x0, p.meio),
                "x1": _aplica(em_x, p.x1, p.meio),
                "y0": _aplica(em_y, (p.x0 + p.x1) / 2, p.y0),
                "y1": _aplica(em_y, (p.x0 + p.x1) / 2, p.y1),
            }
        )
        for p in palavras
    ]


def _aplica(k: tuple[float, float, float], a: float, b: float) -> float:
    return k[0] * a + k[1] * b + k[2]


def _minimos(pontos: list[tuple[float, float, float]]) -> tuple[float, float, float] | None:
    """Mínimos quadrados de z = p·a + q·b + r, resolvido por Cramer."""
    m = [[0.0] * 3 for _ in range(3)]
    v = [0.0] * 3
    for a, b, z in pontos:
        linha = (a, b, 1.0)
        for i in range(3):
            v[i] += linha[i] * z
            for j in range(3):
                m[i][j] += linha[i] * linha[j]

    def det(t: list[list[float]]) -> float:
        return (
            t[0][0] * (t[1][1] * t[2][2] - t[1][2] * t[2][1])
            - t[0][1] * (t[1][0] * t[2][2] - t[1][2] * t[2][0])
            + t[0][2] * (t[1][0] * t[2][1] - t[1][1] * t[2][0])
        )

    base = det(m)
    if abs(base) < 1e-9:
        return None
    k = [
        det([[v[i] if j == c else m[i][j] for j in range(3)] for i in range(3)]) / base
        for c in range(3)
    ]
    return k[0], k[1], k[2]


Par = tuple[Palavra, Palavra]


class Pagina:
    def __init__(self, originais: Sequence[Palavra], origem: Origem) -> None:
        self.origem = origem
        self.pagina = originais[0].pagina if originais else 1
        # A posição alinhada escolhe o campo; a original é a que aparece na tela.
        alinhadas = alinhar(originais)
        self.pares = sorted(
            (
                par
                for par in zip(alinhadas, originais, strict=True)
                if not _SUJEIRA.match(par[1].texto)
            ),
            key=lambda p: (p[0].meio, p[0].x0),
        )
        pontos = [(a.x0, a.meio, o.x0, o.meio) for a, o in zip(alinhadas, originais, strict=True)]
        identidade = (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)
        self.volta_x = _minimos([(a, b, x) for a, b, x, _ in pontos]) or identidade[0]
        self.volta_y = _minimos([(a, b, y) for a, b, _, y in pontos]) or identidade[1]

    def celula(self, x0: float, x1: float, meio: float) -> tuple[float, float, float, float]:
        """Caixa da célula no modelo, levada de volta para a posição na página original."""
        cantos = [(x, y) for x in (x0, x1) for y in (meio - 0.0043, meio + 0.0043)]
        xs = [_aplica(self.volta_x, a, b) for a, b in cantos]
        ys = [_aplica(self.volta_y, a, b) for a, b in cantos]
        return max(min(xs), 0), max(min(ys), 0), min(max(xs), 1), min(max(ys), 1)

    def linhas(self, x0: float, x1: float, y0: float, y1: float) -> list[list[Par]]:
        """Agrupa palavras em linhas seguindo o vizinho da esquerda.

        Papel digitalizado empena: a linha sobe ou desce aos poucos, então a comparação é
        sempre com a palavra mais próxima, nunca com a primeira da linha.
        """
        dentro = sorted(
            (q for q in self.pares if x0 <= (q[0].x0 + q[0].x1) / 2 < x1 and y0 <= q[0].meio < y1),
            key=lambda q: q[0].x0,
        )
        grupos: list[list[Par]] = []
        for par in dentro:
            perto = min(grupos, key=lambda g: abs(g[-1][0].meio - par[0].meio), default=None)
            if perto is not None and abs(perto[-1][0].meio - par[0].meio) < 0.0036:
                perto.append(par)
            else:
                grupos.append([par])
        inclinacoes = sorted(
            (g[-1][0].meio - g[0][0].meio) / (g[-1][0].x0 - g[0][0].x0)
            for g in grupos
            if g[-1][0].x0 - g[0][0].x0 > 0.15
        )
        queda = inclinacoes[len(inclinacoes) // 2] if inclinacoes else 0.0

        def altura(g: list[Par]) -> float:
            return g[0][0].meio - queda * (g[0][0].x0 - x0)

        saida: list[list[Par]] = []
        for g in sorted(grupos, key=altura):
            if saida and altura(g) - altura(saida[-1]) < 0.0036:
                saida[-1] = sorted([*saida[-1], *g], key=lambda q: q[0].x0)
            else:
                saida.append(g)
        return saida

    def regiao(self, x0: float, x1: float, y0: float, y1: float) -> list[Par]:
        return [par for linha in self.linhas(x0, x1, y0, y1) for par in linha]

    def campo(
        self,
        pares: Iterable[Par],
        converte: Callable[[str], str | None],
        juncao: str = "",
        celula: tuple[float, float, float] | None = None,
    ) -> Campo:
        """`celula` é (x0, x1, y do meio) no modelo: onde o campo deveria estar."""
        achadas = [original for _, original in pares]
        onde = self.celula(*celula) if celula else None
        if not achadas:
            return Campo(origem=self.origem, pagina=self.pagina, caixa=onde, celula=onde)
        trecho = " ".join(p.texto for p in achadas)
        return Campo(
            valor=converte(juncao.join(p.texto for p in achadas)),
            trecho=trecho[:200],
            pagina=achadas[0].pagina,
            caixa=(
                min(p.x0 for p in achadas),
                min(p.y0 for p in achadas),
                max(p.x1 for p in achadas),
                max(p.y1 for p in achadas),
            ),
            origem=self.origem,
            celula=onde,
        )


def _chave(palavras: Sequence[Palavra]) -> str | None:
    """Chave de acesso de 44 dígitos, conferida pelo dígito verificador (módulo 11)."""
    for p in palavras:
        d = re.sub(r"\D", "", p.texto)
        if len(d) == 44:
            soma = sum(int(c) * (2 + i % 8) for i, c in enumerate(reversed(d[:43])))
            resto = soma % 11
            if int(d[43]) == (0 if resto < 2 else 11 - resto):
                return d
    return None


def parece_light(palavras: Sequence[Palavra]) -> bool:
    chave = _chave(palavras)
    if chave:
        return chave[6:20] == CNPJ_LIGHT
    texto = simples(" ".join(p.texto for p in palavras))
    if CNPJ_LIGHT in re.sub(r"[./\-\s]", "", texto):
        return True
    # Cópia ruim: o desenho da página denuncia o modelo, pelos rótulos nos lugares certos.
    return len(_rotulos(palavras)) >= 7


def impedimentos(texto: str) -> tuple[str, ...]:
    """O que esta versão não confere, percebido antes de qualquer cálculo."""
    t = simples(texto)
    achados: list[str] = []
    if re.search(r"\bGRUPO B|\bB[1-4]\b ?-|BAIXA TENSAO|RESIDENCIAL|TARIFA BRANCA", t):
        achados.append("Conta do Grupo B (baixa tensão). Esta versão confere só o Grupo A.")
    if re.search(r"MERCADO LIVRE|CONSUMIDOR LIVRE|\bACL\b|AMBIENTE DE CONTRATACAO LIVRE", t):
        achados.append("Conta do mercado livre. Esta versão confere só o mercado cativo.")
    if re.search(r"ENERGIA INJETADA|SCEE|GERACAO DISTRIBUIDA|\bGD ?I{1,3}\b|ENERGIA COMPENSADA", t):
        achados.append("Conta com geração solar ou compensação de energia, fora desta versão.")
    return tuple(achados)


def _classe(descricao: str, modalidade: str | None) -> tuple[str, str, bool, bool]:
    """(tipo, posto, informativo, reconhecido) a partir do nome impresso da linha."""
    t = simples(descricao)
    fora = bool(re.search(r"\bH[FE]P\b|FORA (DE )?PONTA|\bF\.? ?PONTA", t))
    ponta = not fora and bool(re.search(r"\bHP\b|\bPONTA\b", t))
    posto = "FORA_PONTA" if fora else "PONTA" if ponta else "UNICO"
    if re.search(
        r"RETENC|RETIDO|IN ?RFB|IMPOST\w* RE|(IRPJ|CSL\w|COFINS|PIS)\W*(ENERGIA|DEMANDA)", t
    ):
        # Vem antes: "Imposto Retido PIS - Demanda" não é cobrança de demanda.
        return "RETENCAO", "UNICO", False, True
    if "TRAPASS" in t or ("DEMANDA" in t and "EXCED" in t and "REAT" not in t):
        return "ULTRAPASSAGEM", posto if modalidade == "AZUL" else "UNICO", False, True
    if "DEMANDA" in t and "REAT" in t:
        return "DEMANDA_REATIVA", posto, False, True
    if "DEMANDA" in t:
        return "DEMANDA", posto if modalidade == "AZUL" else "UNICO", False, True
    if "ENERGIA REAT" in t or ("REATIV" in t and "KWH" in t):
        return "ENERGIA_REATIVA", posto, False, posto != "UNICO"
    if re.search(r"ENERGIA AT(IVA)?\b", t) or t.startswith("CONSUMO"):
        return "CONSUMO", posto, False, posto != "UNICO"
    if "BANDEIRA" in t:
        return "BANDEIRA", "UNICO", True, True
    regras = (
        (r"\bJUROS", "JUROS"),
        (r"\bMULTA", "MULTA"),
        (r"IPCA|IGP|ATUALIZ|CORRECAO MONET", "ATUALIZACAO"),
        (r"\b[IL1]{1,3}UM", "ILUMINACAO_PUBLICA"),
        (r"\bFECP|\bICMS\b|\bPIS\b|COFINS", "TRIBUTO"),
        (
            r"DEVOLUC|RESTITUIC|CREDITO|RESSARC|ADIANTAMENTO|COMPENSACAO DE (DIC|FIC|DMIC)|\bDIC\b|\bFIC\b",
            "CREDITO",
        ),
    )
    for padrao, tipo in regras:
        if re.search(padrao, t):
            return tipo, "UNICO", False, True
    return "OUTRO", "UNICO", False, False


def _enquadramento(texto: str) -> tuple[str | None, str | None, bool]:
    """(subgrupo, modalidade, certo). O subgrupo sai impresso duas vezes na mesma linha."""
    t = simples(texto)
    grupos = re.findall(r"\b(A1|A2|A3A|A3|A4|AS)\b", t)
    modalidade = "VERDE" if "VERDE" in t else "AZUL" if "AZUL" in t else None
    subgrupo = {"A3A": "A3a"}.get(grupos[0], grupos[0]) if grupos else None
    return subgrupo, modalidade, len(grupos) >= 2 and len(set(grupos)) == 1


def _competencia(texto: str) -> str | None:
    achada = re.match(r"^([A-Z]{3})/?(20\d{2})$", simples(texto))
    if not achada or achada[1] not in MESES:
        return None
    return f"{achada[2]}-{MESES.index(achada[1]) + 1:02d}"


def _municipio(texto: str) -> str | None:
    """Só o nome da cidade, que define a lei de iluminação pública. O endereço não é guardado."""
    achado = re.search(r"- ([A-Z ]{4,40}), ?RJ\b", simples(texto))
    return achado[1].strip() if achado else None


def ler(palavras: Sequence[Palavra], origem: Origem) -> ContaLida:
    pag = Pagina(palavras, origem)
    numero_pagina = palavras[0].pagina if palavras else 1
    inteiro = " ".join(p.texto for p in palavras)
    campos: dict[str, Campo] = {}

    classificacao = pag.regiao(0.07, 0.33, 0.1040, 0.1280)
    subgrupo, modalidade, certo = _enquadramento(" ".join(a.texto for a, _ in classificacao))
    campos["subgrupo"] = pag.campo(classificacao, lambda _: subgrupo, " ")
    campos["modalidade"] = pag.campo(classificacao, lambda _: modalidade, " ")
    campos["subgrupo"].conferido = certo
    campos["modalidade"].conferido = certo and modalidade is not None
    for nome, x0, x1 in (
        ("leitura_anterior", 0.52, 0.63),
        ("leitura_atual", 0.63, 0.735),
        ("proxima_leitura", 0.81, 0.93),
    ):
        campos[nome] = pag.campo(
            pag.regiao(x0, x1, 0.1210, 0.1330), data, celula=(x0, x1 - 0.005, 0.1267)
        )
    municipio = pag.campo(pag.regiao(0.07, 0.52, 0.1650, 0.1860), _municipio, " ")
    if municipio.valor is not None:
        municipio.trecho = municipio.valor  # sem o bairro
        municipio.conferido = municipio.valor == "RIO DE JANEIRO"
        campos["municipio"] = municipio
    campos["dias"] = pag.campo(
        pag.regiao(0.735, 0.81, 0.1210, 0.1330), numero, celula=(0.738, 0.805, 0.1267)
    )
    campos["competencia"] = pag.campo(pag.regiao(0.07, 0.175, 0.2480, 0.2650), _competencia)
    campos["vencimento"] = pag.campo(
        pag.regiao(0.175, 0.283, 0.2480, 0.2650), data, celula=(0.178, 0.280, 0.2560)
    )
    campos["total_impresso"] = pag.campo(
        # A releitura usa o canhoto, onde o mesmo total aparece sem o "R$" colado.
        pag.regiao(0.283, 0.46, 0.2480, 0.2650),
        numero,
        celula=(0.790, 0.930, 0.7490),
    )

    aviso = pag.regiao(0.07, 0.94, 0.2700, 0.3400)
    texto_aviso = simples(" ".join(a.texto for a, _ in aviso))
    perdas = re.search(r"PERDA\w* DE TRANSFORMA\S* ?=? ?(\d[\d,.]*) ?%", texto_aviso)
    campos["medicao_no_secundario"] = Campo(
        valor="true" if perdas else "false",
        trecho=perdas[0] if perdas else None,
        pagina=numero_pagina,
        caixa=pag.campo(aviso[:6], str).caixa if perdas else None,
        origem=origem,
    )
    _tributos(pag, campos)
    _demandas(pag, campos, modalidade)
    _medidor(pag, campos, modalidade)
    linhas = _itens(pag, modalidade)

    alvo = pag.regiao(0.07, 0.76, 0.5255, 0.5400)
    for nome, coluna in (
        ("soma_pis_cofins", "pis_cofins"),
        ("total_nota", "base_icms"),
        ("valor_icms", "icms"),
    ):
        lugar = _lugar(coluna, alvo, 0.5315)
        if nome == "total_nota":
            # Também impresso no canhoto, depois de asteriscos: releitura em outro lugar.
            lugar = (0.478, 0.560, 0.7490)
        campos[nome] = pag.campo(_celula(alvo, coluna), numero, celula=lugar)

    instalacao = pag.campo(pag.regiao(0.33, 0.46, 0.1420, 0.1570), str).valor
    return ContaLida(
        layout=LAYOUT,
        origem=origem,
        paginas=(numero_pagina,),
        codigo_instalacao=re.sub(r"\D", "", instalacao or "") or None,
        chave_acesso=_chave(palavras),
        campos=campos,
        linhas=linhas,
        impedimentos=impedimentos(
            " ".join([*(a.texto for a, _ in classificacao), "|", *(_descricoes(linhas))])
            + (" MERCADO LIVRE" if "MERCADO LIVRE" in simples(inteiro) else "")
        ),
    )


# Áreas de letra miúda, relidas em bloco: classificação, itens, medidor e contrato.
BLOCOS = (
    (0.070, 0.330, 0.1040, 0.1280),
    (0.070, 0.312, INICIO_ITENS, FIM_ITENS),
    (0.110, 0.290, 0.5730, 0.6600),
    (0.765, 0.935, 0.4050, 0.5300),
)


def blocos(palavras: Sequence[Palavra]) -> list[tuple[float, float, float, float]]:
    """Onde estão os BLOCOS na página original."""
    pag = Pagina(palavras, Origem.OCR)
    saida = []
    for x0, x1, y0, y1 in BLOCOS:
        a, b, _, _ = pag.celula(x0, x1, y0)
        _, _, c, d = pag.celula(x0, x1, y1)
        saida.append((a, b, c, d))
    return saida


def _descricoes(linhas: list[LinhaLida]) -> list[str]:
    return [x.campos["descricao"].valor or "" for x in linhas]


def _celula(linha: list[Par], coluna: str) -> list[Par]:
    x0, x1 = COLUNAS[coluna]
    # Números são alinhados à direita: a borda direita diz a coluna.
    return [par for par in linha if x0 < par[0].x1 - 0.002 <= x1 and par[0].x0 > x0 - 0.03]


def _altura(linha: list[Par], x: float) -> float:
    """Altura da linha naquele ponto, pela palavra mais próxima."""
    return min(linha, key=lambda q: abs((q[0].x0 + q[0].x1) / 2 - x))[0].meio


def _lugar(coluna: str, linha: list[Par], padrao: float = 0) -> tuple[float, float, float]:
    x0, x1 = COLUNAS[coluna]
    meio = _altura(linha, (x0 + x1) / 2) if linha else padrao
    return x0 + (0.004 if coluna != "unidade" else 0), x1 - 0.002, meio


def _itens(pag: Pagina, modalidade: str | None) -> list[LinhaLida]:
    saida: list[LinhaLida] = []
    for linha in pag.linhas(0.07, 0.762, INICIO_ITENS, FIM_ITENS):
        celulas = {c: _celula(linha, c) for c in COLUNAS}
        usadas = {id(par) for c in celulas.values() for par in c}
        nome = [par for par in linha if id(par) not in usadas and par[0].x0 < 0.33]
        campos = {"descricao": pag.campo(nome, lambda t: t[:200], " ")}
        descricao = campos["descricao"].valor or ""
        tipo, posto, informativo, reconhecido = _classe(descricao, modalidade)
        if tipo in REGULADOS and not (celulas["quantidade"] and celulas["preco"]):
            reconhecido = False
        valor = pag.campo(celulas["valor"], numero, celula=_lugar("valor", linha))
        if informativo and valor.valor is None:
            # "Adicional Bandeiras - Já incluído" e, embaixo, "Bandeira X  1.234,56".
            if nome and numero(nome[-1][0].texto) is not None:
                valor = pag.campo(nome[-1:], numero)
            else:
                continue
        elif valor.valor is None and not celulas["valor"] and len(nome) < 2:
            continue
        campos["valor"] = valor
        for coluna in ("quantidade", "preco", "pis_cofins", "base_icms", "aliquota_icms", "icms",
                       "tarifa"):  # fmt: skip
            if celulas[coluna] or tipo in REGULADOS:
                campos[coluna] = pag.campo(celulas[coluna], numero, celula=_lugar(coluna, linha))
        if celulas["unidade"] or tipo in REGULADOS:
            campos["unidade"] = pag.campo(celulas["unidade"], _unidade)
        base = campos["descricao"]
        campos["tipo"] = base.model_copy(
            update={
                "valor": tipo,
                "conferido": reconhecido,
                "revisar": not reconhecido,
                "motivo": None if reconhecido else "Não reconhecemos este item. Escolha o tipo.",
            }
        )
        campos["posto"] = base.model_copy(update={"valor": posto, "conferido": reconhecido})
        campos["composicao"] = base.model_copy(
            update={"valor": "INFORMATIVO" if informativo else "SOMA", "conferido": reconhecido}
        )
        base.conferido = reconhecido
        if tipo in ("JUROS", "MULTA"):
            _atraso(campos, descricao)
        saida.append(LinhaLida(numero=len(saida) + 1, campos=campos))
    return saida


def _atraso(campos: dict[str, Campo], descricao: str) -> None:
    base = campos["descricao"]
    sobre = re.search(r"SOBRE R\$ ?([\d.,]+)", simples(descricao))
    dias = re.search(r"(\d+) ?DIA", simples(descricao))
    valor = numero(sobre[1]) if sobre else None
    campos["referencia"] = base.model_copy(update={"valor": valor, "conferido": False})
    if campos["tipo"].valor == "JUROS":
        campos["dias"] = base.model_copy(
            update={"valor": dias[1] if dias else None, "conferido": False}
        )


def _unidade(texto: str) -> str | None:
    t = simples(texto)
    return "kW" if t == "KW" else "kWh" if re.fullmatch(r"KW[HN]", t) else None


def _tributos(pag: Pagina, campos: dict[str, Campo]) -> None:
    linhas = pag.linhas(0.763, 0.94, 0.3580, 0.3900)
    for chave, sufixo, altura in (("PIS", "pis", 0.3662), ("COF", "cofins", 0.3753)):
        linha = next((x for x in linhas if simples(x[0][0].texto).startswith(chave)), [])
        for nome, x0, x1 in (
            ("base_" + chave.lower(), 0.8075, 0.853),
            ("aliquota_" + sufixo, 0.853, 0.886),
            ("valor_" + sufixo, 0.886, 0.932),
        ):
            pares = [p for p in linha if x0 < p[0].x1 <= x1 and p[0].x0 > x0 - 0.02]
            campos[nome] = pag.campo(
                pares, numero, celula=(x0, x1, _altura(linha, x1) if linha else altura)
            )


def _demandas(pag: Pagina, campos: dict[str, Campo], modalidade: str | None) -> None:
    postos = ("PONTA", "FORA_PONTA") if modalidade == "AZUL" else ("UNICO",)
    for posto in postos:
        campos[f"demanda_contratada_{posto}"] = Campo(origem=pag.origem)
    for linha in pag.linhas(0.763, 0.94, 0.4050, 0.5400):
        texto = " ".join(p.texto for p, _ in linha)
        if not simples(texto).startswith("DEMANDA"):
            continue
        _, posto, _, _ = _classe(texto, "AZUL")
        nome = f"demanda_contratada_{posto if modalidade == 'AZUL' else 'UNICO'}"
        if nome in campos and campos[nome].valor is None:
            campos[nome] = pag.campo(
                [p for p in linha if p[0].x1 > 0.87],
                numero,
                celula=(0.86, 0.925, _altura(linha, 0.9)),
            )


GRANDEZAS = {
    ("ENERGIA", False): "ENERGIA_ATIVA", ("DEMANDA", False): "DEMANDA_ATIVA",
    ("ENERGIA", True): "ENERGIA_REATIVA", ("DEMANDA", True): "DEMANDA_REATIVA",
}  # fmt: skip


def _continua(antes: dict[str, Campo | None], depois: dict[str, Campo]) -> bool:
    fim = antes["_atual"]
    return (
        fim is not None
        and fim.valor is not None
        and fim.valor == depois["_anterior"].valor
        and depois["_atual"].valor is not None
        and depois[""].valor is not None
        and antes[""] is not None
        and antes[""].valor is not None
    )


def _soma(a: Campo, b: Campo) -> Campo:
    caixas = [c.caixa for c in (a, b) if c.caixa]
    return a.model_copy(
        update={
            "valor": str(Decimal(a.valor or 0) + Decimal(b.valor or 0)),
            "trecho": f"{a.trecho} + {b.trecho}",
            "caixa": (
                min(c[0] for c in caixas), min(c[1] for c in caixas),
                max(c[2] for c in caixas), max(c[3] for c in caixas),
            ) if caixas else None,
            "celula": None,
        }
    )  # fmt: skip


def _numeros(linha: Sequence[Par]) -> bool:
    """Há pelo menos dois números nas colunas de leitura do medidor."""
    return sum(numero(a.texto) is not None for a, _ in linha if a.x0 > 0.29) >= 2


def _medidor(pag: Pagina, campos: dict[str, Campo], modalidade: str | None) -> None:
    ambiguas: set[str] = set()
    # O quadro sempre traz as grandezas nesta ordem.
    postos = ("PONTA", "FORA_PONTA") if modalidade == "AZUL" else ("UNICO",)
    ordem = [
        *(("ENERGIA_ATIVA", p) for p in ("PONTA", "FORA_PONTA")),
        *(("DEMANDA_ATIVA", p) for p in postos),
        *(("ENERGIA_REATIVA", p) for p in ("PONTA", "FORA_PONTA")),
        *(("DEMANDA_REATIVA", p) for p in postos),
    ]
    ultima = -1
    for linha in pag.linhas(0.06, 0.462, 0.5730, 0.6600):
        nome = simples(" ".join(p.texto for p, _ in linha if p.x0 >= 0.110 and p.x1 < 0.29))
        familia = "DEMANDA" if "DEM" in nome else "ENERGIA" if "ENE" in nome else None
        posto = "FORA_PONTA" if "FORA" in nome else "PONTA" if "PONTA" in nome else "UNICO"
        if familia is not None:
            grandeza = GRANDEZAS[(familia, "REA" in nome)]
        elif 0 <= ultima < len(ordem) - 1 and ordem[ultima + 1][1] == posto and _numeros(linha):
            # Nome ilegível: vale a posição, desde que o posto lido seja o esperado.
            grandeza = ordem[ultima + 1][0]
        else:
            continue
        if (grandeza, posto) in ordem:
            ultima = ordem.index((grandeza, posto))
        base = f"medicao_{grandeza}_{posto}"
        lidos: dict[str, Campo] = {}
        for sufixo, x0, x1 in (
            ("_anterior", 0.290, 0.3225),
            ("_atual", 0.3225, 0.366),
            ("_constante", 0.366, 0.408),
            ("", 0.408, 0.462),
        ):
            lidos[sufixo] = pag.campo(
                [p for p in linha if x0 < p[0].x1 <= x1],
                numero,
                celula=(x0 - 0.004, x1 - 0.004, _altura(linha, x1)),
            )
        antes = {s: campos.get(base + s) for s in lidos}
        if antes[""] is None:
            campos |= {base + s: c for s, c in lidos.items()}
        elif _continua(antes, lidos):
            # Ciclo dividido na virada de tarifa ou bandeira: as leituras se emendam.
            if Decimal(lidos[""].valor or 0) > Decimal(antes[""].valor or 0):
                campos[base + "_constante"] = lidos["_constante"]
            campos[base] = _soma(antes[""], lidos[""])
            campos[base + "_atual"] = lidos["_atual"]
        elif base not in ambiguas:
            ambiguas.add(base)
            for sufixo in lidos:
                campo = campos[base + sufixo]
                campo.revisar, campo.conferido = True, False
                campo.motivo = "O medidor traz esta grandeza mais de uma vez. Confira na conta."
