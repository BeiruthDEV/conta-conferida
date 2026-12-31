#!/bin/sh
# Troca TODOS os dados atuais pelos de um backup.
# Uso: sh ferramentas/restaurar.sh backups/AAAA-MM-DD_HHMMSS --substituir-tudo
set -eu
cd "$(dirname "$0")/.."
export MSYS_NO_PATHCONV=1
origem="${1:-}"
if [ ! -f "$origem/SOMAS" ] || [ "${2:-}" != "--substituir-tudo" ]; then
  echo "Uso: sh ferramentas/restaurar.sh backups/AAAA-MM-DD_HHMMSS --substituir-tudo" >&2
  echo "Os dados atuais serão apagados e trocados pelos do backup." >&2
  exit 2
fi
(cd "$origem" && sha256sum -c SOMAS)
docker compose up -d --wait banco
docker compose stop web api leitor
docker compose exec -T banco pg_restore -U auditoria -d auditoria --clean --if-exists \
  --single-transaction --exit-on-error < "$origem/banco.dump"
docker compose run --rm -T --no-deps leitor sh -c \
  'find /dados/arquivos -mindepth 1 -delete && tar -C /dados/arquivos -xf -' < "$origem/arquivos.tar"
docker compose up -d --wait
echo "Dados de $origem restaurados."
