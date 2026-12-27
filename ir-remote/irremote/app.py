# SPDX-License-Identifier: GPL-3.0-or-later
"""The window of Infrared Remote."""
import os
import shutil
import sys

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango     # noqa: E402

from . import irfile, layout, transmit                          # noqa: E402

APP_ID = 'io.github.sweetdebian.InfraredRemote'
HERE = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
LIBRARY = os.path.join(HERE, 'library')
REMOTES = os.path.join(GLib.get_user_data_dir(), 'infrared-remote')
KINDS = [('tv', 'TV', 'video-display-symbolic'), ('audio', 'Stereo or soundbar', 'audio-speakers-symbolic'),
         ('projector', 'Projector', 'video-single-display-symbolic'), ('ac', 'Air conditioner', 'weather-snow-symbolic')]
HOLD_MS = 120           # shorter touches may be the start of scrolling
CSS = '''
.remote button { min-height: 56px; min-width: 56px; font-weight: 600; }
.remote button.round { border-radius: 999px; min-height: 64px; min-width: 64px; }
.remote .rocker { border-radius: 32px; background: alpha(currentColor, .08); }
.remote .rocker button { background: none; min-height: 64px; min-width: 76px; border-radius: 32px; }
.remote .rocker button:active { background: alpha(currentColor, .2); }
.remote button.power { background: @destructive_bg_color; color: @destructive_fg_color; }
.remote button.red { background: #c01c28; } .remote button.green { background: #26a269; }
.remote button.yellow { background: #e5a50a; } .remote button.blue { background: #1a5fb4; }
.remote button:active { filter: brightness(1.25); }
'''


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
        elif e.name.lower().endswith('.ir'):
            files.append(e.path)
    return dirs, files


def free_path(folder, name):
    base, n = irfile.file_name(name)[:-3], 1
    path = os.path.join(folder, base + '.ir')
    while os.path.exists(path):
        n += 1
        path = os.path.join(folder, f'{base} ({n}).ir')
    return path


class Key(Gtk.Button):
    """A button of the remote. A short touch sends once, holding it goes on sending."""

    def __init__(self, signal, sender, content='', css=()):
        super().__init__(hexpand=False, css_classes=list(css))
        name = layout.nice(signal.name)
        if content.endswith('-symbolic'):
            self.set_child(Gtk.Image(icon_name=content, pixel_size=24))
        else:
            self.set_child(Gtk.Label(label=content or name, ellipsize=Pango.EllipsizeMode.END, wrap=True, lines=2,
                                     wrap_mode=Pango.WrapMode.WORD_CHAR, justify=Gtk.Justification.CENTER))
        self.set_tooltip_text(name)
        self.update_property([Gtk.AccessibleProperty.LABEL], [name])
        self.signal, self.sender, self.timer, self.sent = signal, sender, 0, False
        self.connect('state-flags-changed', self._state)
        self.connect('clicked', self._clicked)
        self.connect('unmap', lambda *_: self._let_go())

    def _state(self, _w, before):
        now = bool(self.get_state_flags() & Gtk.StateFlags.ACTIVE)
        if now == bool(before & Gtk.StateFlags.ACTIVE):
            return
        if now:
            self.sent = False
            self.timer = GLib.timeout_add(HOLD_MS, self._hold)
        else:
            self._let_go()

    def _hold(self):
        self.timer, self.sent = 0, True
        self.sender.press(self.signal)
        return False

    def _let_go(self):
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0
        self.sender.release()

    def _clicked(self, _w):
        if not self.sent:
            self.sender.tap(self.signal)
        self.sent = False


def remote_body(signals, sender):
    known, rest = layout.arrange(signals)
    used = set()
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=20, margin_top=16, margin_bottom=24,
                  margin_start=16, margin_end=16, css_classes=['remote'])

    def key(place, *css):
        if place not in known:
            return None
        used.add(place)
        return Key(known[place], sender, layout.KNOWN[place][0] if place in layout.KNOWN else place[1:], css)

    def row(places, *css, spacing=12):
        keys = [k for p in places if (k := key(p, *css, *([p] if p in ('power', 'red', 'green', 'yellow', 'blue') else [])))]
        if keys:
            line = Gtk.Box(spacing=spacing, halign=Gtk.Align.CENTER)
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
        flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, min_children_per_line=2,
                           max_children_per_line=5, row_spacing=6, column_spacing=6)
        for s in rest:
            flow.append(Key(s, sender))
        child = flow.get_first_child()
        while child:
            child.set_focusable(False)          # the button inside takes the focus
            child = child.get_next_sibling()
        box.append(flow)
    return Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True,
                              child=Adw.Clamp(maximum_size=560, child=box))


def page(title, body, *buttons, tag=None):
    view = Adw.ToolbarView(content=body)
    bar = Adw.HeaderBar()
    for b in buttons:
        bar.pack_end(b)
    view.add_top_bar(bar)
    p = Adw.NavigationPage(title=title, child=view)
    if tag:
        p.set_tag(tag)
    return p


def status(title, text, icon, *buttons):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, halign=Gtk.Align.CENTER)
    for b in buttons:
        box.append(b)
    return Adw.StatusPage(title=title, description=GLib.markup_escape_text(text), icon_name=icon, child=box)


def pill(text, action, *css):
    b = Gtk.Button(label=text, css_classes=['pill', *css])
    b.connect('clicked', lambda *_: action())
    return b


def row_for(title, subtitle, icon, action):
    r = Adw.ActionRow(title=GLib.markup_escape_text(title), subtitle=GLib.markup_escape_text(subtitle), activatable=True)
    r.add_prefix(Gtk.Image(icon_name=icon))
    r.add_suffix(Gtk.Image(icon_name='go-next-symbolic'))
    r.connect('activated', lambda *_: action())
    return r


class Window(Adw.ApplicationWindow):
    def __init__(self, app, sender):
        super().__init__(application=app, title='Infrared Remote', default_width=420, default_height=800)
        self.sender = sender
        self.nav = Adw.NavigationView()
        self.toasts = Adw.ToastOverlay(child=self.nav)
        self.set_content(self.toasts)
        for name, call in (('find', self.find_kind), ('import', self.pick_files), ('import-folder', self.pick_folder)):
            a = Gio.SimpleAction(name=name)
            a.connect('activate', lambda _a, _p, call=call: call())
            self.add_action(a)
        self.nav.push(self.folder_page(REMOTES))
        self.nav.connect('popped', lambda *_: self.sender.stop())

    def say(self, text):
        self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(text), timeout=4))

    # ---- the list of remotes
    def folder_page(self, folder):
        top = folder == REMOTES
        dirs, files = ir_files(folder)
        menu = Gio.Menu()
        menu.append('Find a device…', 'win.find')
        menu.append('Import .ir files…', 'win.import')
        menu.append('Import a folder…', 'win.import-folder')
        add = Gtk.MenuButton(icon_name='list-add-symbolic', menu_model=menu, tooltip_text='Add a remote')
        if top and not dirs and not files:
            body = status('No remotes yet', 'Find the codes for your device, or import .ir files from a Flipper Zero.',
                          'network-wireless-symbolic', pill('Find a device', self.find_kind, 'suggested-action'),
                          pill('Import .ir files', self.pick_files))
        else:
            body = self.list_body(folder, dirs, files)
        p = page('Infrared Remote' if top else os.path.basename(folder), body, *([add] if top else []))
        p.folder = folder
        return p

    def list_body(self, folder, dirs, files):
        search = Gtk.SearchEntry(placeholder_text='Search', margin_top=12, margin_bottom=12)
        lists = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)

        def fill(*_):
            words = search.get_text().lower().split()
            show_dirs, show_files, more = dirs, files, 0
            if words:
                show_dirs, found = [], []
                for root, _d, names in os.walk(folder):
                    for n in names:
                        path = os.path.join(root, n)
                        if n.lower().endswith('.ir') and all(w in os.path.relpath(path, folder).lower() for w in words):
                            found.append(path)
                show_files, more = sorted(found)[:200], max(0, len(found) - 200)
            while c := lists.get_first_child():
                lists.remove(c)
            box = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=['boxed-list'])
            for d in show_dirs:
                box.append(row_for(os.path.basename(d), '', 'folder-symbolic', lambda d=d: self.nav.push(self.folder_page(d))))
            for f in show_files:
                where = os.path.relpath(os.path.dirname(f), folder)
                box.append(row_for(os.path.basename(f)[:-3], '' if where == '.' else where, 'video-display-symbolic',
                                   lambda f=f: self.open_remote(f)))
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
        return Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True, child=Adw.Clamp(maximum_size=600, child=box))

    def refresh(self, *then):
        """Reads the folders again and goes back to the first page, or on to the given remote."""
        self.nav.replace([self.folder_page(REMOTES)])
        for path in then:
            self.open_remote(path)

    # ---- one remote
    def open_remote(self, path):
        problems = []
        try:
            signals = irfile.load(path, problems)
        except (OSError, irfile.BadFile) as e:
            self.say(e.strerror if isinstance(e, OSError) else str(e))
            return
        name = os.path.basename(path)[:-3]
        if not signals:
            self.say(f'{name} has no buttons that can be sent.')
            return
        group, menu = Gio.SimpleActionGroup(), Gio.Menu()
        for text, key, call in (('Rename…', 'rename', self.rename), ('Move to trash', 'trash', self.trash)):
            a = Gio.SimpleAction(name=key)
            a.connect('activate', lambda _a, _p, call=call: call(path))
            group.add_action(a)
            menu.append(text, f'remote.{key}')
        p = page(name, remote_body(signals, self.sender), Gtk.MenuButton(icon_name='view-more-symbolic', menu_model=menu, tooltip_text='Menu'))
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
        old = os.path.basename(path)[:-3]

        def done(name):
            if name != old:
                new = free_path(os.path.dirname(path), name)
                try:
                    os.rename(path, new)
                except OSError as e:
                    return self.say(e.strerror)
                self.refresh(new)
        self.ask_name('Rename remote', old, done)

    def trash(self, path):
        try:
            Gio.File.new_for_path(path).trash(None)
        except GLib.Error as e:
            return self.say(e.message)
        self.refresh()
        self.say('Moved to the trash.')

    # ---- importing
    def pick_files(self):
        f = Gtk.FileFilter(name='Flipper Zero infrared files')
        f.add_pattern('*.ir')
        filters = Gio.ListStore(item_type=Gtk.FileFilter)
        filters.append(f)

        def done(dialog, result):
            try:
                files = dialog.open_multiple_finish(result)
            except GLib.Error:
                return                              # cancelled
            self.import_files([f.get_path() for f in files if f.get_path()])
        Gtk.FileDialog(title='Import .ir files', filters=filters).open_multiple(self, None, done)

    def pick_folder(self):
        def done(dialog, result):
            try:
                folder = dialog.select_folder_finish(result)
            except GLib.Error:
                return
            if folder and folder.get_path():
                self.import_folder(folder.get_path())
        Gtk.FileDialog(title='Import a folder with .ir files').select_folder(self, None, done)

    def import_files(self, paths):
        made, failed = [], []
        os.makedirs(REMOTES, exist_ok=True)
        for p in paths:
            name = os.path.splitext(os.path.basename(p))[0]
            try:
                if not irfile.load(p):
                    raise irfile.BadFile('no usable buttons')
                if os.path.dirname(os.path.realpath(p)) == os.path.realpath(REMOTES):
                    made.append(p)
                    continue
                new = free_path(REMOTES, name)
                shutil.copyfile(p, new)
                made.append(new)
            except (OSError, irfile.BadFile):
                failed.append(name)
        if made:
            self.refresh(*(made if len(made) == 1 else []))
        if failed:
            self.say(f'Not a usable .ir file: {", ".join(failed[:3])}' + (f' and {len(failed) - 3} more' if len(failed) > 3 else ''))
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
                    if name.lower().endswith('.ir') and n < 50000:
                        to = os.path.join(target, os.path.relpath(root, folder))
                        os.makedirs(to, exist_ok=True)
                        shutil.copyfile(os.path.join(root, name), os.path.join(to, name))
                        n += 1
        except OSError as e:
            self.say(f'Stopped after {n} files: {e.strerror}')
        self.refresh()
        self.say(f'{n} files imported.' if n else 'There are no .ir files in this folder.')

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
