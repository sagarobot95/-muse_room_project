// Top bar widget for muse_room. It only looks (the control page's state, Hambe's model) and runs muse_room.sh when clicked.
// setup.sh writes the project folder into project-dir, next to this file.
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Soup from 'gi://Soup?version=3.0';
import St from 'gi://St';

const PAGE = 'http://127.0.0.1:8770/api/state';
const MODEL = 'http://127.0.0.1:8000/v1/models';
const SECONDS = 3;

const clock = s => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;

export default class MuseRoom extends Extension {
    enable() {
        this._cancel = new Gio.Cancellable();
        this._http = new Soup.Session({timeout: 4});
        this._job = null;               // what muse_room.sh is doing for us, as shown to the user
        this._sure = false;             // quitting during a take needs a second click
        this._state = {page: null, model: false};

        this._button = new PanelMenu.Button(0.0, 'Muse Room');
        const box = new St.BoxLayout({style_class: 'panel-status-menu-box'});
        this._icon = new St.Icon({icon_name: 'audio-input-microphone-symbolic', style_class: 'system-status-icon'});
        this._label = new St.Label({text: 'Muse', y_align: Clutter.ActorAlign.CENTER});
        box.add_child(this._icon);
        box.add_child(this._label);
        this._button.add_child(box);

        const menu = this._button.menu;
        this._studio = new PopupMenu.PopupMenuItem('', {reactive: false});
        this._hambe = new PopupMenu.PopupMenuItem('', {reactive: false});
        this._open = new PopupMenu.PopupMenuItem('Open control page');
        this._quit = new PopupMenu.PopupMenuItem('Quit Muse Room');
        this._toggle = new PopupMenu.PopupMenuItem('');
        this._open.connect('activate', () => this._run('opening', 'ui'));
        this._toggle.connect('activate', () => this._state.model
            ? this._run('stopping Hambe', 'hambe', 'off') : this._run('starting Hambe', 'hambe', 'on'));
        // Not the usual activate: that closes the menu before the second click.
        this._quit.activate = () => {
            if (this._recording() && !this._sure) {
                this._sure = true;
                this._draw();
                return;
            }
            menu.close();
            this._run('quitting', 'quit');
        };
        for (const item of [this._studio, this._hambe, new PopupMenu.PopupSeparatorMenuItem(), this._open, this._toggle, this._quit])
            menu.addMenuItem(item);
        menu.connect('open-state-changed', () => {
            this._sure = false;
            this._draw();
        });

        Main.panel.addToStatusArea(this.uuid, this._button);
        this._draw();
        this._look();
        this._timer = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, SECONDS, () => {
            this._look();
            return GLib.SOURCE_CONTINUE;
        });
    }

    disable() {
        GLib.source_remove(this._timer);
        this._cancel.cancel();          // answers that arrive later find it cancelled
        this._http.abort();
        this._button.destroy();
        this._button = this._icon = this._label = this._studio = this._hambe = this._open = this._quit = this._toggle = null;
        this._http = this._cancel = this._timer = this._state = null;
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
        this._state = {page, model};
        this._draw();
    }

    _recording() {
        return (this._state.page?.take?.state ?? 'idle') !== 'idle';
    }

    _draw() {
        const {page, model} = this._state;
        const take = page?.take;
        const live = page && (page.vocal_chain || page.band_chain || page.x8);
        let look = 'off', short = 'Muse', long = 'Studio is off';
        if (this._recording()) {
            look = 'recording';
            short = take.state === 'recording' ? `REC ${clock(take.seconds ?? 0)}` : 'Saving';
            long = take.state === 'recording' ? 'Recording a take' : 'Saving the take';
        } else if (live) {
            look = 'on';
            long = page.x8 ? 'Studio is running' : 'Studio is running, X8 not connected';
        } else if (page) {
            look = 'page';
            long = 'Control page only: listen and remix';
        }
        if (this._job)
            long = `${this._job[0].toUpperCase()}${this._job.slice(1)}…`;
        this._icon.style_class = `system-status-icon muse-${look}`;
        this._label.style_class = `muse-${look}`;
        this._label.text = this._job ? 'Muse …' : short;
        this._studio.label.text = long;
        this._hambe.label.text = model ? "Hambe's model is loaded (about 17 GB of memory)" : "Hambe's model is off";
        this._toggle.label.text = model ? "Stop Hambe's model" : "Start Hambe's model";
        this._quit.label.text = this._sure ? 'Click again: save the take and quit'
            : this._recording() ? 'Save the take and quit' : 'Quit Muse Room';
        this._quit.setSensitive(!!page && !this._job);
        this._open.setSensitive(!this._job);
        this._toggle.setSensitive(!this._job);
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
