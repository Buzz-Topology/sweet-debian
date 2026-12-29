#!/usr/bin/python3
"""Uses the real window on a hidden screen, without the transmitter. test_app.sh starts it. Pictures go to the folder argument."""
import atexit, os, shutil, sys, tempfile
out = sys.argv[1]; here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(here, '..'))
os.environ['XDG_DATA_HOME'] = os.environ['XDG_CONFIG_HOME'] = tempfile.mkdtemp(dir=os.path.expanduser('~/.cache'), prefix='test-infrared-')       # a trash needs the same disk as the home folder
atexit.register(shutil.rmtree, os.environ['XDG_DATA_HOME'])
from irremote import app, irfile, settings, transmit
from gi.repository import Gio, GLib, Gtk, Graphene, Adw, Gdk

wrote = []
transmit.find = lambda: '/dev/null'
transmit.fcntl.ioctl = lambda *a: 0
transmit.Transmitter._write = staticmethod(lambda fd, p: (wrote.append(list(p)), transmit.time.sleep(sum(p) / 1e6)))
sample = os.path.join(out, 'Living room.ir')
names = 'Power Input Mute Vol_up Vol_dn Ch_next Ch_prev Up Down Left Right Ok Back Home Menu Play Pause Prev Next Red Green Yellow Blue Netflix Sleep_timer Picture_mode'.split() + [str(n) for n in range(10)]
irfile.save(sample, [irfile.Signal(n, 'NEC', 4, i) for i, n in enumerate(names)])


def wait(ms):
    loop = GLib.MainLoop(); GLib.timeout_add(ms, loop.quit); loop.run()


def shot(w, name):
    wait(700)
    p = Gtk.WidgetPaintable.new(w); s = Gtk.Snapshot(); p.snapshot(s, w.get_width(), w.get_height())
    w.get_native().get_renderer().render_texture(s.to_node(), None).save_to_png(os.path.join(out, name + '.png'))


def all_of(w, kind):
    found, c = ([w] if isinstance(w, kind) else []), w.get_first_child()
    while c:
        if c.get_mapped():
            found += all_of(c, kind)
        c = c.get_next_sibling()
    return found


def press(text, w):
    for b in all_of(w, Gtk.Button):
        if b.get_label() == text:
            b.emit('clicked'); return
    raise SystemExit(f'no button "{text}": {[b.get_label() for b in all_of(w, Gtk.Button)]}')


def touch(tip, w):
    """Presses the button that is really in this place, if it can be pressed"""
    b = [b for b in all_of(w, Gtk.Button) if b.get_tooltip_text() == tip][0]; r = b.compute_bounds(w)[1]
    hit = w.pick(r.get_x() + r.get_width() / 2, r.get_y() + r.get_height() / 2, Gtk.PickFlags.DEFAULT)
    assert hit and (hit == b or hit.is_ancestor(b)), f'{tip} is covered by {hit}'; assert b.is_sensitive(), f'{tip} is off'; b.activate(); wait(350)


def row(text, w):
    for r in all_of(w, Adw.ActionRow):
        if r.get_title() == text:
            r.emit('activated'); return
    raise SystemExit(f'no row "{text}"')


def run(a):
    w = a.window(); w.set_default_size(405, 860); w.present(); shot(w, '1-empty')
    w.import_files([sample]); shot(w, '2-remote')
    keys = {k.signal.name: k for k in all_of(w, app.Key)}
    assert sorted(keys) == sorted(names), set(names) ^ set(keys)
    wide = [k.signal.name for k in keys.values() if (b := k.compute_bounds(w)[1]).get_width() < 48 or b.get_height() < 44]; print('too small to hit:', wide)
    width = w.get_width(); print('window', width, w.get_height())
    # a short touch, a held one, and one that turns into scrolling
    k = keys['Vol_up']; act = Gtk.StateFlags.ACTIVE
    k.set_state_flags(act, False); wait(40); k.unset_state_flags(act); k.emit('clicked'); wait(300); assert len(wrote) == 1, len(wrote)
    wrote.clear(); k.set_state_flags(act, False); wait(600); k.unset_state_flags(act); k.emit('clicked'); wait(300); n = len(wrote); assert n >= 4, n; wait(200); assert len(wrote) == n
    wrote.clear(); k.set_state_flags(act, False); wait(40); k.unset_state_flags(act); wait(300); assert not wrote
    print('touch, hold and scroll: right')
    w.nav.pop(); shot(w, '3-list'); assert len(all_of(w, Adw.ActionRow)) == 1
    w.find_kind(); shot(w, '4-kind'); row('TV', w); shot(w, '5-button'); wrote.clear(); row('Power', w); wait(1500); shot(w, '6-search')
    press('It reacted', w); wait(600); n = len(wrote); shot(w, '7-choose'); assert len(wrote) == n, 'went on sending'
    press('Try', w); wait(300); assert len(wrote) > n
    press('None of these, go on', w); wait(900); assert len(wrote) > n + 1; press('It reacted', w); wait(500)
    press('Use', w); wait(400); shot(w, '8-name')
    d = w.get_visible_dialog(); d.emit('response', 'ok'); d.force_close(); wait(900); shot(w, '9-found')
    assert os.path.exists(os.path.join(app.REMOTES, 'TV.ir')); w.rename_test = True
    path = os.path.join(app.REMOTES, 'TV.ir'); w.rename(path); wait(300); d = w.get_visible_dialog()
    all_of(d, Adw.EntryRow)[0].set_text('Bed/room: ../x'); d.emit('response', 'ok'); d.force_close(); wait(500)
    print('files:', sorted(os.listdir(app.REMOTES)))
    big = os.path.join(out, 'IRDB'); [os.makedirs(os.path.join(big, b), exist_ok=True) for b in ('Samsung', 'Vizio')]
    for b in ('Samsung', 'Vizio'):
        for i in range(150): irfile.save(os.path.join(big, b, f'{b}_{i}.ir'), [irfile.Signal('Power', 'NEC', i, 8)])
    open(os.path.join(big, 'Vizio', 'broken.ir'), 'w').write('nonsense')
    w.import_folder(big); shot(w, '10-folders'); e = all_of(w, Gtk.SearchEntry)[0]; e.set_text('vizio 14'); wait(600); print('found by search:', len(all_of(w, Adw.ActionRow)))
    # favorites: star, first page, search, rename, restart, trash
    p1 = os.path.join(app.REMOTES, 'IRDB', 'Vizio', 'Vizio_141.ir'); w.open_remote(p1); wait(400)
    star = [b for b in all_of(w, Gtk.ToggleButton) if b.get_tooltip_text() == 'Favorite'][0]; assert not star.get_active(); star.set_active(True); wait(100)
    shot(w, '12-star'); w.nav.pop(); wait(500); e.set_text(''); wait(600); shot(w, '13-favorites')
    assert [r.get_title() for r in all_of(w, Adw.ActionRow)][0] == 'Vizio_141'; e.set_text('vizio 14'); wait(600)
    assert all_of(w, Adw.ActionRow)[0].get_title() == 'Vizio_141', 'favorites come first in the search'
    w.rename(p1); wait(300); d = w.get_visible_dialog(); all_of(d, Adw.EntryRow)[0].set_text('My TV'); d.emit('response', 'ok'); d.force_close(); wait(500)
    assert settings.Settings(app.CONFIG)['favorites'] == ['IRDB/Vizio/My TV.ir'], settings.Settings(app.CONFIG)
    for extra in filter(None, sys.argv[2:]):
        w.open_remote(extra); shot(w, '17-own'); w.nav.pop(); wait(500)
    # settings change an open remote at once
    w.open_remote(sample); wait(400); k = {k.signal.name: k for k in all_of(w, app.Key)}; before = k['Play'].compute_bounds(w)[1].get_width()
    w.show_settings(); wait(700); shot(w, '14-settings'); d = w.get_visible_dialog(); [touch('Larger', w) for _ in range(4)]; assert w.prefs['size'] == 140, w.prefs['size']
    touch('Smaller', w); touch('Larger', w); assert w.prefs['size'] == 140; d.force_close(); wait(700)
    after = k['Play'].compute_bounds(w)[1].get_width(); assert after > before * 1.3, (before, after); shot(w, '15-large')
    w.change('names', True); w.change('shape', 'square'); w.change('size', 90); wait(400); shot(w, '16-names'); assert any(l.get_label() == 'Vol +' for l in all_of(w, Gtk.Label))
    w.change('awake', True); assert w.cookie; w.nav.pop(); wait(500); assert w.cookie; w.nav.pop(); wait(500); assert not w.cookie, 'keeps the screen on without a remote'
    buzzed = []; w.motor.buzz = lambda how: buzzed.append(how) or True; w.change('vibrate', 'strong'); w.touched(); assert buzzed == ['strong']; w.change('vibrate', 'off'); w.touched(); assert len(buzzed) == 1
    # trash: delete, undo, restore, delete for good
    tv = os.path.join(app.REMOTES, 'IRDB', 'Vizio', 'My TV.ir'); w.trash(tv); wait(700); assert not os.path.exists(tv); shot(w, '17-undo'); press('Undo', w); wait(500); assert os.path.exists(tv)
    w.trash(tv); w.trash(os.path.join(app.REMOTES, 'IRDB', 'Vizio', 'Vizio_5.ir')); w.trash(os.path.join(app.REMOTES, 'Living room.ir')); wait(400)
    os.makedirs(app.TRASH + '/files', exist_ok=True); open(app.TRASH + '/files/other.txt', 'w').write('x'); open(app.TRASH + '/info/other.txt.trashinfo', 'w').write('[Trash Info]\nPath=/home/x/other.txt\nDeletionDate=2026-01-01T00:00:00\n')
    w.show_trash(); wait(500); shot(w, '18-trash'); assert len(all_of(w, Adw.ActionRow)) == 3
    rows = [r.get_title() for r in all_of(w, Adw.ActionRow)]; n = rows.index('My TV'); [b for b in all_of(w, Gtk.Button) if b.get_tooltip_text() == 'Restore'][n].activate(); wait(500)
    assert os.path.exists(tv) and len(all_of(w, Adw.ActionRow)) == 2 and 'IRDB/Vizio/My TV.ir' in w.prefs['favorites']
    press('Empty', w); wait(500); w.get_visible_dialog().emit('response', 'cancel'); w.get_visible_dialog().force_close(); wait(400); assert len(all_of(w, Adw.ActionRow)) == 2
    press('Empty', w); wait(500); shot(w, '19-empty'); d = w.get_visible_dialog(); d.emit('response', 'delete'); d.force_close(); wait(500); assert not all_of(w, Adw.ActionRow)
    assert os.path.exists(app.TRASH + '/files/other.txt') and len(os.listdir(app.TRASH + '/files')) == 1; w.nav.pop(); wait(400); assert [r.get_title() for r in all_of(w, Adw.ActionRow)][0] == 'My TV'
    irfile.save(os.path.join(app.REMOTES, 'Living room.ir'), irfile.load(sample)); print('trash: right')
    open(app.CONFIG, 'w').write('{"size": "big", "favorites": [1, "a.ir"], "columns": 9'); assert settings.Settings(app.CONFIG)['size'] == 100
    open(app.CONFIG, 'w').write('{"size": 900, "favorites": [1, "a.ir"], "columns": 9, "x": 1}'); x = settings.Settings(app.CONFIG); assert (x['size'], x['favorites'], x['columns']) == (160, ['a.ir'], 0), x
    for k_, v in settings.DEFAULTS.items(): w.prefs[k_] = v
    print('favorites and settings: right')
    w.open_remote(os.path.join(app.REMOTES, 'IRDB', 'Vizio', 'broken.ir')); shot(w, '11-search')
    print('done'); a.quit()


a = app.App(); a.set_flags(a.get_flags() | Gio.ApplicationFlags.NON_UNIQUE)
failed = []
def go(*_):
    try: run(a)
    except BaseException as e: failed.append(e); import traceback; traceback.print_exc(); a.quit()
a.connect_after('activate', lambda *_: GLib.idle_add(go)); a.run([]); sys.exit(bool(failed))
