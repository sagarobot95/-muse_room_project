// The status panel in the look of the studio page. Shown twice: under the top bar button, and as a card on the desktop.
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GObject from 'gi://GObject';
import Pango from 'gi://Pango';
import St from 'gi://St';

export const clock = s => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
const EMPTY = [['voice', 'VOICE'], ['electric', 'ELECTRIC'], ['acoustic', 'ACOUSTIC'], ['beats', 'BEATS'], ['mixer', 'MIXER X8'], ['camera', 'CAMERA'], ['remote', 'REMOTE'], ['light', 'LIGHT']]
    .map(([id, name]) => ({id, name, art: id, text: '—', lamp: 'off'}));

const label = (style_class, text = '') => {
    const l = new St.Label({style_class, text, y_align: Clutter.ActorAlign.CENTER});
    l.clutter_text.ellipsize = Pango.EllipsizeMode.END;
    return l;
};
const lamp = () => new St.Widget({style_class: 'muse-lamp', y_align: Clutter.ActorAlign.CENTER});

export const Board = GObject.registerClass(class MuseBoard extends St.BoxLayout {
    _init(path, more = '') {
        super._init({style_class: `muse-board ${more}`, vertical: true});
        this._path = path;
        this._pictures = {};
        const head = new St.BoxLayout({style_class: 'muse-head'}), plate = new St.BoxLayout({style_class: 'muse-plate', y_align: Clutter.ActorAlign.CENTER});
        head.add_child(new St.Icon({gicon: this._picture('logo'), icon_size: 42}));
        for (const l of [label('muse-plate-orange', 'MUSE ROOM'), label('muse-plate-words', 'STUDIO\nSTATUS')]) {
            l.clutter_text.ellipsize = Pango.EllipsizeMode.NONE;       // never cut the name
            plate.add_child(l);
        }
        head.add_child(plate);

        const screen = new St.BoxLayout({style_class: 'muse-screen', vertical: true}), line = new St.BoxLayout({style_class: 'muse-screen-line'});
        this._lamp = lamp();
        this._text = label('muse-screen-text');
        this._text.x_expand = true;
        this._clock = label('muse-screen-clock');
        this._foot = label('muse-screen-foot');
        for (const c of [this._lamp, this._text, this._clock])
            line.add_child(c);
        screen.add_child(line);
        screen.add_child(this._foot);

        this.add_child(head);
        this.add_child(screen);
        this._tiles = EMPTY.map(() => this._tile());
        for (let i = 0; i < this._tiles.length; i += 4) {
            const row = new St.BoxLayout({style_class: 'muse-row'});
            this._tiles.slice(i, i + 4).forEach(t => row.add_child(t.box));
            this.add_child(row);
        }
    }

    _picture(name) {
        return this._pictures[name] ??= Gio.icon_new_for_string(`${this._path}/art/${name}.${['camera', 'remote', 'light'].includes(name) ? 'svg' : 'png'}`);
    }

    _tile() {
        const box = new St.BoxLayout({style_class: 'muse-tile', vertical: true}), strip = new St.BoxLayout({style_class: 'muse-tile-strip'});
        const t = {box, art: new St.Icon({icon_size: 58, x_align: Clutter.ActorAlign.CENTER}), name: label('muse-tile-name'), lamp: lamp(), text: label('muse-tile-text')};
        const art = new St.Bin({style_class: 'muse-tile-art', child: t.art});
        t.text.x_expand = true;
        strip.add_child(t.lamp);
        strip.add_child(t.text);
        for (const c of [art, t.name, strip])
            box.add_child(c);
        return t;
    }

    /** s: the answer of /api/status/state, or null when the studio is off. job: what is being done right now. */
    show_state(s, seconds, job, dark) {
        this[dark ? 'add_style_class_name' : 'remove_style_class_name']('muse-dark');
        const look = s ? s.look : 'off';
        this._lamp.style_class = `muse-lamp muse-${look}`;
        this._text.text = job ? `${job.toUpperCase()}…` : s ? s.text : 'STUDIO IS OFF';
        this._clock.text = look === 'recording' ? clock(seconds) + (s.marks ? `  MK ${s.marks}` : '') : '';
        this._foot.text = s ? s.foot : 'OPEN THE APP TO START IT';
        (s ? s.tiles : EMPTY).slice(0, this._tiles.length).forEach((data, i) => {
            const t = this._tiles[i];
            t.art.gicon = this._picture(data.art);
            t.art.opacity = data.lamp === 'off' ? 80 : 255;
            t.name.text = data.name;
            t.text.text = data.text;
            t.lamp.style_class = `muse-lamp muse-${data.lamp}`;
            t.box.style_class = `muse-tile muse-tile-${data.lamp}`;
        });
    }
});
