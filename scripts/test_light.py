"""Checks light.py, and undo of the light and the picture, against a pretend hub and a pretend file, so nothing real is touched.

docker compose exec -T ui python3 /work/scripts/test_light.py
"""
import copy
import json
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import light
import look
import ui_server

lamps = {5: {"connected": True, "power": True, "brightness": 29, "cct_kelvin": 25600}, 6: {"connected": True, "power": True, "brightness": 100, "cct_kelvin": 4505},
         9: {"connected": True, "power": True, "brightness": 80, "cct_kelvin": 4000}}           # 9 is not in the group: nobody may touch it
paths = []
real = {"connected": True, "power": False, "brightness": 0, "last_nonzero_brightness": 50, "cct_kelvin": 3300}
asked, slow = [], [0]


class Hub(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def answer(self):
        paths.append(self.path)
        hall = {f"bulb_{n}": m for n, m in lamps.items() if n != 9}
        group = {"id": "hall_passage", "name": "Hall Passage", "power": any(m["power"] for m in hall.values()), "brightness": 53, "cct_kelvin": 18600, "connected_count": 2, "member_states": hall}
        data = json.dumps(real if self.path.startswith("/g60") else group).encode()
        time.sleep(slow[0])
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    do_GET = answer

    def do_POST(self):          # the rules of the real hub, see g60_ble.py there
        p = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        asked.append(p)
        if not self.path.startswith("/g60"):
            kind, who = self.path.split("/")[1:3]
            for n, m in lamps.items():
                if (n != 9 and who == "hall_passage") if kind == "groups" else int(who) == n:
                    m.update(p)
            return self.answer()
        if p.get("power") is False:
            real.update(power=False, brightness=0)
        else:
            if "cct_kelvin" in p:
                real["cct_kelvin"] = p["cct_kelvin"]
            if p.get("brightness") or p.get("power"):
                b = p.get("brightness") or real["last_nonzero_brightness"]
                real.update(power=True, brightness=b, last_nonzero_brightness=b)
        self.answer()


def check(name, ok):
    print("ok   " if ok else "WRONG", name)
    results.append(ok)


def refused(f, *a):
    try:
        f(*a)
    except (light.LightError, ui_server.Refused):
        return True
    return False


results = []
server = ThreadingHTTPServer(("127.0.0.1", 0), Hub)
threading.Thread(target=server.serve_forever, daemon=True).start()
hub = f"http://127.0.0.1:{server.server_port}"
z = light.Light(hub)
check("not reachable before the first answer", z.state()["connected"] is False)
threading.Thread(target=z.watch, daemon=True).start()
time.sleep(0.4)
check("follows the hub, and shows the remembered brightness while off", z.state() == {"connected": True, "on": False, "brightness": 50, "kelvin": 3300})
z.set({"brightness": 30})
check("brightness switches on and says so", asked[-1] == {"brightness": 30, "power": True} and z.state()["on"])
z.set({"kelvin": 5634})
check("colour in steps of 100 K, brightness untouched", asked[-1] == {"cct_kelvin": 5600} and z.state()["brightness"] == 30)
z.set({"kelvin": 99999, "brightness": 500})
check("limits", asked[-1] == {"cct_kelvin": 6500, "brightness": 100, "power": True})
z.set({"on": False, "kelvin": 3000})
check("off together with a colour sends both, colour first", asked[-2:] == [{"cct_kelvin": 3000}, {"power": False}])
z.set({"brightness": 40})
z.set({"brightness": 0})
check("brightness 0 is off, On brings 40 back", asked[-1] == {"power": False} and z.state()["brightness"] == 40)
check("nonsense is refused", all(refused(z.set, w) for w in ({}, {"brightness": "x"}, {"kelvin": float("nan")}, {"on": "yes"}, {"brightness": float("inf"), "on": 3})))
real["connected"] = False
check("a light out of reach is an error when waiting", refused(z.set, {"on": True}, True))
real["connected"] = True
check("no hub: no light, and changes are refused", light.Light("").state() is None and refused(light.Light("").set, {"on": True}))
check("a hub that is gone is an error", refused(light.Light("http://127.0.0.1:9").set, {"on": True}))

slow[0] = 0.5                   # an old answer must not overwrite a newer change
y = light.Light(hub)
real.update(power=True, brightness=20)
threading.Thread(target=y.watch, daemon=True).start()
time.sleep(0.1)
slow[0] = 0
y.set({"brightness": 77})
time.sleep(0.7)
check("a late answer does not undo a newer change", y.state()["brightness"] == 77)

# Hambe changes the light, the user presses Undo
ui_server.lamp, ui_server.takes, ui_server.chat = z, ui_server.Takes(), ui_server.Chat()
z.set({"brightness": 40, "kelvin": 3300})
was = {k: v for k, v in z.state().items() if k != "connected"}
z.set({"brightness": 60, "kelvin": 5600})
ui_server.chat.say({"text": "x", "light": was})
m = ui_server.chat.messages[-1]
check("the page lists what changed", m["did"] == ["Key light 40% → 60%", "Key light 3300 K → 5600 K"] and m["undo"])
ui_server.chat.undo(m["id"])
check("Undo works without an open remix", (real["brightness"], real["cct_kelvin"]) == (40, 3300) and refused(ui_server.chat.undo, m["id"]))
ui_server.chat.say({"text": "I changed the light", "light": was})
check("no change, no Undo", ui_server.chat.messages[-1]["did"] == [] and not ui_server.chat.messages[-1]["undo"])

# the same for the picture
with tempfile.TemporaryDirectory() as folder:
    look.FILE = folder + "/look.json"
    ui_server.act("look", {"contrast": 10})
    was = look.read()
    ui_server.act("look", {"contrast": 30, "fade": 20})
    ui_server.chat.say({"text": "x", "look": was})
    m = ui_server.chat.messages[-1]
    check("the page lists what changed in the picture", m["did"] == ["Contrast +10 → +30", "Fade 0 → 20"] and m["undo"] and m["light"] is None)
    ui_server.act("look", {"warmth": 5})
    ui_server.chat.undo(m["id"])
    check("Undo puts the picture back", look.read() == was and "picture" in ui_server.chat.messages[-1]["text"])
    ui_server.chat.say({"text": "I changed it", "look": was})
    check("no change of the picture, no Undo", not ui_server.chat.messages[-1]["undo"])
    check("nonsense for the picture is refused", all(refused(ui_server.act, "look", w) for w in ({}, {"contrast": "x"}, {"lut": "../x"}, {"contrast": True})))

# the background lights
back = light.background(hub, "hall_passage, ../g60 hall_passage")
check("names become groups, once each, and cannot leave their path", list(back) == ["hall_passage", "g60"] and back["g60"].path == "/groups/g60")
h = back["hall_passage"]
threading.Thread(target=h.watch, daemon=True).start()
time.sleep(0.4)
at = h.state()
check("a lamp with an impossible colour does not count", (at["name"], at["brightness"], at["kelvin"], at["mixed"], at["on"]) == ("Hall Passage", 64, 4500, True, True))
ui_server.back = {"hall_passage": h}
before = copy.deepcopy(lamps)
ui_server.act("light_bg", {"id": "hall_passage", "brightness": 20, "kelvin": 3000})
check("all lamps of the group change, the others do not", all((lamps[n]["brightness"], lamps[n]["cct_kelvin"]) == (20, 3000) for n in (5, 6)) and lamps[9] == before[9] and not h.state()["mixed"])
ui_server.chat.say({"text": "x", "background": {"hall_passage": at}})
m = ui_server.chat.messages[-1]
check("the page lists what changed in the background", m["did"] == ["Hall Passage 64% → 20%", "Hall Passage 4500 K → 3000 K"] and m["undo"])
ui_server.chat.undo(m["id"])
check("Undo gives every lamp its own brightness back", [lamps[n]["brightness"] for n in (5, 6)] == [29, 100] and lamps[6]["cct_kelvin"] == 4505)
paths.clear()
h.restore({**at, "lamps": [{"id": 9, "on": False, "brightness": 1, "kelvin": 3000}, *at["lamps"]]})
check("Undo never reaches a lamp of another group", not any("/9/" in p for p in paths) and lamps[9] == before[9])
ui_server.act("light_bg", {"id": "all", "on": False})
check("all background lights off", not h.state()["on"] and asked[-1] == {"power": False})
check("other groups and nonsense are refused", all(refused(ui_server.act, "light_bg", w) for w in ({"id": "fan_lights", "on": True}, {"on": True}, {"id": "hall_passage"}, {"id": "hall_passage", "brightness": "x"})))
ui_server.back = {}
check("without background lights a change is refused", refused(ui_server.act, "light_bg", {"id": "all", "on": True}) and light.background(hub, "") == {})
print(f"{sum(results)} of {len(results)} right")
raise SystemExit(sum(results) < len(results))
