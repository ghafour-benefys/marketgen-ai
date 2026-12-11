#!/bin/sh
# Test de restauration : la sauvegarde la plus récente (ou celle passée en argument) est
# restaurée dans une base temporaire, contrôlée, puis la base temporaire est supprimée.
# La base de production n'est jamais modifiée.
set -eu

DIR="${BACKUP_DIR_IN_CONTAINER:-/backups}"
FILE="${1:-$(ls -1t "$DIR"/"${PGDATABASE}"-*.dump 2>/dev/null | head -n 1)}"
if [ -z "$FILE" ] || [ ! -f "$FILE" ]; then
    echo "[restore-test] ÉCHEC : aucune sauvegarde dans $DIR" >&2
    exit 1
fi

TEST_DB="${PGDATABASE}_restore_test"
cleanup() { dropdb --if-exists --maintenance-db=postgres "$TEST_DB" > /dev/null 2>&1 || true; }
trap cleanup EXIT
cleanup
createdb --maintenance-db=postgres "$TEST_DB"

echo "[restore-test] restauration de $FILE dans la base temporaire $TEST_DB"
pg_restore --no-owner --exit-on-error --dbname="$TEST_DB" "$FILE"

count() { psql --dbname="$TEST_DB" --tuples-only --no-align --command="$1"; }

TABLES="$(count "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public'")"
VERSION="$(count "SELECT version_num FROM alembic_version")"
if [ "$TABLES" -lt 5 ] || [ -z "$VERSION" ]; then
    echo "[restore-test] ÉCHEC : $TABLES tables, version de schéma « $VERSION »" >&2
    exit 1
fi

echo "[restore-test] tables restaurées : $TABLES | version du schéma : $VERSION"
for TABLE in users brands contents content_versions llm_calls; do
    echo "[restore-test]   $TABLE : $(count "SELECT count(*) FROM $TABLE") lignes"
done
echo "[restore-test] $(date -u +%FT%TZ) OK : la sauvegarde $(basename "$FILE") se restaure."
