"""Small PipeWire helpers shared by the studio scripts."""
import json
import subprocess

X8 = "Portacapture_X8"
# X8 jack -> index of its USB channel (0-based). USB 1-2 carry the X8's own stereo mix.
X8_CHANNEL = {"mixL": 0, "mixR": 1, "in1": 2, "in2": 3, "in3": 4, "in4": 5, "in5": 6, "in6": 7}


# Audio block size while the studio runs: about 5 ms instead of the desktop's usual 21, so the voice lags less in the
# headphones. It stays locked until the audio container stops, because Carla crashed when it changed while running.
BLOCK = 512


def lock_block_size(size):
    """0 gives control back to PipeWire. The setting is not saved: a PipeWire restart clears it."""
    subprocess.run(["pw-metadata", "-n", "settings", "0", "clock.force-quantum", str(size)],
                   check=True, timeout=5, stdout=subprocess.DEVNULL)

EP_STANDIN = "muse_EP-133"


def dump():
    out = subprocess.run(["pw-dump"], capture_output=True, text=True, timeout=8, check=True)
    return merge(out.stdout)


def merge(text):
    """pw-dump prints a second list when something changes while it runs: later entries replace earlier ones."""
    objs, pos, decoder = {}, 0, json.JSONDecoder()
    while text[pos:].strip():
        pos += len(text[pos:]) - len(text[pos:].lstrip())
        part, pos = decoder.raw_decode(text, pos)
        for o in part:
            if "type" in o and o.get("info", True) is not None:
                objs[o["id"]] = o
            else:               # removed while dumping
                objs.pop(o["id"], None)
    return list(objs.values())


def props(obj):
    return (obj.get("info") or {}).get("props") or {}


def node_id(objs, name):
    for o in objs:
        if o["type"].endswith(":Node") and props(o).get("node.name") == name:
            return o["id"]
    return None


def x8_node(objs, media_class="Audio/Source"):
    for o in objs:
        p = props(o)
        if p.get("media.class") == media_class and X8 in p.get("node.name", ""):
            return p["node.name"]
    return None


def ep133_node(objs):
    """The EP-133's stereo USB audio (firmware 2.5 or later), or None while it is not connected.

    The desktop's own node is preferred over the stand-in that audio_boot.py makes when the desktop has none.
    """
    names = [props(o)["node.name"] for o in objs
             if props(o).get("media.class") == "Audio/Source" and "EP-133" in props(o).get("node.name", "")]
    return min(names, key=lambda n: n == EP_STANDIN) if names else None


def ports(objs, name, direction):
    """Audio port ids of a node in order. direction is "in" or "out"."""
    nid = node_id(objs, name)
    found = []
    for o in objs:
        p = props(o)
        if (o["type"].endswith(":Port") and p.get("node.id") == nid and nid is not None
                and p.get("port.direction") == direction and "audio" in p.get("format.dsp", "")):
            found.append((int(p.get("port.id", 0)), o["id"]))
    return [i for _, i in sorted(found)]


def headphones_in(jack, active):
    """Whether sound goes to plugged-in headphones and not to the speakers.

    A combined headset jack reports plugged-in headphones as "unknown", because it cannot tell headphones from a
    headset. The speakers then report "no". Requiring that keeps us off the speakers where there is no detection.
    """
    phones, speaker = jack.get("analog-output-headphones"), jack.get("analog-output-speaker")
    return "analog-output-headphones" in active and (phones == "yes" or (phones == "unknown" and speaker == "no"))


def laptop_headphones(objs):
    """Node name of the laptop's analog output, only while headphones are really plugged into its jack."""
    for o in objs:
        if not o["type"].endswith(":Device") or props(o).get("device.bus") == "usb":
            continue
        params = o["info"].get("params") or {}
        jack = {r.get("name"): r.get("available") for r in params.get("EnumRoute", [])}
        active = {r.get("name") for r in params.get("Route", [])}
        if headphones_in(jack, active):
            for n in objs:
                p = props(n)
                if p.get("media.class") == "Audio/Sink" and p.get("device.id") == o["id"]:
                    return p["node.name"]
    return None


def links(objs):
    return {(o["info"]["output-port-id"], o["info"]["input-port-id"])
            for o in objs if o["type"].endswith(":Link") and o.get("info")}


def laptop_inputs(objs):
    """Input ports of every non-USB hardware output, which includes the laptop speakers."""
    return {i for o in objs if props(o).get("media.class") == "Audio/Sink"
            and props(o).get("node.name", "").startswith("alsa_output.pci")
            for i in ports(objs, props(o)["node.name"], "in")}


def testing(objs):
    """Whether test_vocal.py or test_guitar.py is running."""
    return any(props(o).get("node.name", "").startswith(("muse_test_", "muse_gtest_")) for o in objs)


def set_headphones(objs, have, bus, enabled):
    """Connect a bus to the laptop headphones, or disconnect it from every laptop output. Returns a status text."""
    # Test tones are loud: no headphones while a test is running.
    jack = laptop_headphones(objs) if enabled and not testing(objs) else None
    source = ports(objs, bus, "out")
    target = ports(objs, jack, "in") if jack else []
    keep = set(zip(source, target)) if len(target) >= 2 else set()
    for a, b in have:
        if a in source and (a, b) not in keep and b in laptop_inputs(objs):
            subprocess.run(["pw-link", "-d", str(a), str(b)], check=False, timeout=5)
    for a, b in keep - have:
        subprocess.run(["pw-link", str(a), str(b)], check=False, timeout=5)
    return "muted for a test" if testing(objs) else "in the laptop jack" if keep else "not in the laptop jack" if enabled else "off"


def read_wav(path, channels):
    """Samples of a 32-bit float WAV made by pw-record, shaped (frames, channels)."""
    import numpy as np
    with open(path, "rb") as f:
        raw = f.read()
    start = raw.index(b"data") + 8
    a = np.frombuffer(raw[start: start + (len(raw) - start) // (4 * channels) * 4 * channels], dtype="<f4")
    return a.reshape(-1, channels)
