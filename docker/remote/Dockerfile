# The Bluetooth remote, see scripts/remote.py. Talks to the laptop's own Bluetooth service over its socket.
FROM ubuntu:24.04
RUN apt-get update && apt-get install -y --no-install-recommends python3-dbus python3-gi tini && rm -rf /var/lib/apt/lists/*
WORKDIR /work
ENTRYPOINT ["tini","--"]
CMD ["python3","/work/scripts/remote.py"]
