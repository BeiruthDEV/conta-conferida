"""Importa os CSVs da ANEEL. Uso: python -m auditoria.tarifas tarifas.csv bandeiras.csv"""

import sys
from pathlib import Path

from auditoria.nucleo.banco import fabrica
from auditoria.tarifas.catalogo import gravar
from auditoria.tarifas.importador import ArquivoInvalido, importar

AGENTE = "LIGHT SESA"


def main() -> int:
    if len(sys.argv) != 3:
        sys.stderr.write(f"{__doc__}\n")
        return 2
    try:
        dados = importar(Path(sys.argv[1]).read_bytes(), Path(sys.argv[2]).read_bytes(), AGENTE)
    except (ArquivoInvalido, OSError) as erro:
        sys.stderr.write(f"Nada foi importado: {erro}\n")
        return 1
    with fabrica()() as s, s.begin():
        versao, nova = gravar(s, dados)
    sys.stdout.write(
        f"{'Versão nova' if nova else 'Versão já existente'}: {versao}\n"
        f"Tarifas: {len(dados.tarifas)}. Bandeiras: {len(dados.bandeiras)}. "
        f"Linhas lidas: {dados.linhas_lidas}. Repetidas: {dados.repetidas}. "
        f"Conflitos: {len(dados.conflitos)}.\n"
    )
    if dados.conflitos:
        sys.stdout.write("A versão ficou em revisão e não será usada:\n")
        for c in dados.conflitos:
            sys.stdout.write(f"  {c.chave}, de {c.inicio} a {c.fim}: {', '.join(c.valores)}\n")
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
