#!/usr/bin/env zsh

# Reset all non-template PostgreSQL databases except 'postgres'
PGUSER="core_user"
PGPORT="5433"
PGHOST="localhost"

db_list=$(psql -h "$PGHOST" -p "$PGPORT" -U "$PGUSER" -d postgres -At -c "
  SELECT datname || '|' || pg_catalog.pg_get_userbyid(datdba)
  FROM pg_database
  WHERE datistemplate = false
    AND datname NOT IN ('postgres');
")

for entry in ${(f)db_list}; do
  db_name=${entry%%|*}
  db_owner=${entry##*|}

  if [[ "$db_owner" != "$PGUSER" ]]; then
    echo "Skip $db_name (owner: $db_owner)"
    continue
  fi

  echo "Reset $db_name"

  psql -h "$PGHOST" -p "$PGPORT" -U "$PGUSER" -d postgres -c "
    SELECT pg_terminate_backend(pid)
    FROM pg_stat_activity
    WHERE datname = '${db_name}'
      AND pid <> pg_backend_pid();
  "

  dropdb -h "$PGHOST" -p "$PGPORT" -U "$PGUSER" --if-exists "$db_name"
  createdb -h "$PGHOST" -p "$PGPORT" -U "$PGUSER" "$db_name"

done
