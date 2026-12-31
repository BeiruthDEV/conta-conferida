"""Contas de conferência com os números do próprio documento.

Serve para decidir o que vai à revisão. Não calcula o valor esperado da conta nem usa
tabela oficial: só verifica se o que foi lido fecha com o que está impresso ao lado.
"""

from collections.abc import Callable
from datetime import date
from decimal import ROUND_DOWN, Decimal

from auditoria.leitura.tipos import Campo, ContaLida, LinhaLida, Origem

CENT = Decimal("0.01")
CEM = Decimal(100)
REGULADOS = {"CONSUMO", "DEMANDA", "ULTRAPASSAGEM", "ENERGIA_REATIVA", "DEMANDA_REATIVA"}
PERDAS = (Decimal(1), Decimal("1.025"), Decimal("1.01"))
OBRIGATORIOS = (
    "subgrupo", "modalidade", "leitura_anterior", "leitura_atual", "competencia",
    "total_impresso", "aliquota_pis", "aliquota_cofins",
)  # fmt: skip
OPCIONAIS = ("dias",)
DE_ITEM = ("quantidade", "unidade", "preco", "tarifa", "base_icms", "aliquota_icms", "icms",
           "pis_cofins")  # fmt: skip

DE_ITEM_CERTO = {"quantidade", "preco", "tarifa"}

NAO_LIDO = "Não conseguimos ler este campo. Digite o valor que está na conta."
SEM_PROVA = "A imagem não permite confirmar este valor. Compare com a conta."
IMAGEM_RUIM = "A imagem está difícil de ler. Confira este campo ou envie uma cópia mais nítida."
# Abaixo disso, a cópia é ruim a ponto de duas leituras erradas concordarem por acaso.
MINIMO_PROVADO = 0.6
SOMA = (
    "A soma dos lançamentos não fecha com o total impresso. "
    "Confira se falta alguma linha ou se algum valor está diferente da conta."
)
NAO_FECHA = "Este valor não fecha com os outros da mesma conta. Compare com o documento."


def _d(campo: Campo | None) -> Decimal | None:
    return Decimal(campo.valor) if campo is not None and campo.valor is not None else None


def _perto(a: Decimal | None, b: Decimal | None, folga: Decimal = CENT) -> bool:
    return a is not None and b is not None and abs(a - b) <= folga


def _marca(*campos: Campo | None) -> None:
    for campo in campos:
        if campo is not None and campo.valor is not None:
            campo.conferido = True


def _pede(campo: Campo, motivo: str) -> None:
    if not campo.revisar:
        campo.revisar, campo.motivo = True, motivo


def _todos(conta: ContaLida) -> list[Campo]:
    return [*conta.campos.values(), *(f for x in conta.linhas for f in x.campos.values())]


def conferir(conta: ContaLida, repetido: Callable[[str, str], int]) -> ContaLida:
    """Texto nativo: prova o que der e manda à revisão o que faltar ou não fechar."""
    provar(conta, repetido)
    _decidir(conta)
    return conta


def resolver(conta: ContaLida, repetido: Callable[[str, str], int]) -> ContaLida:
    """Digitalizada: cada campo tem até três leituras. Fica a que as contas provam.

    Sem prova aritmética, só vale quando todas as leituras são iguais e nada a contradiz.
    """
    campos = _todos(conta)
    fixos = {id(c) for c in campos if c.conferido}
    revisados = {id(c): c.motivo for c in campos if c.revisar}

    def tentar() -> int:
        for c in campos:
            c.conferido = id(c) in fixos
            c.revisar, c.motivo = id(c) in revisados, revisados.get(id(c))
        provar(conta, repetido)
        return sum(c.conferido for c in campos)

    placar = tentar()
    for _ in range(2):
        antes = placar
        for c in campos:
            if c.conferido or not (c.outras or c.palpites):
                continue
            atual = c.valor
            for opcao in dict.fromkeys((*c.outras, *c.palpites)):
                if opcao is None or opcao == c.valor:
                    continue
                anterior, c.valor = c.valor, opcao
                novo = tentar()
                if novo > placar and c.conferido:
                    placar, atual = novo, opcao
                else:
                    c.valor = anterior
            c.valor = atual
            tentar()
        if placar == antes:
            break
    numericos = [c for c in campos if c.celula is not None]
    boa = sum(c.conferido for c in numericos) >= len(numericos) * MINIMO_PROVADO
    if not boa:
        for c in campos:
            c.conferido = False
            _pede(c, IMAGEM_RUIM)
    for c in campos:
        if boa and not c.conferido and not c.revisar and c.valor is not None and len(c.outras) >= 2:
            c.conferido = all(o == c.valor for o in c.outras)
    _decidir(conta)
    return conta


def provar(conta: ContaLida, repetido: Callable[[str, str], int]) -> None:
    """`repetido(valor, tipo)` diz quantas vezes o valor aparece na página."""
    c = conta.campos
    _periodo(c, repetido)
    _totais(conta, repetido)
    taxa = _taxa_pis_cofins(c)
    for linha in conta.linhas:
        _linha(linha, taxa)
    _medicoes(conta)


def _periodo(c: dict[str, Campo], repetido: Callable[[str, str], int]) -> None:
    datas = [c.get(k) for k in ("leitura_anterior", "leitura_atual")]
    dias = _d(c.get("dias"))
    if all(x is not None and x.valor for x in datas) and dias is not None:
        a, b = (date.fromisoformat(x.valor) for x in datas if x is not None and x.valor)
        if (b - a).days == dias:
            _marca(*datas, c.get("dias"))
            proxima = c.get("proxima_leitura")
            if (
                proxima
                and proxima.valor
                and 25 <= (date.fromisoformat(proxima.valor) - b).days <= 36
            ):
                _marca(proxima)
            mes = c.get("competencia")
            if mes and mes.valor and b.strftime("%Y-%m") == mes.valor:
                _marca(mes)
        else:
            for x in (*datas, c.get("dias")):
                if x is not None:
                    _pede(x, NAO_FECHA)
    vencimento = c.get("vencimento")
    if vencimento and vencimento.valor and repetido(vencimento.valor, "data") >= 2:
        _marca(vencimento)


def _totais(conta: ContaLida, repetido: Callable[[str, str], int]) -> None:
    c = conta.campos
    somaveis = [
        x for x in conta.linhas if (x.campos["composicao"].valor or "SOMA") == "SOMA"
    ]  # fmt: skip
    valores = [_d(x.campos["valor"]) for x in somaveis]
    total = _d(c.get("total_impresso"))
    soma_fecha = None not in valores and total == sum(
        (v for v in valores if v is not None), CENT * 0
    )
    if total is None and valores and None not in valores:
        # O total ficou ilegível no quadro principal. Só vale a soma se ela também estiver
        # impressa em outro ponto da página, como o canhoto de pagamento.
        soma = sum((v for v in valores if v is not None), CENT * 0)
        if repetido(str(soma), "numero"):
            c["total_impresso"].valor, total, soma_fecha = str(soma), soma, True
    if total is not None and (soma_fecha or repetido(str(total), "numero") >= 2):
        _marca(c["total_impresso"])
    if soma_fecha:
        _marca(*(x.campos["valor"] for x in somaveis))
    elif total is not None and None not in valores:
        _pede(c["total_impresso"], SOMA)
    com_base = [x for x in conta.linhas if "base_icms" in x.campos]
    for coluna, campo in (
        ("base_icms", "total_nota"),
        ("icms", "valor_icms"),
        ("pis_cofins", "soma_pis_cofins"),
    ):
        partes = [_d(x.campos.get(coluna)) for x in com_base]
        alvo = _d(c.get(campo))
        if (
            partes
            and None not in partes
            and alvo == sum((p for p in partes if p is not None), CENT * 0)
        ):
            _marca(c[campo], *(x.campos[coluna] for x in com_base))
        elif partes and None not in partes and alvo is not None:
            _pede(c[campo], NAO_FECHA)
    nota, icms = _d(c.get("total_nota")), _d(c.get("valor_icms"))
    bases = [c.get("base_pis"), c.get("base_cof")]
    if nota is not None and icms is not None and all(_d(b) == nota - icms for b in bases):
        _marca(*bases, c["total_nota"], c["valor_icms"])
    for aliquota, valor, base in (
        ("aliquota_pis", "valor_pis", bases[0]),
        ("aliquota_cofins", "valor_cofins", bases[1]),
    ):
        a, v, b = _d(c.get(aliquota)), _d(c.get(valor)), _d(base)
        # Cada linha é arredondada à parte, então o total pode variar alguns centavos.
        if a is not None and b is not None and _perto(b * a / CEM, v, CENT * 4):
            _marca(c[aliquota])
    pis, cofins, junto = (
        _d(c.get("valor_pis")),
        _d(c.get("valor_cofins")),
        _d(c.get("soma_pis_cofins")),
    )
    if pis is not None and cofins is not None and pis + cofins == junto:
        _marca(c["valor_pis"], c["valor_cofins"], c["soma_pis_cofins"])


def _taxa_pis_cofins(c: dict[str, Campo]) -> Decimal | None:
    pis, cofins = _d(c.get("aliquota_pis")), _d(c.get("aliquota_cofins"))
    return None if pis is None or cofins is None else (pis + cofins) / CEM


def _linha(linha: LinhaLida, taxa: Decimal | None) -> None:
    f = linha.campos
    v, q, p, t = (_d(f.get(k)) for k in ("valor", "quantidade", "preco", "tarifa"))
    base, aliquota, icms = (_d(f.get(k)) for k in ("base_icms", "aliquota_icms", "icms"))
    folga = CENT * 3 + (q or 0) * Decimal("0.000001")
    # O produto prova a quantidade quando uma unidade a mais ou a menos passaria da folga.
    if q is not None and p is not None and p > folga * 2 and _perto(q * p, v, folga):
        _marca(f["quantidade"])
    if t is not None and p is not None and taxa is not None and aliquota is not None:
        previsto = t / ((1 - aliquota / CEM) * (1 - taxa))
        if abs(previsto - p) <= Decimal("0.00000001"):
            _marca(f["tarifa"], f["preco"], f["aliquota_icms"])
    if base is not None and base == v:
        _marca(f["base_icms"], f["valor"])
    if base is not None and aliquota is not None and _perto(base * aliquota / CEM, icms):
        _marca(f["icms"])
        if base >= 100:
            _marca(f["aliquota_icms"])
    referencia, dias = _d(f.get("referencia")), _d(f.get("dias"))
    if f["tipo"].valor == "MULTA" and referencia and _perto(referencia / 50, v, CENT * 2):
        _marca(f["referencia"])
    if (
        f["tipo"].valor == "JUROS"
        and referencia
        and dias
        and _perto(referencia * dias / 3000, v, CENT * 2)
    ):
        _marca(f["referencia"], f["dias"])
    if "unidade" in f and f["unidade"].valor:
        esperada = (
            "kW"
            if (f["tipo"].valor or "") in {"DEMANDA", "ULTRAPASSAGEM", "DEMANDA_REATIVA"}
            else "kWh"
        )
        if f["unidade"].valor == esperada:
            _marca(f["unidade"])


def _medicoes(conta: ContaLida) -> None:
    c = conta.campos
    faturadas = {
        (x.campos["tipo"].valor, x.campos["posto"].valor): _d(x.campos.get("quantidade"))
        for x in conta.linhas
    }
    for nome in [k for k in c if k.startswith("medicao_") and f"{k}_constante" in c]:
        valor, antes, depois, fator = (
            _d(c.get(nome + s)) for s in ("", "_anterior", "_atual", "_constante")
        )
        if valor is None:
            continue
        bate = False
        if antes is not None and depois is not None and fator is not None:
            conta_feita = (depois - antes) * fator
            bate = abs(conta_feita - valor) <= 1
        grandeza, posto = nome.removeprefix("medicao_"), "UNICO"
        for p in ("FORA_PONTA", "PONTA", "UNICO"):
            if grandeza.endswith("_" + p):
                grandeza, posto = grandeza.removesuffix("_" + p), p
                break
        tipo = {"ENERGIA_ATIVA": "CONSUMO", "ENERGIA_REATIVA": "ENERGIA_REATIVA"}.get(grandeza)
        cobrada = faturadas.get((tipo, posto)) if tipo else None
        fatores = [
            k for k in PERDAS if (valor * k).quantize(Decimal(1), rounding=ROUND_DOWN) == cobrada
        ]
        fecha = bool(fatores)
        if grandeza == "ENERGIA_ATIVA" and valor >= 100 and len(fatores) == 1:
            perdas = c["medicao_no_secundario"]
            if (fatores[0] != 1) == (perdas.valor == "true"):
                _marca(perdas)
            else:
                _pede(perdas, NAO_FECHA)
        if bate or fecha:
            _marca(c[nome])
        if bate:
            # Um dígito errado no fim da leitura quase não muda o consumo: só vale como prova
            # quando cada unidade da leitura pesa pelo menos meia unidade do consumo.
            if antes == depois:
                # Sem avanço no medidor, qualquer constante "fecha". A Light imprime 1,0000.
                if fator is not None and fator != 1:
                    _pede(c[nome + "_constante"], NAO_FECHA)
            elif fator is not None and fator >= Decimal("0.5"):
                _marca(c[nome + "_anterior"], c[nome + "_atual"], c[nome + "_constante"])
        elif antes is not None and depois is not None and fator:
            for s in ("_anterior", "_atual", "_constante"):
                _pede(c[nome + s], NAO_FECHA)
    for posto in ("UNICO", "PONTA", "FORA_PONTA"):
        contratada = c.get(f"demanda_contratada_{posto}")
        cobrada = faturadas.get(("DEMANDA", posto))
        medida = _d(c.get(f"medicao_DEMANDA_ATIVA_{posto}"))
        if contratada is not None and cobrada is not None:
            v = _d(contratada)
            if v == cobrada or (medida is not None and v is not None and medida > v):
                if v == cobrada:
                    _marca(contratada)
                _marca(*(x.campos["quantidade"] for x in conta.linhas
                         if x.campos["tipo"].valor == "DEMANDA" and v == cobrada
                         and x.campos["posto"].valor == posto))  # fmt: skip


def _decidir(conta: ContaLida) -> None:
    c = conta.campos
    postos = ("PONTA", "FORA_PONTA") if c["modalidade"].valor == "AZUL" else ("UNICO",)
    obrigatorios = [
        *OBRIGATORIOS,
        *(f"demanda_contratada_{p}" for p in postos),
        *(f"medicao_DEMANDA_ATIVA_{p}" for p in postos),
        "medicao_ENERGIA_ATIVA_PONTA",
        "medicao_ENERGIA_ATIVA_FORA_PONTA",
    ]
    for nome in obrigatorios:
        c.setdefault(nome, Campo(origem=conta.origem))
    if any(
        x.campos["tipo"].valor == "ILUMINACAO_PUBLICA" or x.campos["tipo"].revisar
        for x in conta.linhas
    ):
        c.setdefault("municipio", Campo(origem=conta.origem))
    if conta.origem is Origem.OCR:
        # O quadro do medidor traz sempre estas linhas. Se uma sumiu, foi o OCR que perdeu.
        for grandeza in ("ENERGIA_REATIVA_PONTA", "ENERGIA_REATIVA_FORA_PONTA",
                         *(f"DEMANDA_REATIVA_{p}" for p in postos)):  # fmt: skip
            c.setdefault(f"medicao_{grandeza}", Campo(origem=conta.origem))
        for nome in [n for n in c if n.startswith("medicao_") and n.endswith(("PONTA", "UNICO"))]:
            for sufixo in ("_anterior", "_atual", "_constante"):
                c.setdefault(nome + sufixo, Campo(origem=conta.origem))
    for nome, campo in c.items():
        if campo.valor is None and nome not in OPCIONAIS:
            _pede(campo, NAO_LIDO)
    for linha in conta.linhas:
        if linha.campos["valor"].valor is None:
            _pede(linha.campos["valor"], NAO_LIDO)
        # Item sem nome legível, mas com preço ou tarifa: é uma linha de energia ou demanda.
        sem_nome = linha.campos["tipo"].revisar and bool(linha.campos.keys() & DE_ITEM_CERTO)
        if linha.campos["tipo"].valor in REGULADOS or sem_nome:
            for nome in DE_ITEM:
                campo = linha.campos.setdefault(nome, Campo(origem=conta.origem))
                if campo.valor is None:
                    _pede(campo, NAO_LIDO)
    for campo in _todos(conta):
        if campo.trecho and campo.valor is None:
            _pede(campo, NAO_LIDO)
        elif conta.origem is Origem.OCR and campo.valor is not None and not campo.conferido:
            _pede(campo, SEM_PROVA)
