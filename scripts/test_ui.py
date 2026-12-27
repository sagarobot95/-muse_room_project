"""Checks the addresses of the new page with a pretend studio: nothing real is recorded, switched or changed.

docker compose exec -T ui python3 /work/scripts/test_ui.py
"""
import http.client
import json
import os
import shutil
import tempfile
import threading
import time
from http.server import ThreadingHTTPServer
from types import SimpleNamespace

import numpy as np

import light
import look
import sys
import ui_server as app
import vocal_chain

results = []


def check(name, ok):
    print("ok   " if ok else "WRONG", name)
    results.append(bool(ok))


with tempfile.TemporaryDirectory() as folder:
    app.TAKES, app.CONFIG, look.FILE, app.mics.PATH = folder + "/takes", folder + "/guitar.json", folder + "/look.json", folder + "/mics.json"
    shutil.copy("/work/config/guitar.json", app.CONFIG)
    before = open(app.CONFIG).read()
    app.VOICES = folder + "/vocal.json"
    shutil.copy("/work/config/vocal.json", app.VOICES)
    app.set_monitoring(True)
    before = open(app.CONFIG).read()
    name = "2026-01-02_030405_song"
    os.makedirs(f"{app.TAKES}/{name}")
    for file, text in (("status", "saved"), ("summary.txt", "length 0:02.0"), ("timeline.json", '{"started_unix": 1000}'), ("markers.json", '[{"unix": 1001.5, "seconds": 9}]')):
        open(f"{app.TAKES}/{name}/{file}", "w").write(text)
    with open(f"{app.TAKES}/{name}/mix.wav", "wb") as f:
        f.write(bytes(44 + 96000 * 6))
    app.takes, app.chat, app.lamp = app.Takes(), app.Chat(), light.Light("")
    app.meters = SimpleNamespace(state=lambda: {"voice": -20.0}, mono=False, info={"x8": False, "headphones": False})
    server = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    app.HOSTS = {"127.0.0.1:8770"}

    def ask(path, body=None, host="127.0.0.1:8770", kind="application/json", raw=False, **more):
        c = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=10)
        c.putrequest("GET" if body is None else "POST", path, skip_host=True)
        data = b"" if body is None else json.dumps(body).encode()
        for k, v in {"Host": host, "Content-Type": kind, "Content-Length": str(len(data)), **more}.items():
            c.putheader(k, v)
        c.endheaders(data)
        r = c.getresponse()
        text = r.read()
        return (r.status, text, r.headers) if raw else (r.status, json.loads(text))

    s = ask("/api/sound/state")[1]
    check("each part only answers for itself", ask("/api/sound/state")[0] == 200 and not {"light", "chat", "look"} & set(s) and set(ask("/api/camera/state")[1]) == {"look", "luts", "connected", "source", "lines"} and set(ask("/api/chat/state")[1]) >= {"status", "messages"})
    check("without a hub the light says so", ask("/api/light/state") == (200, {"configured": False, "key": None, "bg": []}))
    check("the quick state holds no list of takes", set(ask("/api/sound/meters")[1]) == {"take", "player", "levels", "making"})
    check("the older addresses still work", set(ask("/api/state")[1]) >= {"take", "takes", "player", "levels", "mix", "light", "background", "look", "chat"})
    check("the plain address leads to the new page, with its options", [ask(p, raw=True)[2]["Location"] for p in ("/", "/?mock=1")] == ["/v2/", "/v2/?mock=1"])
    code, text, head = ask("/legacy", raw=True)
    check("the legacy page", code == 200 and b"Trim and cut" in text and b"MUSE ROOM" not in text)
    check("marks count from the first sample", s["takes"][0]["markers"] == [1.5])
    code, r = ask("/api/sound/marker", {})
    check("no mark without a recording, with a reason", code == 409 and r["code"] == "refused" and "recorded" in r["error"])
    app.takes.running, app.takes.folder, app.takes.begun = lambda: True, f"{app.TAKES}/{name}", time.monotonic() - 5
    open(f"{app.TAKES}/{name}/status", "w").write("recording\n")
    ask("/api/sound/marker", {})
    m = json.load(open(f"{app.TAKES}/{name}/markers.json"))
    check("a mark in a running take", len(m) == 2 and 4.9 < m[1]["seconds"] < 6)
    del app.takes.running
    open(f"{app.TAKES}/{name}/status", "w").write("saved")

    on = lambda: {k: app.mix()[k] for k in ("marshall", "acoustic", "drums")}
    first = on()
    check("solo leaves one source", ask("/api/sound/channel", {"id": "drums", "solo": True})[1]["solo"] == "drums" and on() == {"marshall": False, "acoustic": False, "drums": True})
    ask("/api/sound/channel", {"id": "acoustic", "solo": True})
    check("solo of another source moves over", on() == {"marshall": False, "acoustic": True, "drums": False})
    check("solo off brings back what was on", ask("/api/sound/channel", {"id": "acoustic", "solo": False})[1]["solo"] is None and on() == first)
    ask("/api/sound/channel", {"id": "drums", "solo": True})
    app.act("guitar", {"value": "both"})
    a = ask("/api/sound/state")[1]
    check("a switch by hand ends the solo, and the voice comes back", a["solo"] is None and not ask("/api/sound/state")[1]["mics"]["muted"]["voice"])
    ask("/api/sound/channel", {"id": "marshall", "muted": True})
    check("mute", not on()["marshall"])
    ask("/api/sound/channel", {"id": "drums", "db": 99})
    check("levels stay within their limits", app.mix()["drums_level"] == 0)
    ask("/api/sound/channel", {"id": "marshall", "muted": False})
    hushed = lambda: ask("/api/sound/state")[1]["mics"]["muted"]
    sung = open("/work/config/vocal.json").read()
    ask("/api/sound/channel", {"id": "voice", "solo": True})
    check("voice alone", not any(on().values()) and not hushed()["voice"])
    ask("/api/sound/channel", {"id": "marshall", "solo": True})
    check("an instrument alone: the voice is out as well", on()["marshall"] and hushed()["voice"] and ask("/api/sound/state")[1]["solo"] == "marshall")
    ask("/api/sound/channel", {"id": "marshall", "solo": False})
    check("and comes back", on()["marshall"] and not hushed()["voice"])
    ask("/api/sound/channel", {"id": "voice", "muted": True})
    check("a voice can be muted, and a new microphone is never muted", hushed() == {"voice": True, "voice2": False} and app.mics.choose(app.mics.read(), {"voice": "dji1"})["muted"]["voice"] is False)
    ask("/api/sound/channel", {"id": "voice", "muted": False})
    kept, band = open(app.VOICES).read(), open(app.CONFIG).read()
    r = ask("/api/sound/monitor", {"on": False})
    check("monitor muted: only the headphones of both programs change", r[1]["monitor"] is False and open(app.VOICES).read() == kept.replace('"headphones": "laptop"', '"headphones": "off"') and open(app.CONFIG).read() == band.replace('"headphones": "laptop"', '"headphones": "off"') and kept != open(app.VOICES).read())
    check("the widget says so, nonsense is refused", ask("/api/status/state")[1]["text"] == "MONITOR MUTED" and ask("/api/sound/monitor", {"on": 1})[0] == 409)
    check("monitor on again: both files are as before", ask("/api/sound/monitor", {"on": True})[1]["monitor"] is True and open(app.VOICES).read() == kept and open(app.CONFIG).read() == band)
    r = ask("/api/sound/talk", {"on": True})[1]
    check("talk mode: both voices without reverb, nothing else changes", r["talk"] is True and all(
        app.mics.read()["talk"] and vocal_chain.load(voice=v)["reverb"] == {**json.loads(sung)["reverb"], "on": False} for v in ("voice", "voice2")))
    check("a new microphone keeps talk mode, nonsense is refused", app.mics.choose(app.mics.read(), {"voice": "dji1"})["talk"] and ask("/api/sound/talk", {"on": "yes"})[0] == 409)
    check("talk mode off: the user's reverb is back", ask("/api/sound/talk", {"on": False})[1]["talk"] is False and vocal_chain.load()["reverb"] == json.loads(sung)["reverb"])
    real, calls = app.takes.share, []
    def slow(*what):
        calls.append(what)
        time.sleep(1)
        if what[2] == "mov":
            raise app.Refused("The video could not be made.")
        return f"{app.TAKES}/{name}/mix.wav", "song.mp4"
    app.takes.share = slow
    a = [app.takes.prepare(name, "mix", "mp4", wait=.2) for _ in range(2)]
    check("a file that takes long: ask again, and it is made only once", a == [None, None] and app.takes.prepare(name, "mix", "mp4", wait=3)[1] == "song.mp4" and len(calls) == 1)
    app.takes.prepare(name, "mix", "mov", wait=.1)
    check("a second file has to wait, and trouble is told", ask(f"/api/sound/prepare/{name}/mix/mp4")[1]["error"].startswith("Another file") and ask(f"/api/sound/prepare/{name}/mix/mov")[1]["error"] == "The video could not be made.")
    app.takes.share = real
    check("the voice sound is never touched", all(ask("/api/sound/channel", {"id": "voice", **w})[0] == 409 for w in ({"db": 3}, {"armed": True})) and open("/work/config/vocal.json").read() == sung)
    check("unknown and missing sources", all(ask("/api/sound/channel", {"id": p, "muted": True})[0] == 409 for p in ("x", "voice2")))
    check("the rest of the settings file is unchanged", len(open(app.CONFIG).read().split("\n")) == len(before.split("\n")) and json.load(open(app.CONFIG))["marshall"]["eq"] == json.loads(before)["marshall"]["eq"])

    use = lambda **b: ask("/api/sound/mics", b)
    m = ask("/api/sound/state")[1]["mics"]
    check("the SM7dB is the voice until something else is chosen", (m["voice"], m["voice2"], m["dji"], m["matched"]) == ("sm7db", "off", 0, ""))
    check("a DJI microphone as the voice, the SM7dB as the second", (use(voice="dji1"), use(voice2="sm7db"))[1][1]["mics"]["voice2"] == "sm7db")
    check("one microphone cannot be both", use(voice2="off")[0] == 200 and use(voice2="dji1")[0] == 409 and use(voice="x")[0] == 409)
    check("level of the second voice", ask("/api/sound/channel", {"id": "voice2", "db": -5})[1]["mics"]["voice2_level"] == -5)
    app.meters.info.update(vocal_chain=True, band_chain=True)
    no = lambda: ask("/api/sound/record", {"name": "x"})[1].get("error", "")
    check("no take without the chosen microphone", "DJI 1 is not connected" in no())
    app.meters.info.update(dji=2)
    use(voice2="dji2")
    app.meters.mono = True
    check("no take of two voices from a mono receiver", "set the receiver to S" in no())
    app.meters.mono = False
    check("no take without the second chain", "second voice" in no())
    use(voice="sm7db", voice2="off")
    check("the SM7dB needs the X8, as before", no() == "The X8 is not connected.")
    app.meters.info.update(dji=0)
    check("matching needs the receiver", ask("/api/sound/mics/match", {})[0] == 409)

    frame = lambda **b: ask("/api/camera/framing", {"take": name, **b})[0]
    file = lambda: json.load(open(f"{app.TAKES}/{name}/framing.json"))
    check("upright framing in the middle", frame(aspect="9:16", cropX=50) == 200 and file()["crop"] == {"x": 656, "y": 0, "w": 608, "h": 1080})
    check("framing stays inside the picture", frame(aspect="9:16", cropX=1) == 200 and file()["crop"]["x"] == 0 and frame(aspect="9:16", cropX=100) == 200 and file()["crop"]["x"] == 1312)
    check("nonsense framing is refused", frame(aspect="4:3") == 409 and frame(aspect="9:16", cropX=float("nan")) == 409 and frame(aspect="9:16", cropX="x") == 400 and frame(take="../x", aspect="9:16") == 409)
    check("a picture change", ask("/api/camera/look", {"contrast": 12})[1]["look"]["contrast"] == 12)
    check("sharing says that it does not exist yet", ask("/api/camera/share", {})[0] == 409)
    check("a take without a picture gives no video and has no delay", ask(f"/api/sound/prepare/{name}/mix/mp4")[0] == 404 and ask("/api/camera/delay", {"take": name, "ms": 50})[0] == 409 and ask("/api/camera/delay", {"take": "../x", "ms": 50})[0] == 409)

    work = tempfile.mkdtemp(dir=folder)
    x = np.zeros((96000, 2), "<f4")
    x[48000:] = .5
    x.tofile(work + "/voice.raw")
    app.takes.remix = {"work": work, "info": {"frames": 96000}, "failed": False}
    w = ask("/api/sound/stem/voice")[1]
    check("picture of one instrument", len(w) == 600 and w[10] == 0 and w[590] == .5)
    check("no such instrument", ask("/api/sound/stem/drums")[0] == 404 and ask("/api/sound/stem/../voice")[0] == 404)
    app.takes.remix = None

    code, text, head = ask("/v2/", raw=True)
    check("the new page", code == 200 and b"MUSE ROOM" in text and head["X-Frame-Options"] == "DENY" and "default-src 'self'" in head["Content-Security-Policy"])
    code, text, head = ask("/v2/app.js?x=1", raw=True)
    check("its files, with the right kind", code == 200 and head["Content-Type"].startswith("text/javascript") and ask("/v2", raw=True)[2]["Location"] == "/v2/")
    check("nothing else can be reached", all(ask("/v2/" + p, raw=True)[0] == 404 for p in ("../scripts/ui_server.py", "..%2fscripts/ui.html", "%2e%2e/config/guitar.json", "/etc/passwd", "BACKEND_INTEGRATION.md", "assets", "assets/../../config/guitar.json", "../ui_v2/app.js")))
    check("other hosts, websites and forms are refused", ask("/v2/", host="evil.example", raw=True)[0] == 403 and ask("/api/light/state", Origin="http://evil.example")[0] == 403 and ask("/api/sound/stop", {}, kind="text/plain")[0] == 403)
    check("unknown addresses", ask("/api/sound/nothing")[0] == 404 and ask("/api/sound/nothing", {})[0] == 404 and ask("/api/light/fan", {"on": True})[0] == 404)
    from routes import status_api
    status_api.PAGE = folder + "/page.json"
    check("light first, then dark for the page and the widget", ask("/api/status/theme") == (200, {"dark": False}) and ask("/api/status/theme", {"dark": True}) == (200, {"dark": True})
          and ask("/api/status/state")[1]["dark"] is True and ask("/api/status/theme", {"dark": "yes"})[0] == 400 and ask("/api/status/theme")[1]["dark"] is True)
    s = ask("/api/status/state")[1]
    now = {t["id"]: (t["text"], t["lamp"]) for t in s["tiles"]}
    check("the widget: eight tiles, nothing is connected", list(now) == ["voice", "electric", "acoustic", "beats", "mixer", "camera", "remote", "light"] and now["mixer"] == ("NOT CONNECTED", "off")
          and now["electric"] == ("NO X8", "off") and now["light"] == ("NO HUB", "off") and now["remote"] == ("NOT RUNNING", "off") and s["look"] == "page" and "1 TAKE //" in s["foot"])
    ready = SimpleNamespace(state=app.meters.state, mono=False, info={"x8": True, "ep133": True, "dji": 0})
    old, app.meters = app.meters, ready
    s = ask("/api/status/state")[1]
    now = {t["id"]: (t["text"], t["lamp"]) for t in s["tiles"]}
    check("the widget: the studio is ready", s["look"] == "on" and now["mixer"] == ("READY", "on") and all(now[p][1] != "off" for p in ("electric", "acoustic", "beats")))
    ask("/api/sound/mics", {"voice": "dji2"})
    now = {t["id"]: (t["text"], t["lamp"], t["art"]) for t in ask("/api/status/state")[1]["tiles"]}
    ready.info["dji"] = 2
    check("the widget: a wireless microphone that is missing, then there", now["voice"] == ("NO DJI 2", "off", "wireless") and ask("/api/status/state")[1]["tiles"][0]["text"] == "DJI 2")
    app.meters = old
    copy = f"{name}-mix1"
    shutil.copytree(f"{app.TAKES}/{name}", f"{app.TAKES}/{copy}")
    os.makedirs(folder + "/elsewhere")
    os.symlink(folder + "/elsewhere", f"{app.TAKES}/2026-01-02_030406_link")
    gone = lambda n: ask("/api/sound/delete", {"name": n})
    check("only takes can be deleted", all(gone(n)[0] == 409 for n in ("", "..", "../takes", ".", name + "/../" + copy, "2026-01-02_030406_link", "2026-01-02_030405_other")) and os.path.isdir(folder + "/elsewhere"))
    app.takes.share_lock.acquire()
    app.takes.sharing = name
    r = gone(name)
    check("not while a file of it is made", r[0] == 409 and "being made" in r[1]["error"] and os.path.exists(f"{app.TAKES}/{name}/mix.wav"))
    app.takes.sharing = "another"
    app.takes.player = {"name": name, "process": None, "at": 0.0, "length": 2.0, "since": 0}
    r = gone(name)
    check("a deleted take is gone from the disk, the list and the player, its mix stays", r[0] == 200 and not os.path.exists(f"{app.TAKES}/{name}") and [t["name"] for t in r[1]["takes"] if "link" not in t["name"]] == [copy]
          and r[1]["player"] is None and os.path.exists(f"{app.TAKES}/{copy}/mix.wav"))
    app.takes.share_lock.release()
    check("deleting leaves the export free for others", gone(copy)[0] == 200 and app.takes.share_lock.acquire(blocking=False) and not app.takes.share_lock.release())
print(f"{sum(results)} of {len(results)} right")
sys.exit(sum(results) < len(results))
