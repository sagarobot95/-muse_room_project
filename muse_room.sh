#!/usr/bin/env bash
# muse_room control: start | stop | status | logs | carla | build
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
export MUSE_UID=$(id -u) MUSE_GID=$(id -g) MUSE_RUNTIME_DIR=${XDG_RUNTIME_DIR:-/run/user/$(id -u)}

case "${1:-}" in
  start)
    # Without this check Docker would create a folder where the socket should be.
    for _ in $(seq 30); do [ -S "$MUSE_RUNTIME_DIR/pipewire-0" ] && docker info >/dev/null 2>&1 && break; sleep 1; done
    [ -S "$MUSE_RUNTIME_DIR/pipewire-0" ] || { echo "PipeWire is not running" >&2; exit 1; }
    docker compose up -d --no-build --remove-orphans ;;
  stop)   docker compose down --timeout 5 ;;
  status) docker compose ps ;;
  logs)   docker compose logs --tail 50 ;;
  build)  docker compose build ;;
  carla)  # Carla window on this desktop, running inside the audio image
    docker compose run --rm --no-deps \
      -e DISPLAY -e XAUTHORITY=/run/xauth -e QT_X11_NO_MITSHM=1 \
      -v /tmp/.X11-unix:/tmp/.X11-unix:ro -v "${XAUTHORITY:-$HOME/.Xauthority}:/run/xauth:ro" \
      --name muse-room-carla audio carla ;;
  *) echo "usage: $0 start|stop|status|logs|carla|build" >&2; exit 2 ;;
esac
