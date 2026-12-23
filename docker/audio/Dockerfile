# Same Ubuntu release as the host so the PipeWire client matches the host's PipeWire 1.0.5.
FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      carla lsp-plugins-lv2 x42-plugins zam-plugins dragonfly-reverb-lv2 iem-plugin-suite-vst \
      pipewire-jack pipewire-bin wireplumber pipewire-alsa alsa-utils \
      ffmpeg python3-numpy libgl1 libgl1-mesa-dri fonts-dejavu-core tini \
 && rm -rf /var/lib/apt/lists/*
# JACK programs (Carla) use PipeWire's JACK library inside this image only.
RUN echo /usr/lib/x86_64-linux-gnu/pipewire-0.3/jack > /etc/ld.so.conf.d/00-pipewire-jack.conf && ldconfig
# Writable home for whichever uid Compose runs as.
RUN mkdir -p /home/muse && chmod 1777 /home/muse
ENV HOME=/home/muse
WORKDIR /work
ENTRYPOINT ["tini","--"]
CMD ["python3","/work/scripts/audio_boot.py"]
