#!/usr/bin/env bash
# More archives on this computer. Each community has its own name, look, address,
# people, database and files. Nothing is shared but the door and the programs.
#
#   ./scripts/archives.sh               shows them
#   ./scripts/archives.sh add river     makes one, or starts it again
#   ./scripts/archives.sh stop river    stops it; everything in it stays
#
# First install papadam with deploy-setup.sh. That archive holds the door for all.
# Without questions, for a script: set DOMAIN, SITE_NAME and ADMIN_PASSWORD.

set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/../deploy"

die() { printf '%s\n' "$*" >&2; exit 1; }
setting() { sed -n "s/^$2=//p" "$1" | tail -1 | tr -d "'"; }
# The door reads its list again, without a break for the others
open_doors() { docker compose exec -T web caddy reload --config /etc/caddy/Caddyfile 2> /dev/null; }

# write_door 'what it does': one address leads to one archive
write_door() {
  local address
  address=$(setting "$CONFIG" PUBLIC_API_URL)
  # When another web server before this one does https, it speaks http to us
  if [ "$(setting service_config.env DOMAIN)" != :80 ]; then address=${address#https://}
  else address=http://${address#https://}; fi
  printf '# Written by scripts/archives.sh\n%s {\n\t%s\n}\n' "$address" "$1" > "$DOOR"
}

[ -f service_config.env ] || die "First install papadam: ./scripts/deploy-setup.sh"
FIRST=$(setting service_config.env PUBLIC_API_URL)

ACTION=${1:-list} NAME=${2:-}
if [ "$ACTION" != list ]; then
  [[ $NAME =~ ^[a-z][a-z0-9-]{1,19}$ ]] ||
    die "Give a short name: 2 to 20 small letters, numbers or -, for example: add river"
fi
CONFIG=archives/$NAME/service_config.env
DOOR=doors/$NAME.caddy

case $ACTION in
  list)
    echo "$FIRST  $(setting service_config.env SITE_NAME) (the first one)"
    for settings in archives/*/service_config.env; do
      [ -f "$settings" ] || continue
      folder=$(dirname "$settings")
      stopped=; [ ! -e "$folder/stopped" ] || stopped=", stopped"
      echo "$(setting "$settings" PUBLIC_API_URL)  $(setting "$settings" SITE_NAME) ($(basename "$folder")$stopped)"
    done ;;

  add)
    [[ $FIRST == https://* ]] ||
      die "The first archive has no address on the internet ($FIRST), so a second one cannot have its own."
    if [ ! -f "$CONFIG" ]; then
      if [ -z "${DOMAIN:-}" ]; then
        printf '  The address of the new archive, without https:// '
        read -r DOMAIN || die "No answer."
      fi
      for settings in service_config.env archives/*/service_config.env; do
        if [ -f "$settings" ] && [ "$(setting "$settings" PUBLIC_API_URL)" = "https://$DOMAIN" ]; then
          die "Another archive here has the address $DOMAIN."
        fi
      done
      export DOMAIN
      (umask 077; mkdir -p "archives/$NAME")
    fi
    ARCHIVE=$NAME ../scripts/deploy-setup.sh
    rm -f "archives/$NAME/stopped"

    PUBLIC=$(setting "$CONFIG" PUBLIC_API_URL)
    write_door "reverse_proxy papadam-$NAME-web:80"
    open_doors || die "The archive runs, but the door did not open. Look at: cd deploy && docker compose logs web"
    echo
    echo "It works: $PUBLIC"
    echo "  Its administrator is \"admin\" with the password that you gave."
    if [ "$(setting service_config.env DOMAIN)" = :80 ]; then
      echo "  Let your web server send $PUBLIC to the same place as $FIRST."
    else
      echo "  The address must point to this computer. The certificate comes at the first visit."
    fi
    echo "  Keep a copy of deploy/$CONFIG in a safe place." ;;

  stop)
    [ -f "$CONFIG" ] || die "There is no archive \"$NAME\"."
    touch "archives/$NAME/stopped"
    # Without a door its visitors would see the first archive
    write_door 'respond "This archive is closed for now." 503'
    open_doors || true
    (unset COMPOSE_PROJECT_NAME; COMPOSE_ENV_FILES=$CONFIG docker compose stop)
    echo "It is stopped. Its recordings and settings stay. Start it again: ./scripts/archives.sh add $NAME" ;;

  *) die "Use add, stop, or nothing." ;;
esac
