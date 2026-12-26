"""Call mode: the microphone and the camera "Muse Room" for call and streaming apps."""


def state(app):
    c, p = app.call.read(), app.call.picture()
    source = app.call.source()
    return {"on": c["on"], "sound": c["sound"], "source": source, "delay": c["delay"][source], "mic": bool(app.meters.info.get("call_mic")),
            "camera": {"running": bool(p), "driver": bool(p.get("driver")), "picture": bool(p.get("picture")), "problem": p.get("problem", "")}}


def get(app, what):
    return state(app) if what == "state" else None


def post(app, what, body):
    if what != "set":
        return None
    if body.get("on") and not app.meters.info.get("call_mic"):
        raise app.Refused("The studio sound is not running, so there is no microphone for the call. Start the studio first.")
    app.call.change(body)
    return state(app)
