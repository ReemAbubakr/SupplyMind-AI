#!/usr/bin/env bash
# Loads AdventureWorks into the PostgreSQL server given by PGHOST, PGUSER and PGPASSWORD, as database PGTARGET.
# Safe to run again: it does nothing when the database exists, and a failed load leaves no half-filled database.
set -euo pipefail

target="${PGTARGET:-Adventureworks}"
loading="adventureworks_loading"
export PGDATABASE=postgres PGOPTIONS="--client-min-messages=warning"

# Microsoft's sample data (MIT licence)
data_url="${AW_DATA_URL:-https://github.com/Microsoft/sql-server-samples/releases/download/adventureworks/AdventureWorks-oltp-install-script.zip}"
data_sha="${AW_DATA_SHA256:-58962e94ea386ef7cd3d8a08211bfd42a79d9b81bdd68fd4b6b0051de6c5bd42}"
# The PostgreSQL port of its install script (MIT licence), fixed to one commit
port_url="https://raw.githubusercontent.com/lorint/AdventureWorks-for-Postgres/b474991f0df1c4bf55ca4735eb0254ca0709eed2"
sql_sha="27f71c99365aa5f44dba5d3b7ca092a654fcf50e6931c4dbe96ba2a13f8b7e0e"
ruby_sha="f9c2575c21f1fc68ac9af655cb47d59ffbc1a85c1ae1b75312bb29994defa2b2"

exists() { [ "$(psql -XAtc "SELECT count(*) FROM pg_database WHERE datname = '$1'")" = 1 ]; }

fetch() {       # url, file, expected SHA-256
    echo "Downloading $1"
    curl --fail --location --silent --show-error --retry 3 --output "$2" "$1"
    if ! echo "$3  $2" | sha256sum --check --status; then
        echo "The download is not the version this setup was tested with, so it was not loaded." >&2
        echo "Expected SHA-256 $3, got $(sha256sum "$2" | cut -d' ' -f1). See docs/Docker.md." >&2
        exit 1
    fi
}

if exists "$target"; then
    echo "Database \"$target\" already exists: nothing to do."
    exit 0
fi

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
cd "$work"
fetch "$data_url" data.zip "$data_sha"
fetch "$port_url/install.sql" install.sql "$sql_sha"
fetch "$port_url/update_csvs.rb" update_csvs.rb "$ruby_sha"

echo "Preparing the files"
unzip -q data.zip '*.csv'
ruby update_csvs.rb > /dev/null

echo "Loading the database"
psql -Xqc "DROP DATABASE IF EXISTS $loading" -c "CREATE DATABASE $loading"
if ! psql -Xq -v ON_ERROR_STOP=1 -d "$loading" -f install.sql > load.log 2>&1; then
    tail -20 load.log >&2
    echo "Loading failed. Nothing was kept; fix the cause and run this again." >&2
    psql -Xqc "DROP DATABASE IF EXISTS $loading"
    exit 1
fi
psql -Xqc "ALTER DATABASE $loading RENAME TO \"$target\""
echo "Done: $(psql -XAt -d "$target" -c 'SELECT count(*) FROM sales.salesorderdetail') order lines in \"$target\"."
