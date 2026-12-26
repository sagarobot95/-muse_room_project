"""The conversation with Hambe. A change to the live sound is only a proposal until the user presses the button."""


def get(app, what):
    return app.chat.state() if what == "state" else None


def post(app, what, body):
    if what == "ask":
        app.chat.ask(str(body.get("text") or ""))
    elif what == "undo":
        app.chat.undo(body.get("id"))
    elif what == "apply":
        app.chat.apply(body.get("id"))
    else:
        return None
    return app.chat.state()
