#!/usr/bin/env bash
# muse_room control: start | stop | quit | hambe | experts | iphone | status | logs | ui | app | levels | guitar | drums | record | play | test | carla | build
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
export MUSE_UID=$(id -u) MUSE_GID=$(id -g) MUSE_RUNTIME_DIR=${XDG_RUNTIME_DIR:-/run/user/$(id -u)}
export MUSE_VIDEO_GID=$(getent group video | cut -d: -f3)

# Hambe's language model (colibri) is installed on the laptop itself. Start it unless it already runs. It gets a unit of its own, so it is
# not stopped together with the studio: other Hambe sessions may be using it. Without colibri the studio works, only the chat stays off.
hambe_model() {
  local coli="${HAMBE_COLIBRI_DIR:-$HOME/colibri}/c/coli"
  curl -sf -m 2 http://127.0.0.1:8000/v1/models >/dev/null && return 0
  [ -f "$coli" ] || { echo "Hambe's model is not installed ($coli): the chat stays off"; return 0; }
  systemctl --user is-active -q muse-hambe-model && return 0          # still loading
  systemd-run --user --quiet --collect --unit=muse-hambe-model --working-directory="$HOME" python3 "$coli" start --no-browser \
    && echo "starting Hambe's model" || echo "Hambe's model could not be started: the chat stays off"
}

# The experts behind Hambe run on Claude and agy, whose logins are on the laptop itself. Without Hambe's folder they use the local model.
experts() {
  mkdir -p -m 700 "$MUSE_RUNTIME_DIR/muse-experts"
  [ -f "${HAMBE_DIR:-$HOME/hambe}/delegate/runners.py" ] || { echo "Hambe is not installed: the experts use the local model"; return 0; }
  systemctl --user is-active -q muse-experts && return 0
  systemd-run --user --quiet --collect --unit=muse-experts --setenv=PATH="$HOME/.local/bin:/usr/local/bin:/usr/bin:/bin" --setenv=HAMBE_DIR="${HAMBE_DIR:-$HOME/hambe}" \
    python3 "$PWD/scripts/experts.py" "$MUSE_RUNTIME_DIR/muse-experts/experts.sock" || echo "Claude and agy could not be connected: the experts use the local model"
}

# Frees its memory. Also stops a model that was not started by the studio, so only on request.
hambe_stop() {
  if systemctl --user is-active -q muse-hambe-model; then systemctl --user stop muse-hambe-model
  else python3 "${HAMBE_COLIBRI_DIR:-$HOME/colibri}/c/coli" stop; fi
}

# Starts what the page needs, unless it runs, and waits until it answers.
page() {
  hambe_model
  experts
  [ -n "$(docker compose ps -q ui)" ] && [ -n "$(docker compose ps -q hambe)" ] && [ -n "$(docker compose ps -q camera)" ] && [ -n "$(docker compose ps -q remote)" ] \
    || docker compose up -d --no-build --no-deps ui hambe camera remote
  for _ in $(seq 60); do curl -sf -m 2 -o /dev/null http://127.0.0.1:8770/api/status/state && return 0; sleep .5; done
  echo "The studio page does not answer. ./muse_room.sh logs shows why." >&2; return 1
}

# Chrome without tabs and address bar. Its own folder keeps it apart from the browser: own window, own icon in the dock. Without Chrome: the browser.
window() {
  local b
  for b in google-chrome google-chrome-stable chromium chromium-browser; do
    command -v "$b" >/dev/null || continue
    setsid -f "$b" --app=http://127.0.0.1:8770/ --class=muse-room --ozone-platform=x11 --user-data-dir="${XDG_DATA_HOME:-$HOME/.local/share}/muse-room/window" \
      --no-first-run --no-default-browser-check --disable-sync --window-size=1500,900 >/dev/null 2>&1 </dev/null
    return 0
  done
  xdg-open http://127.0.0.1:8770
}

ui() { docker compose exec -T ui python3 /work/scripts/ui_client.py "$@"; }     # the control page does the work

case "${1:-}" in
  start)
    # Without this check Docker would create a folder where the socket should be.
    for _ in $(seq 30); do [ -S "$MUSE_RUNTIME_DIR/pipewire-0" ] && docker info >/dev/null 2>&1 && break; sleep 1; done
    [ -S "$MUSE_RUNTIME_DIR/pipewire-0" ] || { echo "PipeWire is not running" >&2; exit 1; }
    hambe_model
    experts
    docker compose up -d --no-build --remove-orphans ;;
  stop)   docker compose stop -t 300 ui; docker compose down --timeout 5; systemctl --user stop muse-experts 2>/dev/null || true ;;
  quit)   # by hand or from the widget. The dock's service must end too, or it would still count as started
    systemctl --user stop muse-room.service 2>/dev/null || true
    "$0" stop ;;
  hambe)  # on | off: only the language model
    case "${2:-}" in on) hambe_model ;; off) hambe_stop ;; *) echo "usage: $0 hambe on|off" >&2; exit 2 ;; esac ;;
  experts) # on (again) | off: Claude and agy for Hambe's experts
    systemctl --user stop muse-experts 2>/dev/null || true
    case "${2:-}" in on) experts ;; off) ;; *) echo "usage: $0 experts on|off" >&2; exit 2 ;; esac ;;
  iphone) # setup: the iPhone on a USB cable as the camera
    case "${2:-}" in
      setup)  # once: the network through the cable, and the settings file for the Blackmagic Camera app
           cable=172.20.10.14         # in the small network that an iPhone makes for its Personal Hotspot
           # This network is only for the picture: the laptop never uses the phone for the internet.
           nmcli -t -f NAME con show | grep -qx "Muse Room iPhone" || nmcli con add type ethernet con-name "Muse Room iPhone" ifname "*" match.driver ipheth connection.autoconnect-priority 50 \
             ipv4.method auto ipv4.addresses $cable/28 ipv4.never-default yes ipv4.ignore-auto-dns yes ipv4.ignore-auto-routes yes ipv6.method disabled >/dev/null
           docker compose up -d phone
           docker compose exec -T phone python3 /work/scripts/phone.py --settings "USB cable=$cable"
           echo "Connect the iPhone with its cable and switch on Personal Hotspot. Waiting..."
           for _ in $(seq 600); do ip -4 -o addr | grep -q " $cable/" && break; sleep 1; done
           ip -4 -o addr | grep -q " $cable/" || { echo "The phone's network did not appear." >&2; exit 1; }
           echo "Now open http://$cable:9711 in Safari on the iPhone. This works for 15 minutes."
           docker run --rm --name muse-room-hand -p $cable:9711:9711 --user "$MUSE_UID:$MUSE_GID" --read-only --cap-drop ALL --security-opt no-new-privileges -e PYTHONUNBUFFERED=1 -e PYTHONDONTWRITEBYTECODE=1 \
             -v "$PWD/scripts:/work/scripts:ro" -v "$PWD/config/phone:/work/config/phone:ro" muse-room-audio:local python3 /work/scripts/phone.py --hand ;;
      *)   echo "usage: $0 iphone setup" >&2; exit 2 ;;
    esac ;;
  status) docker compose ps ;;
  logs)   docker compose logs --tail 50 ;;
  levels) docker compose exec -T audio python3 /work/scripts/levels.py ;;
  ui)     # also without the dock: then only the page runs, for listening and remixing
    page
    xdg-open http://127.0.0.1:8770 ;;      # the legacy page is on http://127.0.0.1:8770/legacy
  app)    # the same page in a window of its own, with its own icon. Menu entry: app/install.sh
    page
    window ;;
  guitar) ui guitar "${2:-}" ;;                     # acoustic | marshall | both
  drums)  ui drums "${2:-}" ;;                      # on | off | up | down
  record) ui record "${2:-}" ;;                     # record [name] | record stop
  play)   if [ "${2:-}" = stop ]; then ui stop_play; else ui play "${2:-}"; fi ;;   # play [take] | play stop
  test)   # both at once: they use separate chains
    ui idle
    docker compose exec -T vocal python3 /work/scripts/test_vocal.py & v=$!
    docker compose exec -T guitar python3 /work/scripts/test_guitar.py & g=$!
    r=0; wait $v || r=1; wait $g || r=1; exit $r ;;
  build)  docker compose build ;;
  carla)  # Carla window on this desktop, running inside the audio image
    docker compose run --rm --no-deps \
      -e DISPLAY -e XAUTHORITY=/run/xauth -e QT_X11_NO_MITSHM=1 \
      -v /tmp/.X11-unix:/tmp/.X11-unix:ro -v "${XAUTHORITY:-$HOME/.Xauthority}:/run/xauth:ro" \
      --name muse-room-carla audio carla ;;
  *) echo "usage: $0 start|stop|quit|hambe|experts|iphone|status|logs|ui|app|levels|guitar|drums|record|play|test|carla|build" >&2; exit 2 ;;
esac
