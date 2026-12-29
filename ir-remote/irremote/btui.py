# SPDX-License-Identifier: GPL-3.0-or-later
"""The pages of the Bluetooth remotes: using one, building one, and connecting devices."""
import copy
import glob
import os
import shutil
import time

from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango

from . import bluetooth, btfile, hid
from .btfile import Button, Row
from .touchpad import Touchpad
from .widgets import Key, page, pill, row_for, status

ICONS = ('go-up go-down go-previous go-next go-home open-menu system-search system-shutdown media-playback-start media-playback-pause '
         'media-playback-stop media-skip-backward media-skip-forward media-seek-backward media-seek-forward media-record media-eject '
         'media-playlist-repeat media-playlist-shuffle audio-volume-high audio-volume-low audio-volume-muted audio-input-microphone '
         'audio-headphones display-brightness keyboard-brightness-high input-keyboard input-mouse input-touchpad input-gaming edit-clear edit-copy edit-cut '
         'edit-paste edit-undo edit-redo edit-find edit-delete edit-select-all document-new document-open document-save document-print view-fullscreen '
         'view-restore view-refresh view-grid view-list zoom-in zoom-out window-close list-add list-remove camera-photo camera-video '
         'video-display x-office-presentation mail-unread web-browser folder user-home system-lock-screen emblem-system starred '
         'weather-clear weather-clear-night alarm phone help-about dialog-information call-start').split()
COLOR_NAMES = {'': 'Normal', 'accent': 'Accent', 'red': 'Red', 'green': 'Green', 'yellow': 'Yellow', 'blue': 'Blue'}


def css_of(b):
    return ['bt', *(['suggested-action'] if b.color == 'accent' else [b.color] if b.color else [])]


def name_of(b):
    return b.name or btfile.label(b.send) or 'Empty'


def grid(row, make):
    """The buttons of a row fill the whole width, in the proportions of their widths."""
    g = Gtk.Grid(column_homogeneous=True, column_spacing=6 if sum(b.width for b in row.buttons) < 8 else 3, hexpand=True)
    x = 0
    for b in row.buttons:
        w = make(b)
        w.set_hexpand(True)
        g.attach(w, x, 0, b.width, 1)
        x += b.width
    return g


def typing_field(sender, say):
    """What is typed here is sent at once. The text stays until Enter, so that it can be corrected."""
    e = Gtk.Entry(placeholder_text='Type here', hexpand=True, height_request=48)
    told = ['']
    sent, waiting = [''], [False]           # what the other device has got

    def update():
        waiting[0] = False
        new = ''.join(c for c in e.get_text() if hid.letter(c))
        missing = ''.join(dict.fromkeys(c for c in e.get_text() if not hid.letter(c)))
        if missing and missing != told[0]:
            say(f'Can\'t be typed on a US keyboard: {missing}')
        told[0] = missing
        same = len(os.path.commonprefix([new, sent[0]]))
        sender.steps(['Backspace'] * (len(sent[0]) - same))
        sender.type(new[same:])
        sent[0] = new
        return False

    def changed(*_):                        # a correction comes as delete and insert, so wait for both
        if not waiting[0]:
            waiting[0] = True
            GLib.idle_add(update)

    def enter(*_):
        update()
        sent[0] = ''
        e.set_text('')
        sender.steps(['Enter'])
    def fresh():                            # another device gets the text from now on
        sent[0] = ''
        e.set_text('')
    e.fresh = fresh
    e.connect('changed', changed)
    e.connect('activate', enter)
    return e


def body(rows, sender, prefs, touched, say):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_top=12, margin_bottom=48, margin_start=12, margin_end=12, css_classes=['remote'])
    keys, fields = [], []

    def make(b):
        if b.blank or not b.send:
            return Gtk.Box()
        k = Key(b, sender, name_of(b) if prefs['names'] or not b.icon else b.icon, css_of(b), touched)
        k.set_tooltip_text(name_of(b))
        k.update_property([Gtk.AccessibleProperty.LABEL], [name_of(b)])
        keys.append(k)
        return k
    for r in rows:
        if r.typing:
            fields.append(typing_field(sender, say))
        box.append(fields[-1] if r.typing else Touchpad(r, sender, prefs, touched) if r.touchpad else grid(r, make))
    s = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True, child=Adw.Clamp(maximum_size=640, child=box))
    s.keys, s.fields = keys, fields
    return s


def listbox(*rows, **more):
    box = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=['boxed-list'], valign=Gtk.Align.START, **more)
    for r in rows:
        box.append(r)
    return box


def scrolled(*children):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, margin_top=12, margin_bottom=36, margin_start=12, margin_end=12)
    for c in children:
        box.append(c)
    return Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True, child=Adw.Clamp(maximum_size=600, child=box))


def heading(text):
    return Gtk.Label(label=text, xalign=0, css_classes=['heading'])


def small(icon, tip, call, *css):
    b = Gtk.Button(icon_name=icon, tooltip_text=tip, valign=Gtk.Align.CENTER, css_classes=list(css) or ['flat'])
    b.connect('clicked', lambda *_: call())
    return b


class Bluetooth:
    """Belongs to the window and does everything that has to do with Bluetooth remotes."""

    def __init__(self, window, remotes, presets, own):
        self.w, self.remotes, self.presets, self.own = window, remotes, presets, own
        self.kb, self.sender, self.question = None, None, None
        self.pages = []                     # (page, function) that renews something when the connection changes

    # ---- the connection
    def start(self):
        if not self.kb:
            self.kb = bluetooth.Keyboard(self.changed, self.ask, self.w.prefs['hosts'])
            self.sender = hid.Sender(self.kb.send, lambda ms, call: GLib.timeout_add(ms, lambda: (call(), False)[1]), self.show_latched)

    def changed(self):
        if not self.kb:
            return
        if self.kb.hosts != self.w.prefs['hosts']:
            self.w.prefs['hosts'] = list(self.kb.hosts)
            self.w.store()
        if name := self.kb.paired():
            self.kb.pair(False)
            self.w.say(f'“{name}” is connected.')
        stack = self.w.nav.get_navigation_stack()
        there = [stack.get_item(i) for i in range(stack.get_n_items())]
        self.pages = [(p, call) for p, call in self.pages if p in there]
        for _p, call in list(self.pages):
            call()

    def page_changed(self):
        p = self.w.nav.get_visible_page()
        on = getattr(p, 'bluetooth', False)
        if on:
            self.start()
        if self.kb:
            if not on:
                self.sender.stop()
            if not getattr(p, 'devices', False):
                self.kb.pair(False)
            if hasattr(p, 'target'):
                self.send_to(p.target())
            self.kb.want(bool(on))

    def send_to(self, address):
        if address != self.kb.target:
            self.sender.stop()              # lets go of everything on the device before
            self.kb.choose(address)

    def close(self):
        if self.kb:
            self.sender.stop()
            self.kb.close()

    def watch(self, p, call):
        """Calls it on every change for as long as the page exists"""
        self.pages.append((p, call))
        call()

    def ask(self, kind, name, number, answer):
        """Questions while pairing. Only one at a time."""
        if self.question:
            q, self.question = self.question, None
            q.force_close()
        if not kind:
            return
        code = f'{number:06d}'
        text = {'compare': f'Does “{name}” show the number {code}?', 'allow': f'“{name}” wants to use this phone as its keyboard.',
                'show': f'Type {code} on “{name}”.'}[kind]
        d = self.question = Adw.AlertDialog(heading='Pair?' if answer else 'Pairing', body=text, close_response='no')
        d.add_response('no', 'No' if answer else 'Close')
        if answer:
            d.add_response('yes', 'Yes, pair')
            d.set_response_appearance('yes', Adw.ResponseAppearance.SUGGESTED)

        def done(_d, r):
            if self.question is d:
                self.question = None
            if answer:
                answer(r == 'yes')
        d.connect('response', done)
        d.present(self.w)

    def show_latched(self):
        p = self.w.nav.get_visible_page()
        for k in getattr(p, 'keys', []):
            (k.add_css_class if id(k.signal) in self.sender.latched else k.remove_css_class)('latched')

    def show_devices(self):
        self.start()
        stop = Gtk.Spinner(spinning=True)
        p = page('Bluetooth devices', Gtk.Box())
        p.bluetooth = p.devices = True

        def remove(path, name):
            d = Adw.AlertDialog(heading=f'Forget “{name}”?', body=f'Remove this phone in the Bluetooth settings of “{name}” too, otherwise they can\'t be paired again. '
                                                                                f'This also ends other Bluetooth connections between them, such as sound.',
                                close_response='no')
            d.add_response('no', 'Cancel')
            d.add_response('yes', 'Forget')
            d.set_response_appearance('yes', Adw.ResponseAppearance.DESTRUCTIVE)
            d.connect('response', lambda _d, r: self.kb.forget(path) if r == 'yes' else None)
            d.present(self.w)

        def fill():
            kb, state = self.kb, self.kb.state()
            if state in ('error', 'none', 'off'):
                return p.get_child().set_content(self.trouble())
            rows = []
            for path, name, on in kb.known():
                r = Adw.ActionRow(title=GLib.markup_escape_text(name), subtitle='Connected' if kb.gets_keys(path) else 'Not connected' if not on else 'Getting ready…' if kb.service else 'Connected, but does not take keys')
                if on:
                    r.add_suffix(small('network-offline-symbolic', 'Disconnect', lambda path=path: kb.disconnect(path)))
                r.add_suffix(small('edit-delete-symbolic', 'Forget', lambda path=path, name=name: remove(path, name)))
                rows.append(r)
            parts = [heading('Your devices'), listbox(*rows)] if rows else []
            for name in kb.strangers():
                parts.append(Gtk.Label(xalign=0, wrap=True, css_classes=['warning'], label=f'“{name}” connected, but was not paired. If it was paired with this phone before, '
                                                                                           'remove this phone in its Bluetooth settings first, then pair it again.'))
            if stop.get_parent():
                stop.get_parent().remove(stop)
            if kb.pairing:
                name = kb.objects[kb.adapter][bluetooth.ADAPTER].get('Alias', '')
                parts += [heading('Pair a new device'), Gtk.Label(xalign=0, wrap=True, label=f'This phone is visible as “{name}”. On the TV, computer or tablet, open the Bluetooth settings, '
                                                                  f'search for a new device and choose “{name}”.'), stop, pill('Stop', lambda: (kb.pair(False), fill()))]
            else:
                parts += [Gtk.Label(xalign=0, wrap=True, css_classes=['dim-label'],
                                    label='A device that is paired connects by itself while a Bluetooth remote is open here. Every connected device gets the keys'
                                    + (', unless you choose one at the top of a remote.' if kb.can_choose else '.')),
                          pill('Pair a new device', lambda: (kb.pair(True), fill()), 'suggested-action')]
            old = kb.old or kb.service and kb.calm and not kb.can_choose
            if old or not (kb.service or os.path.exists(bluetooth.SERVICE)):
                parts.append(Gtk.Label(xalign=0, wrap=True, css_classes=['dim-label'], label='The Bluetooth service has to be updated to match this app.' if old else
                                       'The Bluetooth service is not installed. Without it, Android and Google TV devices have to be paired again every time the app is opened. See the README.'))
            p.get_child().set_content(scrolled(*parts))
        self.watch(p, fill)
        self.w.nav.push(p)

    def trouble(self):
        state = self.kb.state()
        if state == 'off':
            return status('Bluetooth is off', '', 'bluetooth-disabled-symbolic', pill('Turn on', self.kb.turn_on, 'suggested-action'))
        return status('Bluetooth can\'t be used', self.kb.error or 'No Bluetooth adapter that can be a keyboard was found.', 'bluetooth-disabled-symbolic')

    # ---- using a remote
    def load(self, path):
        try:
            return btfile.load(path)
        except (OSError, btfile.BadRemote) as e:
            self.w.say(e.strerror if isinstance(e, OSError) else str(e))
            return None

    def open(self, path):
        rows = self.load(path)
        if rows is None:
            return
        self.start()
        w = self.w
        name = os.path.splitext(os.path.basename(path))[0]
        group, menu = Gio.SimpleActionGroup(), Gio.Menu()
        for text, key, call in (('Edit', 'edit', lambda: self.edit(path)), ('Save as a preset', 'preset', lambda: self.keep(path)),
                                ('Rename…', 'rename', lambda: w.rename(path)), ('Move to trash', 'trash', lambda: w.trash(path))):
            a = Gio.SimpleAction(name=key)
            a.connect('activate', lambda _a, _p, call=call: call())
            group.add_action(a)
            menu.append(text, f'remote.{key}')
        menu.append('Bluetooth devices', 'win.devices')
        menu.append('Settings', 'win.settings')
        banner = Adw.Banner()
        view = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        p = page(name, view, Gtk.MenuButton(icon_name='view-more-symbolic', menu_model=menu, tooltip_text='Menu'), w.star_button(path))
        p.insert_action_group('remote', group)
        p.bluetooth, p.keys = True, []
        p.target = lambda: w.prefs['targets'].get(w.inside(path), '')
        choice = Gtk.Box(margin_top=12, margin_start=12, margin_end=12)
        shown = [None]

        def chosen(g, _what):
            a = g.get_active_name()
            if a is None or a == (p.target() or 'all'):
                return
            w.prefs['targets'].pop(w.inside(path), None)
            if a != 'all':
                w.prefs['targets'][w.inside(path)] = a
            w.store()
            for f in p.fields:
                f.fresh()
            self.send_to(p.target())

        def offer():
            """The switch for the device, as soon as there is something to choose"""
            kb = self.kb
            devices = sorted(((n, kb.device(q)['Address']) for q, n, _on in kb.known()), key=lambda d: (d[0].lower(), d[1]))
            there = kb.can_choose and (len(devices) > 1 or p.target() and p.target() not in [a for _n, a in devices])
            now = [('Both' if len(devices) == 2 else 'All', 'all'), *devices] if there else []
            if now == shown[0]:
                return
            shown[0] = now
            while c := choice.get_first_child():
                choice.remove(c)
            choice.set_visible(bool(now))
            if now:
                g = Adw.ToggleGroup(homogeneous=True, can_shrink=True, hexpand=True)
                g.update_property([Gtk.AccessibleProperty.LABEL], ['Send to'])
                for n, a in now:
                    g.add(Adw.Toggle(name=a, tooltip=f'Send to {n if a != "all" else "every connected device"}', child=Gtk.Label(label=n, ellipsize=Pango.EllipsizeMode.END)))
                g.set_active_name(p.target() or 'all')
                g.connect('notify::active-name', chosen)
                choice.append(g)

        def show():
            offer()
            state = self.kb.state()
            a = p.target() if self.kb.can_choose else ''
            name = next((f'“{n}”' for q, n, _on in self.kb.known() if self.kb.device(q)['Address'] == a), 'The chosen device' if a else '')
            banner.set_title({'waiting': f'{name or "The device"} is getting ready' if self.kb.preparing() else f'{name} is not connected' if name else 'Waiting for a device to connect', 'off': 'Bluetooth is off'}.get(state, self.kb.error or 'No Bluetooth'))
            banner.set_button_label({'waiting': 'Devices', 'off': 'Turn on'}.get(state))
            banner.set_revealed(state != 'ready')
        banner.connect('button-clicked', lambda *_: self.kb.turn_on() if self.kb.state() == 'off' else self.show_devices())

        def draw():
            new = self.load(path)
            while c := view.get_first_child():
                view.remove(c)
            view.append(banner)
            view.append(choice)
            b = body(new or [], self.sender, w.prefs, w.touched, w.say)
            p.keys, p.fields = b.keys, b.fields
            view.append(b)
        p.draw = draw
        draw()
        self.watch(p, show)
        w.nav.push(p)

    # ---- presets
    def choose(self):
        p = page('New Bluetooth remote', Gtk.Box())

        def make(source, title):
            def done(name):
                path = self.w.free(self.remotes, name, btfile.EXT)
                try:
                    btfile.save(path, btfile.load(source) if source else [Row([Button(), Button(), Button()])])
                except (OSError, btfile.BadRemote) as e:
                    return self.w.say(e.strerror if isinstance(e, OSError) else str(e))
                self.w.refresh(path)
                if not source:
                    self.edit(path)
            self.w.ask_name('Name of the remote', title, done)

        def names(folder):
            return sorted((f for f in glob.glob(glob.escape(folder) + '/*' + btfile.EXT)), key=str.lower)

        def drop(f):
            try:
                Gio.File.new_for_path(f).trash(None)
            except GLib.Error as e:
                return self.w.say(e.message)
            fill()

        def fill():
            def row(f):
                n = os.path.splitext(os.path.basename(f))[0]
                return row_for(n, '', 'bluetooth-symbolic', lambda: make(f, n))
            own = []
            for f in names(self.own):
                r = row(f)
                r.add_suffix(small('edit-delete-symbolic', 'Delete this preset', lambda f=f: drop(f)))
                own.append(r)
            p.get_child().set_content(scrolled(
                listbox(row_for('Empty', 'Build your own', 'list-add-symbolic', lambda: make(None, 'My remote'))),
                *([heading('Your presets'), listbox(*own)] if own else []), heading('Presets'), listbox(*(row(f) for f in names(self.presets)))))
        fill()
        self.w.nav.push(p)

    def keep(self, path):
        def done(name):
            to = self.w.free(self.own, name, btfile.EXT)
            try:
                os.makedirs(self.own, exist_ok=True)
                shutil.copyfile(path, to)
            except OSError as e:
                return self.w.say(e.strerror)
            self.w.say('Saved. It is offered when you make a new Bluetooth remote.')
        self.w.ask_name('Name of the preset', os.path.splitext(os.path.basename(path))[0], done)

    # ---- the editor
    def edit(self, path):
        rows = self.load(path)
        if rows is None:
            return
        Editor(self, path, rows)


class Editor:
    """Every change is saved at once, and can be undone."""

    def __init__(self, bt, path, rows):
        self.bt, self.w, self.path, self.rows = bt, bt.w, path, rows
        self.past, self.tag, self.now = [], None, btfile.dump(rows)
        self.undo = small('edit-undo-symbolic', 'Undo', self.back)
        self.page = page('Edit', Gtk.Box(), self.undo)
        self.page.connect('hidden', lambda *_: self.redraw_remote())
        self.draw()
        self.w.nav.push(self.page)

    def commit(self, tag=None):
        """Saves. Changes with the same tag, such as the letters of a name, are undone together."""
        new = btfile.dump(self.rows)
        if new == self.now:
            return
        if tag is None or tag != self.tag:
            self.past = (self.past + [self.now])[-50:]
        self.tag, self.now = tag, new
        self.save()
        self.draw()

    def save(self):
        try:
            btfile.save(self.path, self.rows)
        except OSError as e:
            self.w.say(f'Not saved: {e.strerror}')

    def back(self):
        if self.past:
            self.now, self.tag = self.past.pop(), None
            self.rows = btfile.parse(self.now)
            self.save()
            self.draw()

    def redraw_remote(self):
        pages = self.w.nav.get_navigation_stack()
        for p in (pages.get_item(i) for i in range(pages.get_n_items())):
            if getattr(p, 'bluetooth', False) and hasattr(p, 'draw'):
                p.draw()

    def draw(self):
        self.undo.set_sensitive(bool(self.past))
        old = self.page.get_child().get_content()
        where = old.get_vadjustment().get_value() if isinstance(old, Gtk.ScrolledWindow) else 0
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_top=12, margin_bottom=48, margin_start=12, margin_end=6, css_classes=['remote'])
        for r in self.rows:
            line = Gtk.Box(spacing=4)
            if r.typing or r.touchpad:
                line.append(Gtk.Label(label='Typing field' if r.typing else 'Touchpad', hexpand=True, height_request=48 if r.typing else r.touchpad, css_classes=['touchpad', 'dim-label']))
            else:
                line.append(grid(r, lambda b, r=r: self.key(r, b)) if r.buttons else Gtk.Label(label='Empty row', hexpand=True, css_classes=['dim-label']))
            line.append(self.row_menu(r))
            box.append(line)
        add = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_top=18)
        add.append(Gtk.Label(label='Tap a button to change it. ⋮ changes the row.', wrap=True, css_classes=['dim-label']))
        line = Adw.WrapBox(child_spacing=6, line_spacing=6, align=0.5)
        for text, new in (('Add buttons', lambda: Row([Button(), Button(), Button()])), ('Add a touchpad', lambda: Row(touchpad=260)), ('Add a typing field', lambda: Row(typing=True))):
            b = Gtk.Button(label=text, css_classes=['pill'])
            b.connect('clicked', lambda _b, new=new: (self.rows.append(new()), self.commit()))
            line.append(b)
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        outer.append(box)
        add.append(line)
        add.set_margin_bottom(48)
        outer.append(add)
        s = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True, child=Adw.Clamp(maximum_size=640, child=outer))
        self.page.get_child().set_content(s)
        GLib.idle_add(lambda: (s.get_vadjustment().set_value(where), False)[1])     # stays where it was

    def key(self, row, b):
        content = Gtk.Image(icon_name=b.icon) if b.icon and not b.blank else Gtk.Label(label='' if b.blank else name_of(b), ellipsize=3, wrap=True, lines=3, max_width_chars=9, justify=2)
        k = Gtk.Button(child=content, css_classes=['bt', 'gap'] if b.blank or not b.send else css_of(b), tooltip_text='Gap' if b.blank else name_of(b))
        k.connect('clicked', lambda *_: ButtonPage(self, row, b))
        return k

    def row_menu(self, r):
        i = self.rows.index(r)
        group, menu = Gio.SimpleActionGroup(), Gio.Menu()

        def item(text, key, call, ok=True):
            a = Gio.SimpleAction(name=key, enabled=ok)
            a.connect('activate', lambda *_: (call(), self.commit()))
            group.add_action(a)
            menu.append(text, f'row.{key}')

        def swap(j):
            self.rows[i], self.rows[j] = self.rows[j], self.rows[i]
        if r.touchpad:
            a = Gio.SimpleAction(name='gestures')
            a.connect('activate', lambda *_: GesturePage(self, r))
            group.add_action(a)
            menu.append('Gestures', 'row.gestures')
            item('Higher', 'higher', lambda: setattr(r, 'touchpad', min(600, r.touchpad + 60)), r.touchpad < 600)
            item('Lower', 'lower', lambda: setattr(r, 'touchpad', max(100, r.touchpad - 60)), r.touchpad > 100)
        elif not r.typing:
            item('Add a button', 'button', lambda: r.buttons.append(Button()), len(r.buttons) < 24)
            item('Add a gap', 'gap', lambda: r.buttons.append(Button(blank=True)), len(r.buttons) < 24)
        item('Move up', 'up', lambda: swap(i - 1), i > 0)
        item('Move down', 'down', lambda: swap(i + 1), i < len(self.rows) - 1)
        item('Duplicate', 'copy', lambda: self.rows.insert(i + 1, copy.deepcopy(r)))
        item('Delete the row', 'delete', lambda: self.rows.remove(r))
        m = Gtk.MenuButton(icon_name='view-more-symbolic', menu_model=menu, tooltip_text='Change this row', valign=Gtk.Align.CENTER, css_classes=['flat'])
        m.insert_action_group('row', group)
        return m


class GesturePage:
    """What the gestures of one touchpad send"""
    NAMES = (('Two fingers', (('tap2', 'Tap'), ('apart', 'Move apart'), ('together', 'Move together'))),
             ('Three fingers', (('tap3', 'Tap'), ('left3', 'Swipe left'), ('right3', 'Swipe right'), ('up3', 'Swipe up'), ('down3', 'Swipe down'))),
             ('Four fingers', (('tap4', 'Tap'), ('left4', 'Swipe left'), ('right4', 'Swipe right'), ('up4', 'Swipe up'), ('down4', 'Swipe down'))))

    def __init__(self, editor, row):
        self.e, self.w, self.row = editor, editor.w, row
        self.page = page('Gestures', Gtk.Box())
        self.draw()
        self.w.nav.push(self.page)

    def put(self, name, send):
        self.row.gestures.pop(name, None)
        if send != btfile.GESTURES[name]:
            self.row.gestures[name] = send
        self.e.commit()
        self.draw()

    def draw(self):
        old = self.page.get_child().get_content()
        where = old.get_vadjustment().get_value() if isinstance(old, Gtk.ScrolledWindow) else 0
        parts = [Gtk.Label(xalign=0, wrap=True, css_classes=['dim-label'], label='One finger moves the pointer and a tap clicks. Tap, then touch again and move to drag. '
                                                                                  'Two fingers scroll. The gestures below can be changed. Tap one to choose a key.')]
        for title, group in self.NAMES:
            rows = []
            for name, text in group:
                send = self.row.gesture(name)
                one = send[0] if len(send) == 1 and isinstance(send[0], str) and set(hid.split(send[0])) - set(hid.MODIFIERS) else ''
                r = row_for(text, btfile.label(send) or 'Nothing', 'input-touchpad-symbolic', lambda name=name, one=one: KeyPage(self.w, one, lambda chord: self.put(name, [chord])))
                if send:
                    r.add_suffix(small('edit-delete-symbolic', 'Send nothing', lambda name=name: self.put(name, [])))
                rows.append(r)
            parts += [heading(title), listbox(*rows)]
        if self.row.gestures:
            parts.append(pill('Restore the usual gestures', lambda: (self.row.gestures.clear(), self.e.commit(), self.draw())))
        s = scrolled(*parts)
        self.page.get_child().set_content(s)
        GLib.idle_add(lambda: (s.get_vadjustment().set_value(where), False)[1])


class ButtonPage:
    """Name, look and keys of one button"""

    def __init__(self, editor, row, b):
        self.e, self.w, self.row, self.b = editor, editor.w, row, b
        self.page = page('Gap' if b.blank else 'Button', Gtk.Box())
        self.draw()
        self.w.nav.push(self.page)

    def change(self, key, value, redraw=False):
        setattr(self.b, key, value)
        self.e.commit((id(self.b), key))
        if redraw:
            self.draw()

    def draw(self):
        b, parts = self.b, []
        if not b.blank:
            steps = []
            for i, s in enumerate(b.send):
                kind = 'Key' if isinstance(s, str) else 'Text' if 'text' in s else 'Pause'
                r = row_for(btfile.label([s]), kind, 'input-keyboard-symbolic', lambda i=i, kind=kind: self.step(kind, i))
                if len(b.send) > 1 and i:
                    r.add_suffix(small('go-up-symbolic', 'Earlier', lambda i=i: self.order(i)))
                r.add_suffix(small('edit-delete-symbolic', 'Remove', lambda i=i: self.steps(b.send[:i] + b.send[i + 1:])))
                steps.append(r)
            add = Adw.WrapBox(child_spacing=6, line_spacing=6)
            for kind in ('Key', 'Text', 'Pause'):
                n = Gtk.Button(label={'Key': 'Add a key', 'Text': 'Add a text', 'Pause': 'Add a pause'}[kind])
                n.connect('clicked', lambda _n, kind=kind: self.step(kind, None))
                add.append(n)
            parts += [heading('Sends'), *([listbox(*steps)] if steps else [Gtk.Label(label='Nothing yet. Add a key.', xalign=0, css_classes=['dim-label'])]), add]
            name = Adw.EntryRow(title='Name', text=b.name)
            name.connect('changed', lambda r: self.change('name', r.get_text().strip()[:60]))
            icon = row_for('Icon', '' if b.icon else 'None, the name is shown', b.icon or 'image-missing-symbolic', self.icons)
            color = Adw.ComboRow(title='Color', model=Gtk.StringList.new(list(COLOR_NAMES.values())), selected=btfile.COLORS.index(b.color))
            color.connect('notify::selected', lambda r, _p: self.change('color', btfile.COLORS[r.get_selected()]))
            look = [name, icon, color]
        else:
            look = []
        width, value = Adw.ActionRow(title='Width', subtitle='Compared with the others in the row'), Gtk.Label(label=str(b.width), css_classes=['numeric'], width_chars=2)
        less, more = small('list-remove-symbolic', 'Narrower', lambda: self.change('width', b.width - 1, True), 'circular'), small('list-add-symbolic', 'Wider', lambda: self.change('width', b.width + 1, True), 'circular')
        less.set_sensitive(b.width > 1)
        more.set_sensitive(b.width < 12)
        for x in (less, value, more):
            width.add_suffix(x)
        look.append(width)
        if not b.blank and len(b.send) == 1 and isinstance(b.send[0], str):
            latch = Adw.SwitchRow(title='Stays down until the next key', subtitle='For Shift, Ctrl and the like', active=b.latch)
            latch.connect('notify::active', lambda r, _p: self.change('latch', r.get_active()))
            look.append(latch)
        parts += [heading('Look'), listbox(*look)]
        i, n = self.row.buttons.index(b), len(self.row.buttons)
        place = Adw.ActionRow(title='Move', subtitle=f'{i + 1} of {n} in the row')
        for icon, tip, j in (('go-previous-symbolic', 'To the left', i - 1), ('go-next-symbolic', 'To the right', i + 1)):
            x = small(icon, tip, lambda j=j: self.move(i, j), 'circular')
            x.set_sensitive(0 <= j < n)
            place.add_suffix(x)
        parts += [heading('Place'), listbox(place)]
        end = Adw.WrapBox(child_spacing=6, line_spacing=6)
        for text, call, css in (('Duplicate', lambda: self.row.buttons.insert(i + 1, copy.deepcopy(b)), []),
                                ('Delete', lambda: self.row.buttons.remove(b), ['destructive-action'])):
            x = Gtk.Button(label=text, css_classes=css)
            x.connect('clicked', lambda _x, call=call: (call(), self.e.commit(), self.w.nav.pop()))
            end.append(x)
        parts.append(end)
        self.page.get_child().set_content(scrolled(*parts))

    def move(self, i, j):
        x = self.row.buttons
        x[i], x[j] = x[j], x[i]
        self.e.commit()
        self.draw()

    def steps(self, send):
        """A button without a name gets the name of its key."""
        b = self.b
        if len(send) != 1 or not isinstance(send[0], str):
            b.latch = False
        b.send = send
        self.e.commit()
        self.draw()

    def order(self, i):
        s = list(self.b.send)
        s[i - 1], s[i] = s[i], s[i - 1]
        self.steps(s)

    def put(self, i, value):
        s = list(self.b.send)
        if i is None:
            s.append(value)
        else:
            s[i] = value
        self.steps(s)

    def step(self, kind, i):
        old = self.b.send[i] if i is not None else None
        if kind == 'Key':
            return KeyPage(self.w, old or '', lambda chord: self.put(i, chord))
        d = Adw.AlertDialog(heading='Text' if kind == 'Text' else 'Pause', default_response='ok', close_response='cancel')
        d.add_response('cancel', 'Cancel')
        d.add_response('ok', 'Save')
        d.set_response_appearance('ok', Adw.ResponseAppearance.SUGGESTED)
        if kind == 'Text':
            d.set_body('Typed letter by letter, as on a US keyboard.')
            field = Adw.EntryRow(title='Text', text=old['text'] if old else '')
            enter = Adw.SwitchRow(title='Press Enter at the end', active=bool(old) and old['text'].endswith('\n'))
            field.set_text(field.get_text().rstrip('\n'))
            d.set_extra_child(listbox(field, enter))

            def save():
                t = field.get_text()
                bad = ''.join(dict.fromkeys(c for c in t if not hid.letter(c)))
                if bad:
                    self.w.say(f'Can\'t be typed on a US keyboard: {bad}')
                t += '\n' if enter.get_active() else ''
                if t:
                    self.put(i, {'text': t})
        else:
            field = Adw.EntryRow(title='Milliseconds', text=str(old['wait'] if old else 300), input_purpose=Gtk.InputPurpose.DIGITS)
            d.set_extra_child(listbox(field))

            def save():
                if field.get_text().strip().isdigit():
                    self.put(i, {'wait': max(10, min(10000, int(field.get_text())))})
                else:
                    self.w.say('That is not a number.')
        d.connect('response', lambda _d, r: save() if r == 'ok' else None)
        d.present(self.w)

    def icons(self):
        p = page('Icon', Gtk.Box())
        theme = Gtk.IconTheme.get_for_display(Gdk.Display.get_default())
        flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, min_children_per_line=5, max_children_per_line=8, row_spacing=6, column_spacing=6)

        def take(icon):
            self.change('icon', icon, True)
            self.w.nav.pop()
        for n in ICONS:
            if theme.has_icon(n + '-symbolic'):
                b = Gtk.Button(child=Gtk.Image(icon_name=n + '-symbolic', pixel_size=24), tooltip_text=n.replace('-', ' '), height_request=56, width_request=56)
                b.connect('clicked', lambda _b, n=n: take(n + '-symbolic'))
                flow.append(b)
        none = Gtk.Button(label='No icon, show the name')
        none.connect('clicked', lambda *_: take(''))
        p.get_child().set_content(scrolled(none, flow))
        self.w.nav.push(p)


class KeyPage:
    """Chooses a key or a combination: modifiers at the top, then one tap on the key. Or it is written, as in Ctrl+Alt+Delete."""

    def __init__(self, w, old, done):
        self.w, self.done = w, done
        parts = hid.split(old) if old else []
        self.mods = [m for m in parts if m in hid.MODIFIERS]
        self.keys = [k for k in parts if k not in hid.MODIFIERS]
        self.ok = Gtk.Button(label='Done', css_classes=['suggested-action'])
        self.ok.connect('clicked', lambda *_: self.finish())
        self.page = page('Key', Gtk.Box(), self.ok)
        self.entry = Adw.EntryRow(title='Combination')
        self.entry.connect('changed', self.typed)
        self.wrong = Gtk.Label(xalign=0, wrap=True, css_classes=['error'], visible=False)
        self.toggles, self.busy = {}, False
        line = Adw.WrapBox(child_spacing=6, line_spacing=6)
        for m in ('Ctrl', 'Shift', 'Alt', 'Super', 'AltGr'):
            t = self.toggles[m] = Gtk.ToggleButton(label=m, active=m in self.mods)
            t.connect('toggled', lambda t, m=m: self.modifier(m, t.get_active()))
            line.append(t)
        search = Gtk.SearchEntry(placeholder_text='Search for a key')
        found = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)

        def fill(*_):
            words = search.get_text().lower().split()
            while c := found.get_first_child():
                found.remove(c)
            for title, group in hid.GROUPS:
                names = [n for n in group if all(x in n.lower() or x in title.lower() for x in words)]
                if not names:
                    continue
                found.append(heading(title))
                flow = Adw.WrapBox(child_spacing=6, line_spacing=6)
                for n in names:
                    b = Gtk.Button(label=n, height_request=44, width_request=44)
                    b.connect('clicked', lambda _b, n=n: self.take(n))
                    flow.append(b)
                found.append(flow)
        search.connect('search-changed', fill)
        fill()
        self.page.get_child().set_content(scrolled(listbox(self.entry), self.wrong, line, search, found))
        self.show()
        w.nav.push(self.page)

    def show(self):
        self.busy = True
        self.entry.set_text('+'.join(self.mods + self.keys))
        for m, t in self.toggles.items():
            t.set_active(m in self.mods)
        self.busy = False
        self.check()

    def check(self):
        text, wrong = self.entry.get_text().strip(), ''
        try:
            if text:
                hid.press(text)
        except ValueError as e:
            wrong = str(e)
        self.wrong.set_label(wrong)
        self.wrong.set_visible(bool(wrong))
        self.ok.set_sensitive(bool(text) and not wrong)
        return bool(text) and not wrong

    def typed(self, *_):
        if not self.busy and self.check():
            parts = hid.split(self.entry.get_text())
            self.mods, self.keys = [p for p in parts if p in hid.MODIFIERS], [p for p in parts if p not in hid.MODIFIERS]
            self.busy = True
            for m, t in self.toggles.items():
                t.set_active(m in self.mods)
            self.busy = False

    def modifier(self, name, on):
        if not self.busy:
            self.mods = [m for m in self.mods if m != name] + ([name] if on else [])
            self.show()

    def take(self, name):
        if name in hid.MODIFIERS:
            self.mods = [m for m in self.mods if m != name] + ([] if name in self.mods else [name])
        else:
            self.keys = [name]
        self.show()

    def finish(self):
        if self.check():
            self.w.nav.pop()
            self.done('+'.join(hid.split(self.entry.get_text())))
