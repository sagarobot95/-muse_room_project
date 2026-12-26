"""Runs in the audio container. Keeps the Tascam X8 on its 8-channel "pro-audio" profile, connects the EP-133, and keeps a DJI receiver at full level.

--check exits 0 only when PipeWire is reachable and the X8 shows an 8-channel source, or the voice is a DJI microphone and its receiver is there.
"""
import glob
import signal
import subprocess
import sys
import time

import mics
from pw import EP_STANDIN, X8, dji_node, dump, ep133_node, lock_block_size, node_id, ports, props


def x8_card(objs):
    for o in objs:
        if o["type"].endswith(":Device") and X8 in props(o).get("device.name", ""):
            return o
    return None


def x8_source_channels(objs):
    for o in objs:
        p = props(o)
        if p.get("media.class") == "Audio/Source" and X8 in p.get("node.name", ""):
            return int(p.get("audio.channels") or 0)
    return 0


def dji(objs):
    """The desktop's own volume of the receiver would change the matched level, so it stays at 100 %."""
    name = dji_node(objs)
    if not name:
        return "not connected"
    node = next(o for o in objs if o["id"] == node_id(objs, name))
    now = [p for p in ((node["info"].get("params") or {}).get("Props") or []) if "channelVolumes" in p]
    if now and (now[0].get("mute") or any(abs(v - 1) > 1e-3 for v in now[0]["channelVolumes"])):
        subprocess.run(["wpctl", "set-volume", str(node["id"]), "1.0"], check=True, timeout=8)
        subprocess.run(["wpctl", "set-mute", str(node["id"]), "0"], check=True, timeout=8)
    return "ready" if len(ports(objs, name, "out")) == 2 else "has one channel only: set the receiver to stereo"


def use_all_channels(card):
    """Switch to pro-audio if needed. Returns True when a switch was requested."""
    params = card["info"].get("params", {})
    current = (params.get("Profile") or [{}])[0].get("name")
    if current == "pro-audio":
        return False
    for prof in params.get("EnumProfile", []):
        if prof.get("name") == "pro-audio":
            subprocess.run(["wpctl", "set-profile", str(card["id"]), str(prof["index"])], check=True, timeout=8)
            return True
    raise RuntimeError("X8 has no pro-audio profile")


class Ep133:
    """The desktop's session manager does not always offer the EP-133 (seen after its firmware update). If so, this asks
    PipeWire for a stand-in source. It lives as long as the pw-cli process, and goes when the desktop's own appears."""
    process = None

    def connected(self):
        for path in glob.glob("/sys/class/sound/card*/id"):
            try:
                if open(path).read().strip() == "EP133":
                    return bool(glob.glob(path[:-2] + "pcmC*D0c"))      # older firmware has MIDI only
            except OSError:
                pass
        return False

    def update(self, objs):
        native = ep133_node(objs) not in (None, EP_STANDIN)
        want = self.connected() and not native
        if self.process and (not want or self.process.poll() is not None):
            self.close()
        elif want and not self.process:
            self.process = subprocess.Popen(["pw-cli"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, text=True)
            self.process.stdin.write(
                "create-node adapter { factory.name=api.alsa.pcm.source node.name=" + EP_STANDIN + ' node.description="EP-133"'
                ' media.class=Audio/Source api.alsa.path="hw:EP133" audio.format=S16LE audio.rate=48000 audio.channels=2'
                " audio.position=[FL FR] priority.session=0 priority.driver=0 }\n")
            self.process.stdin.flush()
        return "ready" if native else "ready (stand-in)" if self.process else "not connected"

    def close(self):
        if self.process:
            self.process.terminate()
            self.process.wait()
            self.process = None


def main():
    if "--check" in sys.argv:
        try:
            objs = dump()
            sys.exit(0 if x8_source_channels(objs) == 8 or mics.wireless(mics.read()["voice"]) and dji_node(objs) else 1)
        except Exception as e:
            print(e)
            sys.exit(1)

    ep = Ep133()

    def stop(*_):
        ep.close()
        lock_block_size(0)      # this container stops last, after the plugin chains
        sys.exit(0)

    signal.signal(signal.SIGTERM, stop)
    last = None
    while True:
        try:
            objs = dump()
            card = x8_card(objs)
            if card is None:
                state = "waiting for the X8 (is it on and connected to the dock?)"
            elif use_all_channels(card):
                state = "switching the X8 to 8 channels"
            else:
                state = f"X8 ready: {x8_source_channels(objs)} input channels"
            state += "; EP-133 " + ep.update(objs) + "; DJI microphones " + dji(objs)
        except Exception as e:
            state = f"problem: {e}"
        if state != last:
            print(state)
            last = state
        time.sleep(3)


main()
