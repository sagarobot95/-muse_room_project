#!/usr/bin/env bash
# Sets up muse_room on this laptop: checks requirements, builds the images, installs dock auto-start.
# Safe to run again. Installs no system packages and needs no sudo. Does not start the studio.
#   ./setup.sh           full setup (connect the dock first)
#   ./setup.sh --check   only check the requirements
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
fail=0
ok()  { echo "  ok       $1"; }
bad() { echo "  MISSING  $1"; fail=1; }

# Name of the network adapter built into a Dell dock, or nothing.
dock_iface() {
  local n d
  for n in /sys/class/net/*; do
    d=$(readlink -f "$n/device" 2>/dev/null) || continue
    while [ -n "$d" ] && [ "$d" != / ]; do
      if [ -f "$d/product" ] && grep -qi 'dell dock' "$d/product"; then basename "$n"; return; fi
      d=$(dirname "$d")
    done
  done
}

echo "Checking requirements"
docker info >/dev/null 2>&1 && ok "Docker, usable without sudo" || bad "Docker, usable without sudo (install Docker Engine, add yourself to the docker group, log in again)"
docker compose version >/dev/null 2>&1 && ok "Docker Compose" || bad "Docker Compose plugin"
[ -S "${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/pipewire-0" ] && ok "PipeWire running" || bad "PipeWire (standard on Ubuntu 24.04 desktop)"
systemctl --user show-environment >/dev/null 2>&1 && ok "systemd user services" || bad "systemd user services"
IFACE=${DOCK_IFACE:-$(dock_iface)}
[ -n "$IFACE" ] && ok "Dell dock connected" || bad "Dell dock (connect it, or set DOCK_IFACE=<its network adapter name>)"
grep -qi portacapture /proc/asound/cards 2>/dev/null && ok "Tascam X8 connected" || echo "  note     Tascam X8 not connected; it can be added later"
[ $fail = 0 ] || { echo "Fix the missing items, then run this again."; exit 1; }
[ "${1:-}" = --check ] && exit 0

mkdir -p recordings carla
echo "Building the images (the first time downloads the packages (image is about 1.5 GB) and takes a few minutes)"
./muse_room.sh build

UNITS=${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user
mkdir -p "$UNITS"
for unit in muse-room.service muse-room-login.service; do
  systemctl --user disable "$unit" >/dev/null 2>&1 || true   # clears links to an older dock or folder
  rm -f "$UNITS/$unit"
  sed -e "s|@DOCK_IFACE@|$IFACE|g" -e "s|@PROJECT_DIR@|$PWD|g" "systemd/$unit.in" > "$UNITS/$unit"
done
systemctl --user daemon-reload
systemctl --user enable muse-room.service muse-room-login.service 2>/dev/null
# The app in the start menu and the widget. Neither can run in Docker: this copies small files into your home folder, nothing is installed.
./app/install.sh
if command -v gnome-shell >/dev/null; then ./widget/install.sh; fi
echo "Done. muse_room starts when the dock is connected. To start it now: ./muse_room.sh start"
