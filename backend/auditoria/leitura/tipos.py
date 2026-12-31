"""O que a leitura entrega: cada campo com origem, trecho, posição e motivo de revisão."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class Origem(StrEnum):
    TEXTO = "TEXTO"
    OCR = "OCR"
    MODELO = "MODELO"
    USUARIO = "USUARIO"


class Palavra(BaseModel):
    """Palavra com posição em fração da página (0 a 1), igual para texto nativo e OCR."""

    model_config = ConfigDict(frozen=True)

    texto: str
    pagina: int
    x0: float
    y0: float
    x1: float
    y1: float
    confianca: int = 100

    @property
    def meio(self) -> float:
        return (self.y0 + self.y1) / 2


class Campo(BaseModel):
    """Valor sempre em texto. None significa ausente, nunca zero."""

    model_config = ConfigDict(extra="forbid")

    valor: str | None = None
    trecho: str | None = None
    pagina: int | None = None
    caixa: tuple[float, float, float, float] | None = None
    origem: Origem = Origem.TEXTO
    revisar: bool = False
    motivo: str | None = None
    # Conferido por uma conta independente impressa no próprio documento.
    conferido: bool = False
    # Só durante a leitura: onde procurar de novo e o que as outras leituras acharam.
    celula: tuple[float, float, float, float] | None = Field(default=None, exclude=True)
    outras: tuple[str | None, ...] = Field(default=(), exclude=True)
    # Leituras com vírgula perdida: só valem se uma conta do documento as provar.
    palpites: tuple[str, ...] = Field(default=(), exclude=True)


class Problema(StrEnum):
    CORROMPIDO = "CORROMPIDO"
    PROTEGIDO = "PROTEGIDO"
    PAGINAS_DEMAIS = "PAGINAS_DEMAIS"
    SEM_CONTA = "SEM_CONTA"
    FORA_DO_ESCOPO = "FORA_DO_ESCOPO"


class ErroDeLeitura(Exception):
    def __init__(self, problema: Problema, mensagem: str) -> None:
        super().__init__(mensagem)
        self.problema = problema
        self.mensagem = mensagem


class LinhaLida(BaseModel):
    model_config = ConfigDict(extra="forbid")

    numero: int
    campos: dict[str, Campo]


class ContaLida(BaseModel):
    """Resultado da leitura de uma conta, antes da revisão."""

    model_config = ConfigDict(extra="forbid")

    layout: str
    origem: Origem
    paginas: tuple[int, ...]
    # Identificadores brutos: só existem em memória, para o hash por usuário.
    codigo_instalacao: str | None = Field(default=None, exclude=True, repr=False)
    chave_acesso: str | None = Field(default=None, exclude=True, repr=False)
    campos: dict[str, Campo]
    linhas: list[LinhaLida]
    impedimentos: tuple[str, ...] = ()

    @property
    def pendentes(self) -> int:
        todos = [*self.campos.values(), *(c for x in self.linhas for c in x.campos.values())]
        return sum(c.revisar for c in todos)
