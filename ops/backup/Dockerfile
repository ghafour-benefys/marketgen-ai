# Sauvegarde quotidienne de PostgreSQL : mêmes outils clients que le serveur (16).
FROM postgres:16-alpine

COPY backup.sh restore_test.sh run.sh /usr/local/bin/
RUN chmod +x /usr/local/bin/backup.sh /usr/local/bin/restore_test.sh /usr/local/bin/run.sh \
    && mkdir -p /backups

ENTRYPOINT []
CMD ["run.sh"]
