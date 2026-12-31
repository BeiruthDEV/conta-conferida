import hashlib
import re
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from auditoria.contas.tabelas import Sessao, Usuario
from auditoria.nucleo.config import config
from auditoria.nucleo.erros import ErroDeUso

_cofre = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)
# Verificado quando o e-mail não existe, para o tempo de resposta não revelar cadastros.
_HASH_FALSO = _cofre.hash(secrets.token_urlsafe(16))
SENHA_MINIMA = 12


def _normaliza(email: str) -> str:
    limpo = email.strip().lower()
    if len(limpo) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", limpo):
        raise ErroDeUso("email_invalido", "Confira o e-mail digitado.", 422)
    return limpo


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def cadastrar(s: Session, email: str, senha: str) -> uuid.UUID:
    email = _normaliza(email)
    if len(senha) < SENHA_MINIMA:
        raise ErroDeUso(
            "senha_curta", f"Use uma senha com pelo menos {SENHA_MINIMA} caracteres.", 422
        )
    if senha.lower() in {email, email.split("@")[0]} or len(set(senha)) < 5:
        raise ErroDeUso("senha_fraca", "Escolha uma senha mais difícil de adivinhar.", 422)
    novo: uuid.UUID | None = s.scalar(
        insert(Usuario)
        .values(id=uuid.uuid4(), email=email, senha_hash=_cofre.hash(senha))
        .on_conflict_do_nothing(index_elements=[Usuario.email])
        .returning(Usuario.id)
    )
    if novo is None:
        raise ErroDeUso(
            "cadastro_recusado", "Não foi possível criar a conta. Se já tem uma, entre.", 409
        )
    return novo


def _confere(usuario: Usuario | None, senha: str) -> bool:
    try:
        _cofre.verify(usuario.senha_hash if usuario else _HASH_FALSO, senha)
    except (VerificationError, InvalidHashError):
        return False
    return usuario is not None


def entrar(s: Session, email: str, senha: str) -> tuple[uuid.UUID, str]:
    usuario = s.scalar(select(Usuario).where(Usuario.email == email.strip().lower()))
    if not _confere(usuario, senha) or usuario is None:
        raise ErroDeUso("login_invalido", "E-mail ou senha incorretos.", 401)
    if _cofre.check_needs_rehash(usuario.senha_hash):
        usuario.senha_hash = _cofre.hash(senha)
    return usuario.id, abrir_sessao(s, usuario.id)


def abrir_sessao(s: Session, usuario_id: uuid.UUID) -> str:
    token = secrets.token_urlsafe(32)
    s.add(
        Sessao(
            usuario_id=usuario_id,
            token_hash=_hash_token(token),
            expira_em=datetime.now(UTC) + timedelta(hours=config().sessao_horas),
        )
    )
    return token


def usuario_da_sessao(s: Session, token: str) -> uuid.UUID | None:
    """Vale até a expiração absoluta e enquanto não passar do tempo de inatividade."""
    agora = datetime.now(UTC)
    ativa = agora - timedelta(minutes=config().sessao_inativa_minutos)
    achada = s.scalar(
        select(Sessao).where(
            Sessao.token_hash == _hash_token(token),
            Sessao.expira_em > agora,
            Sessao.vista_em > ativa,
        )
    )
    if achada is None:
        return None
    if agora - achada.vista_em > timedelta(minutes=1):
        s.execute(update(Sessao).where(Sessao.id == achada.id).values(vista_em=agora))
    return achada.usuario_id


def sair(s: Session, token: str) -> None:
    s.execute(delete(Sessao).where(Sessao.token_hash == _hash_token(token)))


def email_de(s: Session, usuario_id: uuid.UUID) -> str:
    return s.scalars(select(Usuario.email).where(Usuario.id == usuario_id)).one()


def exigir_senha(s: Session, usuario_id: uuid.UUID, senha: str) -> None:
    if not _confere(s.get(Usuario, usuario_id), senha):
        raise ErroDeUso("senha_incorreta", "Senha incorreta.", 403)


def apagar_usuario(s: Session, usuario_id: uuid.UUID) -> None:
    s.execute(delete(Usuario).where(Usuario.id == usuario_id))


def limpar_sessoes(s: Session) -> None:
    s.execute(delete(Sessao).where(Sessao.expira_em < datetime.now(UTC)))
