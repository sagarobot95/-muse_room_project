"""Command line side of the control page, used by muse_room.sh inside the ui container."""
import json
import sys
import time
import urllib.error
import urllib.request

URL = "http://127.0.0.1:8770/api/"


def call(what, **body):
    data = None if what == "state" else json.dumps(body).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(URL + what, data, {"Content-Type": "application/json"}), timeout=40) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(json.load(e)["error"])
    except urllib.error.URLError:
        sys.exit("The control page is not running. See: ./muse_room.sh status")


what, value = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "")
if what == "check":
    call("state")
elif what == "idle":            # exits 1 while a take is running
    sys.exit("not during a take" if call("state")["take"]["state"] != "idle" else 0)
elif what == "record" and value != "stop":
    t = call("record", name=value)["take"]
    print("\n".join(["RECORDING recordings/" + t["take"], *t.get("notes", []), "stop with: ./muse_room.sh record stop"]))
elif what == "record":
    name = call("state")["take"].get("take")
    call("stop")
    while call("state")["take"]["state"] != "idle":
        time.sleep(0.3)
    print("take: recordings/" + name)
    for f in ("summary.txt", "status"):
        try:
            print(open(f"/work/recordings/{name}/{f}").read().strip())
            break
        except OSError:
            pass
elif what == "play":
    done = [t["name"] for t in call("state")["takes"] if t["playable"]]
    name = value.strip("/").split("/")[-1] or (done[0] if done else "")
    call("play", name=name)
    print("playing", name, "(stop with: ./muse_room.sh play stop)")
elif what == "stop_play":
    call("stop_play")
else:
    m = call(what, value=value)["mix"]
    print(f"marshall {'on' if m['marshall'] else 'off'}, acoustic {'on' if m['acoustic'] else 'off'}, "
          f"drums {'on' if m['drums'] else 'off'} at {m['drums_level']} dB")
