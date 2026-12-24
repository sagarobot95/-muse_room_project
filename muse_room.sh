#!/usr/bin/env bash
# muse_room control: start | stop | status | logs | ui | levels | guitar | drums | record | play | test | carla | build
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
export MUSE_UID=$(id -u) MUSE_GID=$(id -g) MUSE_RUNTIME_DIR=${XDG_RUNTIME_DIR:-/run/user/$(id -u)}

ui() { docker compose exec -T ui python3 /work/scripts/ui_client.py "$@"; }     # the control page does the work

case "${1:-}" in
  start)
    # Without this check Docker would create a folder where the socket should be.
    for _ in $(seq 30); do [ -S "$MUSE_RUNTIME_DIR/pipewire-0" ] && docker info >/dev/null 2>&1 && break; sleep 1; done
    [ -S "$MUSE_RUNTIME_DIR/pipewire-0" ] || { echo "PipeWire is not running" >&2; exit 1; }
    docker compose up -d --no-build --remove-orphans ;;
  stop)   docker compose stop -t 300 ui; docker compose down --timeout 5 ;;
  status) docker compose ps ;;
  logs)   docker compose logs --tail 50 ;;
  levels) docker compose exec -T audio python3 /work/scripts/levels.py ;;
  ui)     # also without the dock: then only the page runs, for listening and remixing
    [ -n "$(docker compose ps -q ui)" ] || { docker compose up -d --no-build --no-deps ui; sleep 3; }
    xdg-open http://127.0.0.1:8770 ;;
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
  *) echo "usage: $0 start|stop|status|logs|ui|levels|guitar|drums|record|play|test|carla|build" >&2; exit 2 ;;
esac
