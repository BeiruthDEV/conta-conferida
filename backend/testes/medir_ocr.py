"""Lê o mesmo PDF nativo como texto e como imagem e compara. Só para o conjunto de ajuste.

Uso: python -m testes.medir_ocr <pasta em privado> <trecho do nome>... [--ruim]
"""

import sys
import time
from collections import Counter

from auditoria.leitura import ler_arquivo
from testes.apoio import PRIVADO
from testes.medir_leitura import digitalizar, igual, lidos


def main() -> int:
    pasta, trechos = PRIVADO / sys.argv[1], [a for a in sys.argv[2:] if a[0] != "-"]
    for arquivo in sorted(pasta.glob("*.pdf")):
        if not any(t in arquivo.name for t in trechos):
            continue
        dados = arquivo.read_bytes()
        certo = lidos(ler_arquivo(dados)[0])
        inicio = time.perf_counter()
        ruim = "--ruim" in sys.argv
        conta = ler_arquivo(digitalizar(dados, 170 if ruim else 200, 0.6 if ruim else 0.3, 75))[0]
        tempo = time.perf_counter() - inicio
        obtido = lidos(conta)
        placar: Counter[str] = Counter()
        falhas = []
        for nome, campo in certo.items():
            if campo.valor is None or nome.endswith(".descricao"):
                continue
            outro = obtido.get(nome)
            ok = outro is not None and igual(outro.valor, campo.valor)
            revisa = (
                outro.revisar
                if outro is not None
                else obtido["total_impresso"].revisar
                if nome[0].isdigit()
                else False
            )
            marca = ("certo" if ok else "errado") + ("_revisar" if revisa else "_liberado")
            placar[marca] += 1
            if marca == "errado_liberado":
                falhas.append(
                    f"   {nome}: lido={getattr(outro, 'valor', None)} certo={campo.valor}"
                )
        n = sum(placar.values())
        certos = placar["certo_liberado"] + placar["certo_revisar"]
        print(f"{arquivo.name[6:24]} {certos}/{n} {certos / n:.1%} {dict(placar)} {tempo:.1f}s")
        print("\n".join(falhas), end="\n" if falhas else "")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
