#!/bin/sh
# Copia o banco e os PDFs para backups/AAAA-MM-DD_HHMMSS. Os serviços seguem no ar.
# Uso: sh ferramentas/backup.sh
set -eu
umask 077
cd "$(dirname "$0")/.."
export MSYS_NO_PATHCONV=1
destino="backups/$(date +%Y-%m-%d_%H%M%S)"
mkdir -p "$destino"
# O banco primeiro: assim todo arquivo citado nele já está no disco quando a cópia começa.
docker compose exec -T banco pg_dump -U auditoria -d auditoria --format=custom > "$destino/banco.dump"
docker compose exec -T api tar -C /dados/arquivos -cf - . > "$destino/arquivos.tar"
docker compose exec -T banco pg_restore --list < "$destino/banco.dump" > /dev/null
tar -tf "$destino/arquivos.tar" > /dev/null
(cd "$destino" && sha256sum banco.dump arquivos.tar > SOMAS)
echo "Backup pronto em $destino. Guarde também uma cópia do .env, em outro lugar."
