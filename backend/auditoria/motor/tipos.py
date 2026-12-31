"""Tipos do motor. Sem banco, sem rede, sem formatação de tela."""

from datetime import date, timedelta
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from auditoria.motor.numeros import Numero


class Modalidade(StrEnum):
    VERDE = "VERDE"
    AZUL = "AZUL"


class Posto(StrEnum):
    PONTA = "PONTA"
    FORA_PONTA = "FORA_PONTA"
    UNICO = "UNICO"


class TipoItem(StrEnum):
    CONSUMO = "CONSUMO"
    DEMANDA = "DEMANDA"
    ULTRAPASSAGEM = "ULTRAPASSAGEM"
    ENERGIA_REATIVA = "ENERGIA_REATIVA"
    DEMANDA_REATIVA = "DEMANDA_REATIVA"
    BANDEIRA = "BANDEIRA"
    TRIBUTO = "TRIBUTO"
    ILUMINACAO_PUBLICA = "ILUMINACAO_PUBLICA"
    MULTA = "MULTA"
    JUROS = "JUROS"
    ATUALIZACAO = "ATUALIZACAO"
    CREDITO = "CREDITO"
    RETENCAO = "RETENCAO"
    OUTRO = "OUTRO"


REGULADOS = frozenset(
    {
        TipoItem.CONSUMO,
        TipoItem.DEMANDA,
        TipoItem.ULTRAPASSAGEM,
        TipoItem.ENERGIA_REATIVA,
        TipoItem.DEMANDA_REATIVA,
    }
)


class Composicao(StrEnum):
    """SOMA entra no total. INFORMATIVO já está dentro de outra linha."""

    SOMA = "SOMA"
    INFORMATIVO = "INFORMATIVO"


class Grandeza(StrEnum):
    ENERGIA_ATIVA = "ENERGIA_ATIVA"
    DEMANDA_ATIVA = "DEMANDA_ATIVA"
    ENERGIA_REATIVA = "ENERGIA_REATIVA"
    DEMANDA_REATIVA = "DEMANDA_REATIVA"


class Subgrupo(StrEnum):
    A1 = "A1"
    A2 = "A2"
    A3 = "A3"
    A3A = "A3a"
    A4 = "A4"
    AS = "AS"


# Conexão em 69 kV ou mais (REN 1.000, art. 220, I): só a modalidade Azul.
SO_AZUL = frozenset({Subgrupo.A1, Subgrupo.A2, Subgrupo.A3})


class Modelo(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)


Competencia = Annotated[str, Field(pattern=r"^20\d{2}-(0[1-9]|1[0-2])$")]
Texto = Annotated[str, Field(max_length=300)]


class Lancamento(Modelo):
    linha: int = Field(ge=1, le=200)
    tipo: TipoItem
    posto: Posto = Posto.UNICO
    descricao: Texto
    valor: Numero
    composicao: Composicao = Composicao.SOMA
    quantidade: Numero | None = None
    unidade: Annotated[str, Field(max_length=10)] | None = None
    tarifa: Numero | None = None
    preco: Numero | None = None
    base_icms: Numero | None = None
    aliquota_icms: Numero | None = Field(default=None, description="Percentual, ex.: 24")
    icms: Numero | None = None
    pis_cofins: Numero | None = None
    # Só para multa e juros: valor sobre o qual incidem e dias de atraso.
    referencia: Numero | None = None
    dias: int | None = Field(default=None, ge=0, le=3660)


class Medicao(Modelo):
    grandeza: Grandeza
    posto: Posto
    valor: Numero
    leitura_anterior: Numero | None = None
    leitura_atual: Numero | None = None
    constante: Numero | None = None


class Tributos(Modelo):
    """Alíquotas e valores declarados na conta. Percentuais como impressos."""

    base_pis_cofins: Numero | None = None
    aliquota_pis: Numero
    valor_pis: Numero | None = None
    aliquota_cofins: Numero
    valor_cofins: Numero | None = None
    base_icms: Numero | None = None
    valor_icms: Numero | None = None


class Fatura(Modelo):
    unidade: Annotated[str, Field(min_length=1, max_length=64)]
    distribuidora: Annotated[str, Field(min_length=1, max_length=40)]
    uf: Annotated[str, Field(pattern=r"^[A-Z]{2}$")]
    municipio: Annotated[str, Field(max_length=60)] | None = None
    competencia: Competencia
    leitura_anterior: date
    leitura_atual: date
    dias: int | None = None
    subgrupo: Subgrupo
    modalidade: Modalidade
    mercado_livre: bool = False
    compensacao: bool = False
    # Art. 305: medição no secundário do transformador do consumidor.
    medicao_no_secundario: bool = False
    periodo_de_testes: bool = False
    rural_ou_sazonal: bool = False
    demanda_contratada: dict[Posto, Numero]
    medicoes: tuple[Medicao, ...]
    tributos: Tributos
    lancamentos: tuple[Lancamento, ...] = Field(min_length=1, max_length=200)
    total_nota: Numero | None = None
    total_impresso: Numero

    @model_validator(mode="after")
    def _coerente(self) -> Self:
        if self.leitura_atual <= self.leitura_anterior:
            raise ValueError("A leitura atual precisa ser depois da anterior.")
        linhas = [item.linha for item in self.lancamentos]
        if len(linhas) != len(set(linhas)):
            raise ValueError("Número de linha repetido.")
        chaves = [(m.grandeza, m.posto) for m in self.medicoes]
        if len(chaves) != len(set(chaves)):
            raise ValueError("Medição repetida para a mesma grandeza e posto.")
        postos = set(self.demanda_contratada)
        esperado = (
            {Posto.UNICO}
            if self.modalidade is Modalidade.VERDE
            else {Posto.PONTA, Posto.FORA_PONTA}
        )
        if postos != esperado:
            raise ValueError("Demanda contratada incompatível com a modalidade.")
        return self

    @property
    def dias_do_ciclo(self) -> int:
        return (self.leitura_atual - self.leitura_anterior).days

    @property
    def inicio(self) -> date:
        """Primeiro dia faturado: o seguinte à leitura anterior."""
        return self.leitura_anterior + timedelta(days=1)

    def medida(self, grandeza: Grandeza, posto: Posto) -> Decimal | None:
        for item in self.medicoes:
            if item.grandeza is grandeza and item.posto is posto:
                return item.valor
        return None


class Tarifa(Modelo):
    """Linha da tabela oficial, já em R$/kW ou R$/MWh, sem tributos."""

    subgrupo: str
    modalidade: str
    posto: str
    unidade: str
    inicio: date
    fim: date
    tusd: Numero
    te: Numero
    resolucao: str


class Bandeira(Modelo):
    competencia: Competencia
    nome: str
    adicional: Numero  # R$/MWh


class IntervaloHorario(Modelo):
    """Uma hora da memória de massa. Reativo positivo indutivo, negativo capacitivo."""

    fim: Annotated[str, Field(pattern=r"^\d{4}-\d{2}-\d{2}T\d{2}:00$")]
    posto: Posto
    # Seis horas seguidas que a distribuidora define entre 23h30 e 6h30 (art. 304, § 1º).
    janela_capacitiva: bool
    ativa_kwh: Numero = Field(ge=0)
    reativa_kvarh: Numero
    demanda_kw: Numero = Field(ge=0)
