"""Regras contra modelo de linguagem, nos mesmos campos. Ver docs/avaliacao-modelo-protocolo.md.

Uso: MODELO_URL=http://... python -m testes.medir_modelo desenvolvimento [--erros]
"""

import json
import os
import sys
import time
from collections import Counter
from typing import Any

from auditoria.leitura import ContaLida, ler_arquivo
from auditoria.leitura.assistida import extrair, texto_em_linhas
from auditoria.leitura.documento import abrir, palavras
from auditoria.leitura.modelo import ModeloIndisponivel, ModeloLocal
from testes.apoio import PRIVADO
from testes.medir_leitura import esperados, igual

COBRADOS = {"CONSUMO", "DEMANDA", "ULTRAPASSAGEM", "ENERGIA_REATIVA", "DEMANDA_REATIVA"}
DA_CONTA = (
    "competencia", "leitura_anterior", "leitura_atual", "proxima_leitura", "vencimento",
    "total_impresso", "subgrupo", "modalidade", "aliquota_pis", "aliquota_cofins",
)  # fmt: skip
MEDIDAS = ("medicao_ENERGIA_ATIVA_", "medicao_DEMANDA_ATIVA_", "demanda_contratada_")
DA_LINHA = ("quantidade", "preco", "valor")


def linhas_do_gabarito(e: dict[str, str]) -> dict[str, str]:
    """Troca o número da linha por tipo e posto: cada leitor numera do seu jeito."""
    saida = {}
    for chave, tipo in e.items():
        n, _, nome = chave.partition(".")
        if nome != "tipo" or tipo not in COBRADOS:
            continue
        linha = f"{tipo}|{e[n + '.posto']}"
        saida |= {f"{linha}.{campo}": e[f"{n}.{campo}"] for campo in DA_LINHA}
        saida[f"{linha}.linha"] = linha
    return saida


def gabarito(registro: dict[str, Any]) -> dict[str, str]:
    e = esperados(registro)
    proprios = {
        k: v
        for k, v in e.items()
        if k in DA_CONTA
        or (k.startswith(MEDIDAS) and not k.endswith(("_anterior", "_atual", "_constante")))
    }
    return proprios | linhas_do_gabarito(e)


def lido(conta: ContaLida) -> dict[str, str | None]:
    saida = {k: c.valor for k, c in conta.campos.items()}
    for linha in conta.linhas:
        c = linha.campos
        if "tipo" in c and "posto" in c:
            chave = f"{c['tipo'].valor}|{c['posto'].valor}"
            saida |= {f"{chave}.{n}": c[n].valor for n in DA_LINHA if n in c}
            saida[f"{chave}.linha"] = chave
    return saida


def acertos(e: dict[str, str], obtido: dict[str, str | None]) -> dict[str, bool]:
    return {
        k: (obtido.get(k) == v if k.endswith((".linha", "modalidade", "subgrupo"))
            else igual(obtido.get(k), v))
        for k, v in e.items()
    }  # fmt: skip


def familia(chave: str) -> str:
    if "|" in chave:
        return "linha de cobrança: " + chave.split(".")[1]
    return "demanda e consumo medidos ou contratados" if chave.startswith(MEDIDAS) else chave


def main() -> int:
    conjunto = sys.argv[1]
    modelo = ModeloLocal(os.environ["MODELO_URL"], os.environ.get("MODELO_NOME", "qwen3:8b"), 600)
    referencia = json.loads((PRIVADO / "referencia" / f"{conjunto}.json").read_text("utf-8"))
    total: dict[str, Counter[str]] = {"regras": Counter(), "modelo": Counter()}
    por_campo: dict[str, Counter[str]] = {}
    descartados, erros = 0, []
    for r in referencia:
        arquivo = r.get("arquivo", f"light-verde-{r['competencia']}.pdf")
        dados = (PRIVADO / conjunto / arquivo).read_bytes()
        e = gabarito(r)
        inicio = time.perf_counter()
        por_regras = acertos(e, lido(ler_arquivo(dados)[0]))
        tempo_regras = time.perf_counter() - inicio
        inicio = time.perf_counter()
        _, achadas, _ = palavras(abrir(dados, 40), 0)
        try:
            conta, fora = extrair(texto_em_linhas(achadas), modelo)
            obtido = lido(conta)
        except ModeloIndisponivel as erro:
            print(arquivo, "modelo falhou:", erro)
            obtido, fora = {}, 0
        tempo_modelo = time.perf_counter() - inicio
        por_modelo = acertos(e, obtido)
        descartados += fora
        for nome, certos in (("regras", por_regras), ("modelo", por_modelo)):
            total[nome]["certo"] += sum(certos.values())
            total[nome]["campos"] += len(certos)
        for k in e:
            c = por_campo.setdefault(familia(k), Counter())
            c["campos"] += 1
            c["regras"] += por_regras[k]
            c["modelo"] += por_modelo[k]
            if not por_modelo[k]:
                erros.append(f"{arquivo} {k}: modelo={obtido.get(k)!r} certo={e[k]!r}")
        print(
            f"{r['competencia']} {r.get('modalidade', 'VERDE')}: regras {sum(por_regras.values())}"
            f"/{len(e)} ({tempo_regras:.1f}s), modelo {sum(por_modelo.values())}/{len(e)}"
            f" ({tempo_modelo:.1f}s), descartados {fora}",
            flush=True,
        )
    if "--erros" in sys.argv:
        print("\n".join(erros[:80]))
    for k, c in por_campo.items():
        print(f"{k:45} regras {c['regras']}/{c['campos']}  modelo {c['modelo']}/{c['campos']}")
    for nome, c in total.items():
        print(f"TOTAL {nome}: {c['certo']}/{c['campos']} = {c['certo'] / c['campos']:.1%}")
    print("valores do modelo descartados por não estarem na página:", descartados)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
