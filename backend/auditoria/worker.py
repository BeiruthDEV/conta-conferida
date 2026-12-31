"""Processo que lê os PDFs. Uso: python -m auditoria.worker"""

import logging
import os
import signal
import tempfile
import threading
import time
from pathlib import Path

from auditoria.analises import processar_um, recolher_arquivos_orfaos
from auditoria.contas import limpar_sessoes
from auditoria.nucleo import limite
from auditoria.nucleo.banco import fabrica
from auditoria.nucleo.registro import configurar

registro = logging.getLogger(__name__)
PULSO = Path(tempfile.gettempdir()) / "worker-vivo"
ESPERA_S = 1.0
FAXINA_S = 3600.0


def faxina() -> None:
    with fabrica()() as s, s.begin():
        limpar_sessoes(s)
    limite.limpar()
    total = recolher_arquivos_orfaos()
    registro.info("faxina", extra={"dados": {"quantidade": total}})


def rodar(parar: threading.Event) -> None:
    proxima = 0.0
    while not parar.is_set():
        PULSO.touch()
        try:
            if time.monotonic() >= proxima:
                faxina()
                proxima = time.monotonic() + FAXINA_S
            if processar_um() is None:
                parar.wait(ESPERA_S)
        except Exception:
            # Banco fora do ar, por exemplo. O arquivo reservado volta sozinho para a fila.
            registro.exception("falha_no_worker")
            parar.wait(5)


def main() -> None:
    configurar("worker")
    # Um arquivo por vez usa várias leituras em paralelo; cada Tesseract fica com 2 threads.
    os.environ.setdefault("OMP_THREAD_LIMIT", "2")
    parar = threading.Event()
    for sinal in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sinal, lambda *_: parar.set())
    registro.info("worker_iniciado")
    rodar(parar)


if __name__ == "__main__":
    main()
