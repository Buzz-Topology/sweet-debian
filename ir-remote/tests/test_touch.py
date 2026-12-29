#!/usr/bin/python3
"""The touchpad with real touches of several fingers, from a pretend touchscreen (touch_proxy.py): test_app.sh FOLDER test_touch.py"""
import math, os, subprocess, sys
here = os.path.dirname(os.path.abspath(__file__)); d = os.environ['XDG_RUNTIME_DIR']
P = subprocess.Popen([sys.executable, '-B', here + '/touch_proxy.py', d + '/touch-0'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True); P.stdout.readline(); os.environ['WAYLAND_DISPLAY'] = d + '/touch-0'
sys.path.insert(0, os.path.join(here, '..'))
from irremote import app, btui, btfile, hid
from gi.repository import Adw, GLib, Gtk
MODS = {v: k for k, v in hid.MODIFIERS.items()}; CODES = {v: k for k, v in hid.KEYS.items()}; out, prefs, touched = [], {'pointer': 100, 'names': False, 'scroll': 100, 'natural': True}, []


def wait(ms): l = GLib.MainLoop(); GLib.timeout_add(ms, l.quit); l.run()
def send(*w): P.stdin.write(' '.join(str(round(x, 1) if isinstance(x, float) else x) for x in w) + '\n'); P.stdin.flush()


def fingers(*tracks, steps=20, ms=10, hold=0, still=0):
    """Each track is (x, y, x, y): from there to there, all fingers at the same time"""
    for i, t in enumerate(tracks): send('down', i, t[0], t[1]); wait(8)
    wait(hold)
    for k in range(1, steps + 1):
        if any(t[:2] != t[2:] for t in tracks): send('move', *(v for i, t in enumerate(tracks) for v in (i, t[0] + (t[2] - t[0]) * k / steps, t[1] + (t[3] - t[1]) * k / steps))); wait(ms)
    wait(still)
    for i in range(len(tracks)): send('up', i); wait(5)


def heard(ms=330):
    """[(buttons, x, y, wheel, sideways) or the name of a key]"""
    wait(ms); o = []
    for r, b in out:
        if r == hid.MOUSE: s = lambda *a: int.from_bytes(bytes(a), 'little', signed=True); o.append((b[0], s(b[1], b[2]), s(b[3], b[4]), s(b[5]), s(b[6])))
        elif r == hid.KEYBOARD: o.append('+'.join([m for v, m in MODS.items() if b[0] & v] + [CODES[k] for k in b[2:] if k]) or 'up')
    out.clear(); return o


def total(h, i): return sum(m[i] for m in h if isinstance(m, tuple))
def buttons(h): return [m[0] for m in h if isinstance(m, tuple)]


def run(a):
    w = Adw.ApplicationWindow(application=a); sender = hid.Sender(lambda r, b: out.append((r, bytes(b))), lambda ms, c: GLib.timeout_add(ms, lambda: (c(), False)[1]))
    row = btfile.Row(touchpad=360, gestures={'up4': ['Escape']}); b = btui.body([row] + [btfile.Row([btfile.Button('x', '', ['A'])]) for _ in range(20)], sender, prefs, lambda: touched.append(1), print)
    nav = Adw.NavigationView(); nav.push(Adw.NavigationPage(title='1', child=Gtk.Label(label='first'))); page = Adw.NavigationPage(title='2', child=b); nav.push(page); w.set_content(nav); w.present(); wait(1300); scroll = b.get_vadjustment(); out.clear()
    calm = lambda: scroll.get_value() == 0 and nav.get_visible_page() is page
    # one finger
    fingers((60, 100, 300, 100)); h = heard(); assert total(h, 1) > 250 and set(buttons(h)) == {0} and calm(), h
    fingers((100, 300, 100, 60)); h = heard(); assert total(h, 2) < -250 and not total(h, 3) and calm(), h
    fingers((200, 100, 200, 100)); h = heard(); assert buttons(h) == [1, 0], h
    fingers((200, 100, 200, 100)); wait(60); fingers((200, 100, 200, 100)); h = heard(); assert buttons(h) == [1, 0, 1, 0], ('double click', h)
    fingers((200, 100, 200, 100), hold=500); assert heard() == [], 'a finger that rests does nothing'
    fingers((200, 100, 200, 100)); wait(60); fingers((150, 100, 300, 100), still=250); h = heard(); assert h[0][0] == 1 and h[-1][0] == 0 and all(x[0] == 1 for x in h[:-1]) and total(h, 1) > 120, ('drag', h)
    print('one finger: right')
    # two fingers
    fingers((150, 100, 150, 260), (250, 100, 250, 260), still=150); h = heard(); assert 7 <= total(h, 3) <= 10 and not total(h, 4) and not total(h, 2) and set(buttons(h)) == {0} and calm(), h
    fingers((150, 260, 150, 100), (250, 260, 250, 100), still=150); h = heard(); assert -10 <= total(h, 3) <= -7 and calm(), h
    fingers((100, 200, 260, 205), (160, 200, 320, 205), still=150); h = heard(); assert -10 <= total(h, 4) <= -7 and not total(h, 3) and calm(), h
    prefs.update(natural=False, scroll=200); fingers((150, 100, 150, 260), (250, 100, 250, 260), still=150); h = heard(); assert -20 <= total(h, 3) <= -15, h; prefs.update(natural=True, scroll=100)
    fingers((150, 80, 150, 240), (250, 80, 250, 240), steps=12, ms=8); wait(40); now = total(heard(0), 3); wait(1500); on = total(heard(), 3); assert now >= 6 and 5 < on < 120, ('runs on', now, on)
    fingers((150, 80, 150, 240), (250, 80, 250, 240), steps=12, ms=8); wait(60); send('down', 0, 200, 100); wait(60); heard(0); wait(500); assert heard() == [], 'a touch stops it'; send('up', 0); heard()
    fingers((200, 100, 200, 100), (260, 100, 260, 100)); h = heard(); assert buttons(h) == [2, 0], ('right click', h)
    fingers((180, 200, 60, 200), (220, 200, 340, 200)); h = heard(700); up = [x for x in h if isinstance(x, tuple) and x[3]]; assert len(up) >= 6 and all(x[3] == 1 for x in up) and h.count('Ctrl') == len(up) and h[-1] == 'up' and calm(), ('apart', h)
    fingers((60, 200, 180, 200), (340, 200, 220, 200)); h = heard(700); assert total(h, 3) <= -6 and h[-1] == 'up', ('together', h)
    print('two fingers: right')
    # three and four
    three = lambda dx, dy, n=3, **k: fingers(*((120 + i * 50, 180, 120 + i * 50 + dx, 180 + dy) for i in range(n)), **k)
    three(0, 0); h = heard(); assert buttons(h) == [4, 0], ('middle click', h)
    for (dx, dy), want in (((0, -130), ['Super', 'up']), ((0, 130), ['Super+D', 'up']), ((110, 0), [8, 0]), ((-100, 0), [16, 0])): three(dx, dy); h = heard(); assert [x if isinstance(x, str) else x[0] for x in h] == want and calm(), (dx, dy, h)
    n = len(touched); three(0, -130, 4); assert heard() == ['Escape', 'up'] and len(touched) == n + 1; three(0, 130, 4); three(0, 0, 4); assert heard() == [] and len(touched) == n + 1, 'nothing is chosen for these'
    row.gestures['left3'] = ['Alt+Tab']; three(-100, 0); assert heard() == ['Alt+Tab', 'up']
    print('three and four fingers: right')
    fingers((60, 300, 60, 100), (120, 300, 330, 300)); heard(700); assert calm(), 'the second finger must not go back either'
    # next to it: the page still scrolls and its buttons work; leaving in the middle of a drag lets go
    k = b.keys[1]; _ok, r = k.compute_bounds(w); x, y = r.get_x() + 30, r.get_y() + r.get_height() / 2; fingers((x, y, x, y)); assert heard() == ['A', 'up']
    fingers((x, 700, x, 500), still=300); wait(300); assert scroll.get_value() > 100, 'the page has to scroll again'; scroll.set_value(0); wait(100); heard()
    fingers((200, 100, 200, 100)); wait(60); send('down', 0, 150, 100); wait(20); send('move', 0, 220, 100); wait(60); assert heard(0)[-1][0] == 1; nav.pop(); wait(700); h = heard(); assert h and h[-1][0] == 0 and not sender.held, ('let go', h); send('up', 0); wait(50)
    r = btfile.parse(btfile.dump([row, btfile.Row(touchpad=200)])); assert r[0].gestures == {'up4': ['Escape'], 'left3': ['Alt+Tab']} and not r[1].gestures and '"gestures"' not in btfile.dump(r[1:])
    assert btfile.parse('{"type": "bluetooth remote", "rows": [{"touchpad": 200, "gestures": {"up3": ["super"], "nonsense": ["A"], "tap2": 5}}]}')[0].gestures == {}
    try: btfile.parse('{"type": "bluetooth remote", "rows": [{"touchpad": 200, "gestures": {"up3": ["Nokey"]}}]}'); raise SystemExit('a wrong key was not noticed')
    except btfile.BadRemote: pass
    print('around it: right\ndone', flush=True); P.kill(); os._exit(0)


a = Adw.Application(application_id='io.github.sweetdebian.TouchTest'); a.connect('activate', run)
def failed(t, v, tb): sys.__excepthook__(t, v, tb); sys.stderr.flush(); P.kill(); os._exit(1)
sys.excepthook = failed; a.run()
