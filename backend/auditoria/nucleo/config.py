"""Configuração por ambiente, validada na partida. Sem valor padrão para segredo."""

from functools import cache
from pathlib import Path

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    banco_url: SecretStr
    # Usado para transformar o número da instalação em código não reversível.
    chave_segredo: SecretStr = Field(min_length=32)
    origem_publica: str
    pasta_arquivos: Path = Path("/dados/arquivos")

    modelo_url: str = ""
    modelo_nome: str = "qwen3:8b"
    modelo_tempo_s: float = Field(default=120, gt=0, le=600)

    limite_arquivo_mb: int = Field(default=15, ge=1, le=50)
    limite_arquivos_por_analise: int = Field(default=40, ge=12, le=200)
    limite_paginas: int = Field(default=40, ge=1, le=200)
    limite_analises: int = Field(default=50, ge=1, le=1000)

    sessao_horas: int = Field(default=12, ge=1, le=72)
    sessao_inativa_minutos: int = Field(default=60, ge=5, le=1440)

    @field_validator("origem_publica")
    @classmethod
    def _origem(cls, valor: str) -> str:
        if not valor.startswith(("http://localhost", "http://127.0.0.1", "https://")):
            raise ValueError("ORIGEM_PUBLICA precisa ser https, ou http só em localhost.")
        return valor.rstrip("/")


@cache
def config() -> Config:
    return Config()
