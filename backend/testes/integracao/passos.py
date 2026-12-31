"""Ações repetidas nos testes de integração."""

from typing import Any

from auditoria.analises.fila import Leitor, ler_com_imagens, processar_um
from testes.conta_ficticia import Mes, desenhar


def nova_analise(cliente: Any) -> str:
    r = cliente.post("/api/analises", json={"nome": "Padaria fictícia"})
    assert r.status_code == 201, r.text
    return str(r.json()["id"])


def enviar(cliente: Any, analise: str, dados: bytes, nome: str = "conta.pdf") -> Any:
    return cliente.post(f"/api/analises/{analise}/arquivos", files={"arquivo": (nome, dados)})


def ler_fila(leitor: Leitor = ler_com_imagens) -> list[str]:
    situacoes: list[str] = []
    while (situacao := processar_um(leitor)) is not None:
        situacoes.append(situacao)
    return situacoes


def analise_com(cliente: Any, *meses: Mes) -> str:
    analise = nova_analise(cliente)
    for m in meses:
        r = enviar(cliente, analise, desenhar(m), f"{m.competencia}.pdf")
        assert r.status_code == 202, r.text
    ler_fila()
    return analise


def ver(cliente: Any, analise: str) -> dict[str, Any]:
    r = cliente.get(f"/api/analises/{analise}")
    assert r.status_code == 200, r.text
    return dict(r.json())


def fatura(cliente: Any, analise: str, competencia: str) -> dict[str, Any]:
    qual = next(f for f in ver(cliente, analise)["faturas"] if f["competencia"] == competencia)
    return dict(cliente.get(f"/api/faturas/{qual['id']}").json())


def resultado(cliente: Any, analise: str) -> dict[str, Any]:
    r = cliente.post(f"/api/analises/{analise}/resultados")
    assert r.status_code == 200, r.text
    return dict(r.json())
