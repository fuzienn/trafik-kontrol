#!/bin/sh
# Tabloları CLICKHOUSE_DB ile verilen veritabanında oluşturur (ilk açılışta çalışır).
set -e
clickhouse-client --user "$CLICKHOUSE_USER" --password "$CLICKHOUSE_PASSWORD" \
  --database "$CLICKHOUSE_DB" --multiquery < /docker-entrypoint-initdb.d/sql/schema.sql
