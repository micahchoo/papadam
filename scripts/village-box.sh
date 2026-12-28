#!/usr/bin/env bash
# Makes a small computer into a box with the whole archive and its own Wi-Fi. People
# join that Wi-Fi with a phone and open the archive. No internet is needed after this.
#
#   sudo ./scripts/village-box.sh         first at a place with internet, by cable
#   sudo ./scripts/village-box.sh --off   the Wi-Fi of the box stops; the archive stays
#
# Needs Docker, NetworkManager (Raspberry Pi OS, Debian and Ubuntu have it) and a
# Wi-Fi part that can be the station. It never deletes data.
#
# Without questions, for a script: set WIFI_NAME, WIFI_PASSWORD, WIFI_COUNTRY,
# SITE_NAME and ADMIN_PASSWORD.

set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"
# A number and no name: phones that ask a far server for names find it as well
ADDRESS=10.42.0.1
STATION=papadam-box

die() { printf '%s\n' "$*" >&2; exit 1; }
# ask VARIABLE "Question" "default": keeps an answer that is set already
ask() {
  [ -z "${!1:-}" ] || return 0
  printf '  %s%s ' "$2" "${3:+ [$3]}"
  read -r "$1" || die "No answer."
  [ -n "${!1}" ] || printf -v "$1" '%s' "$3"
}

command -v nmcli > /dev/null || die "NetworkManager is missing. Install the package network-manager."
[ "$(nmcli -t -f RUNNING general)" = running ] || die "NetworkManager does not run."

if [ "${1:-}" = --off ]; then
  nmcli connection delete "$STATION" > /dev/null || die "The box has no Wi-Fi of its own."
  echo "The Wi-Fi of the box is off."
  exit
fi

PART=
for d in $(nmcli -t -f DEVICE,TYPE device | sed -n 's/:wifi$//p'); do
  if [ "$(nmcli -g WIFI-PROPERTIES.AP device show "$d")" = yes ]; then PART=$d; break; fi
done
[ -n "$PART" ] || die "This computer has no Wi-Fi part that can be the station."

OTHER=$(nmcli -g GENERAL.CONNECTION device show "$PART")
if [ -n "$OTHER" ] && [ "$OTHER" != "$STATION" ]; then
  echo "This computer uses its Wi-Fi now for \"$OTHER\". That stops: one part does one thing."
  echo "With a cable the box can still reach the internet."
  ask GO_ON "Go on?" no
  [ "$GO_ON" = yes ] || die "Nothing was changed."
fi

ask WIFI_NAME "The name of the Wi-Fi of the box" papadam
[ "$(printf %s "$WIFI_NAME" | wc -c)" -le 32 ] || die "That name is too long: 32 letters at most, and fewer in some scripts."
ask WIFI_PASSWORD "A password for it, 8 letters or more. People see it on the wall" ""
# LC_ALL: in another language the range of the letters is not the same
printf %s "$WIFI_PASSWORD" | LC_ALL=C grep -qE '^[ -~]{8,63}$' || die "8 to 63 letters, numbers and signs of the English keyboard."
ask WIFI_COUNTRY "The country, in two letters. It decides which radio channels are allowed" IN
[[ $WIFI_COUNTRY =~ ^[A-Z]{2}$ ]] || die "Two capital letters, for example IN."

# Before the Wi-Fi: this part can need the internet
if [ -f ../deploy/service_config.env ]; then
  grep -q "^PUBLIC_API_URL=http://$ADDRESS\$" ../deploy/service_config.env ||
    die "papadam is on this computer already, for another address. A box needs a computer of its
own, or change PUBLIC_API_URL and PUBLIC_CRDT_URL in deploy/service_config.env to
$ADDRESS. Nothing was changed."
  ./deploy-setup.sh
else
  WHERE=home DOMAIN=$ADDRESS HTTP_PORT=80 ./deploy-setup.sh
fi

iw reg set "$WIFI_COUNTRY" 2> /dev/null || true
raspi-config nonint do_wifi_country "$WIFI_COUNTRY" > /dev/null 2>&1 || true
nmcli connection delete "$STATION" > /dev/null 2>&1 || true
# "shared" gives each phone a number, and the internet too while the box has a cable
nmcli connection add type wifi ifname "$PART" con-name "$STATION" ssid "$WIFI_NAME" \
  connection.autoconnect yes connection.autoconnect-priority 100 \
  802-11-wireless.mode ap 802-11-wireless.band bg \
  wifi-sec.key-mgmt wpa-psk wifi-sec.proto rsn wifi-sec.pairwise ccmp wifi-sec.psk "$WIFI_PASSWORD" \
  ipv4.method shared ipv4.addresses "$ADDRESS/24" ipv6.method disabled > /dev/null
nmcli connection up "$STATION" > /dev/null ||
  die "The Wi-Fi did not start. Look at: journalctl -u NetworkManager -n 50"
systemctl enable docker > /dev/null 2>&1 || true

echo
echo "The box works. It starts by itself when it gets power."
echo "  Join the Wi-Fi \"$WIFI_NAME\" and open http://$ADDRESS"
echo "  A sheet with codes to scan: log in as admin, Settings, Sheet for the wall."
