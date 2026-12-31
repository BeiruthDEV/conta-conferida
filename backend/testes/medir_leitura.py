"""Compara a leitura com a referência manual, campo a campo. Uso: python -m testes.medir_leitura desenvolvimento"""

import io
import json
import sys
import time
from collections import Counter, defaultdict
from decimal import Decimal, InvalidOperation
from typing import Any

import pypdfium2 as pdfium
from PIL import Image, ImageFilter

from auditoria.leitura import ContaLida, ler_arquivo
from testes.apoio import PRIVADO

ITENS = {"DEMANDA": "DEMANDA", "CONSUMO": "CONSUMO", "ERE": "ENERGIA_REATIVA",
         "ULTRA": "ULTRAPASSAGEM"}  # fmt: skip
OUTROS = {"JUROS": "JUROS", "MULTA": "MULTA", "IPCA": "ATUALIZACAO",
          "COSIP": "ILUMINACAO_PUBLICA", "FECP": "TRIBUTO",
          "RET": "RETENCAO", "CRED": "CREDITO"}  # fmt: skip
MEDIDAS = {"ATIVA": "ENERGIA_ATIVA", "DEM": "DEMANDA_ATIVA", "REAT": "ENERGIA_REATIVA",
           "DREAT": "DEMANDA_REATIVA"}  # fmt: skip
POSTOS = {"P": "PONTA", "FP": "FORA_PONTA", "U": "UNICO"}


def esperados(r: dict[str, Any]) -> dict[str, str]:
    e: dict[str, str] = {k: r[k] for k in ("competencia", "leitura_anterior", "leitura_atual")}
    modalidade = r.get("modalidade", "VERDE")
    e |= {"proxima_leitura": r["proxima_leitura"], "vencimento": r["vencimento"],
          "subgrupo": r.get("subgrupo", "A4"), "modalidade": modalidade, "total_impresso": r["total"],
          "total_nota": r["total_nota"], "medicao_no_secundario": str(r.get("secundario", True)).lower(),
          "base_pis": r["pis"][0], "aliquota_pis": r["pis"][1], "valor_pis": r["pis"][2],
          "base_cof": r["cofins"][0], "aliquota_cofins": r["cofins"][1],
          "valor_cofins": r["cofins"][2], "soma_pis_cofins": r["totais"][0],
          "valor_icms": r["totais"][2]}  # fmt: skip
    e |= {k: r[k] for k in ("municipio", "dias") if k in r}
    for posto, valor in r.get("contratada", {"U": "200"}).items():
        e[f"demanda_contratada_{POSTOS[posto]}"] = valor
    for g, p, a, b, c, v in r["medidas"]:
        base = f"medicao_{MEDIDAS[g]}_{POSTOS[p]}"
        e |= {base: v, base + "_anterior": a.replace(".", ""), base + "_atual": b.replace(".", ""),
              base + "_constante": c}  # fmt: skip
    n = 0
    for chave, q, preco, valor, pc, base_icms, aliquota, icms, tarifa in r["itens"]:
        n += 1
        tipo, posto = chave.split("|")
        unico = tipo in ("DEMANDA", "ULTRA") and modalidade == "VERDE"
        kw = tipo in ("DEMANDA", "ULTRA")
        e |= {f"{n}.{k}": v for k, v in {
            "tipo": ITENS[tipo], "posto": "UNICO" if unico else POSTOS[posto],
            "unidade": "kW" if kw else "kWh", "quantidade": q, "preco": preco, "valor": valor,
            "pis_cofins": pc, "base_icms": base_icms, "aliquota_icms": aliquota, "icms": icms,
            "tarifa": tarifa, "composicao": "SOMA"}.items()}  # fmt: skip
    for nome, valor in r["outros"]:
        n += 1
        e |= {f"{n}.tipo": OUTROS[nome], f"{n}.valor": valor, f"{n}.composicao": "SOMA"}
        for k, v in r.get("atraso", {}).get(nome, {}).items():
            e[f"{n}.{k}"] = str(v)
    if r.get("bandeira"):
        n += 1
        e |= {
            f"{n}.tipo": "BANDEIRA",
            f"{n}.valor": r["bandeira"],
            f"{n}.composicao": "INFORMATIVO",
        }
    return e


def lidos(conta: ContaLida) -> dict[str, Any]:
    d = dict(conta.campos)
    for linha in conta.linhas:
        d |= {f"{linha.numero}.{k}": v for k, v in linha.campos.items()}
    return d


def igual(a: str | None, b: str) -> bool:
    if a is None:
        return False
    try:
        return a == b or Decimal(a) == Decimal(b)
    except InvalidOperation:
        return False


def digitalizar(
    dados: bytes, pontos: int = 200, inclina: float = 0.3, qualidade: int = 75
) -> bytes:
    """Imprime e digitaliza de mentira: imagem inclinada, borrada e comprimida."""
    pagina = pdfium.PdfDocument(dados)[0].render(scale=pontos / 72).to_pil().convert("RGB")
    pagina = pagina.rotate(inclina, Image.Resampling.BICUBIC, fillcolor="white")
    pagina = pagina.filter(ImageFilter.GaussianBlur(0.5))
    saida = io.BytesIO()
    pagina.save(saida, "PDF", resolution=pontos, quality=qualidade)
    return saida.getvalue()


def main() -> int:
    conjunto = sys.argv[1]
    referencia = json.loads((PRIVADO / "referencia" / f"{conjunto}.json").read_text("utf-8"))
    por_campo: dict[str, Counter[str]] = defaultdict(Counter)
    por_origem: dict[str, Counter[str]] = defaultdict(Counter)
    detalhes: list[str] = []
    for r in [
        x
        for x in referencia
        if "--so" not in sys.argv
        or x["competencia"] in sys.argv
        or x.get("arquivo", "")[:-4] in sys.argv
    ]:
        arquivo = r.get("arquivo", f"light-verde-{r['competencia']}.pdf")
        inicio = time.perf_counter()
        dados = (PRIVADO / conjunto / arquivo).read_bytes()
        if "--digitalizar" in sys.argv:
            dados = digitalizar(dados)
            inicio = time.perf_counter()
        contas = ler_arquivo(dados)
        tempo = time.perf_counter() - inicio
        e, obtido = esperados(r), lidos(contas[0])
        local: Counter[str] = Counter()
        for nome, valor in e.items():
            campo = obtido.get(nome)
            certo = campo is not None and igual(campo.valor, valor)
            # Linha perdida só conta como avisada se a soma mandou o total à revisão.
            linha_perdida = campo is None and nome[0].isdigit()
            revisar = (
                obtido["total_impresso"].revisar
                if linha_perdida
                else (campo is not None and campo.revisar)
            )
            marca = ("certo" if certo else "errado") + ("_revisar" if revisar else "_liberado")
            local[marca] += 1
            familia = nome.split(".")[-1]
            por_campo[familia][marca] += 1
            if not certo or revisar:
                detalhes.append(
                    f"{r['competencia']} {marca:15} {nome}: lido={getattr(campo, 'valor', None)!r} "
                    f"trecho={getattr(campo, 'trecho', None)!r} certo={valor}"
                )
        sobrando = [k for k, v in obtido.items()
                    if k not in e and v.valor is not None and k.split(".")[-1] in ("valor",)]  # fmt: skip
        if sobrando:
            detalhes.append(f"{r['competencia']} linhas a mais: {sobrando}")
        origem = contas[0].origem.value
        por_origem[f"{origem} {r.get('modalidade', 'VERDE')} {contas[0].layout}"] += local
        por_origem[origem + " tempo"]["ms"] += round(tempo * 1000)
        print(r["competencia"], origem, dict(local), f"{tempo:.2f}s")
    print("\n".join(detalhes[:120]))
    if "--campos" in sys.argv:
        for k in sorted(por_campo):
            t = por_campo[k]
            print(f"{k:32} {t['certo_liberado'] + t['certo_revisar']}/{sum(t.values())} {dict(t)}")
    for k, t in por_origem.items():
        n = sum(t.values())
        certos = t["certo_liberado"] + t["certo_revisar"]
        print(k, dict(t), "" if "tempo" in k else f"acerto {certos}/{n} = {certos / n:.2%}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
