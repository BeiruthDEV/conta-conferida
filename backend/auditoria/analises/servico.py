"""Regras de negócio das análises. Toda consulta filtra pela pessoa dona da análise."""

import hashlib
import hmac
import logging
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import Select, delete, func, insert, select, update
from sqlalchemy.orm import Session

from auditoria import tarifas
from auditoria.analises import guarda
from auditoria.analises.montagem import DadosIncompletos, montar, validar_campo
from auditoria.analises.tabelas import (
    Analise,
    Arquivo,
    CalculoDaConta,
    CampoLido,
    ContaDeEnergia,
    MedicaoHoraria,
    Resultado,
    Revisao,
    Unidade,
)
from auditoria.leitura import VERSAO_LEITURA, Campo, ContaLida, Origem
from auditoria.motor.calculo import DISTRIBUIDORA_V1, motivos_fora_do_escopo
from auditoria.motor.tipos import Fatura, IntervaloHorario
from auditoria.nucleo.config import config
from auditoria.nucleo.erros import ErroDeUso, nao_encontrado

registro = logging.getLogger(__name__)
VALIDAS = ("REVISAR", "PRONTA")
MAXIMO_LINHAS = 60


def codigo(texto: str) -> str:
    """Código não reversível de um identificador, com segredo do servidor."""
    segredo = config().chave_segredo.get_secret_value().encode()
    return hmac.new(segredo, texto.encode(), hashlib.sha256).hexdigest()


# --- Acesso. Um id de outra pessoa responde igual a um id que não existe. ---


def analise_de(
    s: Session, usuario: uuid.UUID, analise_id: uuid.UUID, travar: bool = False
) -> Analise:
    consulta = select(Analise).where(Analise.id == analise_id, Analise.usuario_id == usuario)
    achada = s.scalar(consulta.with_for_update() if travar else consulta)
    if achada is None:
        raise nao_encontrado()
    return achada


def conta_de(
    s: Session, usuario: uuid.UUID, fatura_id: uuid.UUID, travar: bool = False
) -> tuple[Analise, ContaDeEnergia]:
    dona = s.scalar(
        select(Analise.id)
        .join(ContaDeEnergia, ContaDeEnergia.analise_id == Analise.id)
        .where(ContaDeEnergia.id == fatura_id, Analise.usuario_id == usuario)
    )
    if dona is None:
        raise nao_encontrado()
    # A trava é sempre na análise, para o worker e a pessoa nunca se cruzarem.
    analise = analise_de(s, usuario, dona, travar)
    conta = s.get(ContaDeEnergia, fatura_id, populate_existing=travar)
    if conta is None:
        raise nao_encontrado()
    return analise, conta


def arquivo_de(s: Session, usuario: uuid.UUID, arquivo_id: uuid.UUID) -> Arquivo:
    achado = s.scalar(
        select(Arquivo)
        .join(Analise, Arquivo.analise_id == Analise.id)
        .where(Arquivo.id == arquivo_id, Analise.usuario_id == usuario)
    )
    if achado is None:
        raise nao_encontrado()
    return achado


# --- Análise ---


def criar_analise(s: Session, usuario: uuid.UUID, nome: str) -> Analise:
    total = s.scalar(select(func.count()).select_from(Analise).where(Analise.usuario_id == usuario))
    if (total or 0) >= config().limite_analises:
        raise ErroDeUso("limite_de_analises", "Você chegou ao limite de análises. Apague uma.", 409)
    versao = tarifas.versao_atual(s, DISTRIBUIDORA_V1)
    if versao is None:
        raise ErroDeUso(
            "sem_tarifas", "As tarifas oficiais ainda não foram carregadas neste servidor.", 503
        )
    nova = Analise(usuario_id=usuario, nome=nome.strip()[:80], versao_tarifaria_id=versao)
    s.add(nova)
    s.flush()
    return nova


def apagar_analise(s: Session, usuario: uuid.UUID, analise_id: uuid.UUID) -> None:
    analise = analise_de(s, usuario, analise_id, travar=True)
    arquivos = list(s.scalars(select(Arquivo.id).where(Arquivo.analise_id == analise.id)))
    unidade = analise.unidade_id
    s.delete(analise)
    s.flush()
    if unidade and not s.scalar(select(Analise.id).where(Analise.unidade_id == unidade).limit(1)):
        s.execute(delete(Unidade).where(Unidade.id == unidade))
    guarda.apagar_ao_confirmar(s, arquivos)


def apagar_do_usuario(s: Session, usuario: uuid.UUID) -> None:
    arquivos = list(
        s.scalars(select(Arquivo.id).join(Analise).where(Analise.usuario_id == usuario))
    )
    s.execute(delete(Analise).where(Analise.usuario_id == usuario))
    s.execute(delete(Unidade).where(Unidade.usuario_id == usuario))
    guarda.apagar_ao_confirmar(s, arquivos)


def atualizar_tarifas(s: Session, usuario: uuid.UUID, analise_id: uuid.UUID) -> bool:
    """Só muda a tabela usada quando a pessoa pede. Os resultados antigos ficam como estão."""
    analise = analise_de(s, usuario, analise_id, travar=True)
    nova = tarifas.versao_atual(s, DISTRIBUIDORA_V1)
    if nova is None or nova == analise.versao_tarifaria_id:
        return False
    analise.versao_tarifaria_id = nova
    analise.versao += 1
    return True


# --- Arquivos ---


def receber_arquivo(
    s: Session, analise: Analise, nome: str, dados: bytes
) -> tuple[Arquivo | None, str | None]:
    """Guarda e põe na fila. Devolve (arquivo, motivo da recusa)."""
    if not dados.startswith(b"%PDF-"):
        return None, "Este arquivo não é um PDF."
    marca = hashlib.sha256(dados).hexdigest()
    igual = s.scalar(
        select(Arquivo.nome).where(Arquivo.analise_id == analise.id, Arquivo.hash == marca)
    )
    if igual is not None:
        return None, f"Este arquivo já foi enviado como “{igual}”."
    total = s.scalar(select(func.count()).where(Arquivo.analise_id == analise.id)) or 0
    if total >= config().limite_arquivos_por_analise:
        return None, f"O limite é de {config().limite_arquivos_por_analise} arquivos por análise."
    limpo = "".join(c for c in nome.replace("\\", "/").split("/")[-1] if c.isprintable())
    arquivo = Arquivo(
        id=uuid.uuid4(),
        analise_id=analise.id,
        nome=limpo[:120] or "conta.pdf",
        hash=marca,
        tamanho=len(dados),
        situacao="NA_FILA",
    )
    guarda.gravar(s, arquivo.id, dados)
    s.add(arquivo)
    s.flush()
    return arquivo, None


def reprocessar(s: Session, usuario: uuid.UUID, arquivo_id: uuid.UUID) -> None:
    """Lê de novo só este arquivo. As contas dele e as correções nelas são refeitas."""
    arquivo = arquivo_de(s, usuario, arquivo_id)
    analise = analise_de(s, usuario, arquivo.analise_id, travar=True)
    if arquivo.situacao in ("NA_FILA", "LENDO"):
        raise ErroDeUso("em_leitura", "Este arquivo ainda está sendo lido.", 409)
    s.execute(delete(ContaDeEnergia).where(ContaDeEnergia.arquivo_id == arquivo.id))
    arquivo.situacao, arquivo.tentativas = "NA_FILA", 0
    arquivo.problema = arquivo.mensagem = None
    analise.versao += 1


def apagar_arquivo(s: Session, usuario: uuid.UUID, arquivo_id: uuid.UUID) -> None:
    arquivo = arquivo_de(s, usuario, arquivo_id)
    analise = analise_de(s, usuario, arquivo.analise_id, travar=True)
    _apagar_resultados_com(
        s, select(ContaDeEnergia.id).where(ContaDeEnergia.arquivo_id == arquivo.id)
    )
    s.delete(arquivo)
    analise.versao += 1
    s.flush()
    _soltar_unidade(s, analise)
    guarda.apagar_ao_confirmar(s, [arquivo.id])


def _apagar_resultados_com(s: Session, contas: Select[uuid.UUID]) -> None:
    """Excluir uma conta leva junto os resultados e relatórios feitos com ela."""
    usam = select(CalculoDaConta.resultado_id).where(CalculoDaConta.fatura_id.in_(contas))
    s.execute(delete(Resultado).where(Resultado.id.in_(usam)))


def _soltar_unidade(s: Session, analise: Analise) -> None:
    """Sem nenhuma conta, a análise volta a aceitar qualquer unidade."""
    if not s.scalar(
        select(ContaDeEnergia.id).where(ContaDeEnergia.analise_id == analise.id).limit(1)
    ):
        analise.unidade_id = None


# --- Contas lidas ---


def registrar_leitura(s: Session, arquivo: Arquivo, contas: Sequence[ContaLida]) -> None:
    analise = s.scalars(
        select(Analise).where(Analise.id == arquivo.analise_id).with_for_update()
    ).one()
    for lida in contas:
        _registrar_conta(s, analise, arquivo, lida)
    arquivo.versao_leitura = VERSAO_LEITURA
    analise.versao += 1


def _registrar_conta(s: Session, analise: Analise, arquivo: Arquivo, lida: ContaLida) -> None:
    competencia = lida.campos["competencia"].valor
    conta = ContaDeEnergia(
        id=uuid.uuid4(),
        analise_id=analise.id,
        arquivo_id=arquivo.id,
        pagina=lida.paginas[0],
        competencia=competencia,
        situacao="REVISAR",
        origem=lida.origem.value,
        layout=lida.layout,
        chave_hash=codigo("nota:" + lida.chave_acesso) if lida.chave_acesso else None,
    )
    situacao, motivo = _triagem(s, analise, conta, lida)
    conta.situacao, conta.motivo = situacao, motivo
    s.add(conta)
    s.flush()
    celulas = [
        *((0, n, c) for n, c in lida.campos.items()),
        *((x.numero, n, c) for x in lida.linhas for n, c in x.campos.items()),
    ]
    s.execute(insert(CampoLido), [_linha_de_campo(conta.id, *c) for c in celulas])
    if situacao == "REVISAR":
        recalcular_situacao(s, conta)


def _triagem(
    s: Session, analise: Analise, conta: ContaDeEnergia, lida: ContaLida
) -> tuple[str, str | None]:
    if lida.impedimentos:
        return "FORA_DO_ESCOPO", lida.impedimentos[0]
    if lida.codigo_instalacao:
        marca = codigo("instalacao:" + lida.codigo_instalacao)
        unidade = s.scalar(
            select(Unidade).where(
                Unidade.usuario_id == analise.usuario_id, Unidade.codigo_hash == marca
            )
        )
        if unidade is None:
            unidade = Unidade(id=uuid.uuid4(), usuario_id=analise.usuario_id, codigo_hash=marca)
            s.add(unidade)
            s.flush()
        if analise.unidade_id is None:
            analise.unidade_id = unidade.id
        elif analise.unidade_id != unidade.id:
            return (
                "OUTRA_UNIDADE",
                "O número da instalação que lemos é diferente do das outras contas. "
                "Se for outra unidade, crie outra análise para ela.",
            )
    elif analise.unidade_id is not None:
        return "OUTRA_UNIDADE", "Não conseguimos ler o número da instalação nesta conta."
    return _triagem_do_mes(s, analise, conta)


def _triagem_do_mes(s: Session, analise: Analise, conta: ContaDeEnergia) -> tuple[str, str | None]:
    igual = s.scalar(
        select(ContaDeEnergia).where(
            ContaDeEnergia.analise_id == analise.id,
            ContaDeEnergia.competencia == conta.competencia,
            ContaDeEnergia.situacao.in_(VALIDAS),
        )
    )
    if conta.competencia is not None and igual is not None:
        if conta.chave_hash is not None and conta.chave_hash == igual.chave_hash:
            return "REPETIDA", "É uma segunda via de uma conta que já está na análise."
        return (
            "REPETIDA",
            "Já existe uma conta deste mês. Confira qual vale e apague a outra.",
        )
    return "REVISAR", None


def _linha_de_campo(fatura: uuid.UUID, linha: int, nome: str, c: Campo) -> dict[str, Any]:
    return {
        "id": uuid.uuid4(),
        "fatura_id": fatura,
        "linha": linha,
        "nome": nome,
        "valor_lido": c.valor,
        "valor": c.valor,
        "origem": c.origem.value,
        "pagina": c.pagina,
        "trecho": c.trecho,
        "caixa": [round(x, 5) for x in c.caixa] if c.caixa else None,
        "revisar": c.revisar,
        "motivo": c.motivo,
    }


def celulas_de(s: Session, fatura_id: uuid.UUID) -> list[tuple[int, str, str | None]]:
    return [
        (linha, nome, valor)
        for linha, nome, valor in s.execute(
            select(CampoLido.linha, CampoLido.nome, CampoLido.valor).where(
                CampoLido.fatura_id == fatura_id
            )
        )
    ]


def problemas_da_conta(s: Session, conta: ContaDeEnergia) -> list[str]:
    """O que ainda falta para calcular, em frases para a tela."""
    try:
        montar(celulas_de(s, conta.id), str(conta.analise_id))
    except DadosIncompletos as erro:
        return erro.problemas
    return []


def recalcular_situacao(s: Session, conta: ContaDeEnergia) -> list[str]:
    """PRONTA só quando nada está pendente e o motor aceita os dados."""
    if conta.situacao not in (*VALIDAS, "FORA_DO_ESCOPO"):
        return []
    pendentes = s.scalar(
        select(func.count()).where(CampoLido.fatura_id == conta.id, CampoLido.revisar)
    )
    problemas: list[str] = []
    fora: tuple[str, ...] = ()
    try:
        fatura = montar(celulas_de(s, conta.id), str(conta.analise_id))
        fora = motivos_fora_do_escopo(fatura)
    except DadosIncompletos as erro:
        problemas = erro.problemas
    if conta.situacao == "FORA_DO_ESCOPO" and conta.origem != Origem.USUARIO:
        return problemas
    conta.situacao = "FORA_DO_ESCOPO" if fora else "REVISAR" if pendentes or problemas else "PRONTA"
    conta.motivo = fora[0] if fora else " ".join(problemas)[:300] or None
    return problemas


def confirmar_unidade(s: Session, usuario: uuid.UUID, fatura_id: uuid.UUID) -> ContaDeEnergia:
    """A pessoa diz que a conta é da mesma unidade. Fica registrado como uma correção."""
    analise, conta = conta_de(s, usuario, fatura_id, travar=True)
    if conta.situacao != "OUTRA_UNIDADE":
        raise ErroDeUso("ja_incluida", "Esta conta não está de fora por causa da unidade.", 409)
    conta.situacao, conta.motivo = _triagem_do_mes(s, analise, conta)
    s.add(
        Revisao(
            fatura_id=conta.id, linha=0, nome="mesma_unidade", valor_anterior="false",
            valor_novo="true", autor_id=usuario,
        )
    )  # fmt: skip
    conta.versao += 1
    analise.versao += 1
    s.flush()
    recalcular_situacao(s, conta)
    return conta


def corrigir(
    s: Session,
    usuario: uuid.UUID,
    fatura_id: uuid.UUID,
    versao: int,
    mudancas: Sequence[tuple[int, str, str | None]],
) -> ContaDeEnergia:
    """Aplica as correções de uma vez. Guarda valor anterior, novo, autor e data."""
    analise, conta = conta_de(s, usuario, fatura_id, travar=True)
    if conta.situacao in ("REPETIDA", "OUTRA_UNIDADE"):
        raise ErroDeUso("conta_ignorada", "Esta conta não entra na análise.", 409)
    if conta.versao != versao:
        raise ErroDeUso(
            "versao_antiga",
            "Esta conta mudou em outra aba. Recarregue para não perder a correção.",
            409,
        )
    campos = {
        (c.linha, c.nome): c
        for c in s.scalars(select(CampoLido).where(CampoLido.fatura_id == conta.id))
    }
    maior = max((linha for linha, _ in campos), default=0)
    for linha, nome, bruto in mudancas:
        if not 0 <= linha <= min(maior + len(mudancas), MAXIMO_LINHAS):
            raise ErroDeUso("linha_invalida", "Linha inválida.", 422)
        try:
            valor = validar_campo(linha, nome, bruto)
        except ValueError as erro:
            raise ErroDeUso("valor_invalido", f"{_rotulo(linha, nome)}: {erro}", 422) from erro
        campo = campos.get((linha, nome))
        if campo is None:
            campo = CampoLido(
                fatura_id=conta.id, linha=linha, nome=nome, origem=Origem.USUARIO.value,
                revisar=False,
            )  # fmt: skip
            s.add(campo)
            campos[(linha, nome)] = campo
        s.add(
            Revisao(
                fatura_id=conta.id,
                linha=linha,
                nome=nome,
                valor_anterior=campo.valor,
                valor_novo=valor,
                autor_id=usuario,
            )
        )
        if campo.valor != valor:
            campo.valor, campo.origem = valor, Origem.USUARIO.value
        campo.revisar, campo.motivo = False, None
    s.flush()
    _mudar_competencia(s, conta, campos)
    conta.versao += 1
    analise.versao += 1
    recalcular_situacao(s, conta)
    return conta


def _rotulo(linha: int, nome: str) -> str:
    limpo = nome.replace("_", " ").capitalize()
    return f"Linha {linha}, {limpo.lower()}" if linha else limpo


def _mudar_competencia(
    s: Session, conta: ContaDeEnergia, campos: dict[tuple[int, str], CampoLido]
) -> None:
    campo = campos.get((0, "competencia"))
    nova = campo.valor if campo else None
    if nova == conta.competencia:
        return
    if nova and s.scalar(
        select(ContaDeEnergia.id).where(
            ContaDeEnergia.analise_id == conta.analise_id,
            ContaDeEnergia.competencia == nova,
            ContaDeEnergia.situacao.in_(VALIDAS),
            ContaDeEnergia.id != conta.id,
        )
    ):
        raise ErroDeUso("mes_repetido", "Já existe uma conta deste mês na análise.", 409)
    conta.competencia = nova


def apagar_linha(
    s: Session, usuario: uuid.UUID, fatura_id: uuid.UUID, versao: int, linha: int
) -> ContaDeEnergia:
    analise, conta = conta_de(s, usuario, fatura_id, travar=True)
    if conta.versao != versao:
        raise ErroDeUso("versao_antiga", "Esta conta mudou em outra aba. Recarregue.", 409)
    antes = s.scalars(
        select(CampoLido).where(CampoLido.fatura_id == conta.id, CampoLido.linha == linha)
    ).all()
    if linha < 1 or not antes:
        raise nao_encontrado()
    for campo in antes:
        s.add(
            Revisao(
                fatura_id=conta.id,
                linha=linha,
                nome=campo.nome,
                valor_anterior=campo.valor,
                valor_novo=None,
                autor_id=usuario,
            )
        )
        s.delete(campo)
    s.flush()
    conta.versao += 1
    analise.versao += 1
    recalcular_situacao(s, conta)
    return conta


def digitar_conta(
    s: Session,
    usuario: uuid.UUID,
    analise_id: uuid.UUID,
    valores: Sequence[tuple[int, str, str | None]],
) -> ContaDeEnergia:
    analise = analise_de(s, usuario, analise_id, travar=True)
    total = s.scalar(select(func.count()).where(ContaDeEnergia.analise_id == analise.id)) or 0
    if total >= config().limite_arquivos_por_analise * 2:
        raise ErroDeUso("limite_de_contas", "Esta análise já tem contas demais.", 409)
    conta = ContaDeEnergia(
        id=uuid.uuid4(), analise_id=analise.id, situacao="REVISAR", origem=Origem.USUARIO.value
    )
    s.add(conta)
    s.flush()
    return corrigir(s, usuario, conta.id, 1, valores)


def apagar_conta(s: Session, usuario: uuid.UUID, fatura_id: uuid.UUID) -> None:
    analise, conta = conta_de(s, usuario, fatura_id, travar=True)
    mes, valida = conta.competencia, conta.situacao in VALIDAS
    _apagar_resultados_com(s, select(ContaDeEnergia.id).where(ContaDeEnergia.id == conta.id))
    s.delete(conta)
    s.flush()
    if valida and mes:
        # Se havia outra conta do mesmo mês esperando, ela assume o lugar.
        outra = s.scalar(
            select(ContaDeEnergia)
            .where(
                ContaDeEnergia.analise_id == analise.id,
                ContaDeEnergia.competencia == mes,
                ContaDeEnergia.situacao == "REPETIDA",
            )
            .order_by(ContaDeEnergia.criada_em)
            .limit(1)
        )
        if outra:
            outra.situacao, outra.motivo = "REVISAR", None
            s.flush()
            recalcular_situacao(s, outra)
    analise.versao += 1
    _soltar_unidade(s, analise)


def contas_prontas(s: Session, analise: Analise) -> list[tuple[ContaDeEnergia, Fatura]]:
    contas = s.scalars(
        select(ContaDeEnergia)
        .where(ContaDeEnergia.analise_id == analise.id, ContaDeEnergia.situacao == "PRONTA")
        .order_by(ContaDeEnergia.competencia)
    ).all()
    por_conta: dict[uuid.UUID, list[tuple[int, str, str | None]]] = {c.id: [] for c in contas}
    for fatura, linha, nome, valor in s.execute(
        select(CampoLido.fatura_id, CampoLido.linha, CampoLido.nome, CampoLido.valor).where(
            CampoLido.fatura_id.in_(por_conta)
        )
    ):
        por_conta[fatura].append((linha, nome, valor))
    return [(c, montar(por_conta[c.id], str(analise.id))) for c in contas]


# --- Dados complementares ---


def guardar_medicoes(
    s: Session, usuario: uuid.UUID, analise_id: uuid.UUID, horas: Sequence[IntervaloHorario]
) -> int:
    analise = analise_de(s, usuario, analise_id, travar=True)
    s.execute(delete(MedicaoHoraria).where(MedicaoHoraria.analise_id == analise.id))
    if horas:
        s.execute(
            insert(MedicaoHoraria), [{"analise_id": analise.id, **h.model_dump()} for h in horas]
        )
    analise.versao += 1
    return len(horas)


class Medicoes:
    """Série horária da análise, carregada de uma vez para todas as contas."""

    def __init__(self, horas: Sequence[IntervaloHorario]) -> None:
        self._horas = horas

    def do_periodo(self, fatura: Fatura) -> tuple[IntervaloHorario, ...] | None:
        """Só devolve a série se ela cobrir o ciclo inteiro, hora por hora."""
        primeiro = f"{fatura.inicio.isoformat()}T01:00"
        ultimo = f"{fatura.leitura_atual.isoformat()}T24:00"
        horas = tuple(h for h in self._horas if primeiro <= h.fim <= ultimo)
        return horas if len(horas) == fatura.dias_do_ciclo * 24 else None


def medicoes_da_analise(s: Session, analise_id: uuid.UUID) -> Medicoes:
    linhas = s.scalars(
        select(MedicaoHoraria)
        .where(MedicaoHoraria.analise_id == analise_id)
        .order_by(MedicaoHoraria.fim)
    )
    nomes = ("fim", "posto", "janela_capacitiva", "ativa_kwh", "reativa_kvarh", "demanda_kw")
    return Medicoes([IntervaloHorario(**{n: getattr(x, n) for n in nomes}) for x in linhas])


def guardar_demandas(
    s: Session,
    usuario: uuid.UUID,
    analise_id: uuid.UUID,
    demandas: dict[str, dict[str, str]],
) -> None:
    analise = analise_de(s, usuario, analise_id, travar=True)
    analise.demandas_por_posto = demandas
    analise.versao += 1


# --- Fila ---


def reservar_arquivo(s: Session, segundos: int) -> Arquivo | None:
    """Pega um arquivo sem disputar com outros workers. Reserva vencida volta à fila."""
    agora = datetime.now(UTC)
    arquivo: Arquivo | None = s.scalar(
        select(Arquivo)
        .where(
            (Arquivo.situacao == "NA_FILA")
            | ((Arquivo.situacao == "LENDO") & (Arquivo.reservado_ate < agora))
        )
        .order_by(Arquivo.criado_em)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if arquivo is None:
        return None
    arquivo.situacao = "LENDO"
    arquivo.tentativas += 1
    arquivo.reservado_ate = agora + timedelta(seconds=segundos)
    return arquivo


def marcar_falha(s: Session, arquivo_id: uuid.UUID, problema: str, mensagem: str) -> None:
    s.execute(
        update(Arquivo)
        .where(Arquivo.id == arquivo_id)
        .values(situacao="FALHOU", problema=problema, mensagem=mensagem[:300])
    )
