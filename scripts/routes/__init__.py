"""The addresses of the new page (ui_v2), one module for each part of the studio: /api/sound/*, /api/camera/*, /api/light/*, /api/chat/*, /api/call/*, /api/remote/*,
/api/status/* (for the desktop widget).

Each has get(app, what) and post(app, what, body). app is ui_server.py, which does the work; the older addresses (/api/record and so on) call the same functions.
A module only answers for its own part, so that a camera or lamp that is gone cannot disturb the sound.
"""
from routes import call_api, camera_api, chat_api, light_api, remote_api, sound_api, status_api

DOMAINS = {"sound": sound_api, "camera": camera_api, "light": light_api, "chat": chat_api, "call": call_api, "remote": remote_api, "status": status_api}


def find(path):
    """(module, rest of the path) for an address of the new page, or None."""
    part = path.removeprefix("/api/").split("/", 1)
    return (DOMAINS[part[0]], part[1]) if path.startswith("/api/") and len(part) == 2 and part[0] in DOMAINS else None
