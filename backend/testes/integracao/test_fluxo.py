"""Do envio ao resultado, com contas fictícias. Não é prova de desempenho em contas reais."""

import uuid
from decimal import Decimal as D
from typing import Any

import pytest

from auditoria.nucleo.erros import ErroDeUso
from testes.conta_ficticia import ano_de_demonstracao, azul, desenhar, verde
from testes.integracao.passos import (
    analise_com,
    enviar,
    fatura,
    ler_fila,
    nova_analise,
    resultado,
    ver,
)


@pytest.fixture(scope="module")
def ano(app: Any) -> Any:
    """Doze meses enviados fora de ordem, por uma pessoa, uma vez só para o módulo."""
    from starlette.testclient import TestClient

    c = TestClient(app, base_url="https://testserver", headers={"Origin": "http://localhost:8080"},
                   client=(f"teste-{uuid.uuid4()}", 1))  # fmt: skip
    c.post("/api/usuarios", json={"email": f"{uuid.uuid4().hex}@exemplo.test",
                                  "senha": "frase-longa-de-teste"})  # fmt: skip
    meses = ano_de_demonstracao()
    analise = analise_com(c, *meses[6:], *reversed(meses[:6]))
    return c, analise, resultado(c, analise)


def test_doze_meses_ficam_prontos(ano: Any) -> None:
    cliente, analise, _ = ano
    tela = ver(cliente, analise)
    assert [f["situacao"] for f in tela["faturas"]] == ["PRONTA"] * 12
    assert tela["progresso"] == {
        "recebidos": 12, "necessarios": 12, "ausentes": [], "ano_completo": True,
    }  # fmt: skip


def test_so_os_dois_erros_plantados_viram_divergencia(ano: Any) -> None:
    conteudo = ano[2]["conteudo"]
    divergem = [
        (a["competencia"], a["achado"]["causa"], a["achado"]["diferenca"])
        for a in conteudo["achados"]
        if a["divergencia"]
    ]
    assert divergem == [
        ("2025-05", "VALOR_ERRADO", "312.40"),
        ("2025-09", "DUPLICIDADE", "184.20"),
    ]
    assert conteudo["resumo"]["a_mais"] == "496.60"
    assert conteudo["resumo"]["a_menos"] == "0"


def test_as_diferencas_das_linhas_explicam_a_do_total(ano: Any) -> None:
    for c in ano[2]["conteudo"]["contas"]:
        assert sum(D(x["diferenca"]) for x in c["linhas"]) == D(c["soma_lancamentos"]) - D(
            c["total_esperado"]
        )
        assert D(c["verificado"]) + D(c["transcrito"]) == D(c["total_esperado"])
        assert D(c["diferenca_soma"]) == 0


def test_cada_divergencia_aponta_o_trecho_do_pdf(ano: Any) -> None:
    cliente, _, r = ano
    for a in r["conteudo"]["achados"]:
        for e in a["evidencias"]:
            assert e["pagina"] == 1
            assert e["trecho"]
            x0, y0, x1, y1 = e["caixa"]
            assert 0 <= x0 < x1 <= 1
            assert 0 <= y0 < y1 <= 1
    conta = r["conteudo"]["contas"][0]
    pagina = cliente.get(f"/api/arquivos/{conta['arquivo_id']}/paginas/1")
    assert pagina.headers["content-type"] == "image/png"
    assert cliente.get(f"/api/arquivos/{conta['arquivo_id']}/paginas/2").status_code == 404


def test_simulacao_do_ano_reproduz_o_contrato_atual(ano: Any) -> None:
    cliente, _, r = ano
    s = r["conteudo"]["simulacao"]
    assert s["referencia"]["contrato"]["demanda"] == {"UNICO": "200.00"}
    assert D(s["melhor"]["diferenca_anual"]) > 0
    assert any("Azul" in m for m in s["modalidades_nao_simuladas"])
    pedido = {"modalidade": "VERDE", "demanda": {"UNICO": "150"}, "aumentos": ["7.5"]}
    nova = cliente.post(f"/api/resultados/{r['id']}/simulacoes", json=pedido)
    assert nova.status_code == 200, nova.text
    # Os aumentos descrevem o contrato pedido, e não o melhor.
    comparada = nova.json()["comparada"]
    assert comparada["contrato"]["demanda"] == {"UNICO": "150"}
    assert nova.json()["melhor"]["contrato"]["demanda"] != {"UNICO": "150"}
    so_consumo = nova.json()["cenarios"][0]
    assert so_consumo["aumento_demanda"] == "0"
    assert so_consumo["diferenca"] == comparada["diferenca_anual"]
    assert {c["aumento_demanda"] for c in nova.json()["cenarios"]} == {"0", "7.5"}
    pedido["modalidade"] = "AZUL"
    assert cliente.post(f"/api/resultados/{r['id']}/simulacoes", json=pedido).status_code == 422


def test_pedir_de_novo_devolve_o_mesmo_resultado(ano: Any) -> None:
    cliente, analise, r = ano
    assert resultado(cliente, analise)["id"] == r["id"]


def test_a_api_nunca_devolve_dinheiro_em_ponto_flutuante(ano: Any) -> None:
    def flutuantes(valor: Any, caminho: str = "") -> list[str]:
        if isinstance(valor, dict):
            return [x for k, v in valor.items() for x in flutuantes(v, f"{caminho}.{k}")]
        if isinstance(valor, list):
            return [x for v in valor for x in flutuantes(v, caminho)]
        return [caminho] if isinstance(valor, float) else []

    # Só a posição do trecho na página é fração.
    assert all(c.endswith(".caixa") for c in flutuantes(ano[2]))


def test_relatorio_em_pdf_e_a_mesma_versao(ano: Any) -> None:
    cliente, _, r = ano
    pdf = cliente.get(f"/api/resultados/{r['id']}/relatorio.pdf")
    assert pdf.status_code == 200
    assert pdf.content.startswith(b"%PDF-")


def test_corrigir_cria_versao_nova_e_guarda_a_antiga(ana: Any) -> None:
    analise = analise_com(ana, verde("2025-03"))
    antes = resultado(ana, analise)
    f = fatura(ana, analise, "2025-03")
    pedido = {"versao": f["versao"], "campos": [
        {"linha": 0, "nome": "demanda_contratada_UNICO", "valor": "150"}]}  # fmt: skip
    r = ana.patch(f"/api/faturas/{f['id']}", json=pedido)
    assert r.status_code == 200, r.text
    assert r.json()["versao"] == f["versao"] + 1
    # A mesma correção com a versão velha é recusada.
    assert ana.patch(f"/api/faturas/{f['id']}", json=pedido).status_code == 409
    historico = ana.get(f"/api/faturas/{f['id']}/revisoes").json()
    assert [(h["valor_anterior"], h["valor_novo"]) for h in historico] == [("200.00", "150")]
    assert ana.get(f"/api/resultados/{antes['id']}").json()["atual"] is False
    depois = resultado(ana, analise)
    assert (depois["numero"], depois["atual"]) == (antes["numero"] + 1, True)
    causas = {a["achado"]["causa"] for a in depois["conteudo"]["achados"]}
    assert "ITEM_AUSENTE" in causas  # 172 kW passam de 105% de 150 kW
    assert ana.get(f"/api/resultados/{antes['id']}").json()["conteudo"] == antes["conteudo"]


def test_valor_invalido_nao_muda_nada(ana: Any) -> None:
    analise = analise_com(ana, verde("2025-03"))
    f = fatura(ana, analise, "2025-03")
    for campo, valor in (("total_impresso", "abc"), ("total_impresso", "NaN"), ("xis", "1"),
                         ("modalidade", "BRANCA"), ("leitura_atual", "31/02/2025")):  # fmt: skip
        r = ana.patch(
            f"/api/faturas/{f['id']}",
            json={"versao": 1, "campos": [{"linha": 0, "nome": campo, "valor": valor}]},
        )
        assert r.status_code == 422, campo
    assert fatura(ana, analise, "2025-03") == f


def test_total_que_nao_fecha_vai_para_revisao_e_vira_achado_de_soma(ana: Any) -> None:
    analise = analise_com(ana, verde("2025-03"))
    f = fatura(ana, analise, "2025-03")
    novo = str(D(f["total"]) + D("0.01"))
    r = ana.patch(
        f"/api/faturas/{f['id']}",
        json={"versao": 1, "campos": [{"linha": 0, "nome": "total_impresso", "valor": novo}]},
    )
    assert r.json()["diferenca"] == "-0.01"
    causas = [a["achado"]["causa"] for a in resultado(ana, analise)["conteudo"]["achados"]]
    assert "SOMA_DIFERENTE" in causas


def test_lote_misto_um_arquivo_ruim_nao_para_os_outros(ana: Any) -> None:
    analise = nova_analise(ana)
    boa = desenhar(verde("2025-03"))
    assert enviar(ana, analise, b"isto nao e pdf").status_code == 422
    assert enviar(ana, analise, b"%PDF-1.7 quebrado", "ruim.pdf").status_code == 202
    assert enviar(ana, analise, boa, "boa.pdf").status_code == 202
    repetido = enviar(ana, analise, boa, "copia.pdf")
    assert repetido.status_code == 422
    assert "boa.pdf" in repetido.json()["erro"]["mensagem"]
    outra = desenhar(verde("2025-03", demanda=180))
    assert enviar(ana, analise, outra, "mesmo-mes.pdf").status_code == 202
    ler_fila()
    tela = ver(ana, analise)
    assert [(a["nome"], a["situacao"]) for a in tela["arquivos"]] == [
        ("ruim.pdf", "FALHOU"), ("boa.pdf", "LIDO"), ("mesmo-mes.pdf", "LIDO"),
    ]  # fmt: skip
    assert sorted(f["situacao"] for f in tela["faturas"]) == ["PRONTA", "REPETIDA"]


def test_conta_de_outra_instalacao_so_entra_se_a_pessoa_confirmar(ana: Any) -> None:
    outra = verde("2025-02")._replace(instalacao="0420000002")
    analise = analise_com(ana, verde("2025-01"), outra)
    fora = next(f for f in ver(ana, analise)["faturas"] if f["competencia"] == "2025-02")
    assert fora["situacao"] == "OUTRA_UNIDADE"
    assert ver(ana, analise)["progresso"]["recebidos"] == 1
    r = ana.post(f"/api/faturas/{fora['id']}/mesma-unidade")
    assert r.json()["situacao"] == "PRONTA"
    assert ver(ana, analise)["progresso"]["recebidos"] == 2
    assert ana.get(f"/api/faturas/{fora['id']}/revisoes").json()[0]["nome"] == "mesma_unidade"
    assert ana.post(f"/api/faturas/{fora['id']}/mesma-unidade").status_code == 409


def test_mes_que_falta_aparece(ana: Any) -> None:
    analise = analise_com(ana, verde("2025-01"), verde("2025-02"), verde("2025-04"))
    assert ver(ana, analise)["progresso"]["ausentes"] == ["2025-03"]
    conteudo = resultado(ana, analise)["conteudo"]
    assert conteudo["meses_ausentes"] == ["2025-03"]
    assert conteudo["simulacao"] is None
    assert "12 meses" in conteudo["simulacao_indisponivel"]


def test_leitura_que_quebra_tenta_tres_vezes_e_libera_os_outros(ana: Any) -> None:
    from auditoria.analises.fila import ler_com_imagens

    analise = nova_analise(ana)
    ruim, boa = desenhar(verde("2025-01")), desenhar(verde("2025-02"))
    enviar(ana, analise, ruim, "ruim.pdf")
    enviar(ana, analise, boa, "boa.pdf")

    def leitor(dados: bytes, limite: int) -> Any:
        if dados == ruim:
            raise RuntimeError("queda simulada")
        return ler_com_imagens(dados, limite)

    assert ler_fila(leitor) == ["NA_FILA", "NA_FILA", "FALHOU", "LIDO"]
    arquivos = ver(ana, analise)["arquivos"]
    assert arquivos[0]["mensagem"]
    assert ana.post(f"/api/arquivos/{arquivos[0]['id']}/reprocessar").status_code == 202
    assert ler_fila() == ["LIDO"]
    assert len(ver(ana, analise)["faturas"]) == 2


def test_modelo_fora_do_ar_preserva_o_lote(ana: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from auditoria.analises import fila
    from auditoria.leitura.modelo import ModeloLocal

    monkeypatch.setattr(fila, "_modelo", lambda: ModeloLocal("http://127.0.0.1:9", "x", 1))
    desconhecido = verde("2025-03")._replace(extras=(("Serviço Xis do Cliente", D("10.00")),))
    analise = analise_com(ana, desconhecido, verde("2025-04"))
    situacoes = {f["competencia"]: f["situacao"] for f in ver(ana, analise)["faturas"]}
    assert situacoes == {"2025-03": "REVISAR", "2025-04": "PRONTA"}
    f = fatura(ana, analise, "2025-03")
    tipo = next(c for c in f["campos"] if c["nome"] == "tipo" and c["revisar"])
    assert tipo["valor"] == "OUTRO"
    r = ana.patch(f"/api/faturas/{f['id']}", json={"versao": f["versao"], "campos": [
        {"linha": tipo["linha"], "nome": "tipo", "valor": "OUTRO"}]})  # fmt: skip
    assert r.json()["situacao"] == "PRONTA"


def test_conta_digitada_sem_pdf_passa_pelo_mesmo_calculo(ana: Any) -> None:
    lida = fatura(ana, analise_com(ana, azul("2025-06")), "2025-06")
    analise = nova_analise(ana)
    campos = [{k: c[k] for k in ("linha", "nome", "valor")} for c in lida["campos"]]
    r = ana.post(f"/api/analises/{analise}/faturas", json={"campos": campos})
    assert r.status_code == 201, r.text
    assert (r.json()["origem"], r.json()["situacao"]) == ("USUARIO", "PRONTA")
    conta = resultado(ana, analise)["conteudo"]["contas"][0]
    assert conta["arquivo_id"] is None
    assert conta["total_esperado"] == conta["total_impresso"]


def test_atualizar_a_tabela_nao_muda_resultado_antigo(ana: Any) -> None:
    from dataclasses import dataclass  # noqa: F401
    from pathlib import Path

    from auditoria.nucleo.banco import fabrica
    from auditoria.tarifas import gravar, importar

    analise = analise_com(ana, verde("2025-03"))
    antes = resultado(ana, analise)
    dados = Path("oficial")
    nova = importar(
        (dados / "tarifas_light.csv").read_bytes(), (dados / "bandeiras.csv").read_bytes(),
        "LIGHT SESA",
    ).model_copy(update={"hash_tarifas": uuid.uuid4().hex * 2})  # fmt: skip
    with fabrica()() as s, s.begin():
        gravar(s, nova)
    assert ver(ana, analise)["tarifas_desatualizadas"] is True
    assert resultado(ana, analise)["id"] == antes["id"]
    assert ana.post(f"/api/analises/{analise}/tarifas").json()["tarifas_desatualizadas"] is False
    depois = resultado(ana, analise)
    assert depois["conteudo"]["tarifas"]["hash_tarifas"] == nova.hash_tarifas
    assert ana.get(f"/api/resultados/{antes['id']}").json()["conteudo"] == antes["conteudo"]


def test_medicoes_por_hora_verificam_o_reativo(ana: Any) -> None:
    cabeca = "fim;posto;janela_capacitiva;ativa_kwh;reativa_kvarh;demanda_kw"
    analise = analise_com(ana, verde("2025-03"))

    def mandar(texto: str) -> Any:
        return ana.put(
            f"/api/analises/{analise}/medicoes", files={"arquivo": ("m.csv", texto.encode())}
        )

    assert mandar("a;b\n1;2").status_code == 422
    assert mandar(f"{cabeca}\n2025-03-01T25:00;ponta;nao;1;1;1").status_code == 422
    linhas = [
        f"2025-03-{d:02d}T{h:02d}:00;{'ponta' if h in (19, 20, 21) else 'fora_ponta'};"
        f"{'sim' if h <= 6 else 'nao'};40,5;0;45"
        for d in range(1, 32)
        for h in range(1, 25)
    ]
    assert mandar("\n".join([cabeca, *linhas])).json() == {"horas": 744}
    assert ver(ana, analise)["horas_de_medicao"] == 744
    assert mandar("\n".join([cabeca, linhas[0], linhas[0]])).status_code == 422


def test_leitura_em_processo_separado(ambiente: Any) -> None:
    from auditoria.analises.fila import ler_isolado
    from auditoria.leitura import ErroDeLeitura

    contas, paginas = ler_isolado(desenhar(verde("2025-03")), 40)
    assert contas[0].campos["competencia"].valor == "2025-03"
    assert paginas[1].startswith(b"\x89PNG")
    with pytest.raises(ErroDeLeitura):
        ler_isolado(b"%PDF-1.7 quebrado", 40)


def test_poucas_consultas_por_tela(ano: Any) -> None:
    """Doze contas não podem virar doze consultas."""
    from sqlalchemy import event

    from auditoria.nucleo.banco import motor_do_banco

    cliente, analise, r = ano
    total = [0]

    def contar(*_: Any) -> None:
        total[0] += 1

    event.listen(motor_do_banco(), "before_cursor_execute", contar)
    try:
        for caminho, maximo in (
            (f"/api/analises/{analise}", 14),
            ("/api/analises", 6),
            (f"/api/resultados/{r['id']}", 6),
        ):
            total[0] = 0
            assert cliente.get(caminho).status_code == 200
            assert total[0] <= maximo, (caminho, total[0])
    finally:
        event.remove(motor_do_banco(), "before_cursor_execute", contar)


def test_limite_de_uso_responde_quando_voltar(ambiente: Any) -> None:
    from auditoria.nucleo.limite import consumir

    quem = uuid.uuid4().hex
    consumir("teste", quem, 1, 60)
    with pytest.raises(ErroDeUso) as erro:
        consumir("teste", quem, 1, 60)
    assert erro.value.status == 429
    assert 0 < (erro.value.espera_s or 0) <= 60
