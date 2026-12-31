"""Testes com PostgreSQL de verdade. Precisam de BANCO_URL_TESTE; sem ela, são pulados."""

import os
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

URL = os.environ.get("BANCO_URL_TESTE")
AQUI = Path(__file__).parent
ORIGEM = "http://localhost:8080"
SENHA = "frase-longa-de-teste"


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if AQUI in item.path.parents:
            item.add_marker("banco")
            if not URL:
                item.add_marker(pytest.mark.skip(reason="Defina BANCO_URL_TESTE."))


@pytest.fixture(scope="session")
def ambiente(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    """Banco vazio, migrado do zero e com a tabela oficial carregada."""
    assert URL
    pasta = tmp_path_factory.mktemp("arquivos")
    os.environ |= {
        "BANCO_URL": URL,
        "CHAVE_SEGREDO": "x" * 40,
        "ORIGEM_PUBLICA": ORIGEM,
        "PASTA_ARQUIVOS": str(pasta),
        "MODELO_URL": "",
    }
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import text

    from auditoria.nucleo.banco import fabrica, motor_do_banco
    from auditoria.tarifas import gravar, importar

    with motor_do_banco().begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE"))
        c.execute(text("CREATE SCHEMA public"))
    command.upgrade(Config("alembic.ini"), "head")
    dados = Path("oficial")
    with fabrica()() as s, s.begin():
        gravar(
            s,
            importar(
                (dados / "tarifas_light.csv").read_bytes(),
                (dados / "bandeiras.csv").read_bytes(),
                "LIGHT SESA",
            ),
        )
    yield pasta
    motor_do_banco().dispose()


@pytest.fixture(scope="session")
def app(ambiente: Path):  # type: ignore[no-untyped-def]
    from auditoria.web.app import criar_app

    return criar_app()


@pytest.fixture
def cliente(app):  # type: ignore[no-untyped-def]
    """Navegador sem login. O IP é único por teste para não gastar o limite dos outros."""
    from starlette.testclient import TestClient

    return TestClient(
        app,
        base_url="https://testserver",
        headers={"Origin": ORIGEM},
        client=(f"teste-{uuid.uuid4()}", 1),
    )


@pytest.fixture
def pessoa(app) -> Callable[[], object]:  # type: ignore[no-untyped-def]
    """Cria outra pessoa já logada."""
    from starlette.testclient import TestClient

    def nova() -> TestClient:
        c = TestClient(
            app,
            base_url="https://testserver",
            headers={"Origin": ORIGEM},
            client=(f"teste-{uuid.uuid4()}", 1),
        )
        r = c.post(
            "/api/usuarios", json={"email": f"{uuid.uuid4().hex}@exemplo.test", "senha": SENHA}
        )
        assert r.status_code == 201, r.text
        return c

    return nova


@pytest.fixture
def ana(pessoa):  # type: ignore[no-untyped-def]
    return pessoa()


@pytest.fixture
def bia(pessoa):  # type: ignore[no-untyped-def]
    return pessoa()
