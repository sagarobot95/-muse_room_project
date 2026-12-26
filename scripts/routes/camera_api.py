"""The look of the picture and its framing. The live picture itself comes from camera.py on its own port, so that video never slows down the sound."""
import camera


def state(app):
    return {"look": app.look.read(), "luts": list(app.look.lut_files()), "connected": camera.find_device() is not None}


def get(app, what):
    return state(app) if what == "state" else app.look.read() if what == "look" else list(app.look.lut_files()) if what == "luts" else None


def post(app, what, body):
    if what == "look":
        app.set_look(body)
    elif what == "framing":
        app.takes.frame(str(body.get("take") or ""), body.get("aspect"), body.get("cropX", 50))
    elif what == "delay":
        app.takes.delay(str(body.get("take") or ""), body["ms"])
    elif what == "share":
        raise app.Refused("Direct sharing is not connected yet. Export the file and upload it yourself.")
    else:
        return None
    return state(app)
