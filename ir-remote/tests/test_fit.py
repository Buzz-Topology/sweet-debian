#!/usr/bin/python3
"""test_fit.py OUT FOLDER: opens real remotes on a hidden screen (test_app.sh OUT test_fit.py FOLDER) in several button sizes, and looks for
buttons that stick out of the window, lie on top of each other or show only a part of their name."""
import os, random, sys, tempfile, time
out, folder = sys.argv[1:3]; here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(here, '..'))
os.environ['XDG_DATA_HOME'] = os.environ['XDG_CONFIG_HOME'] = tempfile.mkdtemp()
from irremote import app, irfile, settings, transmit
from gi.repository import Adw, Gio, GLib, Gtk, Graphene
transmit.find = lambda: '/dev/null'
random.seed(4)
paths = sorted(os.path.join(r, f) for r, _, fs in os.walk(folder) for f in fs if f.lower().endswith('.ir') and not f.startswith('.'))


class Nobody:
    def release(self, _signal=None): pass


def wait(ms):
    loop = GLib.MainLoop(); GLib.timeout_add(ms, loop.quit); loop.run()


def all_of(w, kind):
    found, c = ([w] if isinstance(w, kind) else []), w.get_first_child()
    while c:
        found += all_of(c, kind); c = c.get_next_sibling()
    return found


def shot(w, name):
    p = Gtk.WidgetPaintable.new(w); s = Gtk.Snapshot(); p.snapshot(s, w.get_width(), w.get_height())
    w.get_native().get_renderer().render_texture(s.to_node(), None).save_to_png(os.path.join(out, name + '.png'))


def run(a):
    w = a.window(); w.set_default_size(405, 860); w.present(); wait(500)
    looks = [{'size': n, 'shape': 'round', 'names': m, 'columns': c} for n, m, c in ((70, False, 0), (100, False, 0), (100, True, 4), (130, False, 0), (160, False, 0), (160, True, 5))]
    for look in looks:
        w.prefs.update(look); w.look.load_from_string(settings.css(w.prefs))
        wide = []; many = random.sample(paths, min(130, len(paths))); start = time.time(); n = 0
        for p in many:                              # the narrowest the page can get
            try: sig = irfile.load(p)
            except irfile.BadFile: continue
            if not sig: continue
            b = app.remote_body(sig, Nobody(), w.prefs); w.toasts.set_child(b); m = b.measure(Gtk.Orientation.HORIZONTAL, -1)[0]; n += 1
            if m > 360: wide.append((m, os.path.basename(p)))
        cut = cover = shown = 0; worst = {}
        for p in random.sample(many, min(14, len(many))):
            try: sig = irfile.load(p)
            except irfile.BadFile: continue
            if not sig: continue
            b = app.remote_body(sig, Nobody(), w.prefs); w.toasts.set_child(b); wait(70); boxes = []
            for k in all_of(b, app.Key):
                r = k.compute_bounds(w)[1]; shown += 1
                boxes.append((r.get_x(), r.get_y(), r.get_x() + r.get_width(), r.get_y() + r.get_height()))
                if r.get_x() < 0 or r.get_x() + r.get_width() > 432.5: cut += 1; worst[os.path.basename(p)] = k.signal.name
                for l in all_of(k, Gtk.Label):
                    if l.get_layout().is_ellipsized(): worst.setdefault('shortened', []).append(l.get_label())
            for i, x in enumerate(boxes):
                cover += any(min(x[2], y[2]) - max(x[0], y[0]) > 1 and min(x[3], y[3]) - max(x[1], y[1]) > 1 for y in boxes[i + 1:])
        if w.get_width() != 432: print('THE WINDOW GREW:', w.get_width())
        s = worst.pop('shortened', [])
        print(f'{look["size"]} % names={look["names"]} columns={look["columns"]}: {n} remotes, wider than 360: {len(wide)} {wide[:3]}; {shown} buttons drawn, outside {cut}, overlapping {cover}, shortened {len(s)} {s[:4]} {worst or ""} {time.time() - start:.0f} s', flush=True)
    a.quit()


a = app.App(); a.set_flags(a.get_flags() | Gio.ApplicationFlags.NON_UNIQUE); failed = []
def go(*_):
    try: run(a)
    except BaseException as e: failed.append(e); import traceback; traceback.print_exc(); a.quit()
a.connect_after('activate', lambda *_: GLib.idle_add(go)); a.run([]); sys.exit(bool(failed))
