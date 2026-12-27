#!/usr/bin/python3
# moving-picture.py SECONDS: a moving picture with 60 frames per second, drawn with OpenGL. As a Wayland program with
# FRAME_LOG set, it writes down itself when each picture reached the screen.
import os, sys, time, gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gtk, Gdk, GLib, Graphene
nxt = [0]
n, t0, gaps, last = 0, time.monotonic(), [], None
class A(Gtk.Widget):
    def do_snapshot(self, s):
        w, h = self.get_width(), self.get_height(); x = (time.monotonic() - t0) * 300 % max(w, 1)
        for c, r in (((0.1, 0.2, 0.5, 1), (0, 0, w, h)), ((1, 0.6, 0, 1), (x, 0, 60, h))):
            k = Gdk.RGBA(); k.red, k.green, k.blue, k.alpha = c; s.append_color(k, Graphene.Rect().init(*r))
def go(a):
    w = Gtk.ApplicationWindow(application=a, title='anim'); v = A(); w.set_child(v); w.fullscreen(); w.present()
    log = os.environ.get('FRAME_LOG') if 'Wayland' in type(w.get_display()).__name__ else None; todo = []; out = []
    def tick(_v, clock):
        global n, last
        while log and todo and todo[0].get_complete():
            f = todo.pop(0)
            if f.get_presentation_time(): out.append((f.get_presentation_time() * 1000, f.get_refresh_interval() * 1000))
        now = time.monotonic()
        if now < nxt[0] - .002: return True
        nxt[0] = max(nxt[0] + 1/60, now - .02); n += 1
        if last: gaps.append(now - last)
        last = now; v.queue_draw()
        if log: todo.append(clock.get_current_timings())
        return True
    v.add_tick_callback(tick)
    def end():
        if log: open(log, 'w').writelines(f'{a} {b}\n' for a, b in out)
        c={}
        for x in gaps[30:]: k=round(x*120); c[k]=c.get(k,0)+1
        print('ANIM drew every ... refreshes:', dict(sorted(c.items())), 'uneven %.0f%%' % (100*sum(v for k,v in c.items() if k!=2)/max(1,sum(c.values()))))
        g = sorted(gaps); s = w.get_native().get_surface()
        print(f'ANIM {type(w.get_display()).__name__} {type(w.get_native().get_renderer()).__name__} {s.get_width()}x{s.get_height()} {n/(time.monotonic()-t0):.0f} frames/s, slowest 1%: {g[int(len(g)*.99)]*1000:.0f} ms', flush=True); a.quit()
    GLib.timeout_add(int(float(sys.argv[1]) * 1000), end)
a = Gtk.Application(); a.connect('activate', go); a.run([])
