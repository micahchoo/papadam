#!/usr/bin/env bash
# Installs papadam on this computer, or updates it. Needs only Docker.
#
#   ./scripts/deploy-setup.sh
#
# The first time it asks a few questions; press Enter for the answer in [ ].
# Later it keeps your answers and your data, and only updates the programs.
# It never deletes data.
#
# Without questions, for a script: set WHERE (internet, home or proxy), DOMAIN,
# SITE_NAME, ADMIN_PASSWORD and, if port 80 is in use, HTTP_PORT.

set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/../deploy"
CONFIG=service_config.env
# Set by archives.sh: one more archive on this computer, with everything of its own
ARCHIVE=${ARCHIVE:-}
if [ -n "$ARCHIVE" ]; then
  CONFIG=archives/$ARCHIVE/service_config.env
  unset COMPOSE_PROJECT_NAME  # the settings hold it
  export COMPOSE_ENV_FILES=$CONFIG
fi

bold=$'\033[1m'; red=$'\033[31m'; reset=$'\033[0m'
step() { printf '\n%s%s%s\n' "$bold" "$*" "$reset"; }
die() { printf '%s%s%s\n' "$red" "$*" "$reset" >&2; exit 1; }
# ask VARIABLE "Question" "default": keeps an answer that is set already
ask() {
  [ -z "${!1:-}" ] || return 0
  printf '  %s%s ' "$2" "${3:+ [$3]}"
  read -r "$1" || die "No answer."
  [ -n "${!1}" ] || printf -v "$1" '%s' "$3"
}
secret() { od -An -N32 -tx1 /dev/urandom | tr -d ' \n'; }
ask_password() {
  if [ -z "${ADMIN_PASSWORD:-}" ]; then
    printf '  A password for the person "admin", at least 10 letters: '
    read -rs ADMIN_PASSWORD || die "No answer."; echo
  fi
  [ ${#ADMIN_PASSWORD} -ge 10 ] || die "That password is too short."
}
in_use() { (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null; }

command -v docker > /dev/null || die "Docker is missing. Get it from https://docs.docker.com/engine/install/"
docker compose version > /dev/null 2>&1 || die "Docker Compose is missing. Install the package docker-compose-plugin."
docker info > /dev/null 2>&1 || die "Docker does not run, or you may not use it. Start it, or run this with sudo."

if [ -f "$CONFIG" ]; then
  step "papadam is here already. Your settings and your data stay; the programs are updated."
  if ! grep -q '^HTTP_PORT=' "$CONFIG"; then
    # Settings from before "web" was the only door. The last line of a name counts.
    PUBLIC=$(sed -n 's/^PUBLIC_API_URL=//p' "$CONFIG" | tail -1)
    {
      echo
      echo "# Added by scripts/deploy-setup.sh"
      if grep -q '^PAPAD_FILE_STORAGE_TYPE=minio' "$CONFIG"; then echo "COMPOSE_PROFILES=minio"; fi
      if in_use 80 || [[ $PUBLIC == http://* ]]; then
        echo "DOMAIN=:80"; echo "HTTP_PORT=${HTTP_PORT:-8090}"; echo "HTTPS_PORT=127.0.0.1:0"
      else
        echo "DOMAIN=${PUBLIC#https://}"; echo "HTTP_PORT=80"; echo "HTTPS_PORT=443"
      fi
      if [[ $PUBLIC == http://* ]]; then echo "DJANGO_APP_HTTPS=False"; fi
    } >> "$CONFIG"
  fi
  [ -n "$ARCHIVE" ] || [ -e .env ] || ln -s "$CONFIG" .env
else
  PROJECT=${COMPOSE_PROJECT_NAME:-$(basename "$PWD")}
  [ -z "$ARCHIVE" ] || PROJECT=papadam-$ARCHIVE
  if docker volume inspect "${PROJECT}_pg-data" > /dev/null 2>&1; then
    die "There is data of an earlier papadam (${PROJECT}_pg-data), but the settings are gone:
deploy/$CONFIG. Put that file back and run this again. Without its passwords the data
cannot be opened. Nothing was changed."
  fi

  if [ -n "$ARCHIVE" ]; then WHERE=proxy HTTP_PORT=127.0.0.1:0; else
  step "Where will people open it?"
  echo "  internet  at an address such as songs.example.org, which points to this computer"
  echo "  proxy     the same, but another web server here has the ports 80 and 443"
  echo "  home      only on this computer, or in this building"
  if in_use 80; then echo "  (Port 80 is in use here, so \"internet\" cannot work.)"; ask WHERE "Your choice:" proxy
  else ask WHERE "Your choice:" internet; fi
  fi

  case $WHERE in
    internet)
      if in_use 80; then die "Port 80 is in use. Stop that program, or choose \"proxy\"."; fi
      ask DOMAIN "The address, without https://" ""
      SITE=$DOMAIN HTTP_PORT=80 HTTPS_PORT=443 PUBLIC=https://$DOMAIN SECURE=True ;;
    proxy)
      ask DOMAIN "The address, without https://" ""
      ask HTTP_PORT "A free port for papadam" 8090
      SITE=:80 HTTPS_PORT=127.0.0.1:0 PUBLIC=https://$DOMAIN SECURE=True ;;
    home)
      ask DOMAIN "The name or number of this computer" localhost
      if in_use 80; then ask HTTP_PORT "Port 80 is in use. A free port" 8090; else HTTP_PORT=${HTTP_PORT:-80}; fi
      SITE=:80 HTTPS_PORT=127.0.0.1:0 SECURE=False
      PUBLIC=http://$DOMAIN; [ "$HTTP_PORT" = 80 ] || PUBLIC=$PUBLIC:$HTTP_PORT ;;
    *) die "Write internet, proxy or home." ;;
  esac
  [[ $DOMAIN =~ ^[A-Za-z0-9.-]+$ ]] || die "This is not an address: $DOMAIN"
  if [ -z "$ARCHIVE" ] && in_use "$HTTP_PORT"; then die "Port $HTTP_PORT is in use."; fi

  ask SITE_NAME "The name of your archive" "Community Archive"
  # Compose reads this name from the settings: these signs would change it
  case $SITE_NAME in *[\'\"\\\$\`]*) die "Please use no quotes, \\, \$ or \` in the name." ;; esac
  ask_password

  DATABASE_PASSWORD=$(secret)
  umask 077
  cat > "$CONFIG.new" <<SETTINGS
# Written by scripts/deploy-setup.sh. Secret: never share it, and keep a copy in a
# safe place. Without it your data cannot be opened. Other settings: see
# service_config.env.sample
DJANGO_SECRET_KEY=$(secret)
DJANGO_APP_ENV=production
DJANGO_APP_HTTPS=$SECURE
PORT=8000

POSTGRES_PASSWORD=$DATABASE_PASSWORD
DB_URL=postgres://papadam:$DATABASE_PASSWORD@postgres:5432/papadam
REDIS_URL=redis://redis:6379/0

COMPOSE_PROFILES=minio
PAPAD_FILE_STORAGE_TYPE=minio
PAPAD_STORAGE_BUCKET_NAME=papadam
MINIO_ROOT_USER=papadam
MINIO_ROOT_PASSWORD=$(secret)
MINIO_S3_ENDPOINT_URL=http://minio:9000

INTERNAL_SERVICE_KEY=$(secret)
CRDT_SERVER_TOKEN=$(secret)
CRDT_API_URL=http://api:8000

DOMAIN=$SITE
HTTP_PORT=$HTTP_PORT
HTTPS_PORT=$HTTPS_PORT
PUBLIC_API_URL=$PUBLIC
PUBLIC_CRDT_URL=ws${PUBLIC#http}/ws

SITE_NAME='$SITE_NAME'
SEED_GROUP_NAME='$SITE_NAME'
SEED_BRAND_NAME='$SITE_NAME'
SETTINGS
  if [ -n "$ARCHIVE" ]; then
    cat >> "$CONFIG.new" <<SETTINGS

COMPOSE_PROJECT_NAME=$PROJECT
CONTAINER_PREFIX=$PROJECT
SETTINGS_FILE=$CONFIG
SETTINGS
  fi
  mv "$CONFIG.new" "$CONFIG"
  [ -n "$ARCHIVE" ] || [ -e .env ] || ln -s "$CONFIG" .env
fi

# Compose would take these from the environment before it looks in the settings
export -n WHERE DOMAIN HTTP_PORT HTTPS_PORT SITE_NAME

setting() { sed -n "s/^$1=//p" "$CONFIG" | tail -1 | tr -d "'"; }

if ! grep -q '^TRUSTED_PROXIES=' "$CONFIG"; then
  # Only when we speak http for an https address does another web server stand before us
  BELIEVED=
  if [ "$(setting DOMAIN)" = ":80" ] && [[ $(setting PUBLIC_API_URL) == https://* ]]; then
    BELIEVED=private_ranges
  fi
  printf '\n# Whose word about the address of a visitor counts; empty: nobody. See README.md\nTRUSTED_PROXIES=%s\n' "$BELIEVED" >> "$CONFIG"
fi

step "Building and starting. The first time this takes some minutes."
docker network inspect nginx_network > /dev/null 2>&1 || docker network create nginx_network > /dev/null
docker compose build --quiet
docker compose up -d --wait --wait-timeout 300 api ui crdt web bg-app || {
  docker compose ps
  die "It did not start. Look at: cd deploy && docker compose logs"
}

# Ask the site itself: an earlier run can have stopped before this
ADMINS=$(docker compose exec -T api python manage-prod.py shell --no-imports -c \
  "from django.contrib.auth import get_user_model as u; print('admins', u().objects.filter(is_superuser=True).count())" |
  sed -n 's/^admins //p')
if [ "$ADMINS" = 0 ]; then
  ask_password
  # Through the environment, so that the password is not in the list of processes
  export ADMIN_PASSWORD
  docker compose exec -T -e ADMIN_PASSWORD api python manage-prod.py seed_prod > /dev/null
fi

[ -z "$ARCHIVE" ] || exit 0

for settings in archives/*/service_config.env; do
  folder=$(dirname "$settings")
  if [ ! -f "$settings" ] || [ -e "$folder/stopped" ]; then continue; fi
  ARCHIVE=$(basename "$folder") ../scripts/deploy-setup.sh < /dev/null ||
    die "The archive \"$(basename "$folder")\" did not start."
done

PUBLIC=$(setting PUBLIC_API_URL)
step "It works."
echo "  Open $PUBLIC"
[ "$ADMINS" != 0 ] || echo "  Log in as \"admin\" with your password. Settings then tells what works and what is missing."
if [ "$(setting DOMAIN)" = ":80" ] && [[ $PUBLIC == https://* ]]; then
  echo "  First let your web server send $PUBLIC to port $(setting HTTP_PORT) of this computer"
  echo "  (in Nginx Proxy Manager: host papadam-web, port 80, with WebSockets)."
fi
if [[ $PUBLIC == http://* && $PUBLIC != http://localhost* ]]; then
  echo "  Browsers allow a microphone only at an https address, or at localhost."
fi
echo "  Keep a copy of deploy/$CONFIG in a safe place."
if [ "$ADMINS" = 0 ] && [ -t 0 ] && command -v crontab > /dev/null && git rev-parse '@{upstream}' > /dev/null 2>&1; then
  ask BUTTON "May the administrator update papadam with a button on the site? This adds a line to your crontab:" yes
  if [ "$BUTTON" = yes ]; then ../scripts/update.sh --button; fi
fi
