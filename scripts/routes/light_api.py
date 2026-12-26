"""The key light, and the background lights that the user named in .env. No other lamp of the home can be reached from here."""


def state(app):
    key = app.lamp.state()
    return {"configured": key is not None, "key": key, "bg": [g.state() for g in app.back.values()] if key else []}


def get(app, what):
    return state(app) if what == "state" else None


def post(app, what, body):
    if what == "key":
        app.set_light(body, body.get("wait") is True)
    elif what == "bg":
        app.set_back(body, body.get("wait") is True)
    else:
        return None
    return state(app)
