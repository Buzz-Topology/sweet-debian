#!/usr/bin/python3
"""Bluetooth remotes on a hidden screen with a pretend BlueZ and TV: test_app.sh FOLDER test_bluetooth.py. The real Bluetooth is not touched.
With INFRARED_SERVICE=1 the keyboard is held by the service in bluetooth-service/, and the TV asks for the keys only once, like Android.
The pretend devices are described in fake_bluez.py. PART=1, 2, 3 or 4 does a part of it, so that they can run at the same time."""
import atexit, json, os, shutil, subprocess, sys, tempfile
out = sys.argv[1]; here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(here, '..'))
os.environ['XDG_DATA_HOME'] = os.environ['XDG_CONFIG_HOME'] = tempfile.mkdtemp(dir=os.path.expanduser('~/.cache'), prefix='test-infrared-')
os.environ['DBUS_SYSTEM_BUS_ADDRESS'] = os.environ['DBUS_SESSION_BUS_ADDRESS']
atexit.register(shutil.rmtree, os.environ['XDG_DATA_HOME'])
SERVICE = bool(os.environ.get('INFRARED_SERVICE')); run_dir = os.environ['XDG_RUNTIME_DIR']; air = [run_dir + '/air'] if SERVICE else []
fake = subprocess.Popen([sys.executable, '-B', os.path.join(here, 'fake_bluez.py'), *air]); atexit.register(fake.kill)
from irremote import app, bluetooth, btfile, btui, hid, settings
bluetooth.SERVICE = run_dir + '/keys'
from gi.repository import Adw, Gio, GLib, Gtk, Graphene
bus = Gio.bus_get_sync(Gio.BusType.SESSION)
CODES = {v: k for g in (hid.KEYS,) for k, v in g.items()}; MEDIA = {v: k for k, v in hid.CONSUMER.items()}; MODS = {v: k for k, v in hid.MODIFIERS.items()}


def wait(ms):
    loop = GLib.MainLoop(); GLib.timeout_add(ms, loop.quit); loop.run()


def until(true, what='', ms=12000):
    end = GLib.get_monotonic_time() + ms * 1000
    while not true():
        assert GLib.get_monotonic_time() < end, (what or 'took too long', log()[-12:]); wait(50)


running = []


def service():
    s = subprocess.Popen([sys.executable, '-B', os.path.join(here, 'fake_service.py'), run_dir]); atexit.register(s.kill); running.append(s); wait(900)


def no_service():
    running.pop().kill(); os.unlink(run_dir + '/keys')


def do(what, ms=700 if SERVICE else 400):
    bus.call_sync('org.bluez', '/test', 'test.Control', 'Do', GLib.Variant('(s)', (what,)), None, 0, 3000, None); wait(ms)


def log():
    return json.loads(bus.call_sync('org.bluez', '/test', 'test.Control', 'Log', None, None, 0, 3000, None).unpack()[0])


def heard(times=False, who='report'):
    """What a TV understands: 'Ctrl+C down', 'up' ..."""
    o = []
    for x in log():
        if x[0] != who: continue
        d = bytes.fromhex(x[2]); n = x[1]
        if n == 'report1': t = '+'.join([m for b, m in MODS.items() if d[0] & b] + [CODES[k] for k in d[2:] if k]) or 'up'
        elif n == 'report2': t = MEDIA[int.from_bytes(d, 'little')] if any(d) else 'media up'
        elif n == 'report3': t = ('mouse', d[0], int.from_bytes(d[1:3], 'little', signed=True), int.from_bytes(d[3:5], 'little', signed=True), int.from_bytes(d[5:6], 'little', signed=True))
        else: t = (n, d.hex())
        o.append((t, x[3]) if times else t)
    return o


def all_of(w, kind):
    found, c = ([w] if isinstance(w, kind) else []), w.get_first_child()
    while c:
        if c.get_mapped(): found += all_of(c, kind)
        c = c.get_next_sibling()
    return found


def shot(w, name):
    wait(600); p = Gtk.WidgetPaintable.new(w); s = Gtk.Snapshot(); p.snapshot(s, w.get_width(), w.get_height())
    w.get_native().get_renderer().render_texture(s.to_node(), None).save_to_png(os.path.join(out, name + '.png'))


def find(w, text):
    f = [b for b in all_of(w, Gtk.Button) if text in (b.get_label(), b.get_tooltip_text())]
    assert f, f'no button "{text}": {[b.get_label() or b.get_tooltip_text() for b in all_of(w, Gtk.Button)]}'
    return f[0]


def press(w, text, ms=350):
    b = find(w, text); assert b.is_sensitive(), text; b.emit('clicked'); wait(ms)


def row(w, text):
    [r for r in all_of(w, Adw.ActionRow) if r.get_title() == text][0].emit('activated'); wait(450)


def answer(w, r):
    d = w.get_visible_dialog(); d.emit('response', r); d.force_close(); wait(500)


def run(a):
    if SERVICE: service()
    w = a.window(); w.set_default_size(405, 860); w.present(); wait(500); assert w.bt.kb is None, 'Bluetooth is only used when it is needed'
    w.bt.choose(); shot(w, 'b1-presets'); titles = [r.get_title() for r in all_of(w, Adw.ActionRow)]; assert titles[0] == 'Empty' and len(titles) == 8, titles
    row(w, 'TV box'); answer(w, 'ok'); tv = os.path.join(app.REMOTES, 'TV box.btremote'); assert os.path.exists(tv); shot(w, 'b2-tv-waiting')
    l = log(); adv = [x[1] for x in l if x[0] == 'advert']; assert adv and adv[-1]['Discoverable'] is False and adv[-1]['ServiceUUIDs'][0][4:8] == '1812' and 20 <= adv[-1]['MinInterval'] <= adv[-1]['MaxInterval'] <= 50, l
    assert not [x for x in l if x[0] in ('set', 'RegisterAgent')], 'nobody can pair without being asked'
    w.bt.show_devices(); wait(400); press(w, 'Pair a new device'); shot(w, 'b3-pairing'); l = log()
    assert ['set', 'Pairable', True] in l and ['RegisterAgent'] in l and [x for x in l if x[0] == 'advert'][-1][1]['Discoverable'] is True, l
    do('pair'); shot(w, 'b4-question'); d = w.get_visible_dialog(); assert '004711' in d.get_body(), d.get_body(); log(); answer(w, 'yes'); until(lambda: not w.bt.kb.pairing, 'pairing does not end'); wait(400); l = log()
    assert ['paired'] in l and ['map', hid.REPORT_MAP.hex()] in l and ['set', 'Pairable', False] in l and ['UnregisterAgent'] in l, l
    assert w.prefs['hosts'] == ['00:11:22:33:44:55'] and w.bt.kb.advert is None; shot(w, 'b5-connected'); w.nav.pop(); wait(500); shot(w, 'b6-tv')
    print('pairing: right', flush=True)
    for n, part in (('1', using), ('2', making), ('3', two), ('4', one)):
        if n in os.environ.get('PART', '1234'): part(w, tv)
    print('done', flush=True); a.quit()


def using(w, tv):
    # a short touch, a long one
    k = {k.signal.name: k for k in all_of(w, app.Key)}; act = Gtk.StateFlags.ACTIVE; heard()
    k['OK'].emit('clicked'); k['Volume up'].emit('clicked'); wait(300); h = heard(); assert h == ['Enter', 'up', 'Volume up', 'media up'], h
    k['Left'].set_state_flags(act, False); wait(600); h = heard(); assert h == ['Left'], h; k['Left'].unset_state_flags(act); k['Left'].emit('clicked'); wait(200); h = heard(); assert h == ['up'], h
    k['Up'].set_state_flags(act, False); k['Right'].set_state_flags(act, False); wait(250); k['Up'].unset_state_flags(act); wait(50); h = heard(); assert h[-1] == 'Right' and len(h) == 3, h
    w.nav.pop(); wait(400); h = heard(); assert h == ['up'], ('a key hangs after leaving the page', h); w.open_remote(tv); wait(400)
    e = all_of(w, Gtk.Entry)[0]; e.set_text('Hi 5!'); wait(500); h = [x for x in heard() if x != 'up']; assert h == ['Shift+H', 'I', 'Space', '5', 'Shift+1'], h
    e.set_text('Hi 6ü'); wait(500); h = [x for x in heard() if x != 'up']; assert h == ['Backspace', 'Backspace', '6'], h; e.emit('activate'); wait(200); h = [x for x in heard() if x != 'up']; assert h == ['Enter'] and not e.get_text(), h
    print('keys and typing: right')
    # keyboard with keys that stay down, touchpad
    w.bt.choose(); wait(400); row(w, 'Keyboard'); answer(w, 'ok'); k = {k.signal.name: k for k in all_of(w, app.Key)}; heard()
    k['Shift'].emit('clicked'); wait(80); assert k['Shift'].has_css_class('latched'); shot(w, 'b7-keyboard'); k['A'].emit('clicked'); wait(200); k['A'].emit('clicked'); wait(200)
    h = heard(); assert h == ['Shift', 'Shift+A', 'up', 'A', 'up'] or h == ['Shift', 'Shift+A', 'Shift', 'up', 'A', 'up'], h; assert not k['Shift'].has_css_class('latched')
    k['Ctrl'].emit('clicked'); k['Alt'].emit('clicked'); k['Del'].emit('clicked'); wait(250); h = heard(); assert 'Ctrl+Alt+Delete' in h and h[-1] == 'up', h
    w.bt.choose(); wait(400); row(w, 'Touchpad'); answer(w, 'ok'); shot(w, 'b8-touchpad'); heard(); t = all_of(w, btui.Touchpad)[0]; f = t.fingers.touch       # real touches: test_touch.py
    f('down', 1, 0, 0)
    for i in range(1, 41): f('move', 1, i * 3, -i); wait(2)
    f('up', 1); wait(200); h = heard(); x, y = sum(m[2] for m in h), sum(m[3] for m in h); assert 150 < x < 260 and -100 < y < -45 and len(h) < 40 and not any(m[1] for m in h), (x, y, len(h))
    f('down', 1, 0, 0); f('up', 1); wait(350); h = heard(); assert [m[1] for m in h] == [1, 0], h
    f('down', 1, 0, 0); f('down', 2, 50, 0); f('up', 1); f('up', 2); wait(300); h = heard(); assert [m[1] for m in h] == [2, 0], ('two fingers are a right click only', h)
    k = {k.signal.name: k for k in all_of(w, app.Key)}; k['Left click'].set_state_flags(act, False); wait(200); w.bt.sender.rest = [0.0] * 4; w.bt.sender.move(9, 9); wait(60); k['Left click'].unset_state_flags(act); wait(100); h = heard(); assert h == [('mouse', 1, 0, 0, 0), ('mouse', 1, 9, 9, 0), ('mouse', 0, 0, 0, 0)], ('dragging', h)
    print('keyboard and touchpad: right')
    # disconnected, Bluetooth off
    do('disconnect'); assert w.bt.kb.state() == 'waiting' and w.bt.kb.advert is False; do('connect'); assert w.bt.kb.state() == 'ready'; do('off'); assert w.bt.kb.state() == 'off'; shot(w, 'b9-off'); log(); do('on'); do('connect'); assert w.bt.kb.state() == 'ready'
    if SERVICE: l = [x[0] for x in log() if x[0] in ('calm', 'advert')]; assert l == ['calm', 'advert'], ('the speed is set before the phone becomes visible', l)
    # the app is closed and opened again: the TV does not ask for the keys again
    if SERVICE:
        w.bt.kb.close(); wait(300); w.bt.kb.send(1, bytes(8)); log(); assert not w.bt.kb.service; w.bt.page_changed(); wait(900); assert w.bt.kb.state() == 'ready'
        w.bt.sender.tap(btfile.Button('', '', ['A'])); wait(200); h = heard(); assert h == ['A', 'up'], ('after opening the app again', h)
        k['Left click'].set_state_flags(act, False); wait(200); w.bt.kb._leave_service(); wait(300); h = heard(); assert h[-1] == ('mouse', 0, 0, 0, 0), ('nothing stays pressed', h); k['Left click'].unset_state_flags(act)
        w.bt.kb._update(); wait(300); assert w.bt.kb.service; log(); no_service(); wait(600); l = log()         # and the service again, with the TV connected
        assert w.bt.kb.away and w.bt.kb.advert is None and not [x for x in l if x[0] in ('advert', 'RegisterApplication')], ('not visible without the keyboard', l)
        service(); until(lambda: w.bt.kb.preparing(), 'the TV does not come back'); wait(300); shot(w, 'b10-preparing'); assert [b for b in all_of(w, Gtk.Label) if 'getting ready' in b.get_label()]
        until(w.bt.kb.ready, 'the TV does not get ready'); l = [x[:2] if x[0] == 'RegisterApplication' else x[0] for x in log()]; assert l[0] == 'Disconnect' and ['RegisterApplication', 'nobody there'] in l, l
        assert l.index('advert') > l.index(['RegisterApplication', 'nobody there']) and l.count('Disconnect') == 2, l
        heard(); w.bt.sender.tap(btfile.Button('', '', ['B'])); wait(200); h = heard(); assert h == ['B', 'up'], ('after a restart of the service', h); print('closing and opening: right', flush=True)


def making(w, tv):
    # the editor: a new remote from nothing
    w.bt.choose(); wait(400); row(w, 'Empty'); d = w.get_visible_dialog(); all_of(d, Adw.EntryRow)[0].set_text('Mine'); answer(w, 'ok'); mine = os.path.join(app.REMOTES, 'Mine.btremote'); shot(w, 'e1-empty')
    all_of(w, Gtk.Button); [b for b in all_of(w, Gtk.Button) if b.get_tooltip_text() == 'Empty'][0].emit('clicked'); wait(450); press(w, 'Add a key'); shot(w, 'e2-key')
    f = [t for t in all_of(w, Gtk.ToggleButton) if t.get_label() == 'Ctrl'][0]; f.set_active(True); press(w, 'C'); press(w, 'Done'); assert btfile.load(mine)[0].buttons[0].send == ['Ctrl+C']
    [r for r in all_of(w, Adw.EntryRow)][0].set_text('Copy'); wait(100); press(w, 'Wider'); row(w, 'Icon'); shot(w, 'e3-icons'); press(w, 'edit copy'); wait(300); all_of(w, Adw.ComboRow)[0].set_selected(3); wait(200); shot(w, 'e4-button')
    b = btfile.load(mine)[0].buttons[0]; assert (b.name, b.width, b.icon, b.color) == ('Copy', 2, 'edit-copy-symbolic', 'green'), b
    press(w, 'Add a pause'); answer(w, 'ok'); press(w, 'Add a text'); d = w.get_visible_dialog(); all_of(d, Adw.EntryRow)[0].set_text('ls'); all_of(d, Adw.SwitchRow)[0].set_active(True); answer(w, 'ok')
    assert btfile.load(mine)[0].buttons[0].send == ['Ctrl+C', {'wait': 300}, {'text': 'ls\n'}]; shot(w, 'e5-steps'); press(w, 'To the right'); assert btfile.load(mine)[0].buttons[1].name == 'Copy'; w.nav.pop(); wait(450)
    press(w, 'Add a touchpad'); press(w, 'Add buttons'); press(w, 'Add a typing field'); shot(w, 'e6-editor'); assert len(btfile.load(mine)) == 4; press(w, 'Undo'); press(w, 'Undo'); assert len(btfile.load(mine)) == 2
    m = [b for b in all_of(w, Gtk.MenuButton) if b.get_tooltip_text() == 'Change this row']; assert m[0].activate_action('row.down', None); wait(300); assert btfile.load(mine)[0].touchpad
    m = [b for b in all_of(w, Gtk.MenuButton) if b.get_tooltip_text() == 'Change this row']; assert m[0].activate_action('row.gestures', None); wait(400); shot(w, 'e7-gestures'); own = lambda: btfile.load(mine)[0].gestures; assert not own()
    [r for r in all_of(w, Adw.ActionRow) if r.get_title() == 'Swipe up'][0].emit('activated'); wait(450); press(w, 'Home'); press(w, 'Done') if [b for b in all_of(w, Gtk.Button) if b.get_label() == 'Done'] else None; wait(300); assert own() == {'up3': ['Home']}, own()
    find(w, 'Send nothing').emit('clicked'); wait(300); assert own() == {'up3': ['Home'], 'tap2': []}, own(); shot(w, 'e8-gestures'); press(w, 'Restore the usual gestures'); assert not own(); w.nav.pop(); wait(400)
    m = [b for b in all_of(w, Gtk.MenuButton) if b.get_tooltip_text() == 'Change this row']; assert m[0].activate_action('row.delete', None); wait(300); r = btfile.load(mine); assert len(r) == 1 and r[0].buttons
    w.nav.pop(); wait(500); heard(); k = {k.signal.name: k for k in all_of(w, app.Key)}; assert list(k) == ['Copy'], list(k); shot(w, 'e7-mine'); k['Copy'].emit('clicked'); wait(900); h = heard(True); t_ = [t for t, _ in h if t != 'up']
    assert t_ == ['Ctrl+C', 'L', 'S', 'Enter'], h; assert h[2][1] - h[1][1] >= 295, 'the pause'
    # every preset fits, also with the largest buttons
    for size in (70, 150, 160):
        w.prefs.update(size=size); w.look.load_from_string(settings.css(w.prefs))
        for names in (False, True):
            for f in sorted(os.listdir(app.PRESETS)):
                b = btui.body(btfile.load(os.path.join(app.PRESETS, f)), w.bt.sender, w.prefs | {'names': names}, lambda: None, print); w.toasts.set_child(b)
                least = b.measure(Gtk.Orientation.HORIZONTAL, -1)[0]; assert least <= 432, (f, size, names, least)
                if size == 150 and not names and f.startswith(('Keyb', 'TV')): shot(w, 'f-' + f[:4])
    w.prefs.update(size=100); w.look.load_from_string(settings.css(w.prefs)); w.toasts.set_child(w.nav); wait(400); print('sizes: right')
    # wrong combinations
    said = []; KP = btui.KeyPage(w, '', said.append); wait(400); KP.entry.set_text('ctrl+blub'); assert not KP.ok.get_sensitive() and 'blub' in KP.wrong.get_label(); KP.entry.set_text('win + shift+s'); KP.finish(); wait(400); assert said == ['Super+Shift+S'], said
    # preset, favorite, rename, trash, import
    w.bt.keep(mine); wait(400); all_of(w.get_visible_dialog(), Adw.EntryRow)[0].set_text('My preset'); answer(w, 'ok'); w.bt.choose(); wait(400); assert 'My preset' in [r.get_title() for r in all_of(w, Adw.ActionRow)]; shot(w, 'e8-own-preset'); w.nav.pop(); wait(400)
    find(w, 'Favorite').set_active(True); w.rename(mine); wait(300); all_of(w.get_visible_dialog(), Adw.EntryRow)[0].set_text('Desk'); answer(w, 'ok'); desk = os.path.join(app.REMOTES, 'Desk.btremote'); assert os.path.exists(desk) and w.prefs['favorites'] == ['Desk.btremote']
    w.nav.pop(); wait(450); shot(w, 'e9-list'); names = [r.get_title() for r in all_of(w, Adw.ActionRow)]; assert names[0] == 'Desk' and 'My preset' not in names, names
    w.trash(desk); wait(300); assert not os.path.exists(desk); w.show_trash(); wait(400); press(w, 'Restore'); assert os.path.exists(desk); shutil.copy(desk, out + '/Other.btremote'); w.import_files([out + '/Other.btremote']); wait(400); assert os.path.exists(os.path.join(app.REMOTES, 'Other.btremote'))
    for bad in ('nonsense', '{"type": "bluetooth remote", "rows": [{"buttons": [{"send": ["Blub"]}]}]}', '{"type": "bluetooth remote", "rows": [7]}', '[]', '{"type": "bluetooth remote", "rows": [{"buttons": [{"send": [{"wait": "x"}]}]}]}'):
        try: btfile.parse(bad); raise SystemExit('accepted: ' + bad)
        except btfile.BadRemote: pass
    print('editor, presets, favorites and trash: right')
    w.bt.show_devices(); wait(400); old = lambda: [x for x in all_of(w, Gtk.Label) if 'Old laptop' in x.get_label()]; assert not old(); do('stranger'); assert old(); shot(w, 'e10-stranger')
    press(w, 'Pair a new device'); assert not old(); press(w, 'Stop'); w.nav.pop(); wait(450); print('old pairing of a computer: right', flush=True)


def both_heard():
    l = log(); names = lambda who: [bytes.fromhex(x[2]) for x in l if x[0] == who and x[1] == 'report1']; read = lambda d: '+'.join([m for b, m in MODS.items() if d[0] & b] + [CODES[k] for k in d[2:] if k]) or 'up'
    return [read(d) for d in names('report')], [read(d) for d in names('second')]


def one(w, tv):
    """The switch at the top of a remote: which device gets the keys"""
    kb = w.bt.kb; TV, PC = '00:11:22:33:44:55', '00:00:00:00:00:02'; tap = lambda key: (w.bt.sender.tap(btfile.Button('', '', [key])), wait(250))[1]; act = Gtk.StateFlags.ACTIVE
    w.open_remote(tv); wait(400); assert not all_of(w, Adw.ToggleGroup), 'one device: nothing to choose'
    w.bt.show_devices(); wait(400); press(w, 'Pair a new device'); until(lambda: kb.advert is True and not kb.advert_busy and kb.last is None); wait(100); do('second'); answer(w, 'yes'); until(lambda: not kb.pairing, 'pairing does not end'); wait(300); w.nav.pop(); wait(450)
    if not SERVICE: assert len(kb.known()) == 2 and not all_of(w, Adw.ToggleGroup), 'BlueZ can only send to all'; return
    g = lambda: [x for x in all_of(w.nav.get_visible_page(), Adw.ToggleGroup)][0]; pick = lambda a: (g().set_active_name(a), wait(250))[1]; banner = lambda: all_of(w.nav.get_visible_page(), Adw.Banner)[0]
    names = [g().get_toggle(i).get_name() for i in range(g().get_n_toggles())]; assert names == ['all', PC, TV] and g().get_active_name() == 'all', names; shot(w, 'g1-choice')
    log(); tap('A'); assert both_heard() == (['A', 'up'], ['A', 'up']); pick(TV); log(); tap('B'); assert both_heard() == (['B', 'up'], []); shot(w, 'g2-tv')
    pick(PC); log(); tap('C'); assert both_heard() == ([], ['C', 'up'])
    # nothing stays pressed on the device before, and the typed text is not corrected on the wrong one
    key = [x for x in all_of(w, app.Key) if x.signal.name == 'Left'][0]; key.set_state_flags(act, False); wait(600); assert both_heard() == ([], ['Left']); pick(TV); h = both_heard(); assert h == ([], ['up']), h; key.unset_state_flags(act); wait(200); log()
    e = all_of(w.nav.get_visible_page(), Gtk.Entry)[0]; e.set_text('ab'); wait(400); assert both_heard()[0][::2] == ['A', 'B']; pick(PC); assert not e.get_text() and both_heard() == ([], []); e.set_text('c'); wait(300); assert both_heard() == ([], ['C', 'up'])
    # each remote has its own choice, also after a new start of the service or the app, and with another name
    assert w.prefs['targets'] == {'TV box.btremote': PC} and settings.Settings(w.prefs.path)['targets'] == w.prefs['targets']; mine = app.REMOTES + '/Mine2.btremote'; shutil.copy(tv, mine); w.open_remote(mine); wait(400); assert g().get_active_name() == 'all'; log(); tap('D'); assert both_heard() == (['D', 'up'], ['D', 'up'])
    w.nav.pop(); wait(450); log(); tap('E'); assert both_heard() == ([], ['E', 'up']), 'back on the first remote'
    no_service(); wait(600); service(); until(lambda: len(kb.links) == 2, 'both after a new start', 30000); wait(300); log(); tap('F'); h = both_heard(); assert h == ([], ['F', 'up']), h
    w.prefs.moved('TV box.btremote', 'x'); assert w.prefs['targets'] == {'x': PC}; w.prefs.moved('x', 'TV box.btremote')
    # the chosen device leaves: the other one must not get its keys
    do('disconnect second'); until(lambda: kb.state() == 'waiting'); wait(300); assert banner().get_revealed() and 'Second laptop' in banner().get_title(), banner().get_title(); shot(w, 'g3-away'); log(); tap('G'); assert both_heard() == ([], [])
    pick('all'); assert not banner().get_revealed() and w.prefs['targets'] == {}; tap('H'); assert both_heard() == (['H', 'up'], []); do('connect second'); until(lambda: len(kb.links) == 2); w.nav.pop(); wait(450); print('choosing a device: right', flush=True)


def two(w, tv):
    # a second device while the first is connected, and the first one coming back while the question is open
    kb = w.bt.kb; assert kb.ready(); w.bt.show_devices(); wait(400); do('disconnect'); press(w, 'Pair a new device'); do('connect'); assert kb.ready() and kb.pairing; log()      # the TV comes first, and ends the visibility
    until(lambda: kb.last is None and not kb.advert_busy, 'not visible again'); wait(100); do('second'); assert w.bt.question and kb.pairing, ('the question has gone', log()); shot(w, 'e11-second')
    do('disconnect'); do('connect'); assert w.bt.question and kb.pairing, 'the question has gone'
    answer(w, 'yes'); until(lambda: not kb.pairing, 'pairing does not end'); wait(300); assert ['second paired'] in log() and not w.bt.question; k = {n: (p, on, kb.gets_keys(p)) for p, n, on in kb.known()}; assert k['Second laptop'][1:] == (True, True), k
    assert kb.advert is None, 'both are there'; do('disconnect'); assert (kb.ready() or not SERVICE) and kb.advert is False, 'the TV has to find the phone while the laptop is connected'
    do('connect'); assert kb.advert is None and len([1 for _p, _n, on in kb.known() if on]) == 2; shot(w, 'e12-two')
    # both come back by themselves, although the phone stops being visible with the first one
    do('disconnect'); do('disconnect second'); assert kb.advert is False and not kb.ready(); log(); do('connect', 0); do('connect second', 0); until(lambda: all(kb.gets_keys(p) for p, _n, _on in kb.known()), 'one does not come back')
    wait(300); l = log(); assert kb.advert is None and not [x for x in l if x[0] == 'lost'], l; w.bt.sender.tap(btfile.Button('', '', ['C'])); wait(250); l = log(); assert [x[0] for x in l if x[2:3] == ['0000060000000000']] == (['report', 'second'] if SERVICE else ['report']), l
    if SERVICE:             # the service is updated while both are connected, and the computer loses the keyboard at that
        do('forgets'); log(); no_service(); wait(600); service(); t = GLib.get_monotonic_time(); until(lambda: len(kb.links) == 2, 'not both are ready after an update', 30000); print(f'both ready {(GLib.get_monotonic_time() - t) / 1e6:.1f} s after an update', flush=True)
        l = log(); assert not [x for x in l if x[0] == 'lost' or x[-1] == 'while it was reading'], l; w.bt.sender.tap(btfile.Button('', '', ['D'])); wait(250); l = log(); assert [x[0] for x in l if x[2:3] == ['0000070000000000']] == ['report', 'second'], l
    kb.forget(k['Second laptop'][0]); wait(500); assert [n for _p, n, _on in kb.known()] == ['Test TV'], kb.known(); w.nav.pop(); wait(450); print('second device: right')
    log(); w.bt.show_devices(); wait(400); press(w, 'Forget'); answer(w, 'yes'); assert w.prefs['hosts'] == []; w.bt.close(); wait(300); l = log(); assert SERVICE or ['UnregisterApplication'] in l, l


a = app.App(); a.set_flags(a.get_flags() | Gio.ApplicationFlags.NON_UNIQUE); failed = []
def go(*_):
    try: run(a)
    except BaseException as e: failed.append(e); import traceback; traceback.print_exc(); a.quit()
a.connect_after('activate', lambda *_: GLib.idle_add(go)); a.run([]); sys.exit(bool(failed))
