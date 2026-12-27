"""The Bluetooth remote of the studio: an Ulanzi AS006 (it calls itself "U-Remote"), or another remote made for Sony cameras.

Such a remote only gives all its buttons to a Sony camera, so this program looks like one: it offers the service that Sony cameras have, and the remote writes a code for
every press and release. The codes are known from github.com/coral/freemote and were checked with the real remote on 2026-12-27.
What the buttons do is decided in routes/remote_api.py. Every 2 s this program tells the page how the remote is, and hears whether the user wants to pair one.

A remote remembers the numbers ("handles") of the service from when it was paired and never asks again, while Bluetooth would hand out new ones at every start. So the
service always asks for the same number, which is kept with the remote.
When it is switched on, the remote offers itself to phones and looks for its camera at the same time. If the laptop connects first, it is only a phone remote and no button
arrives. So the laptop is told not to connect to it by itself, and a connection that the laptop started is ended: the remote then comes as the remote of a camera.
Only one remote counts, the one in /work/config/look/remote.json. Pairing is only possible for 2 minutes after a click on the page. Other devices are refused.
--check exits 0 only while it works.
"""
import fcntl
import json
import os
import queue
import signal
import socket
import struct
import sys
import threading
import time
import urllib.request

HANDLE = 0x100             # for a remote that is paired from now on
PAGE, FILE, ALIVE = "http://127.0.0.1:8770/api/remote/", "/work/config/look/remote.json", "/tmp/alive"
BASE, SERVICE = "/muse/remote", "8000ff00-ff00-ffff-ffff-ffffffffffff"
PROPS, DEVICE, ADAPTER, BATTERY, OBJECTS, AGENT, CHAR = ("org.freedesktop.DBus.Properties", "org.bluez.Device1", "org.bluez.Adapter1", "org.bluez.Battery1",
                                                         "org.freedesktop.DBus.ObjectManager", "org.bluez.Agent1", "org.bluez.GattCharacteristic1")
# first two bytes: (button, down). The half press of the shutter counts as a press: this remote sends no more than that.
CODES = {0x0107: ("shutter", True), 0x0106: ("shutter", False), 0x0109: ("shutter", True), 0x0108: ("shutter", False), 0x010F: ("rec", True), 0x010E: ("rec", False),
         0x0115: ("af", True), 0x0114: ("af", False), 0x0245: ("t", True), 0x0244: ("t", False), 0x0247: ("w", True), 0x0246: ("w", False)}


def understand(raw):
    """(button, down) or None."""
    return CODES.get(int.from_bytes(raw[:2], "big")) if len(raw) >= 2 else None


def announcement(pairing):
    """What a Sony camera says about itself after the number of the company: a camera, protocol 0x64, model E1, open for pairing or not."""
    return bytes.fromhex("030064004531" + ("22ef00" if pairing else "22af00") + "210000")


def started_here(raw, path):
    """In the kernel's list of connections: did the laptop start the one to this device? None: there is none."""
    address = bytes.fromhex(path.rsplit("dev_", 1)[-1].replace("_", ""))[::-1]
    for i in range(struct.unpack_from("H", raw, 2)[0]):
        _, who, _, _, _, mode = struct.unpack_from("H6sBBHI", raw, 4 + 16 * i)
        if who == address:
            return bool(mode & 1)
    return None


def connections(adapter):
    """The kernel's list of Bluetooth connections (HCIGETCONNLIST). Needs no rights."""
    raw = bytearray(struct.pack("HH", int(adapter.rsplit("hci", 1)[-1]), 20) + bytes(16 * 20))
    with socket.socket(socket.AF_BLUETOOTH, socket.SOCK_RAW, socket.BTPROTO_HCI) as s:
        fcntl.ioctl(s, 0x800448D4, raw)
    return raw


def ask(what, body):
    r = urllib.request.Request(PAGE + what, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=5) as f:
        return json.load(f)


def check():
    try:
        sys.exit(time.time() - os.path.getmtime(ALIVE) > 15)
    except OSError:
        sys.exit(1)


def main():
    import dbus
    import dbus.mainloop.glib
    import dbus.service
    from gi.repository import GLib

    class No(dbus.DBusException):
        _dbus_error_name = "org.bluez.Error.Rejected"

    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    bus, loop = dbus.SystemBus(), GLib.MainLoop()
    objects = lambda: dbus.Interface(bus.get_object("org.bluez", "/"), OBJECTS).GetManagedObjects()
    hci = next((p for p, i in objects().items() if ADAPTER in i), None)
    if not hci:
        raise RuntimeError("This laptop has no Bluetooth, or it is switched off.")
    adapter = bus.get_object("org.bluez", hci)
    manager = lambda name, path=hci: dbus.Interface(bus.get_object("org.bluez", path), "org.bluez." + name)
    me = {"remote": None, "pairing": False, "connected": False, "done": False, "trouble": "", "handle": HANDLE}
    presses = queue.Queue()
    try:
        with open(FILE) as f:
            known = json.load(f)
        me.update(remote=known["device"], handle=int(known["handle"]))
    except (OSError, ValueError, KeyError, TypeError):
        pass

    def about(path, what, kind=DEVICE):
        try:
            return dbus.Interface(bus.get_object("org.bluez", path), PROPS).Get(kind, what) if path else None
        except dbus.DBusException:
            return None

    class Advert(dbus.service.Object):
        @dbus.service.method(PROPS, in_signature="s", out_signature="a{sv}")
        def GetAll(self, _):
            data = dbus.Array(announcement(me["pairing"]), signature="y")
            return {"Type": "peripheral", "LocalName": "ILCE-7C", "Discoverable": dbus.Boolean(True), "ManufacturerData": dbus.Dictionary({dbus.UInt16(0x012D): data}, signature="qv"),
                    "MinInterval": dbus.UInt32(100), "MaxInterval": dbus.UInt32(200)}           # ms: how soon the remote finds the studio when it wakes up

        @dbus.service.method("org.bluez.LEAdvertisement1")
        def Release(self):
            stop("Bluetooth was switched off or restarted.")

    class Part(dbus.service.Object):
        def __init__(self, path, kind, values):
            super().__init__(bus, path)
            self.path, self.kind, self.values, self.on = path, kind, values, False

        @dbus.service.method(PROPS, in_signature="s", out_signature="a{sv}")
        def GetAll(self, _):
            return self.values

        @dbus.service.signal(PROPS, signature="sa{sv}as")
        def PropertiesChanged(self, kind, changed, gone):
            pass

    class Char(Part):
        @dbus.service.method(CHAR, in_signature="aya{sv}")
        def WriteValue(self, value, options):
            if options.get("device") != me["remote"]:
                print("a button of another device was refused", flush=True)
                raise No("not the remote of the studio")
            pressed(bytes(value))

        @dbus.service.method(CHAR, in_signature="a{sv}", out_signature="ay")
        def ReadValue(self, options):
            return dbus.Array(b"\x02\xd5\x00", signature="y")

        @dbus.service.method(CHAR)
        def StartNotify(self):
            self.on = True
            print("the remote listens for answers", flush=True)

        @dbus.service.method(CHAR)
        def StopNotify(self):
            self.on = False

        def tell(self, *b):
            if self.on:
                self.PropertiesChanged(self.kind, {"Value": dbus.Array(bytes(b), signature="y")}, [])

    class App(dbus.service.Object):
        @dbus.service.method(OBJECTS, out_signature="a{oa{sa{sv}}}")
        def GetManagedObjects(self):
            return {p.path: {p.kind: p.values} for p in parts}

    class Agent(dbus.service.Object):
        """Answers for the user while pairing is open: a remote without a screen may pair, anything that needs a code may not."""
        @dbus.service.method(AGENT, in_signature="o")
        def RequestAuthorization(self, device):
            if not me["pairing"] or me["new"] not in (None, device):
                raise No("not now")
            me["new"] = device

        @dbus.service.method(AGENT, in_signature="os")
        def AuthorizeService(self, device, uuid):
            if device != me["new"] and not about(device, "Paired"):
                raise No("not now")

        @dbus.service.method(AGENT, in_signature="ou")
        def RequestConfirmation(self, device, key):
            raise No("no")

        @dbus.service.method(AGENT, in_signature="o", out_signature="s")
        def RequestPinCode(self, device):
            raise No("no")

        @dbus.service.method(AGENT, in_signature="o", out_signature="u")
        def RequestPasskey(self, device):
            raise No("no")

        @dbus.service.method(AGENT)
        def Cancel(self):
            pass

        @dbus.service.method(AGENT)
        def Release(self):
            pass

    flags = lambda *f: dbus.Array(f, signature="s")
    short = lambda n: f"0000{n}-0000-1000-8000-00805f9b34fb"
    parts = [Part(BASE + "/s", "org.bluez.GattService1", {"UUID": SERVICE, "Primary": dbus.Boolean(True), "Handle": dbus.UInt16(me["handle"])}),
             Char(BASE + "/s/c1", CHAR, {"UUID": short("ff01"), "Service": dbus.ObjectPath(BASE + "/s"), "Flags": flags("write", "write-without-response", "encrypt-write")}),
             Char(BASE + "/s/c2", CHAR, {"UUID": short("ff02"), "Service": dbus.ObjectPath(BASE + "/s"), "Flags": flags("notify", "read")})]
    answers = parts[2]
    app, advert, agent = App(bus, BASE), Advert(bus, BASE + "/ad"), Agent(bus, BASE + "/agent")
    me["new"], me["shown"], me["recording"], me["code"] = None, False, None, 0

    def stop(why):
        me["trouble"] = me["trouble"] or why
        loop.quit()

    def pressed(raw):
        found = understand(raw)
        if found:
            print("button", *found, flush=True)
            presses.put(found)
        else:
            print("unknown code", raw.hex(" "), flush=True)

    def send():
        """In a thread of its own, one after the other, so that a slow answer does not hold up Bluetooth."""
        while True:
            button, down = presses.get()
            try:
                ask("button", {"button": button, "down": down})
            except OSError as e:
                print("the page did not take a button:", e, flush=True)

    def announce(on):
        """The announcement is made anew when pairing opens or closes. Without a remote and without pairing the laptop says nothing."""
        ads = manager("LEAdvertisingManager1")
        if me["shown"]:
            me["shown"] = False
            try:
                ads.UnregisterAdvertisement(advert)
            except dbus.DBusException:
                pass
        if on:
            def shown():
                me["shown"] = True
            ads.RegisterAdvertisement(advert, {}, reply_handler=shown, error_handler=lambda e: stop(f"Bluetooth did not accept the announcement: {e}"))

    def pair(on):
        me["pairing"], me["new"] = on, None
        agents = manager("AgentManager1", "/org/bluez")
        if on:
            me["pairable"] = settings.Get(ADAPTER, "Pairable")
            if me["remote"] and about(me["remote"], "Paired") is not None:         # Bluetooth refuses to pair a remote it knows, so the old pairing goes first
                dbus.Interface(adapter, ADAPTER).RemoveDevice(me["remote"])
            agents.RegisterAgent(agent, "NoInputNoOutput")
            agents.RequestDefaultAgent(agent)
            settings.Set(ADAPTER, "Pairable", dbus.Boolean(True))
        else:
            settings.Set(ADAPTER, "Pairable", me["pairable"])
            try:
                agents.UnregisterAgent(agent)
            except dbus.DBusException:
                pass
        announce(on or bool(me["remote"]))
        print("pairing open" if on else "pairing closed", flush=True)

    def hang_up():
        """Also when it is not connected: for a device that is not trusted, this forbids the laptop to connect by itself until Bluetooth restarts."""
        try:
            dbus.Interface(bus.get_object("org.bluez", me["remote"]), PROPS).Set(DEVICE, "Trusted", dbus.Boolean(False))
            dbus.Interface(bus.get_object("org.bluez", me["remote"]), DEVICE).Disconnect()
        except dbus.DBusException:
            pass

    def wrong_way():
        """The laptop has taken the remote as a phone would. While pairing, everything is left alone."""
        if me["remote"] and not me["pairing"] and started_here(connections(hci), me["remote"]):
            print("the laptop had taken it as a phone remote: hung up, it can come as a camera remote now", flush=True)
            hang_up()
            return True
        return False

    def changed(kind, values, gone, path=None):
        if kind == DEVICE and path == me["remote"] and "Connected" in values:
            GLib.timeout_add(100, lambda: (wrong_way() if values["Connected"] else hang_up()) and False)

    def tick():
        r = me["remote"]
        if me["pairing"] and me["new"] and about(me["new"], "Paired"):
            r = me["remote"] = str(me["new"])
            with open(FILE + ".tmp", "w") as f:
                json.dump({"device": r, "handle": me["handle"]}, f)
            os.replace(FILE + ".tmp", FILE)
            print("a remote was paired", flush=True)
            me["done"] = True
            pair(False)
        paired, connected, battery = bool(about(r, "Paired")), bool(about(r, "Connected")) and not wrong_way(), about(r, "Percentage", BATTERY)
        if connected != me["connected"]:
            me["connected"] = connected
            print("remote connected" if connected else "remote gone or asleep", flush=True)
        try:
            a = ask("status", {"connected": connected, "paired": paired, "pairing": me["pairing"], "battery": None if battery is None else int(battery), "done": me["done"], "trouble": me["trouble"]})
            me["done"] = False
        except (OSError, ValueError):
            a = {"pair": False, "recording": None}               # the page is not running
        with open(ALIVE, "w"):
            pass
        if a["pair"] != me["pairing"]:
            pair(a["pair"])
        if a["recording"] is not None and a["recording"] != me["recording"]:
            me["recording"] = a["recording"]
            answers.tell(2, 0xD5, 0x20 if a["recording"] else 0)         # like a camera: some remotes show it with their lamp
        return True

    def safely():
        try:
            return tick()
        except dbus.DBusException as e:
            stop(str(e))
            return False

    settings = dbus.Interface(adapter, PROPS)
    bus.watch_name_owner("org.bluez", lambda owner: None if owner else stop("Bluetooth was restarted."))
    threading.Thread(target=send, daemon=True).start()
    for s in (signal.SIGTERM, signal.SIGINT):
        GLib.unix_signal_add(GLib.PRIORITY_HIGH, s, lambda: me.update(end=True) or loop.quit())

    def ready():
        announce(bool(me["remote"]))
        if me["remote"] and not about(me["remote"], "Connected"):
            hang_up()
        bus.add_signal_receiver(changed, "PropertiesChanged", PROPS, "org.bluez", path_keyword="path")
        GLib.timeout_add(2000, safely)
        print("ready", "" if me["remote"] else "(no remote is paired yet)", flush=True)
    manager("GattManager1").RegisterApplication(app, {}, reply_handler=ready, error_handler=lambda e: stop(f"Bluetooth did not accept the service: {e}"))
    loop.run()
    try:
        if me["pairing"]:
            pair(False)
        announce(False)
    except dbus.DBusException:
        pass
    if not me.get("end"):
        raise RuntimeError(me["trouble"])


if __name__ == "__main__":
    if "--check" in sys.argv:
        check()
    try:
        main()
    except Exception as e:          # Bluetooth is off, was restarted, or the laptop slept: try again from the start
        print("again in 10 s:", e, flush=True)
        try:
            ask("status", {"trouble": str(e)[:200]})
        except (OSError, ValueError):
            pass
        time.sleep(10)
        os.execv(sys.executable, [sys.executable, *sys.argv])
