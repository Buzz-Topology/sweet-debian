# SPDX-License-Identifier: GPL-3.0-or-later
"""The window of Infrared Remote."""
import os
import shutil
import sys

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango     # noqa: E402

from . import btfile, btui, irfile, layout, settings, transmit, trash, vibrate      # noqa: E402
from .widgets import Key, page, pill, row_for, status                               # noqa: E402

APP_ID = 'io.github.sweetdebian.InfraredRemote'
HERE = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
LIBRARY = os.path.join(HERE, 'library')
REMOTES = os.path.join(GLib.get_user_data_dir(), 'infrared-remote')
TRASH = os.path.join(GLib.get_user_data_dir(), 'Trash')
CONFIG = os.path.join(GLib.get_user_config_dir(), 'infrared-remote', 'settings.json')
PRESETS = os.path.join(HERE, 'presets')
OWN_PRESETS = os.path.join(REMOTES, '.presets')
ENDINGS = ('.ir', btfile.EXT)
KINDS = [('tv', 'TV', 'video-display-symbolic'), ('audio', 'Stereo or soundbar', 'audio-speakers-symbolic'),
         ('projector', 'Projector', 'video-single-display-symbolic'), ('ac', 'Air conditioner', 'weather-snow-symbolic')]
CSS = '''
.remote button { font-weight: 600; }
.remote .rocker { background: alpha(currentColor, .08); }
.remote .rocker button { background: none; }
.remote .rocker button:active { background: alpha(currentColor, .2); }
.remote button.power { background: @destructive_bg_color; color: @destructive_fg_color; }
.remote button.red { background: #c01c28; color: white; } .remote button.green { background: #26a269; color: white; }
.remote button.yellow { background: #e5a50a; color: black; } .remote button.blue { background: #1a5fb4; color: white; }
.remote button:active { filter: brightness(1.25); }
.remote button.latched { background: @accent_bg_color; color: @accent_fg_color; }
.remote button.gap { background: none; border: 2px dashed alpha(currentColor, .25); }
.remote .touchpad { background: alpha(currentColor, .08); border-radius: 18px; }
'''


def stem(path):
    return os.path.splitext(os.path.basename(path))[0]


def usable(name):
    return name.lower().endswith(ENDINGS) and not name.startswith('.')


def ir_files(folder):
    """Folders and remotes directly in a folder."""
    dirs, files = [], []
    try:
        entries = sorted(os.scandir(folder), key=lambda e: e.name.lower())
    except OSError:
        entries = []
    for e in entries:
        if e.name.startswith('.'):
            continue
        if e.is_dir():
            dirs.append(e.path)
        elif usable(e.name):
            files.append(e.path)
    return dirs, files


def free_path(folder, name, ending='.ir'):
    base, n = irfile.file_name(name)[:-3], 1
    path = os.path.join(folder, base + ending)
    while os.path.exists(path):
        n += 1
        path = os.path.join(folder, f'{base} ({n}){ending}')
    return path


def remote_body(signals, sender, look=settings.DEFAULTS, touched=lambda: None):
    known, rest = layout.arrange(signals)
    used = set()
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=20, margin_top=16, margin_bottom=48,
                  margin_start=16, margin_end=16, css_classes=['remote'])

    def key(place, *css):
        if place not in known:
            return None
        used.add(place)
        content = layout.text(place) if look['names'] or place not in layout.KNOWN else layout.KNOWN[place][0]
        return Key(known[place], sender, content, css, touched)

    def row(places, *css, spacing=12):
        keys = [k for p in places if (k := key(p, *css, *([p] if p in ('power', 'red', 'green', 'yellow', 'blue') else []), *(['color'] if p in ('red', 'green', 'yellow', 'blue') else [])))]
        if keys:
            line = Adw.WrapBox(child_spacing=spacing, line_spacing=spacing, align=0.5)     # too many for one line go to the next
            for k in keys:
                line.append(k)
            box.append(line)

    row(['power', 'power_on', 'power_off', 'input', 'mute'], 'round')
    rockers = Gtk.Box(spacing=28, halign=Gtk.Align.CENTER)
    for text, a, b in (('Volume', 'vol_up', 'vol_down'), ('Channel', 'ch_up', 'ch_down')):
        if a in known or b in known:
            r = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, css_classes=['rocker'])
            for w in (key(a), Gtk.Label(label=text, css_classes=['caption', 'dim-label']), key(b)):
                if w:
                    r.append(w)
            rockers.append(r)
    if rockers.get_first_child():
        box.append(rockers)
    if any(p in known for p in ('up', 'down', 'left', 'right', 'ok')):
        pad = Gtk.Grid(row_spacing=6, column_spacing=6, halign=Gtk.Align.CENTER)
        for p, x, y in (('up', 1, 0), ('left', 0, 1), ('ok', 1, 1), ('right', 2, 1), ('down', 1, 2)):
            if k := key(p, 'round', *(['suggested-action'] if p == 'ok' else [])):
                pad.attach(k, x, y, 1, 1)
        box.append(pad)
    row(['back', 'home', 'menu', 'exit'], spacing=8)
    row(['info', 'guide'], spacing=8)
    row(['previous', 'rewind', 'play', 'pause', 'forward', 'next'], spacing=4)
    row(['stop', 'record'], spacing=8)
    if any(f'n{n}' in known for n in range(10)):
        pad = Gtk.Grid(row_spacing=8, column_spacing=8, halign=Gtk.Align.CENTER)
        for n in range(10):
            if k := key(f'n{n}', 'round'):
                pad.attach(k, 1 if n == 0 else (n - 1) % 3, 3 if n == 0 else (n - 1) // 3, 1, 1)
        box.append(pad)
    row(['red', 'green', 'yellow', 'blue'])
    rest = [s for p, s in known.items() if p not in used] + rest
    if rest:
        flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, min_children_per_line=look['columns'] or 2,
                           max_children_per_line=look['columns'] or 5, row_spacing=6, column_spacing=6)
        for s in rest:
            flow.append(Key(s, sender, css=['extra'], touched=touched))
        child = flow.get_first_child()
        while child:
            child.set_focusable(False)          # the button inside takes the focus
            child = child.get_next_sibling()
        box.append(flow)
    return Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True,
                              child=Adw.Clamp(maximum_size=560, child=box))


class Window(Adw.ApplicationWindow):
    def __init__(self, app, sender):
        super().__init__(application=app, title='Infrared Remote', default_width=420, default_height=800)
        self.sender = sender
        self.prefs = settings.Settings(CONFIG)
        self.look = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), self.look, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
        self.look.load_from_string(settings.css(self.prefs))
        self.cookie = 0
        self.motor = vibrate.Motor()
        self.bt = btui.Bluetooth(self, REMOTES, PRESETS, OWN_PRESETS)
        self.nav = Adw.NavigationView()
        self.toasts = Adw.ToastOverlay(child=self.nav)
        self.set_content(self.toasts)
        for name, call in (('find', self.find_kind), ('import', self.pick_files), ('import-folder', self.pick_folder),
                           ('settings', self.show_settings), ('trash', self.show_trash),
                           ('bluetooth', self.bt.choose), ('devices', self.bt.show_devices)):
            a = Gio.SimpleAction(name=name)
            a.connect('activate', lambda _a, _p, call=call: call())
            self.add_action(a)
        self.nav.push(self.folder_page(REMOTES))
        self.nav.connect('popped', lambda *_: self.sender.stop())
        self.nav.connect('notify::visible-page', lambda *_: (self.stay_awake(), self.bt.page_changed()))
        self.connect('close-request', lambda *_: self.bt.close())

    def say(self, text):
        self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(text), timeout=4))

    # ---- settings
    def change(self, key, value):
        """Takes effect at once, also for a remote that is open."""
        if self.prefs[key] == value:
            return
        self.prefs[key] = value
        self.store()
        if key in ('size', 'shape', 'columns'):
            self.look.load_from_string(settings.css(self.prefs))
        if key in ('names', 'columns'):
            pages = self.nav.get_navigation_stack()
            for p in (pages.get_item(i) for i in range(pages.get_n_items())):
                if hasattr(p, 'draw'):
                    p.draw()
        elif key == 'awake':
            self.stay_awake()

    def store(self):
        try:
            self.prefs.save()
        except OSError as e:
            self.say(f'The settings could not be saved: {e.strerror}')

    def stay_awake(self):
        want = self.prefs['awake'] and hasattr(self.nav.get_visible_page(), 'draw')
        if want and not self.cookie:
            self.cookie = self.get_application().inhibit(self, Gtk.ApplicationInhibitFlags.IDLE, 'A remote is open')
        elif not want and self.cookie:
            self.get_application().uninhibit(self.cookie)
            self.cookie = 0

    def touched(self):
        how = self.prefs['vibrate']
        if how != 'off' and not self.motor.buzz(how):   # no motor of its own: ask feedbackd, which phone desktops have
            Gio.bus_get(Gio.BusType.SESSION, None, lambda _s, r: Gio.bus_get_finish(r).call(
                'org.sigxcpu.Feedback', '/org/sigxcpu/Feedback', 'org.sigxcpu.Feedback', 'TriggerFeedback',
                GLib.Variant('(ssa{sv}i)', (APP_ID, 'button-pressed', {}, -1)), None, Gio.DBusCallFlags.NONE, 1000, None, None))

    def show_settings(self):
        d = Adw.PreferencesDialog(title='Settings')
        p, buttons, other = Adw.PreferencesPage(), Adw.PreferencesGroup(title='Buttons'), Adw.PreferencesGroup(title='While you use a remote')
        size, value = Adw.ActionRow(title='Size'), Gtk.Label(css_classes=['numeric'], width_chars=5)
        steps = {}

        def resize(by):
            self.change('size', max(settings.SMALLEST, min(settings.LARGEST, self.prefs['size'] + by)))
            value.set_label(f'{self.prefs["size"]} %')
            steps[-10].set_sensitive(self.prefs['size'] > settings.SMALLEST)
            steps[10].set_sensitive(self.prefs['size'] < settings.LARGEST)
        for by, icon, name in ((-10, 'list-remove-symbolic', 'Smaller'), (10, 'list-add-symbolic', 'Larger')):
            steps[by] = Gtk.Button(icon_name=icon, tooltip_text=name, valign=Gtk.Align.CENTER, css_classes=['circular'])
            steps[by].connect('clicked', lambda _b, by=by: resize(by))
        for w in (steps[-10], value, steps[10]):
            size.add_suffix(w)
        resize(0)
        buttons.add(size)

        def choice(group, title, key, values, names, then=lambda: None):
            r = Adw.ComboRow(title=title, model=Gtk.StringList.new(names), selected=values.index(self.prefs[key]))
            r.connect('notify::selected', lambda r, _p: (self.change(key, values[r.get_selected()]), then()))
            group.add(r)

        def switch(group, title, subtitle, key):
            r = Adw.SwitchRow(title=title, subtitle=subtitle, active=self.prefs[key])
            r.connect('notify::active', lambda r, _p: self.change(key, r.get_active()))
            group.add(r)
        choice(buttons, 'Shape', 'shape', ['round', 'square'], ['Round', 'Square'])
        choice(buttons, 'Extra buttons in a row', 'columns', [0, 2, 3, 4, 5], ['As many as fit', '2', '3', '4', '5'])
        switch(buttons, 'Names instead of icons', '', 'names')
        choice(other, 'Vibrate', 'vibrate', list(settings.VIBRATE), ['Off', 'Light', 'Medium', 'Strong'], self.touched)      # lets you feel it
        switch(other, 'Keep the screen on', 'As long as a remote is open', 'awake')
        bluetooth = Adw.PreferencesGroup(title='Bluetooth touchpad')

        def speed(title, key):
            row, label = Adw.ActionRow(title=title), Gtk.Label(css_classes=['numeric'], width_chars=5)

            def faster(by):
                self.change(key, max(30, min(300, self.prefs[key] + by)))
                label.set_label(f'{self.prefs[key]} %')
            for x in (btui.small('list-remove-symbolic', 'Slower', lambda: faster(-10), 'circular'), label, btui.small('list-add-symbolic', 'Faster', lambda: faster(10), 'circular')):
                row.add_suffix(x)
            faster(0)
            bluetooth.add(row)
        speed('Pointer speed', 'pointer')
        speed('Scroll speed', 'scroll')
        switch(bluetooth, 'Natural scrolling', 'The page follows the fingers', 'natural')
        p.add(buttons)
        p.add(other)
        p.add(bluetooth)
        d.add(p)
        d.present(self)

    # ---- favorites
    def inside(self, path):
        return os.path.relpath(path, REMOTES)

    def star(self, path, on):
        self.prefs.star(self.inside(path), on)
        self.store()
        top = self.nav.get_navigation_stack().get_item(0)
        if hasattr(top, 'fill'):
            top.fill()

    def star_button(self, path):
        star = Gtk.ToggleButton(active=self.inside(path) in self.prefs['favorites'], tooltip_text='Favorite')

        def show_star(*_):
            star.set_icon_name('starred-symbolic' if star.get_active() else 'non-starred-symbolic')
        show_star()
        star.connect('toggled', lambda *_: (show_star(), self.star(path, star.get_active())))
        return star

    def free(self, folder, name, ending):
        return free_path(folder, name, ending)

    # ---- the list of remotes
    def folder_page(self, folder):
        top = folder == REMOTES
        dirs, files = ir_files(folder)
        menu = Gio.Menu()
        menu.append('Find an infrared device…', 'win.find')
        menu.append('New Bluetooth remote…', 'win.bluetooth')
        menu.append('Import files…', 'win.import')
        menu.append('Import a folder…', 'win.import-folder')
        more = Gio.Menu()
        more.append('Bluetooth devices', 'win.devices')
        more.append('Trash', 'win.trash')
        more.append('Settings', 'win.settings')
        more = Gtk.MenuButton(icon_name='view-more-symbolic', menu_model=more, tooltip_text='Menu')
        add = Gtk.MenuButton(icon_name='list-add-symbolic', menu_model=menu, tooltip_text='Add a remote')
        if top and not dirs and not files:
            body = status('No remotes yet', 'Find the codes for your device, import .ir files from a Flipper Zero, or use the phone as a Bluetooth keyboard and media remote.',
                          'network-wireless-symbolic', pill('Find a device', self.find_kind, 'suggested-action'),
                          pill('New Bluetooth remote', self.bt.choose), pill('Import .ir files', self.pick_files))
        else:
            body = self.list_body(folder, dirs, files)
        p = page('Infrared Remote' if top else os.path.basename(folder), body, *([more, add] if top else []))
        p.folder = folder
        if hasattr(body, 'fill'):
            p.fill = body.fill
        return p

    def list_body(self, folder, dirs, files):
        search = Gtk.SearchEntry(placeholder_text='Search', margin_top=12, margin_bottom=12)
        lists = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        every = []                                  # (what is searched, path), read when the first letter is typed

        def remote_row(path):
            where = os.path.relpath(os.path.dirname(path), folder)
            return row_for(stem(path), '' if where == '.' else where, 'bluetooth-symbolic' if path.endswith(btfile.EXT) else 'video-display-symbolic', lambda: self.open_remote(path))

        def fill(*_):
            words = search.get_text().lower().replace('_', ' ').split()
            show_dirs, show_files, more = dirs, files, 0
            if words:
                if not every:
                    for root, below, names in os.walk(folder):
                        below[:] = [d for d in below if not d.startswith('.')]
                        every.extend((os.path.join(root, n)[len(folder):].lower().replace('_', ' '), os.path.join(root, n))
                                     for n in names if usable(n))
                    every.sort()
                found = [path for text, path in every if all(w in text for w in words)]
                found.sort(key=lambda path: self.inside(path) not in self.prefs['favorites'])     # favorites first
                show_dirs, show_files, more = [], found[:100], max(0, len(found) - 100)
            while c := lists.get_first_child():
                lists.remove(c)
            stars = [p for f in self.prefs['favorites'] if os.path.exists(p := os.path.join(REMOTES, f))] if folder == REMOTES and not words else []
            if stars:
                box = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=['boxed-list'])
                for f in stars:
                    box.append(remote_row(f))
                for w in (Gtk.Label(label='Favorites', xalign=0, css_classes=['heading'], margin_bottom=8), box,
                          Gtk.Label(label='All remotes', xalign=0, css_classes=['heading'], margin_top=24, margin_bottom=8)):
                    lists.append(w)
            box = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=['boxed-list'])
            for d in show_dirs:
                box.append(row_for(os.path.basename(d), '', 'folder-symbolic', lambda d=d: self.nav.push(self.folder_page(d))))
            for f in show_files:
                box.append(remote_row(f))
            if box.get_first_child():
                lists.append(box)
            text = f'{more} more. Type more letters to narrow it down.' if more else '' if show_dirs or show_files else 'Nothing found.'
            if text:
                lists.append(Gtk.Label(label=text, css_classes=['dim-label'], margin_top=12, wrap=True))
        search.connect('search-changed', fill)
        fill()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, margin_start=12, margin_end=12, margin_bottom=24)
        if dirs or len(files) > 6:
            box.append(search)
        else:
            lists.set_margin_top(12)
        box.append(lists)
        scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True, child=Adw.Clamp(maximum_size=600, child=box))
        scroll.fill = fill
        return scroll

    def refresh(self, *then):
        """Reads the folders again and goes back to the first page, or on to the given remote."""
        self.nav.replace([self.folder_page(REMOTES)])
        for path in then:
            self.open_remote(path)

    # ---- one remote
    def open_remote(self, path):
        if path.endswith(btfile.EXT):
            return self.bt.open(path)
        problems = []
        try:
            signals = irfile.load(path, problems)
        except (OSError, irfile.BadFile) as e:
            self.say(e.strerror if isinstance(e, OSError) else str(e))
            return
        name = stem(path)
        if not signals:
            self.say(f'{name} has no buttons that can be sent.')
            return
        group, menu = Gio.SimpleActionGroup(), Gio.Menu()
        for text, key, call in (('Rename…', 'rename', self.rename), ('Move to trash', 'trash', self.trash)):
            a = Gio.SimpleAction(name=key)
            a.connect('activate', lambda _a, _p, call=call: call(path))
            group.add_action(a)
            menu.append(text, f'remote.{key}')
        menu.append('Settings', 'win.settings')
        star = self.star_button(path)
        make = lambda: remote_body(signals, self.sender, self.prefs, self.touched)
        p = page(name, make(), Gtk.MenuButton(icon_name='view-more-symbolic', menu_model=menu, tooltip_text='Menu'), star)
        p.draw = lambda: p.get_child().set_content(make())
        p.insert_action_group('remote', group)
        self.nav.push(p)
        if problems:
            print(*problems, sep='\n', file=sys.stderr)
            self.say(f'{len(problems)} button{"s" if len(problems) > 1 else ""} left out, the code is not known.')

    def ask_name(self, title, before, done):
        entry = Adw.EntryRow(title='Name', text=before)
        box = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=['boxed-list'])
        box.append(entry)
        d = Adw.AlertDialog(heading=title, extra_child=box, default_response='ok', close_response='cancel')
        d.add_response('cancel', 'Cancel')
        d.add_response('ok', 'Save')
        d.set_response_appearance('ok', Adw.ResponseAppearance.SUGGESTED)
        entry.connect('entry-activated', lambda *_: (done(entry.get_text().strip()), d.force_close()) if entry.get_text().strip() else None)
        d.connect('response', lambda _d, r: done(entry.get_text().strip() or before) if r == 'ok' else None)
        d.present(self)

    def rename(self, path):
        old, ending = os.path.splitext(os.path.basename(path))

        def done(name):
            if name != old:
                new = free_path(os.path.dirname(path), name, ending)
                try:
                    os.rename(path, new)
                except OSError as e:
                    return self.say(e.strerror)
                self.prefs.moved(self.inside(path), self.inside(new))
                self.store()
                self.refresh(new)
        self.ask_name('Rename remote', old, done)

    # ---- the trash
    def trash(self, path):
        try:
            Gio.File.new_for_path(path).trash(None)
        except GLib.Error as e:
            return self.say(e.message)
        self.refresh()                              # the star stays, for the case that the remote comes back
        t = Adw.Toast(title='Moved to the trash.', button_label='Undo', timeout=6)

        def undo(*_):
            if back := next((i for i in trash.items(TRASH, REMOTES) if i.path == path), None):
                self.restore(back)
                self.refresh()
        t.connect('button-clicked', undo)
        self.toasts.add_toast(t)

    def restore(self, item):
        to = item.path
        if os.path.exists(to):
            to = free_path(os.path.dirname(to), stem(to), os.path.splitext(to)[1])
        try:
            trash.restore(item, to)
        except OSError as e:
            return self.say(f'Not restored: {e.strerror}')
        self.say(f'{stem(to)} is back.')

    def show_trash(self):
        empty = Gtk.Button(label='Empty', tooltip_text='Delete all remotes in the trash')
        p = page('Trash', Gtk.Box(), empty)

        def forever(items, text):
            def answer(_d, r):
                if r == 'delete':
                    for i in items:
                        try:
                            trash.delete(i)
                        except OSError as e:
                            self.say(f'Not deleted: {e.strerror}')
                        if not os.path.exists(i.path):
                            self.prefs.moved(self.inside(i.path))
                    self.store()
                    fill()
            d = Adw.AlertDialog(heading='Delete for good?', body=text, default_response='cancel', close_response='cancel')
            d.add_response('cancel', 'Cancel')
            d.add_response('delete', 'Delete')
            d.set_response_appearance('delete', Adw.ResponseAppearance.DESTRUCTIVE)
            d.connect('response', answer)
            d.present(self)

        def back(item):
            self.restore(item)
            fill()
            self.nav.replace([self.folder_page(REMOTES), p])

        def fill():
            items = trash.items(TRASH, REMOTES)
            empty.set_visible(bool(items))
            if not items:
                p.get_child().set_content(status('The trash is empty', 'Remotes that you delete are kept here.', 'user-trash-symbolic'))
                return
            box = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=['boxed-list'], valign=Gtk.Align.START, margin_top=12,
                              margin_start=12, margin_end=12, margin_bottom=24)
            for i in items:
                name, where = stem(i.path), os.path.dirname(self.inside(i.path))
                r = Adw.ActionRow(title=GLib.markup_escape_text(name),
                                  subtitle=GLib.markup_escape_text('\n'.join(filter(None, (where, i.date.replace('T', ' ')[:16])))))
                for icon, tip, call in (('edit-undo-symbolic', 'Restore', lambda _b, i=i: back(i)),
                                        ('edit-delete-symbolic', 'Delete for good', lambda _b, i=i, name=name: forever([i], f'“{name}” can\'t be restored after this.'))):
                    b = Gtk.Button(icon_name=icon, tooltip_text=tip, valign=Gtk.Align.CENTER, css_classes=['flat'])
                    b.connect('clicked', call)
                    r.add_suffix(b)
                box.append(r)
            p.get_child().set_content(Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True, child=Adw.Clamp(maximum_size=600, child=box)))
        empty.connect('clicked', lambda *_: forever(items := trash.items(TRASH, REMOTES), f'{len(items)} remote{"s" if len(items) > 1 else ""} can\'t be restored after this.'))
        fill()
        self.nav.push(p)

    # ---- importing
    def pick_files(self):
        f = Gtk.FileFilter(name='Remotes')
        f.add_pattern('*.ir')
        f.add_pattern('*' + btfile.EXT)
        filters = Gio.ListStore(item_type=Gtk.FileFilter)
        filters.append(f)

        def done(dialog, result):
            try:
                files = dialog.open_multiple_finish(result)
            except GLib.Error:
                return                              # cancelled
            self.import_files([f.get_path() for f in files if f.get_path()])
        Gtk.FileDialog(title='Import remotes', filters=filters).open_multiple(self, None, done)

    def pick_folder(self):
        def done(dialog, result):
            try:
                folder = dialog.select_folder_finish(result)
            except GLib.Error:
                return
            if folder and folder.get_path():
                self.import_folder(folder.get_path())
        Gtk.FileDialog(title='Import a folder with remotes').select_folder(self, None, done)

    def import_files(self, paths):
        made, failed = [], []
        os.makedirs(REMOTES, exist_ok=True)
        for p in paths:
            name, ending = os.path.splitext(os.path.basename(p))
            try:
                if ending == btfile.EXT:
                    btfile.load(p)
                elif not irfile.load(p):
                    raise irfile.BadFile('no usable buttons')
                if os.path.dirname(os.path.realpath(p)) == os.path.realpath(REMOTES):
                    made.append(p)
                    continue
                new = free_path(REMOTES, name, btfile.EXT if ending == btfile.EXT else '.ir')
                shutil.copyfile(p, new)
                made.append(new)
            except (OSError, irfile.BadFile, btfile.BadRemote):
                failed.append(name)
        if made:
            self.refresh(*(made if len(made) == 1 else []))
        if failed:
            self.say(f'Not a usable remote: {", ".join(failed[:3])}' + (f' and {len(failed) - 3} more' if len(failed) > 3 else ''))
        elif len(made) > 1:
            self.say(f'{len(made)} remotes imported.')

    def import_folder(self, folder):
        target = os.path.join(REMOTES, os.path.basename(folder.rstrip('/')) or 'Imported')
        if os.path.realpath(folder) == os.path.realpath(REMOTES) or os.path.realpath(REMOTES).startswith(os.path.realpath(folder) + os.sep):
            return self.say('Choose another folder.')
        if os.path.exists(target):
            return self.say(f'There is already a folder called {os.path.basename(target)}.')
        n = 0
        try:
            for root, dirs, names in os.walk(folder):
                dirs[:] = [d for d in dirs if not d.startswith('.')]
                for name in names:
                    if usable(name) and n < 50000:
                        to = os.path.join(target, os.path.relpath(root, folder))
                        os.makedirs(to, exist_ok=True)
                        shutil.copyfile(os.path.join(root, name), os.path.join(to, name))
                        n += 1
        except OSError as e:
            self.say(f'Stopped after {n} files: {e.strerror}')
        self.refresh()
        self.say(f'{n} files imported.' if n else 'There are no remotes in this folder.')

    # ---- finding a device
    def find_kind(self):
        box = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=['boxed-list'], valign=Gtk.Align.START, margin_top=12,
                          margin_start=12, margin_end=12)
        for key, name, icon in KINDS:
            box.append(row_for(name, '', icon, lambda key=key, name=name: self.find_button(key, name)))
        self.nav.push(page('What is it?', Adw.Clamp(maximum_size=600, child=box)))

    def find_button(self, kind, title):
        try:
            library = irfile.load(os.path.join(LIBRARY, kind + '.ir'))
        except (OSError, irfile.BadFile) as e:
            return self.say(f'The code library is missing: {e}')
        names = list(dict.fromkeys(s.name for s in library))
        box = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=['boxed-list'], valign=Gtk.Align.START, margin_top=12)
        for n in names:
            seen, codes = set(), []
            for s in library:
                if s.name == n and s.code() not in seen:
                    seen.add(s.code())
                    codes.append(s)
            text = {'Cool_hi': 'Cool, high fan', 'Cool_lo': 'Cool, low fan', 'Heat_hi': 'Heat, high fan', 'Heat_lo': 'Heat, low fan',
                    'Dh': 'Dehumidify', 'Vol_up': 'Volume up', 'Vol_dn': 'Volume down', 'Ch_next': 'Next channel',
                    'Ch_prev': 'Previous channel'}.get(n, layout.nice(n))
            box.append(row_for(text, f'{len(codes)} codes', 'media-playback-start-symbolic',
                               lambda codes=codes, text=text: self.search_page(title, text, codes, library)))
        hint = Gtk.Label(label='Choose a button. The phone then sends the code of one device after the other, until yours reacts.\n\n'
                               '“Power” works best while the device is off.', wrap=True, xalign=0, css_classes=['dim-label'], margin_top=12)
        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, margin_start=12, margin_end=12, margin_bottom=24)
        body.append(hint)
        body.append(box)
        self.nav.push(page(title, Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, child=Adw.Clamp(maximum_size=600, child=body))))

    def search_page(self, kind, button, codes, library):
        bar = Gtk.ProgressBar(margin_top=12)
        count = Gtk.Label(css_classes=['title-2', 'numeric'])
        state = {'i': -1, 'on': False}
        stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)

        def step(i):                                # comes from the sending thread
            def show():
                state['i'] = i
                bar.set_fraction((i + 1) / len(codes))
                count.set_label(f'{i + 1} of {len(codes)}')
                return False
            GLib.idle_add(show)

        def end(stopped):
            def show():
                state['on'] = False
                if not stopped:
                    choices(True)
                return False
            GLib.idle_add(show)

        def start(first):
            state['on'] = True
            stack.set_visible_child_name('run')
            self.sender.try_all(codes[first:], 0.35, lambda i: step(first + i), end)

        def reacted():
            self.sender.stop()
            choices(False)

        def choices(finished):
            """The device may have reacted to one of the last codes, so they can be tried one by one."""
            old = stack.get_child_by_name('pick')
            if old:
                stack.remove(old)
            i = state['i']
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin_start=12, margin_end=12, margin_top=12, margin_bottom=24)
            box.append(Gtk.Label(wrap=True, xalign=0, label='All codes have been sent. If your device reacted near the end, try the last ones again.'
                                 if finished else 'It was one of these. Try them again, the most likely one is first.'))
            recent = [codes[k] for k in range(i, max(-1, i - 6), -1)]
            rows = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=['boxed-list'])
            for s in recent:
                n = len(irfile.device_of(library, s))
                r = Adw.ActionRow(title=GLib.markup_escape_text(s.protocol or 'Recorded signal'), subtitle=f'{n} button{"s" if n > 1 else ""}')
                for text, call, css in (('Try', lambda _b, s=s: self.sender.tap(s), []),
                                        ('Use', lambda _b, s=s: self.keep(kind, irfile.device_of(library, s)), ['suggested-action'])):
                    b = Gtk.Button(label=text, valign=Gtk.Align.CENTER, css_classes=css)
                    b.connect('clicked', call)
                    r.add_suffix(b)
                rows.append(r)
            box.append(rows)
            if not finished and i + 1 < len(codes):
                box.append(pill('None of these, go on', lambda: start(i + 1)))
            else:
                box.append(pill('Start again', lambda: start(0)))
            stack.add_named(Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, child=Adw.Clamp(maximum_size=600, child=box)), 'pick')
            stack.set_visible_child_name('pick')

        run = status(f'Trying “{button}”', "Point the phone's top edge at the device.", 'network-wireless-symbolic', count, bar,
                     pill('It reacted', reacted, 'suggested-action'))
        stack.add_named(run, 'run')
        self.nav.push(page(kind, stack))
        start(0)

    def keep(self, kind, signals):
        def done(name):
            os.makedirs(REMOTES, exist_ok=True)
            path = free_path(REMOTES, name)
            try:
                irfile.save(path, signals)
            except OSError as e:
                return self.say(e.strerror)
            self.refresh(path)
        self.ask_name('Name of the remote', kind, done)


class App(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_OPEN)
        self.sender = None

    def do_startup(self):
        Adw.Application.do_startup(self)
        css = Gtk.CssProvider()
        css.load_from_string(CSS)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.sender = transmit.Transmitter(lambda text: GLib.idle_add(self.error, text))

    def error(self, text):
        if w := self.get_active_window():
            w.say(text)
        return False

    def window(self):
        return self.get_active_window() or Window(self, self.sender)

    def do_activate(self):
        self.window().present()

    def do_open(self, files, _n, _hint):
        w = self.window()
        w.present()
        w.import_files([f.get_path() for f in files if f.get_path()])


def main():
    GLib.set_application_name('Infrared Remote')
    return App().run(sys.argv)
