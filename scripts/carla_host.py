"""Shared engine for the studio's chains: hosts LV2 plugins with Carla, keeps them connected, applies live settings."""
import json
import os
import signal
import subprocess
import sys
import time

import pw

LSP = "http://lsp-plug.in/plugins/lv2/"


def lin(db):
    return 10 ** (db / 20)


def eq_parameters(e):
    """Settings for an LSP x8 parametric EQ from {"on", "highpass", "bands"}."""
    if len(e["bands"]) > 7:
        raise ValueError("at most 7 EQ bands")
    # Filter mode 6 (APO) uses the textbook Q. Filter 0 is the 24 dB/oct Butterworth high-pass.
    eq = {"enabled": e["on"], "ft_0": 2, "fm_0": 2, "s_0": 1, "f_0": e["highpass"], "q_0": 0, "g_0": 1}
    kinds = {"bell": 1, "highshelf": 3, "lowshelf": 5}
    for i in range(1, 8):
        if i <= len(e["bands"]):
            b = e["bands"][i - 1]
            eq.update({f"ft_{i}": kinds[b["type"]], f"fm_{i}": 6, f"s_{i}": 0, f"f_{i}": b["freq"],
                       f"g_{i}": lin(b["gain"]), f"q_{i}": b["q"]})
        else:
            eq[f"ft_{i}"] = 0
    return eq


def port(objs, node, direction, i):
    """Port id, or None while it does not exist."""
    found = pw.ports(objs, node, direction) if node else []
    return found[i] if i < len(found) else None


def input_port(objs, jack):
    """jack is an X8 input (in1 to in6), epL / epR for the EP-133 over USB, or dji1 / dji2 for a wireless microphone."""
    if jack in ("epL", "epR"):
        return port(objs, pw.ep133_node(objs), "out", jack == "epR")
    if jack in ("dji1", "dji2"):
        return port(objs, pw.dji_node(objs), "out", jack == "dji2")
    if jack not in pw.X8_CHANNEL:
        raise ValueError(f"unknown input {jack!r}")
    return port(objs, pw.x8_node(objs), "out", pw.X8_CHANNEL[jack])


def load(config):
    with open(config) as f:
        return json.load(f)


def check(name, config, wanted_links, load=load):
    """Health check: 0 only when every required connection of the chain is in place."""
    objs = pw.dump()
    have = pw.links(objs)
    cfg = load(config)
    missing = [d for d, a, b in wanted_links(objs, cfg) if a is None or b is None or (a, b) not in have]
    print("missing: " + ", ".join(missing) if missing else f"{name} chain connected")
    return 1 if missing else 0


def run(name, bus, plugins, config, parameters, wanted_links, optional_links=lambda objs, cfg: [], load=load, also=()):
    """plugins: [(node name, LV2 URI)]. parameters(cfg) -> {node name: {symbol: value}}.
    wanted_links(objs, cfg) -> [(description, source port, target port)].
    load(config) reads the settings, again whenever this file or one in `also` changes."""
    sys.path.insert(0, "/usr/share/carla")
    import carla_backend as cb

    pw.lock_block_size(pw.BLOCK)
    time.sleep(0.5)
    # A null sink is the bus. It lives as long as this pw-cli process, so nothing is left behind on stop.
    sink = subprocess.Popen(["pw-cli"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True)
    sink.stdin.write("create-node adapter { factory.name=support.null-audio-sink node.name=" + bus +
                     f' node.description="muse {name} bus" media.class=Audio/Sink audio.position=[FL FR]'
                     " priority.session=0 priority.driver=0 }\n")
    sink.stdin.flush()

    host = cb.CarlaHostDLL("/usr/lib/carla/libcarla_standalone2.so", False)
    host.set_engine_option(cb.ENGINE_OPTION_PROCESS_MODE, cb.ENGINE_PROCESS_MODE_MULTIPLE_CLIENTS, "")
    host.set_engine_option(cb.ENGINE_OPTION_PATH_BINARIES, 0, "/usr/lib/carla")
    if not host.engine_init("JACK", "muse_" + name):
        sys.exit("Carla engine: " + host.get_last_error())
    symbols = {}
    for n, (node, uri) in enumerate(plugins):
        if not host.add_plugin(cb.BINARY_NATIVE, cb.PLUGIN_LV2, "", node, uri, 0, None, 0):
            sys.exit(f"{node}: {host.get_last_error()}")
        symbols[node] = {host.get_parameter_info(n, p)["symbol"]: p for p in range(host.get_parameter_count(n))}
        host.set_active(n, True)

    running = True

    def stop(*_):
        nonlocal running
        running = False

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    stamp, cfg, next_links, last = None, None, 0, None
    while running:
        host.engine_idle()
        now = time.monotonic()
        try:
            new_stamp = [os.stat(config).st_mtime_ns] + [os.stat(f).st_mtime_ns if os.path.exists(f) else 0 for f in also]
        except OSError:
            new_stamp = stamp
        if new_stamp != stamp:
            stamp = new_stamp
            try:
                new = load(config)
                if new["headphones"] not in ("laptop", "off"):
                    raise ValueError('headphones must be "laptop" or "off"')
                values = {node: {symbols[node][s]: float(v) for s, v in p.items()}
                          for node, p in parameters(new).items()}
                objs = pw.dump()
                every = lambda c: {(a, b) for _, a, b in wanted_links(objs, c) + optional_links(objs, c)}
                rows, old = every(new), every(cfg) if cfg else set()
                for n, (node, _) in enumerate(plugins):
                    for p, v in values[node].items():
                        host.set_parameter_value(n, p, v)
                for a, b in (old - rows) & pw.links(objs):      # an input was changed
                    subprocess.run(["pw-link", "-d", str(a), str(b)], check=False, timeout=5)
                cfg, next_links = new, 0
                print("settings applied")
            except Exception as e:
                print(f"settings NOT applied, keeping the previous ones: {type(e).__name__}: {e}")
        if cfg and now >= next_links:
            next_links = now + 1
            try:
                objs = pw.dump()
                have = pw.links(objs)
                rows = wanted_links(objs, cfg)
                own = {i for node, _ in plugins for i in pw.ports(objs, node, "out")}
                testing = pw.testing(objs)
                for _, a, b in rows + optional_links(objs, cfg):
                    if a is None or b is None:
                        continue
                    # During a test, keep out the microphones and the other chain: only test signals may come in.
                    keep = a in own or not testing
                    if keep and (a, b) not in have:
                        subprocess.run(["pw-link", str(a), str(b)], check=False, timeout=5)
                    elif not keep and (a, b) in have:
                        subprocess.run(["pw-link", "-d", str(a), str(b)], check=False, timeout=5)
                absent = [d for d, a, b in rows if a is None or b is None]
                state = "waiting for: " + ", ".join(absent) if absent else f"{name} chain connected"
                state += "; headphones " + pw.set_headphones(objs, have, bus, cfg["headphones"] == "laptop")
            except Exception as e:
                state = f"problem: {e}"
            if state != last:
                print(state)
                last = state
        time.sleep(0.05)
    host.engine_close()
    sink.terminate()
