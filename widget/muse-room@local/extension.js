// Widget of the studio: a button in the top bar with a status panel, and the same panel as a card on the desktop.
// It only looks (/api/status, Hambe's model) and runs muse_room.sh when a key is pressed. install.sh writes the project folder into project-dir, next to this file.
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Soup from 'gi://Soup?version=3.0';
import St from 'gi://St';

import {Board, clock} from './board.js';

const PAGE = GLib.getenv('MUSE_WIDGET_PAGE') ?? 'http://127.0.0.1:8770/api/status/state';          // the variable is for tests
const MODEL = GLib.getenv('MUSE_WIDGET_MODEL') ?? 'http://127.0.0.1:8000/v1/models';
const SECONDS = 3, GAP = 24;
const PLACES = ['top right', 'top left', 'bottom left', 'bottom right', 'off'];

export default class MuseRoom extends Extension {
    enable() {
        this._cancel = new Gio.Cancellable();
        this._http = new Soup.Session({timeout: 4});
        this._job = null;               // what muse_room.sh is doing for us, as shown to the user
        this._sure = false;             // quitting during a take needs a second click
        this._state = {page: null, model: false, at: 0};
        this._file = GLib.build_filenamev([GLib.get_user_config_dir(), 'muse-room', 'widget.json']);
        Object.assign(this, this._read());

        this._button = new PanelMenu.Button(0.5, 'Muse Room');
        const box = new St.BoxLayout({style_class: 'muse-top'});
        this._lamp = new St.Widget({style_class: 'muse-lamp', y_align: Clutter.ActorAlign.CENTER});
        this._label = new St.Label({text: '', style_class: 'muse-top-text', y_align: Clutter.ActorAlign.CENTER, visible: false});
        box.add_child(new St.Icon({gicon: Gio.icon_new_for_string(`${this.path}/art/logo.png`), icon_size: 20, y_align: Clutter.ActorAlign.CENTER}));
        box.add_child(this._lamp);
        box.add_child(this._label);
        this._button.add_child(box);

        const menu = this._button.menu, key = (more, click) => {
            const b = new St.Button({style_class: `muse-key ${more}`, can_focus: true, reactive: true});
            b.connect('clicked', click);
            return b;
        };
        menu.box.add_style_class_name('muse-menu');
        this._board = new Board(this.path);
        this._open = key('muse-key-orange', () => { menu.close(); this._openApp(); });
        this._open.label = 'OPEN THE APP';
        this._pin = key('', () => { this._place = PLACES[(PLACES.indexOf(this._place) + 1) % PLACES.length]; this._write(); this._put(); this._draw(); });
        this._model = key('', () => this._state.model ? this._run('stopping Hambe', 'hambe', 'off') : this._run('starting Hambe', 'hambe', 'on'));
        this._quit = key('', () => {
            if (this._recording() && !this._sure) {
                this._sure = true;
                this._draw();
                return;
            }
            menu.close();
            this._run('quitting', 'quit');
        });
        const upper = new St.BoxLayout({style_class: 'muse-keys'}), lower = new St.BoxLayout({style_class: 'muse-keys'});
        upper.add_child(this._open);
        upper.add_child(this._pin);
        lower.add_child(this._model);
        lower.add_child(this._quit);
        this._note = new St.Label({style_class: 'muse-note'});
        for (const c of [upper, lower, this._note])
            this._board.add_child(c);
        menu.box.add_child(this._board);
        menu.connect('open-state-changed', () => {
            this._sure = false;
            this._draw();
        });
        Main.panel.addToStatusArea(this.uuid, this._button);

        // The card lies on the wallpaper, under the desktop icons and all windows. It cannot be clicked there.
        this._card = new Board(this.path, 'muse-desktop');
        Main.layoutManager._backgroundGroup.add_child(this._card);
        this._screens = Main.layoutManager.connect('monitors-changed', () => this._put());
        this._area = global.display.connect('workareas-changed', () => this._put());
        this._size = this._card.connect('notify::height', () => this._put());

        this._draw();
        this._put();
        this._look();
        this._timer = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, 1, () => {
            if (this._recording())
                this._draw();           // the clock
            if (++this._ticks % SECONDS === 0)
                this._look();
            return GLib.SOURCE_CONTINUE;
        });
        this._ticks = 0;
    }

    disable() {
        GLib.source_remove(this._timer);
        Main.layoutManager.disconnect(this._screens);
        global.display.disconnect(this._area);
        this._card.disconnect(this._size);
        this._cancel.cancel();          // answers that arrive later find it cancelled
        this._http.abort();
        this._card.destroy();
        this._button.destroy();
        this._button = this._lamp = this._label = this._board = this._card = this._open = this._pin = this._model = this._quit = this._note = null;
        this._http = this._cancel = this._timer = this._state = null;
    }

    _read() {
        let saved = {};
        try {
            saved = JSON.parse(new TextDecoder().decode(GLib.file_get_contents(this._file)[1]));
        } catch {
        }
        return {_place: PLACES.includes(saved.card) ? saved.card : PLACES[0], _dark: saved.dark === true};
    }

    _write() {
        try {
            GLib.mkdir_with_parents(GLib.path_get_dirname(this._file), 0o700);
            GLib.file_set_contents(this._file, JSON.stringify({card: this._place, dark: this._dark}));
        } catch (e) {
            console.warn(`Muse Room: ${e.message}`);
        }
    }

    _put() {
        const screen = Main.layoutManager.primaryIndex;
        this._card.visible = this._place !== 'off' && screen >= 0;
        if (!this._card.visible)
            return;
        const area = Main.layoutManager.getWorkAreaForMonitor(screen), [, width] = this._card.get_preferred_width(-1), [, height] = this._card.get_preferred_height(-1);
        this._card.set_position(this._place.includes('right') ? area.x + area.width - width - GAP : area.x + GAP,
            this._place.includes('bottom') ? area.y + area.height - height - GAP : area.y + GAP);
    }

    _get(url) {
        return new Promise((resolve, reject) => {
            const message = Soup.Message.new('GET', url);
            this._http.send_and_read_async(message, GLib.PRIORITY_DEFAULT, this._cancel, (http, result) => {
                try {
                    const data = http.send_and_read_finish(result).get_data();
                    if (message.get_status() !== Soup.Status.OK)
                        throw new Error(`status ${message.get_status()}`);
                    resolve(JSON.parse(new TextDecoder().decode(data)));
                } catch (e) {
                    reject(e);
                }
            });
        });
    }

    async _look() {
        if (this._looking)
            return;
        this._looking = true;
        const cancel = this._cancel;
        const [page, model] = await Promise.all([
            this._get(PAGE).catch(() => null),
            // A busy model may answer late: only a refused connection means it is off.
            this._get(MODEL).then(() => true, e => !!e.matches?.(Gio.IOErrorEnum, Gio.IOErrorEnum.TIMED_OUT)),
        ]);
        this._looking = false;
        if (cancel.is_cancelled())
            return;
        this._state = {page, model, at: GLib.get_monotonic_time()};
        if (page && !!page.dark !== this._dark) {           // light or dark as the page, also after the studio is switched off
            this._dark = !!page.dark;
            this._write();
        }
        this._draw();
    }

    _recording() {
        return ['recording', 'saving'].includes(this._state.page?.look);
    }

    _draw() {
        const {page, model, at} = this._state, look = page?.look ?? 'off';
        const seconds = (page?.seconds ?? 0) + (look === 'recording' ? Math.floor((GLib.get_monotonic_time() - at) / 1e6) : 0);
        this._lamp.style_class = `muse-lamp muse-${look}`;
        this._label.style_class = `muse-top-text muse-${look}`;
        this._label.text = this._job ? '…' : look === 'recording' ? `REC ${clock(seconds)}` : look === 'saving' ? 'SAVING' : '';
        this._label.visible = !!this._label.text;
        this._board.show_state(page, seconds, this._job, this._dark);
        this._card.show_state(page, seconds, this._job, this._dark);
        this._pin.label = `DESKTOP CARD: ${this._place.toUpperCase()}`;
        this._model.label = model ? 'STOP HAMBE' : 'START HAMBE';
        this._quit.label = this._sure ? 'CLICK AGAIN: SAVE AND QUIT' : this._recording() ? 'SAVE THE TAKE AND QUIT' : 'QUIT THE STUDIO';
        this._note.text = model ? 'Hambe is loaded and uses about 17 GB of memory.' : 'Hambe is off.';
        for (const [b, on] of [[this._quit, !!page && !this._job], [this._open, !this._job], [this._model, !this._job]])
            b.reactive = b.can_focus = on, b.opacity = on ? 255 : 110;
    }

    _openApp() {
        const open = global.get_window_actors().map(a => a.meta_window).find(w => w.get_wm_class() === 'muse-room');
        if (open)
            Main.activateWindow(open);
        else
            this._run('opening', 'app');
    }

    _run(job, ...args) {
        if (this._job)
            return;
        const cancel = this._cancel;
        const failed = text => Main.notify('Muse Room', `Problem while ${job}: ${text}`);
        try {
            const [, bytes] = GLib.file_get_contents(`${this.path}/project-dir`);
            const folder = new TextDecoder().decode(bytes).trim();
            const child = Gio.Subprocess.new([`${folder}/muse_room.sh`, ...args],
                Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_PIPE);
            this._job = job;
            this._sure = false;
            this._draw();
            child.communicate_utf8_async(null, null, (_, result) => {
                let error = null;
                try {
                    const [, , stderr] = child.communicate_utf8_finish(result);
                    if (!child.get_successful())
                        error = stderr.trim().split('\n').pop() || 'no message';
                } catch (e) {
                    error = e.message;
                }
                if (error)
                    failed(error);
                if (cancel.is_cancelled())
                    return;
                this._job = null;
                this._draw();
                this._look();
            });
        } catch (e) {
            failed(e.message);
        }
    }
}
