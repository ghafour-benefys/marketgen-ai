#!/bin/sh
# Boucle du service `backup` : une sauvegarde par jour à BACKUP_TIME (UTC), suivie d'un
# test de restauration. Au premier démarrage, une sauvegarde est faite tout de suite.
set -u

DIR="${BACKUP_DIR_IN_CONTAINER:-/backups}"
BACKUP_TIME="${BACKUP_TIME:-03:00}"

run_once() {
    if backup.sh && restore_test.sh; then
        date -u +%FT%TZ > "$DIR/.last-success"
    else
        echo "[backup] $(date -u +%FT%TZ) ÉCHEC de la sauvegarde ou du test de restauration" >&2
    fi
}

if [ -z "$(ls -1 "$DIR"/"${PGDATABASE}"-*.dump 2>/dev/null | head -n 1)" ]; then
    run_once
fi

while true; do
    NOW="$(date -u +%s)"
    NEXT="$(date -u -d "$(date -u +%Y-%m-%d) $BACKUP_TIME:00" +%s)"
    [ "$NEXT" -le "$NOW" ] && NEXT=$((NEXT + 86400))
    echo "[backup] prochaine sauvegarde dans $(( (NEXT - NOW) / 60 )) minutes ($BACKUP_TIME UTC)"
    sleep $((NEXT - NOW))
    run_once
done
