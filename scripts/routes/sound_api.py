"""Recording, takes, playback, remix and live levels."""
import re
import threading

SAME = {"record": "record", "stop": "stop", "play": "play", "pause": "pause", "seek": "seek", "stop_play": "stop_play", "delete": "delete",
        "guitar": "guitar", "drums": "drums", "remix": "remix", "remix/set": "remix_set", "remix/save": "remix_save", "mics": "mics", "talk": "talk", "monitor": "monitor", "mics/match": "mics_match",
        **{"tune/" + w: "tune_" + w for w in ("start", "again", "cancel", "hear", "adjust", "save", "use", "delete")}}
LIVE = {"marshall": (-30, 12), "acoustic": (-30, 12), "drums": (-40, 0)}         # dB limits of the live mix
lock = threading.RLock()        # a question of the page must not see half of a solo
solo = {}               # {"id": the one that plays alone, "before": what was on}


def fast(app):
    """What moves all the time. Asked for several times a second, so nothing here reads the folder of takes."""
    return {"take": app.takes.current(), "player": app.takes.player_state(), "levels": app.meters.state(), "making": app.takes.made}


def sources(app):
    """What is on in the live mix: the instruments and the voices that have a microphone."""
    now, m = app.mix(), app.mic_state()
    return {**{p: now[p] for p in LIVE}, **{v: not m["muted"][v] for v in ("voice", "voice2") if m[v] != "off"}}


def switch(app, part, on):
    app.mute_voice(part, not on) if part in ("voice", "voice2") else app.change(part, "on", on)


def alone(app):
    """The source that plays alone, or None. Forgotten as soon as somebody switches a source by hand, here or on the legacy page.
    A voice that only the solo had muted comes back then: a singer must not stay out of the mix unnoticed."""
    with lock:
        now = sources(app)
        if solo and any(on != (p == solo["id"]) for p, on in now.items()):
            for p in ("voice", "voice2"):
                if p in now and solo["before"].get(p):
                    switch(app, p, True)
            solo.clear()
        return solo.get("id")


def state(app):
    m = app.mic_state()
    return {**fast(app), "takes": app.takes.list(), "mix": app.mix(), "mics": m, "talk": m["talk"], "monitor": app.monitoring(), "tune": app.tuner.state(), "solo": alone(app), **app.meters.info}


def get(app, what):
    if what == "state":
        return state(app)
    if what == "meters":
        return fast(app)
    if what == "measure":
        return app.takes.measure()
    if m := re.fullmatch(r"wave/([A-Za-z0-9_-]+)", what):
        return app.takes.wave(m[1])
    if m := re.fullmatch(r"stem/([a-z0-9]+)", what):
        return app.takes.stem(m[1])
    return None


def channel(app, body):
    """Mute, solo or level of one source in the live mix. The user's own click, so it applies at once."""
    part = body.get("id")
    if body.get("armed") is not None:
        raise app.Refused("Every channel is always recorded on its own track, so there is nothing to arm.")
    if part == "voice2" and body.get("db") is not None:
        return app.act("mics", {"voice2_level": body["db"]})
    if part == "voice" and body.get("db") is not None:
        raise app.Refused("The main voice has no level here. Use the fader of the SM7dB on the X8.")
    if part not in LIVE and part not in ("voice", "voice2"):
        raise app.Refused("Unknown channel.")
    alone(app)
    now = sources(app)
    if part not in now:
        raise app.Refused("There is no second voice.")
    if body.get("solo") is True:
        before = solo["before"] if solo else now
        for p in now:
            switch(app, p, p == part)
        solo.update(id=part, before=before)
    elif body.get("solo") is False and solo:
        for p, on in solo["before"].items():
            if p in now:
                switch(app, p, on)
        solo.clear()
    if body.get("muted") is not None:
        switch(app, part, not body["muted"])
    if body.get("db") is not None:
        low, high = LIVE[part]
        db = float(body["db"])
        if db != db:
            raise ValueError("not a level")
        app.change(part, "level", round(max(low, min(high, db)), 1))


def post(app, what, body):
    if what == "channel":
        with lock:
            channel(app, body)
    elif what == "marker":
        app.takes.mark()
    elif what in SAME:
        app.act(SAME[what], body)
    else:
        return None
    return state(app)
