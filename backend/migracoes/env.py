from alembic import context

# Cada módulo é dono das suas tabelas; aqui elas só são registradas para comparar com o banco.
import auditoria.analises.tabelas
import auditoria.contas.tabelas
import auditoria.nucleo.limite
import auditoria.tarifas.tabelas  # noqa: F401
from auditoria.nucleo.banco import Base, motor_do_banco

with motor_do_banco().connect() as conexao:
    context.configure(connection=conexao, target_metadata=Base.metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()
