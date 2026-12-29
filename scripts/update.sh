#!/usr/bin/env bash
# Updates papadam: makes a backup first, gets the new version, and starts it.
#
#   ./scripts/update.sh               do it now
#   ./scripts/update.sh --button      let the administrator do it with a button on the
#                                     site (adds one line to your crontab)
#   ./scripts/update.sh --no-button   take that line away
#
# The site itself cannot change the programs: it only leaves a wish in Redis. This
# script runs each minute outside of the site, reads the wish, and does the same as above.

set -euo pipefail

SITE=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
KEY=papadam:update

die() { printf '%s\n' "$*" >&2; exit 1; }
compose() { (cd "$SITE/deploy" && docker compose "$@" < /dev/null); }
redis() { compose exec -T redis redis-cli "$@"; }
# git refuses a folder of another person, for example with sudo
repo() { git -c safe.directory="$SITE" -C "$SITE" "$@"; }

# For the page of the administrator. An update never stops because this fails.
tell() {
  echo "$1"
  redis HSET $KEY state "$1" at "$(date +%s)" version "$(repo log -1 --format='%h %cs')" > /dev/null 2>&1 || true
}

look() {
  if ! repo fetch --quiet; then
    redis HSET $KEY looked no > /dev/null || true
    return 1
  fi
  local news
  # What people notice, without the marks of the programmers
  news=$(repo log --no-merges --format=%s 'HEAD..@{upstream}' | sed -nE 's/^(feat|fix)(\([^)]*\))?!?: //p' | head -n 20)
  redis HSET $KEY looked "$(date +%s)" count "$(repo rev-list --count 'HEAD..@{upstream}')" \
    version "$(repo log -1 --format='%h %cs')" news "$news" > /dev/null || true
}

# How the backup of an archive ended. 3: it has everything, apart from files that the
# storage lost; see LOST_FILES in api/papadapi/common/management/commands/backup.py
saved() {
  case $1 in
    0) ;;
    3) echo "The storage has lost the files above. Everything else is saved, so the update goes on." ;;
    *) tell backup_failed; return 1 ;;
  esac
}

update() {
  local old new code=0
  repo rev-parse '@{upstream}' > /dev/null 2>&1 || { tell no_source; return 1; }
  look || { tell no_network; return 1; }
  old=$(repo rev-parse HEAD); new=$(repo rev-parse '@{upstream}')
  if [ "$old" = "$new" ]; then tell 'done'; return 0; fi
  if [ -n "$(repo status --porcelain --untracked-files=no)" ] ||
    ! repo merge-base --is-ancestor "$old" "$new"; then
    tell changed_here; return 1
  fi

  tell backup
  compose exec -T bg-app python manage-prod.py backup || code=$?
  saved $code || return 1

  local settings
  for settings in "$SITE"/deploy/archives/*/service_config.env; do
    if [ ! -f "$settings" ] || [ -e "$(dirname "$settings")/stopped" ]; then continue; fi
    code=0
    (unset COMPOSE_PROJECT_NAME; export COMPOSE_ENV_FILES="$settings"
      compose exec -T bg-app python manage-prod.py backup) || code=$?
    saved $code || return 1
  done

  tell updating
  repo merge --quiet --ff-only "$new" || { tell changed_here; return 1; }
  if "$SITE/scripts/deploy-setup.sh" < /dev/null; then
    look || true
    tell 'done'
    return 0
  fi
  # The old programs can go on only when the database is still theirs
  if repo diff --quiet "$old" "$new" -- '*/migrations/*'; then
    repo reset --quiet --keep "$old"
    if "$SITE/scripts/deploy-setup.sh" < /dev/null; then tell went_back; return 1; fi
  fi
  tell failed
  return 1
}

each_minute() {
  local wish
  redis SET $KEY:alive yes EX 300 > /dev/null || return 0  # the site does not run now
  # Nobody else holds the lock, so an update that still "runs" was cut off
  case $(redis HGET $KEY state | tr -d '\r') in backup | updating) tell failed ;; esac
  wish=$(redis GETDEL $KEY:wish | tr -d '\r')
  if [ "$wish" = update ]; then update || true
  elif [ "$wish" = look ] || [ -z "$(find "$DATA/looked" -mmin -1440 2> /dev/null)" ]; then
    touch "$DATA/looked"
    look || true
  fi
}

cron_lines() { crontab -l 2> /dev/null | grep -vF "$SITE/scripts/update.sh" || true; }

main() {
  DATA=$(repo rev-parse --absolute-git-dir 2> /dev/null)/papadam-update ||
    die "This folder did not come from git, so it cannot be updated. See SETUP.md."
  mkdir -p "$DATA"
  case ${1:-} in
    --button)
      command -v crontab > /dev/null || die "The program crontab is missing. Install the package cron."
      local name=${COMPOSE_PROJECT_NAME:+COMPOSE_PROJECT_NAME=$COMPOSE_PROJECT_NAME }
      { cron_lines; echo "* * * * * $name'$SITE/scripts/update.sh' --each-minute > '$DATA/log' 2>&1"; } | crontab -
      echo "The button is in Settings, for administrators. It works after one minute." ;;
    --no-button)
      cron_lines | crontab -
      echo "The button is off." ;;
    --each-minute)
      exec 9> "$DATA/lock"
      flock --nonblock 9 || return 0
      each_minute ;;
    "")
      exec 9> "$DATA/lock"
      flock --nonblock 9 || die "An update runs already."
      update ;;
    *) die "Use --button, --no-button, or nothing." ;;
  esac
}

# In one piece: the update replaces this file while it runs
main "$@"; exit
