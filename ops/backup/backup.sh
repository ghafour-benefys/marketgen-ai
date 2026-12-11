#!/bin/sh
# Une sauvegarde complète de la base (format « custom » de pg_dump, compressé).
# Connexion : variables PGHOST, PGUSER, PGPASSWORD, PGDATABASE.
set -eu

DIR="${BACKUP_DIR_IN_CONTAINER:-/backups}"
KEEP_DAYS="${BACKUP_RETENTION_DAYS:-14}"
STAMP="$(date -u +%Y%m%d-%H%M%S)"
FILE="$DIR/${PGDATABASE}-$STAMP.dump"

mkdir -p "$DIR"
# Écriture dans un fichier temporaire : une sauvegarde interrompue ne laisse pas de
# fichier .dump incomplet.
pg_dump --format=custom --no-owner --file="$FILE.tmp"
# Le fichier doit être lisible par pg_restore avant d'être gardé.
pg_restore --list "$FILE.tmp" > /dev/null
mv "$FILE.tmp" "$FILE"
echo "[backup] $(date -u +%FT%TZ) sauvegarde écrite : $FILE ($(du -h "$FILE" | cut -f1))"

# Rétention : les sauvegardes plus anciennes que KEEP_DAYS jours sont supprimées.
find "$DIR" -name "${PGDATABASE}-*.dump" -type f -mtime "+$KEEP_DAYS" -print -delete \
    | sed 's/^/[backup] ancienne sauvegarde supprimée : /'
find "$DIR" -name "*.dump.tmp" -type f -mmin +60 -delete
