"""Transforma PDFs nativos em cópias ruins, para calibrar o OCR com resposta conhecida.

Uso: python -m testes.degradar. Grava em privado/degradado, fora do repositório. As cópias vêm
das contas de desenvolvimento e não contam como amostra real de avaliação.
"""

import io
import json
import random

import numpy as np
from PIL import Image, ImageFilter

from auditoria.leitura.documento import abrir, imagem
from testes.apoio import PRIVADO

VARIACOES = {
    "boa": (250, 0.0, 0.3, 4, 80),
    "torta": (220, 0.8, 0.5, 8, 60),
    "ruim": (170, -0.5, 0.7, 14, 35),
}


def main() -> None:
    destino = PRIVADO / "degradado"
    destino.mkdir(exist_ok=True)
    referencia = json.loads((PRIVADO / "referencia/desenvolvimento.json").read_text("utf-8"))
    sorte = np.random.default_rng(7)
    random.seed(7)
    saida = []
    for r in [x for x in referencia if x["competencia"] >= "2025-03"]:
        dados = (PRIVADO / "desenvolvimento" / f"light-verde-{r['competencia']}.pdf").read_bytes()
        for nome, (pontos, angulo, borrao, ruido, qualidade) in VARIACOES.items():
            i = imagem(abrir(dados, 5), 0, pontos).convert("L")
            i = i.rotate(angulo, Image.Resampling.BICUBIC, fillcolor=255)
            i = i.filter(ImageFilter.GaussianBlur(borrao))
            m = np.asarray(i).astype(float) * 0.85 + 30
            m = np.clip(m + sorte.normal(0, ruido, m.shape), 0, 255).astype(np.uint8)
            memoria = io.BytesIO()
            Image.fromarray(m).save(memoria, "JPEG", quality=qualidade)
            arquivo = f"{r['competencia']}-{nome}.pdf"
            Image.open(memoria).save(destino / arquivo, "PDF", resolution=pontos)
            saida.append({**r, "arquivo": arquivo})
    (PRIVADO / "referencia" / "degradado.json").write_text(json.dumps(saida), "utf-8")


if __name__ == "__main__":
    main()
