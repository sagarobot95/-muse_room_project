#!/usr/bin/env bash
# Puts the top bar widget in your home folder and switches it on. No sudo, no packages. Safe to run again.
#   ./widget/install.sh            install or update
#   ./widget/install.sh --remove   take it away again
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
id=muse-room@local
to=${XDG_DATA_HOME:-$HOME/.local/share}/gnome-shell/extensions/$id
enabled() {     # add or remove the widget in the desktop's own list, leaving the others as they are
  python3 - "$1" "$id" "$(gsettings get org.gnome.shell enabled-extensions)" <<'PY'
import ast, subprocess, sys
what, me, now = sys.argv[1:]
new = [x for x in ast.literal_eval(now.removeprefix("@as ")) if x != me] + ([me] if what == "on" else [])
subprocess.run(["gsettings", "set", "org.gnome.shell", "enabled-extensions", str(new)], check=True)
PY
}
if [ "${1:-}" = --remove ]; then enabled off; rm -rf "$to" "${XDG_DATA_HOME:-$HOME/.local/share}/fonts/muse-room"; echo "Widget removed"; exit; fi
mkdir -p "$to"
cp "$id"/{metadata.json,extension.js,board.js,stylesheet.css} "$to/"
rm -rf "$to/art"; cp -r "$id/art" "$to/art"
fonts=${XDG_DATA_HOME:-$HOME/.local/share}/fonts/muse-room         # the fonts of the studio page
mkdir -p "$fonts"; cp "$id"/fonts/*.ttf "$fonts/"; fc-cache -f "$fonts" || true
dirname "$PWD" > "$to/project-dir"
enabled on
echo "Widget installed. It appears after you log out and in again."
