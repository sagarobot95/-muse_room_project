#!/usr/bin/env bash
# Puts the Muse Room app in the start menu: a menu entry and its icons in your home folder. No sudo, no packages. Safe to run again.
#   ./app/install.sh            install or update
#   ./app/install.sh --remove   take it away again
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
data=${XDG_DATA_HOME:-$HOME/.local/share}
entry=$data/applications/muse-room.desktop
if [ "${1:-}" = --remove ]; then
  rm -f "$entry" "$data"/icons/hicolor/{48x48,128x128,512x512}/apps/muse-room.png
  echo "App removed"; exit
fi
for n in 48 128 512; do install -Dm644 "icon-$n.png" "$data/icons/hicolor/${n}x$n/apps/muse-room.png"; done
mkdir -p "$data/applications"
sed "s|@PROJECT_DIR@|$(dirname "$PWD")|g" muse-room.desktop.in > "$entry"
touch "$data/icons/hicolor"          # so that the desktop notices the new icons
command -v update-desktop-database >/dev/null && update-desktop-database -q "$data/applications" || true
echo "App installed: look for \"Muse Room\" in the start menu. Right-click its icon there to pin it to the dock."
