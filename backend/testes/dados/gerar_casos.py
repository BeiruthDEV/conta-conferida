"""Gabarito independente da auditoria. NÃO importa nada de `auditoria`.

Refaz a conta com frações exatas e tarifas copiadas à mão das resoluções homologatórias, e
planta erros conhecidos. Contas fictícias: servem para testar o programa, não como prova de
desempenho em documentos reais. Uso: python -m testes.dados.gerar_casos
"""

import copy
import json
import sys
from calendar import monthrange
from datetime import date, timedelta
from fractions import Fraction as F
from pathlib import Path

ANTES, DEPOIS, NOVA = date(2024, 3, 15), date(2025, 6, 23), date(2026, 3, 15)
# (REH 3.310/2024, REH 3.474/2025, REH 3.571/2026), A4. kW em R$/kW; energia em R$/MWh.
TAR = {
    ("VERDE", "DEMANDA", "UNICO"): ("27.02", "28.05", "28.05"),
    ("VERDE", "CONSUMO", "FORA_PONTA"): ("491.87", "455.86", "500.38"),
    ("VERDE", "CONSUMO", "PONTA"): ("1613.12", "1583.80", "1613.74"),
    ("AZUL", "DEMANDA", "PONTA"): ("38.65", "39.66", "39.70"),
    ("AZUL", "DEMANDA", "FORA_PONTA"): ("27.02", "28.05", "28.05"),
    ("AZUL", "CONSUMO", "FORA_PONTA"): ("491.87", "455.86", "500.38"),
    ("AZUL", "CONSUMO", "PONTA"): ("676.79", "622.49", "652.43"),
}
REATIVO = ("364.41", "310.26", "302.00")
BANDEIRA = {
    "2024-09": "44.63", "2024-10": "78.77", "2024-11": "18.85", "2024-12": "0",
    "2025-01": "0", "2025-02": "0", "2025-03": "0", "2025-04": "0", "2025-05": "18.85",
    "2025-06": "44.63", "2025-07": "44.63", "2025-08": "78.77", "2025-09": "78.77",
    "2025-10": "44.63", "2025-11": "44.63", "2025-12": "18.85", "2026-01": "0",
    "2026-02": "0", "2026-03": "0", "2026-04": "0", "2026-05": "18.85",
}  # fmt: skip


def corta(v: F, casas: int = 2) -> F:
    return F(int(v * 10**casas), 10**casas)


def meio(v: F, casas: int = 2) -> F:
    return F(int(v * 10**casas + F(1, 2)), 10**casas)


def txt(v: F, casas: int = 2) -> str:
    n = int(abs(v) * 10**casas + F(1, 2))
    return f"{'-' if v < 0 else ''}{n // 10**casas}.{n % 10**casas:0{casas}d}"


def proporcional(valores, inicio: date, fim: date) -> F:
    soma, dias, d = F(0), 0, inicio
    while d <= fim:
        soma += F(valores[2 if d >= NOVA else 1 if d >= DEPOIS else 0])
        dias += 1
        d += timedelta(days=1)
    return soma / dias


def linha(n, tipo, posto, qtd, unit: F, icms, pis, cofins, unidade, nome):
    liquido = corta(F(qtd) * unit)
    i, p, c = F(icms) / 100, F(pis) / 100, F(cofins) / 100
    bruto = liquido / ((1 - i) * (1 - p - c))
    vi, vp, vc = meio(bruto * i), meio(bruto * (1 - i) * p), meio(bruto * (1 - i) * c)
    total = liquido + vi + vp + vc
    tarifa = meio(unit, 5)
    return {
        "linha": n, "tipo": tipo, "posto": posto, "descricao": nome, "valor": txt(total),
        "quantidade": str(qtd), "unidade": unidade, "tarifa": txt(tarifa, 5),
        "preco": txt(tarifa / ((1 - i) * (1 - p - c)), 8), "base_icms": txt(total),
        "aliquota_icms": icms, "icms": txt(vi), "pis_cofins": txt(vp + vc),
        "_pis": txt(vp), "_cofins": txt(vc),
    }  # fmt: skip


def conta(mes, modalidade, fp, p, demanda, contrato, reativo=0, icms="24", pis="0.90",
          cofins="4.16", perdas=False, outros=()):  # fmt: skip
    ano, m = int(mes[:4]), int(mes[5:])
    fim = date(ano, m, monthrange(ano, m)[1])
    inicio = date(ano, m, 1)
    k = F(1025, 1000) if perdas else F(1)
    ls = []

    def add(tipo, posto, qtd, unit, un, nome):
        ls.append(linha(len(ls) + 1, tipo, posto, qtd, unit, icms, pis, cofins, un, nome))

    for posto, dc in contrato.items():
        t = proporcional(TAR[(modalidade, "DEMANDA", posto)], inicio, fim)
        medida = int(demanda[posto] * k)
        add("DEMANDA", posto, max(medida, dc), t, "kW", f"Demanda Ativa kW {posto}")
        if F(medida) > F(dc) * F(105, 100):
            add("ULTRAPASSAGEM", posto, medida - dc, 2 * t, "kW", f"Ultrapassagem kW {posto}")
    b = F(BANDEIRA[mes])
    for posto, kwh in (("FORA_PONTA", fp), ("PONTA", p)):
        t = proporcional(TAR[(modalidade, "CONSUMO", posto)], inicio, fim)
        add("CONSUMO", posto, int(kwh * k), (t + b) / 1000, "kWh", f"Energia Ativa kWh {posto}")
    if reativo:
        t = proporcional(REATIVO, inicio, fim) / 1000
        add("ENERGIA_REATIVA", "FORA_PONTA", int(reativo * k), t, "kWh", "Energia Reativa kWh")
    nota = sum(F(x["valor"]) for x in ls)
    tp, tc = sum(F(x["_pis"]) for x in ls), sum(F(x["_cofins"]) for x in ls)
    ti = sum(F(x["icms"]) for x in ls)
    for x in ls:
        del x["_pis"], x["_cofins"]
    for tipo, nome, valor in outros:
        ls.append({"linha": len(ls) + 1, "tipo": tipo, "posto": "UNICO", "descricao": nome,
                   "valor": valor})  # fmt: skip
    med = [("ENERGIA_ATIVA", "FORA_PONTA", fp), ("ENERGIA_ATIVA", "PONTA", p)]
    med += [("DEMANDA_ATIVA", x, v) for x, v in demanda.items()]
    return {
        "unidade": "exemplo", "distribuidora": "LIGHT", "uf": "RJ", "competencia": mes,
        "leitura_anterior": str(inicio - timedelta(days=1)), "leitura_atual": str(fim),
        "subgrupo": "A4", "modalidade": modalidade, "medicao_no_secundario": perdas,
        "demanda_contratada": {x: str(v) for x, v in contrato.items()},
        "medicoes": [{"grandeza": g, "posto": x, "valor": str(v)} for g, x, v in med],
        "tributos": {"base_pis_cofins": txt(nota - ti), "aliquota_pis": pis, "valor_pis": txt(tp),
                     "aliquota_cofins": cofins, "valor_cofins": txt(tc), "base_icms": txt(nota),
                     "valor_icms": txt(ti)},
        "lancamentos": ls, "total_nota": txt(nota),
        "total_impresso": txt(sum(F(x["valor"]) for x in ls)),
    }  # fmt: skip


def acha(c, tipo, posto=None):
    return next(x for x in c["lancamentos"]
                if x["tipo"] == tipo and posto in (None, x["posto"]))  # fmt: skip


def refaz(c, x, unit=None, qtd=None):
    """Recalcula a linha com outra tarifa ou quantidade: o erro fica coerente no total."""
    t = c["tributos"]
    nova = linha(x["linha"], x["tipo"], x["posto"], qtd if qtd is not None else x["quantidade"],
                 F(unit) if unit is not None else F(x["tarifa"]), x["aliquota_icms"],
                 t["aliquota_pis"], t["aliquota_cofins"], x["unidade"], x["descricao"])  # fmt: skip
    del nova["_pis"], nova["_cofins"]
    x.update(nova)


def soma(c):
    c["total_impresso"] = txt(sum(F(x["valor"]) for x in c["lancamentos"]))


V = {"UNICO": 200}
COSIP = ("ILUMINACAO_PUBLICA", "Contribuição de iluminação pública", "60.94")
CREDITO = ("CREDITO", "Devolução de valor cobrado a maior", "-250.00")


def bases():
    a = {"PONTA": 150, "FORA_PONTA": 300}
    yield conta("2024-10", "VERDE", 33936, 4142, {"UNICO": 112}, V, perdas=True, outros=[COSIP])
    yield conta("2024-11", "AZUL", 52100, 6033, {"PONTA": 141, "FORA_PONTA": 288}, a)
    yield conta("2024-12", "VERDE", 21007, 1999, {"UNICO": 210}, V, outros=[COSIP])  # 105,00%
    yield conta("2025-01", "AZUL", 61234, 7001, {"PONTA": 158, "FORA_PONTA": 315}, a)  # 5,0%
    yield conta("2025-02", "VERDE", 18453, 2771, {"UNICO": 199}, V, icms="22", outros=[CREDITO])
    yield conta("2025-03", "VERDE", 40321, 3333, {"UNICO": 250}, V, outros=[COSIP])  # ultrapassa
    yield conta(
        "2025-04", "AZUL", 47777, 5123, {"PONTA": 171, "FORA_PONTA": 290}, a
    )  # ultrapassa P
    yield conta("2025-05", "VERDE", 29873, 3127, {"UNICO": 180}, V, perdas=True)
    yield conta("2025-06", "VERDE", 30618, 3378, {"UNICO": 94}, V, perdas=True)  # virada
    yield conta("2025-06", "AZUL", 55001, 6100, {"PONTA": 149, "FORA_PONTA": 299}, a)  # virada
    yield conta("2025-07", "VERDE", 35111, 4001, {"UNICO": 201}, V, pis="0.75", cofins="3.48")
    yield conta("2025-08", "AZUL", 49999, 5777, {"PONTA": 130, "FORA_PONTA": 260}, a, icms="22")
    yield conta("2025-09", "VERDE", 27654, 2888, {"UNICO": 150}, V, outros=[COSIP, CREDITO])
    yield conta("2025-10", "VERDE", 31313, 3131, {"UNICO": 175}, V)
    yield conta(
        "2025-11", "AZUL", 58888, 6666, {"PONTA": 145, "FORA_PONTA": 333}, a
    )  # ultrapassa FP
    yield conta("2025-12", "VERDE", 25252, 2525, {"UNICO": 160}, V, icms="20")
    yield conta(
        "2026-01", "AZUL", 50505, 5050, {"PONTA": 150, "FORA_PONTA": 300}, a, outros=[COSIP]
    )
    yield conta("2026-03", "VERDE", 28282, 2828, {"UNICO": 188}, V)  # virada de tarifa
    yield conta("2026-04", "AZUL", 53535, 5353, {"PONTA": 120, "FORA_PONTA": 240}, a)
    yield conta("2026-05", "VERDE", 26262, 2626, {"UNICO": 140}, V, pis="1.13", cofins="5.20")


def adulterados(b):
    """Cada caso: (nome, conta, lista de (causa, linhas, diferença em R$))."""

    def caso(nome, i, muda, causa_linhas, fecha=True):
        c = copy.deepcopy(b[i])
        antes = copy.deepcopy(c)
        muda(c)
        if fecha:
            soma(c)
        gabarito = []
        for causa, linhas in causa_linhas:
            depois = sum(F(x["valor"]) for x in c["lancamentos"] if x["linha"] in linhas)
            original = sum(F(x["valor"]) for x in antes["lancamentos"] if x["linha"] in linhas)
            gabarito.append([causa, linhas, txt(depois - original)])
        return {"nome": nome, "conta": c, "gabarito": gabarito}

    def tarifa(tipo, posto, valor):
        return lambda c: refaz(c, acha(c, tipo, posto), valor)

    def duplica(tipo, posto):
        def f(c):
            c["lancamentos"].append({**acha(c, tipo, posto), "linha": len(c["lancamentos"]) + 1})

        return f  # fmt: skip

    def inverte(c):
        x = acha(c, "CREDITO")
        x["valor"] = x["valor"].lstrip("-")

    def dobra(campo):
        def f(c):
            c["lancamentos"].append(
                {
                    "linha": len(c["lancamentos"]) + 1,
                    "tipo": "TRIBUTO",
                    "posto": "UNICO",
                    "descricao": campo,
                    "valor": c["tributos"][campo],
                }
            )

        return f  # fmt: skip

    def dentro(tipo, posto, quais):
        def f(c):
            x, t = acha(c, tipo, posto), c["tributos"]
            i = 1 - F(x["aliquota_icms"]) / 100
            p = 1 - (F(t["aliquota_pis"]) + F(t["aliquota_cofins"])) / 100
            x["valor"] = txt(corta(F(x["quantidade"]) * F(x["tarifa"])) / (i * p) / F(quais(i, p)))

        return f  # fmt: skip

    def troca(tipo):
        def f(c):
            x, y = acha(c, tipo, "PONTA"), acha(c, tipo, "FORA_PONTA")
            qx, qy = x["quantidade"], y["quantidade"]
            refaz(c, x, qtd=qy)
            refaz(c, y, qtd=qx)

        return f  # fmt: skip

    def ultra(posto, kw, unit):
        def f(c):
            n, t = len(c["lancamentos"]) + 1, c["tributos"]
            x = linha(
                n,
                "ULTRAPASSAGEM",
                posto,
                kw,
                F(unit),
                "24",
                t["aliquota_pis"],
                t["aliquota_cofins"],
                "kW",
                "Ultrapassagem kW",
            )
            del x["_pis"], x["_cofins"]
            c["lancamentos"].append(x)

        return f  # fmt: skip

    def anula(c):
        a, z = acha(c, "CONSUMO", "FORA_PONTA"), acha(c, "CONSUMO", "PONTA")
        a["valor"] = txt(F(a["valor"]) + 731)
        z["valor"] = txt(F(z["valor"]) - 731)

    def anula_tarifa(c):
        refaz(c, acha(c, "DEMANDA", "UNICO"), "30.00")
        x = acha(c, "CONSUMO", "PONTA")
        x["valor"] = txt(F(x["valor"]) - 500)

    def quantidade(tipo, posto, q):
        return lambda c: refaz(c, acha(c, tipo, posto), qtd=q)

    def soma_errada(c):
        c["total_impresso"] = txt(F(c["total_impresso"]) + F("0.01"))

    n = [len(c["lancamentos"]) + 1 for c in b]
    um = [
        caso("tarifa inexistente, total coerente", 0, tarifa("CONSUMO", "FORA_PONTA", "0.58064"), [("TARIFA_ERRADA", [2])]),
        caso("tarifa da Verde na Azul", 1, tarifa("CONSUMO", "PONTA", "1.63197"), [("TARIFA_ERRADA", [4])]),
        caso("vigência anterior na demanda", 6 + 4, tarifa("DEMANDA", "UNICO", "27.02"), [("VIGENCIA_ERRADA", [1])]),
        caso("vigência futura na demanda de ponta", 3, tarifa("DEMANDA", "PONTA", "39.66"), [("VIGENCIA_ERRADA", [1])]),
        caso("virada ignorada no consumo", 8, tarifa("CONSUMO", "PONTA", "1.65775"), [("VIGENCIA_ERRADA", [3])]),
        caso("consumo de ponta em dobro", 2, duplica("CONSUMO", "PONTA"), [("DUPLICIDADE", [n[2]])]),
        caso("demanda em dobro", 13, duplica("DEMANDA", "UNICO"), [("DUPLICIDADE", [n[13]])]),
        caso("iluminação pública em dobro", 16, duplica("ILUMINACAO_PUBLICA", None), [("DUPLICIDADE", [n[16]])]),
        caso("crédito somado", 4, inverte, [("CREDITO_INVERTIDO", [4])]),
        caso("crédito somado com iluminação", 12, inverte, [("CREDITO_INVERTIDO", [5])]),
        caso("ICMS cobrado à parte", 7, dobra("valor_icms"), [("IMPOSTO_EM_DOBRO", [n[7]])]),
        caso("Cofins cobrada à parte", 11, dobra("valor_cofins"), [("IMPOSTO_EM_DOBRO", [n[11]])]),
        caso("ICMS duas vezes no preço", 15, dentro("CONSUMO", "FORA_PONTA", lambda i, p: i), [("IMPOSTO_EM_DOBRO", [2])]),
        caso("PIS e Cofins duas vezes no preço", 18, dentro("CONSUMO", "FORA_PONTA", lambda i, p: p), [("IMPOSTO_EM_DOBRO", [3])]),
        caso("consumo com postos trocados", 13, troca("CONSUMO"), [("POSTO_TROCADO", [2, 3])]),
        caso("demanda com postos trocados", 18, troca("DEMANDA"), [("POSTO_TROCADO", [1, 2])]),
        caso("diferenças que se anulam", 17, anula, [("VALOR_ERRADO", [2]), ("VALOR_ERRADO", [3])]),
        caso("tarifa e valor em linhas distintas", 19, anula_tarifa, [("TARIFA_ERRADA", [1]), ("VALOR_ERRADO", [3])]),
        caso("ultrapassagem em 105,00%", 2, ultra("UNICO", 10, "54.04"), [("ULTRAPASSAGEM_INDEVIDA", [n[2]])]),
        caso("ultrapassagem fora de ponta na tolerância", 3, ultra("FORA_PONTA", 15, "54.04"), [("ULTRAPASSAGEM_INDEVIDA", [n[3]])]),
        caso("ultrapassagem sobre base maior", 5, quantidade("ULTRAPASSAGEM", "UNICO", 60), [("ULTRAPASSAGEM_ERRADA", [2])]),
        caso("consumo maior que o medido", 9, quantidade("CONSUMO", "FORA_PONTA", 56001), [("QUANTIDADE_ERRADA", [3])]),
    ]  # fmt: skip
    c = copy.deepcopy(b[14])
    soma_errada(c)
    um.append({"nome": "total um centavo acima da soma", "conta": c, "gabarito": [["SOMA_DIFERENTE", [], "0.01"]]})  # fmt: skip
    return um


def main() -> int:
    b = list(bases())
    saida = {"controles": b, "adulterados": adulterados(b)}
    destino = Path(__file__).with_name("casos_auditoria.json")
    destino.write_text(json.dumps(saida, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    sys.stdout.write(f"{len(b)} controles, {len(saida['adulterados'])} adulterados\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
