#!/bin/sh
# Cria o .env com segredos aleatórios. Nunca troca um .env que já existe.
set -eu
cd "$(dirname "$0")/.."
if [ -e .env ]; then
  echo "O arquivo .env já existe. Nada mudou."
  exit 0
fi
aleatorio() { head -c 64 /dev/urandom | sha256sum | cut -c1-48; }
umask 077
sed -e "s/^SENHA_BANCO=$/SENHA_BANCO=$(aleatorio)/" \
    -e "s/^CHAVE_SEGREDO=$/CHAVE_SEGREDO=$(aleatorio)/" .env.example > .env
echo "Arquivo .env criado."
