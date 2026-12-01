#!/bin/bash
set -euo pipefail

# Assuming that you've tagged the built docker image with gwosc_ingest
# And created a sqlite.db file
# And created a .env file

# Load .env without shell evaluation: values (e.g. GWCLOUD_TOKEN) may contain
# shell-special characters that `source` would interpret.
while IFS='=' read -r key value; do
  case "$key" in
    ''|\#*) continue ;;
    *[!A-Za-z0-9_]*|'') continue ;;
  esac
  export "$key=$value"
done < .env

: "${HOST_DB_PATH:?HOST_DB_PATH must be set in .env}"
: "${DB_PATH:?DB_PATH must be set in .env}"

# Ensure log file exists and is writable by the container (non-root) when bind-mounted
touch ./gwosc_ingest.log && chmod a+w ./gwosc_ingest.log
sudo docker run --env-file .env --network=host --mount type=bind,src="$HOST_DB_PATH",target="$DB_PATH" --mount type=bind,src="./gwosc_ingest.log",target="/app/gwosc_ingest.log" gwosc_ingest
