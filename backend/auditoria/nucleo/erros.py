class ErroDeUso(Exception):
    """Erro esperado, com mensagem segura para mostrar à pessoa."""

    def __init__(
        self, codigo: str, mensagem: str, status: int = 400, espera_s: int | None = None
    ) -> None:
        super().__init__(mensagem)
        self.codigo, self.mensagem, self.status, self.espera_s = codigo, mensagem, status, espera_s


def nao_encontrado() -> ErroDeUso:
    # O mesmo texto para "não existe" e "é de outra pessoa".
    return ErroDeUso("nao_encontrado", "Não encontramos o que você pediu.", 404)
