import uuid

from fastapi import APIRouter, Response

from auditoria.analises import Conteudo, resultado_de
from auditoria.contas import Banco, UsuarioAtual
from auditoria.nucleo.limite import consumir
from auditoria.relatorio.pdf import desenhar

roteador = APIRouter(prefix="/api", tags=["Resultados"])


@roteador.get("/resultados/{resultado_id}/relatorio.pdf")
def baixar_relatorio(resultado_id: uuid.UUID, s: Banco, usuario: UsuarioAtual) -> Response:
    """PDF da mesma fotografia que a tela mostra."""
    consumir("relatorio", str(usuario), 60, 3600)
    r = resultado_de(s, usuario, resultado_id)
    pdf = desenhar(Conteudo.model_validate(r.conteudo), r.numero, r.hash[:12])
    return Response(
        pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="relatorio-{r.numero}.pdf"',
            "Cache-Control": "private, no-store",
        },
    )
