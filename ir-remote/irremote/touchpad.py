# SPDX-License-Identifier: GPL-3.0-or-later
"""The touchpad of a Bluetooth remote. Fingers says what the fingers mean and knows nothing about the window, Touchpad is the widget.

One finger moves, a touch clicks, and a touch that is followed by a finger that stays down drags. Two fingers scroll, and what they scroll runs on
for a moment. Everything else can be changed, see GESTURES."""
import time

from gi.repository import Gdk, Gtk, GLib

from .btfile import Button

SLOP = 10               # pixels that a finger may move in a touch
TOUCH = 0.3             # seconds that a touch may last
AGAIN = 0.2             # the button stays down this long after a touch, in case the finger comes back to drag
SWIPE = 60              # pixels for a swipe with three or four fingers
DETENT = 16             # pixels for one step of the wheel
PINCH = 1.18            # how much further apart for one step of zoom
STEP = 12               # milliseconds between two steps when it runs on


class Fingers:
    """touch(what, finger, x, y) with 'down', 'move', 'up' or 'cancel'. do(name) runs a gesture from GESTURES and says
    whether it sends something."""

    def __init__(self, sender, prefs, do, later, touched=lambda: None, now=time.monotonic):
        self.sender, self.prefs, self.do, self.later, self.touched, self.now = sender, prefs, do, later, touched, now
        self.left = Button(send=['Left click'])
        self.at, self.most, self.mode, self.moved = {}, 0, '', 0.0
        self.start, self.first, self.middle, self.apart = 0.0, (0, 0), (0, 0), 0.0
        self.speed, self.run, self.clicked = [], 0, 0
        self.pressed = False                # the left button is down

    def touch(self, what, finger, x=0, y=0):
        if what == 'down':
            self.run += 1                   # stops what is still running on
            self.at[finger] = (x, y)
            if len(self.at) == 1:
                self.start, self.most, self.mode, self.moved, self.speed = self.now(), 1, 'drag?' if self.pressed else '', 0.0, []
            elif len(self.at) > self.most:
                self.most = len(self.at)
                if self.mode == 'drag?':
                    self.release()
                if self.mode != 'drag':
                    self.mode = ''
            self.rest()
        elif finger not in self.at:
            return
        elif what == 'move':
            self.at[finger] = (x, y)
            self.move()
        elif what == 'up':
            del self.at[finger]
            if self.at:
                self.rest()
            else:
                self.end()
        else:
            self.stop()

    def rest(self):
        """Counts from here, because the middle jumps when a finger comes or goes"""
        self.middle, self.apart = self.where()
        self.first = self.middle

    def where(self):
        """The middle of the fingers, and how far apart they are"""
        n = len(self.at)
        x, y = sum(p[0] for p in self.at.values()) / n, sum(p[1] for p in self.at.values()) / n
        return (x, y), sum(((p[0] - x) ** 2 + (p[1] - y) ** 2) ** .5 for p in self.at.values()) / n * 2

    def move(self):
        (x, y), apart = self.where()
        dx, dy = x - self.middle[0], y - self.middle[1]
        fx, fy = x - self.first[0], y - self.first[1]
        self.moved = max(self.moved, abs(fx) + abs(fy), abs(apart - self.apart))
        if self.most == 1 or self.mode == 'drag':
            if self.mode == 'drag?' and self.moved > SLOP:
                self.mode = 'drag'
            if self.mode != 'drag?':
                fast = min(2.2, 1 + (dx * dx + dy * dy) ** .5 / 12)     # quick movements go further
                k = self.prefs['pointer'] / 100 * 1.3 * fast
                self.sender.move(dx * k, dy * k)
        elif len(self.at) == self.most == 2:
            if not self.mode and self.moved > SLOP:
                self.mode = 'pinch' if abs(apart - self.apart) > 1.5 * (abs(fx) + abs(fy)) else 'across' if abs(fx) > 1.5 * abs(fy) else 'along'
            if self.mode == 'pinch':
                self.pinch(apart)
            elif self.mode:
                self.scroll(dx if self.mode == 'across' else 0, dy if self.mode == 'along' else 0)
        elif len(self.at) == self.most and not self.mode and max(abs(fx), abs(fy)) > SWIPE:
            self.mode = 'done'
            self.gesture(('right' if fx > 0 else 'left') if abs(fx) > abs(fy) else 'down' if fy > 0 else 'up', self.most)
        self.middle = (x, y)

    def pinch(self, apart):
        apart = max(apart, 20)
        while apart > self.apart * PINCH:
            self.apart = max(self.apart, 20) * PINCH
            self.do('apart')
        while apart < self.apart / PINCH:
            self.apart /= PINCH
            self.do('together')

    def scroll(self, dx, dy):
        now = self.now()
        self.speed = [s for s in self.speed if now - s[0] < .1] + [(now, dx, dy)]
        self.wheel(dx, dy)

    def wheel(self, dx, dy):
        k = self.prefs['scroll'] / 100 / DETENT * (1 if self.prefs['natural'] else -1)
        self.sender.move(0, 0, dy * k, -dx * k)

    def gesture(self, name, fingers):
        if self.do(name + str(min(fingers, 4))):
            self.touched()

    def end(self):
        now, mode = self.now(), self.mode
        self.mode = ''
        if mode == 'drag':
            return self.release()
        if mode in ('along', 'across'):
            self.speed = [s for s in self.speed if now - s[0] < .1]
            if len(self.speed) > 2:
                took = max(.02, now - self.speed[0][0])
                self.coast(sum(s[1] for s in self.speed) / took, sum(s[2] for s in self.speed) / took)
            return
        if self.moved > SLOP or now - self.start > TOUCH or mode not in ('', 'drag?'):
            if mode == 'drag?':
                self.release()
            return
        if self.most > 1:
            return self.gesture('tap', self.most)
        if self.pressed:                    # the second touch of a double click
            self.release()
        self.press()
        self.touched()
        self.clicked += 1
        self.later(int(AGAIN * 1000), lambda n=self.clicked: n == self.clicked and self.mode not in ('drag', 'drag?') and self.release())

    def coast(self, vx, vy):
        """Runs on after two fingers have left, slower and slower"""
        run, sent = self.run, self.sender.run

        def step(vx, vy):
            if run != self.run or sent != self.sender.run or abs(vx) + abs(vy) < 60:
                return
            self.wheel(vx * STEP / 1000, vy * STEP / 1000)
            self.later(STEP, lambda: step(vx * .965, vy * .965))
        if abs(vx) + abs(vy) > 250:
            most = 3500 / max(3500, abs(vx) + abs(vy))
            step(vx * most, vy * most)

    def press(self):
        self.pressed = True
        self.sender.press(self.left)

    def release(self):
        if self.pressed:
            self.pressed = False
            self.sender.release(self.left)

    def stop(self):
        self.run += 1
        self.at.clear()
        self.mode, self.most = '', 0
        self.release()


class Touchpad(Gtk.Box):
    def __init__(self, row, sender, prefs, touched=lambda: None):
        super().__init__(height_request=row.touchpad, css_classes=['touchpad'], hexpand=True)
        self.row, self.sender = row, sender
        self.fingers = Fingers(sender, prefs, self.do, lambda ms, call: GLib.timeout_add(ms, lambda: (call(), False)[1]), touched)
        self.paused = []                    # (gesture, phase) of the page around it
        events = Gtk.EventControllerLegacy(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        events.connect('event', self.event)
        self.add_controller(events)
        wheel = Gtk.EventControllerScroll(flags=Gtk.EventControllerScrollFlags.BOTH_AXES)
        wheel.connect('scroll', lambda _c, dx, dy: self.sender.move(0, 0, -dy, dx) or True)
        self.add_controller(wheel)
        self.connect('unmap', lambda *_: (self.fingers.stop(), self.pause(False)))

    def do(self, name):
        if send := self.row.gesture(name):
            self.sender.steps(send)
        return bool(send)

    def event(self, c, _e):
        """Fingers, or a mouse with its left button, which counts as one finger"""
        T, e = Gdk.EventType, c.get_current_event()     # PyGObject gives None as the argument
        what = {T.TOUCH_BEGIN: 'down', T.TOUCH_UPDATE: 'move', T.TOUCH_END: 'up', T.TOUCH_CANCEL: 'cancel',
                T.BUTTON_PRESS: 'down', T.MOTION_NOTIFY: 'move', T.BUTTON_RELEASE: 'up'}.get(e.get_event_type())
        if what:
            sequence = e.get_event_sequence()
            _ok, x, y = e.get_position()        # in the window; only differences are used
            if what == 'down' and not self.fingers.at:
                self.pause(True)
            self.fingers.touch(what, hash(sequence) if sequence else 'mouse', x, y)
            if not self.fingers.at:
                self.pause(False)
        return False

    def pause(self, on):
        """Without this the page around it would scroll or go back, because its gestures take over single fingers."""
        for g, phase in self.paused:
            g.set_propagation_phase(phase)
        self.paused = []
        w = self.get_parent() if on else None
        while w:
            controllers = w.observe_controllers()
            for g in [controllers.get_item(i) for i in range(controllers.get_n_items())]:
                if isinstance(g, Gtk.Gesture) and g.get_propagation_phase() != Gtk.PropagationPhase.NONE:
                    self.paused.append((g, g.get_propagation_phase()))
                    g.set_propagation_phase(Gtk.PropagationPhase.NONE)
            w = w.get_parent()
