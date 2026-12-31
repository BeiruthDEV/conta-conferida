"""Tentativas de passar por cima das regras de acesso."""

import re
import uuid
from pathlib import Path
from typing import Any

import pytest

from testes.conta_ficticia import desenhar, verde
from testes.integracao.conftest import ORIGEM, SENHA
from testes.integracao.passos import analise_com, enviar, fatura, nova_analise, resultado, ver

PUBLICAS = {"/api/usuarios", "/api/sessoes", "/api/sessoes/atual", "/saude/vivo", "/saude/pronto",
            "/metricas"}  # fmt: skip


def rotas(app: Any) -> list[tuple[str, str]]:
    """Todas as rotas da API, tiradas do próprio aplicativo: rota nova já nasce testada."""
    return [
        (metodo.upper(), caminho)
        for caminho, metodos in app.openapi()["paths"].items()
        for metodo in metodos
        if caminho not in PUBLICAS
    ]


def corpo(caminho: str) -> dict[str, Any]:
    """Corpo válido para a rota, para a recusa vir do acesso e não do formato."""
    campo = {"linha": 0, "nome": "dias", "valor": "30"}
    if caminho.endswith(("/arquivos", "/medicoes")):
        hora = b"fim;posto;janela_capacitiva;ativa_kwh;reativa_kvarh;demanda_kw\n"
        return {"files": {"arquivo": ("x", hora + b"2025-01-01T01:00;ponta;nao;1;0;1")}}
    if caminho.endswith("/faturas"):
        return {"json": {"campos": [campo]}}
    if caminho.endswith("/faturas/{fatura_id}"):
        return {"json": {"versao": 1, "campos": [campo]}}
    if caminho.endswith("/demandas"):
        return {"json": {"meses": {}}}
    if caminho.endswith("/simulacoes"):
        return {"json": {"modalidade": "VERDE", "demanda": {"UNICO": "100"}}}
    if caminho.endswith("/exclusao"):
        return {"json": {"senha": "x"}}
    if caminho.endswith("/analises") or caminho.endswith("/analises/{analise_id}"):
        return {"json": {"nome": "x"}}
    return {}


def chamar(cliente: Any, metodo: str, caminho: str, ids: dict[str, str]) -> Any:
    url = re.sub(r"\{(\w+)\}", lambda m: ids.get(m[1], str(uuid.uuid4())), caminho)
    extra = corpo(caminho) if metodo not in ("GET", "DELETE") else {}
    if "linhas" in caminho:
        extra["params"] = {"versao": 1}
    return cliente.request(metodo, url, **extra)


def test_sem_login_nada_responde(app: Any, cliente: Any) -> None:
    todas = rotas(app)
    assert len(todas) > 20
    for metodo, caminho in todas:
        r = chamar(cliente, metodo, caminho, {"pagina": "1", "linha": "1"})
        assert r.status_code == 401, (metodo, caminho, r.text)


def test_outra_pessoa_recebe_nao_encontrado_em_todas_as_rotas(app: Any, ana: Any, bia: Any) -> None:
    analise = analise_com(ana, verde("2025-03"))
    r = resultado(ana, analise)
    f = fatura(ana, analise, "2025-03")
    ids = {"analise_id": analise, "fatura_id": f["id"], "arquivo_id": f["arquivo_id"],
           "resultado_id": r["id"], "pagina": "1", "linha": "1"}  # fmt: skip
    antes = ver(ana, analise)
    for metodo, caminho in rotas(app):
        if "{" not in caminho:
            continue
        real = chamar(bia, metodo, caminho, ids)
        assert real.status_code == 404, (metodo, caminho, real.text)
        # A resposta é igual à de um id que não existe.
        falso = chamar(bia, metodo, caminho, {"pagina": "1", "linha": "1"})
        assert falso.status_code == 404
        assert real.json()["erro"]["mensagem"] == falso.json()["erro"]["mensagem"]
    assert bia.get("/api/analises").json()["itens"] == []
    assert ver(ana, analise) == antes


def test_pedido_de_outro_site_e_recusado(ana: Any) -> None:
    for origem in ("https://malicioso.test", "http://localhost:8080.malicioso.test", "null"):
        r = ana.post("/api/analises", json={"nome": "x"}, headers={"Origin": origem})
        assert r.status_code == 403
    del ana.headers["Origin"]
    assert ana.post("/api/analises", json={"nome": "x"}).status_code == 403


def test_campos_extras_sao_recusados(ana: Any) -> None:
    r = ana.post("/api/analises", json={"nome": "x", "usuario_id": str(uuid.uuid4())})
    assert r.status_code == 422


def test_login_nao_revela_quem_existe_e_tem_limite(cliente: Any) -> None:
    email = f"{uuid.uuid4().hex}@exemplo.test"
    assert cliente.post("/api/usuarios", json={"email": email, "senha": SENHA}).status_code == 201
    errada = cliente.post("/api/sessoes", json={"email": email, "senha": "outra-senha-aqui"})
    ninguem = cliente.post("/api/sessoes", json={"email": f"x{email}", "senha": "outra-senha-aqui"})
    assert errada.status_code == ninguem.status_code == 401
    assert errada.json()["erro"]["mensagem"] == ninguem.json()["erro"]["mensagem"]
    for _ in range(9):
        cliente.post("/api/sessoes", json={"email": email, "senha": "outra-senha-aqui"})
    barrado = cliente.post("/api/sessoes", json={"email": email, "senha": SENHA})
    assert barrado.status_code == 429
    assert int(barrado.headers["retry-after"]) > 0


def test_cookie_protegido_e_sair_encerra_no_servidor(cliente: Any) -> None:
    email = f"{uuid.uuid4().hex}@exemplo.test"
    r = cliente.post("/api/usuarios", json={"email": email, "senha": SENHA})
    cookie = r.headers["set-cookie"].lower()
    assert all(x in cookie for x in ("httponly", "secure", "samesite=strict", "path=/"))
    token = cliente.cookies["sessao"]
    assert cliente.get("/api/eu").json() == {"email": email}
    assert cliente.delete("/api/sessoes/atual").status_code == 204
    cliente.cookies.set("sessao", token)
    assert cliente.get("/api/eu").status_code == 401


def test_sessao_parada_ou_velha_nao_vale(ana: Any) -> None:
    from sqlalchemy import text

    from auditoria.nucleo.banco import motor_do_banco

    for coluna in ("vista_em", "expira_em"):
        assert ana.get("/api/eu").status_code == 200
        with motor_do_banco().begin() as c:
            c.execute(text(f"UPDATE sessao SET {coluna} = now() - interval '61 minutes'"))  # noqa: S608
        assert ana.get("/api/eu").status_code == 401
        with motor_do_banco().begin() as c:
            c.execute(text("UPDATE sessao SET vista_em = now(), expira_em = now() + interval '1h'"))


def test_erros_trazem_o_numero_do_pedido_e_nada_interno(ana: Any) -> None:
    r = ana.get("/api/analises/nao-e-uuid", headers={"X-Request-ID": "pedido-12345"})
    assert r.status_code == 422
    assert r.headers["x-request-id"] == r.json()["erro"]["request_id"] == "pedido-12345"
    assert set(r.json()["erro"]) == {"codigo", "mensagem", "request_id"}
    injetado = ana.get("/api/eu", headers={"X-Request-ID": 'x" evil'})
    assert "evil" not in injetado.headers["x-request-id"]


def test_cabecalhos_de_seguranca(cliente: Any) -> None:
    c = cliente.get("/saude/vivo").headers
    assert "frame-ancestors 'none'" in c["content-security-policy"]
    assert c["x-content-type-options"] == "nosniff"
    assert "max-age" in c["strict-transport-security"]
    assert c["referrer-policy"] == "no-referrer"
    assert "permissions-policy" in c


def test_arquivo_acima_do_limite(ana: Any) -> None:
    analise = nova_analise(ana)
    grande = b"%PDF-" + b"0" * (15 * 1024 * 1024 + 1)
    assert enviar(ana, analise, grande).status_code == 413
    assert enviar(ana, analise, grande + b"0" * 200_000).status_code == 413


def test_nome_do_arquivo_nunca_vira_caminho(ana: Any, ambiente: Path) -> None:
    analise = nova_analise(ana)
    dados = desenhar(verde("2025-03"))
    r = enviar(ana, analise, dados, "..\\..\\etc/passwd\x07.pdf")
    assert r.status_code == 202, r.text
    assert "/" not in r.json()["nome"]
    assert "\\" not in r.json()["nome"]
    assert (ambiente / r.json()["id"][:2] / uuid.UUID(r.json()["id"]).hex).read_bytes() == dados


@pytest.mark.parametrize("alvo", ["arquivo", "analise", "usuario"])
def test_excluir_apaga_pdf_imagens_e_resultados(ana: Any, ambiente: Path, alvo: str) -> None:
    analise = analise_com(ana, verde("2025-03"), verde("2025-04"))
    r = resultado(ana, analise)
    arquivos = [uuid.UUID(a["id"]).hex for a in ver(ana, analise)["arquivos"]]

    def no_disco(nome: str) -> int:
        return len(list(ambiente.glob(f"??/{nome}*")))

    assert [no_disco(a) for a in arquivos] == [2, 2]  # o PDF e a imagem da página
    if alvo == "arquivo":
        assert ana.delete(f"/api/arquivos/{uuid.UUID(arquivos[0])}").status_code == 204
        assert [no_disco(a) for a in arquivos] == [0, 2]
        assert ana.get(f"/api/resultados/{r['id']}").status_code == 404
        return
    if alvo == "analise":
        assert ana.delete(f"/api/analises/{analise}").status_code == 204
        assert ana.get(f"/api/analises/{analise}").status_code == 404
    else:
        assert ana.post("/api/eu/exclusao", json={"senha": "errada"}).status_code == 403
        assert ana.post("/api/eu/exclusao", json={"senha": SENHA}).status_code == 204
        assert ana.get("/api/eu").status_code == 401
    assert [no_disco(a) for a in arquivos] == [0, 0]


def test_log_nao_leva_dado_da_conta() -> None:
    import json
    import logging

    from auditoria.nucleo.registro import Formato

    evento = logging.LogRecord("x", logging.INFO, "", 1, "evento", None, None)
    evento.dados = {"situacao": "ok", "email": "a@b.c", "nome": "conta.pdf", "valor": "10.00"}
    assert set(json.loads(Formato("t").format(evento))) == {
        "ts", "nivel", "servico", "evento", "request_id", "situacao",
    }  # fmt: skip


def test_so_responde_depois_de_gravar(app: Any) -> None:
    """Sem isso, a pessoa vê sucesso antes de o banco confirmar."""
    from sqlalchemy import event
    from starlette.testclient import TestClient

    from auditoria.nucleo.banco import motor_do_banco

    ordem: list[str] = []

    async def espiao(scope: Any, receive: Any, send: Any) -> None:
        async def enviar(mensagem: Any) -> None:
            if mensagem["type"] == "http.response.start":
                ordem.append("resposta")
            await send(mensagem)

        await app(scope, receive, enviar)

    def gravou(_: Any) -> None:
        ordem.append("gravou")

    c = TestClient(espiao, base_url="https://testserver", headers={"Origin": ORIGEM})
    event.listen(motor_do_banco(), "commit", gravou)
    try:
        email = f"{uuid.uuid4().hex}@exemplo.test"
        assert c.post("/api/usuarios", json={"email": email, "senha": SENHA}).status_code == 201
    finally:
        event.remove(motor_do_banco(), "commit", gravou)
    assert ordem[-1] == "resposta"
    assert "gravou" in ordem
