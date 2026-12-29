# SPDX-License-Identifier: GPL-3.0-or-later
"""What a Bluetooth keyboard, media remote and mouse sends (USB HID usage tables), and the names of all keys."""
from collections import deque
from typing import NamedTuple

KEYBOARD, MEDIA, MOUSE, SYSTEM = 1, 2, 3, 4
REPORT_MAP = bytes.fromhex(
    '05010906A1018501' '050719E029E71500250175019508' '8102' '750895018101'          # keyboard: modifiers, a free byte,
    '05081901290575019505' '9102' '750395019101' '050719002AFF00150026FF0075089506' '8100' 'C0'     # lamps, 6 keys
    '050C0901A1018502150026FF0319002AFF0375109501' '8100' 'C0'                          # one media key
    '05010902A10185030901A100' '0509190129051500250175019505' '8102' '750395018101'     # mouse: 5 buttons,
    '05010930093116' '01F8' '26' 'FF07' '75109502' '8106' '09381581257F75089501' '8106' '050C0A3802' '8106' 'C0C0'   # way, wheels
    '05010980A10185041981298315012503' '75029501' '8140' '75069501' '8101' 'C0')        # power, sleep, wake up
LENGTHS = {KEYBOARD: 8, MEDIA: 2, MOUSE: 7, SYSTEM: 1}

MODIFIERS = {'Ctrl': 1, 'Shift': 2, 'Alt': 4, 'Super': 8, 'Right Ctrl': 16, 'Right Shift': 32, 'AltGr': 64, 'Right Super': 128}
_letters = {chr(65 + i): 4 + i for i in range(26)}
_digits = {c: 0x1E + i for i, c in enumerate('1234567890')}
_signs = dict(zip(('-', '=', '[', ']', '\\'), range(0x2D, 0x32))) | dict(zip((';', "'", '`', ',', '.', '/'), range(0x33, 0x39)))
_edit = {'Enter': 0x28, 'Escape': 0x29, 'Backspace': 0x2A, 'Tab': 0x2B, 'Space': 0x2C, 'Insert': 0x49, 'Delete': 0x4C, 'Caps Lock': 0x39,
         'Print Screen': 0x46, 'Scroll Lock': 0x47, 'Pause Break': 0x48, 'Context menu': 0x65}
_move = {'Up': 0x52, 'Down': 0x51, 'Left': 0x50, 'Right': 0x4F, 'Home': 0x4A, 'End': 0x4D, 'Page Up': 0x4B, 'Page Down': 0x4E}
_f = {f'F{i + 1}': 0x3A + i for i in range(12)} | {f'F{i + 13}': 0x68 + i for i in range(12)}
_pad = {'Num Lock': 0x53, 'Keypad /': 0x54, 'Keypad *': 0x55, 'Keypad minus': 0x56, 'Keypad plus': 0x57, 'Keypad Enter': 0x58, 'Keypad .': 0x63,
        'Keypad 0': 0x62} | {f'Keypad {i}': 0x58 + i for i in range(1, 10)}
_media = {'Play/Pause': 0xCD, 'Play': 0xB0, 'Pause': 0xB1, 'Stop': 0xB7, 'Next track': 0xB5, 'Previous track': 0xB6, 'Fast forward': 0xB3,
          'Rewind': 0xB4, 'Record': 0xB2, 'Eject': 0xB8, 'Volume up': 0xE9, 'Volume down': 0xEA, 'Mute': 0xE2}
_device = {'Go back': 0x224, 'Home screen': 0x223, 'Menu': 0x40, 'Power': 0x30, 'Channel up': 0x9C, 'Channel down': 0x9D, 'Guide': 0x8D,
           'Info': 0x60, 'Subtitles': 0x61, 'Red': 0x69, 'Green': 0x6A, 'Blue': 0x6B, 'Yellow': 0x6C, 'Voice command': 0xCF, 'Search': 0x221,
           'Brightness up': 0x6F, 'Brightness down': 0x70, 'Keyboard light up': 0x79, 'Keyboard light down': 0x7A}
_start = {'Web browser': 0x196, 'Go forward': 0x225, 'Reload page': 0x227, 'Bookmarks': 0x22A, 'Mail': 0x18A, 'Calculator': 0x192, 'Files': 0x194,
          'Media player': 0x183}
_mouse = {'Left click': 1, 'Right click': 2, 'Middle click': 4, 'Mouse back': 8, 'Mouse forward': 16}
_wheel = {'Scroll up': (1, 0), 'Scroll down': (-1, 0), 'Scroll left': (0, -1), 'Scroll right': (0, 1)}
_system = {'Shut down': 1, 'Sleep': 2, 'Wake up': 3}
GROUPS = [('Media', _media), ('TV and device', _device), ('Arrows and pages', _move), ('Editing', _edit), ('Letters', _letters),
          ('Digits and signs', _digits | _signs), ('Function keys', _f), ('Keypad', _pad), ('Mouse', _mouse | _wheel),
          ('Start and browse', _start), ('Computer', _system), ('Modifiers', MODIFIERS)]
KEYS = _letters | _digits | _signs | _edit | _move | _f | _pad
CONSUMER = _media | _device | _start
NAMES = {n.lower(): n for _, g in GROUPS for n in g}
NAMES |= {'control': 'Ctrl', 'win': 'Super', 'windows': 'Super', 'cmd': 'Super', 'command': 'Super', 'meta': 'Super', 'option': 'Alt', 'esc': 'Escape',
          'del': 'Delete', 'ins': 'Insert', 'pgup': 'Page Up', 'pgdn': 'Page Down', 'return': 'Enter', 'right alt': 'AltGr'}
_shifted = dict(zip('!@#$%^&*()_+{}|:"~<>?', '1234567890-=[]\\;\'`,./'))


class Press(NamedTuple):
    """Everything that is down at the same time"""
    mods: int = 0
    keys: tuple = ()
    media: int = 0
    buttons: int = 0
    system: int = 0
    wheel: tuple = (0, 0)


def split(chord):
    """'ctrl + c' -> ['Ctrl', 'C'], in the usual spelling"""
    out = []
    for part in str(chord).split('+'):
        name = NAMES.get(' '.join(part.split()).lower())
        if not name:
            raise ValueError(f'There is no key called “{part.strip()}”.')
        if name not in out:
            out.append(name)
    return out


def press(chord):
    mods, keys, media, buttons, system, wheel = 0, [], 0, 0, 0, (0, 0)
    for n in split(chord):
        if n in MODIFIERS:
            mods |= MODIFIERS[n]
        elif n in KEYS:
            keys.append(KEYS[n])
        elif n in CONSUMER:
            if media:
                raise ValueError('Only one media key fits in a combination.')
            media = CONSUMER[n]
        elif n in _mouse:
            buttons |= _mouse[n]
        elif n in _wheel:
            wheel = _wheel[n]
        else:
            system = _system[n]
    if len(keys) > 6:
        raise ValueError('A keyboard can send 6 keys at the same time.')
    return Press(mods, tuple(keys), media, buttons, system, wheel)


def letter(c):
    """A character as a key of the US layout, or None"""
    if c in ('\n', '\t', ' '):
        return Press(0, ({'\n': 0x28, '\t': 0x2B, ' ': 0x2C}[c],))
    if c in _shifted:
        return Press(2, (KEYS[_shifted[c]],))
    if c.upper() in KEYS and len(c) == 1 and c.isascii():
        return Press(2 if c.isupper() else 0, (KEYS[c.upper()],))
    return None


def clamp(v, most):
    return max(-most, min(most, v))


class Sender:
    """Turns buttons into reports, one after the other. emit(report, bytes) sends, later(ms, call) is a timer."""
    GAP = 10        # milliseconds between two reports, so that none gets lost and their order is kept

    def __init__(self, emit, later, on_latch=lambda: None):
        self.emit, self.later, self.on_latch = emit, later, on_latch
        self.queue, self.running = deque(), False
        self.held, self.latched, self.used = {}, {}, False      # button -> Press
        self.way, self.rest = [0, 0, 0, 0], [0.0, 0.0, 0.0, 0.0]
        self.last = {}
        self.run = 0                # goes up to end a sequence that is still running

    # what the buttons do
    def press(self, button):
        """Down until release(), so that the other side repeats the key as with a real keyboard"""
        if button.latch or len(button.send) != 1 or not isinstance(button.send[0], str):
            return self.tap(button)
        p = press(button.send[0])
        self.held[id(button)] = p
        self._state()
        if p.wheel != (0, 0):
            self._scroll(id(button), p.wheel)

    def release(self, button=None):
        if button is None:
            self.held.clear()
        elif self.held.pop(id(button), None) is None:
            return
        self._unlatch()
        self._state()

    def tap(self, button):
        if button.latch:
            if id(button) in self.latched:
                del self.latched[id(button)]
            else:
                self.latched[id(button)] = press(button.send[0])
            self.on_latch()
            return self._state()
        self.steps(button.send)

    def steps(self, send):
        """A combination, or several things one after the other"""
        for s in send:
            if isinstance(s, str):
                p = press(s)
                self._add(lambda p=p: self._state(p))
                self._add(lambda p=p: p.wheel != (0, 0) and self.emit(MOUSE, bytes(5) + bytes(x & 255 for x in p.wheel)))
                self._add(lambda: (self._unlatch(), self._state()), 20)
            elif 'text' in s:
                self.type(s['text'])
            else:
                self._add(lambda: None, s['wait'])

    def type(self, text):
        """Returns the characters that a US keyboard doesn't have"""
        missing = []
        for c in text:
            p = letter(c)
            if not p:
                missing.append(c)
                continue
            self._add(lambda p=p: self._state(p))
            self._add(lambda: (self._unlatch(), self._state()))
        return ''.join(dict.fromkeys(missing))

    def move(self, dx, dy, wheel=0, sideways=0):
        """Collects movements, because more come in than Bluetooth can send."""
        idle = not any(self.way)
        for i, v in enumerate((dx, dy, wheel, sideways)):
            self.rest[i] += v
            whole = int(self.rest[i])
            self.rest[i] -= whole
            self.way[i] += whole
        if idle and any(self.way):
            self._add(self._moved)

    def stop(self):
        """Lets go of everything, for example when the page is closed"""
        self.run += 1
        self.queue.clear()
        self.held.clear()
        self.latched.clear()
        self.way = [0, 0, 0, 0]
        self.on_latch()
        self._state()

    # how it is sent
    def _moved(self):
        x, y, w, s = (clamp(v, m) for v, m in zip(self.way, (2047, 2047, 127, 127)))
        self.way = [v - u for v, u in zip(self.way, (x, y, w, s))]
        self.emit(MOUSE, bytes([self._buttons()]) + x.to_bytes(2, 'little', signed=True) + y.to_bytes(2, 'little', signed=True) + bytes([w & 255, s & 255]))
        if any(self.way):
            self._add(self._moved)

    def _buttons(self, *more):
        out = 0
        for p in (*self.held.values(), *more):
            out |= p.buttons
        return out

    def _unlatch(self):
        if self.latched:
            self.latched.clear()
            self.on_latch()

    def _scroll(self, key, wheel, first=True):
        if key in self.held:
            self.move(0, 0, *wheel)
            self.later(350 if first else 90, lambda: self._scroll(key, wheel, False))

    def _state(self, *more):
        """Sends what is down now. Only reports that have changed are sent."""
        all_ = [*self.latched.values(), *self.held.values(), *more]
        mods, keys = 0, []
        for p in all_:
            mods |= p.mods
            keys += [k for k in p.keys if k not in keys]
        now = {KEYBOARD: bytes([mods, 0, *(keys + [0] * 6)[:6]]), MEDIA: next((p.media for p in reversed(all_) if p.media), 0).to_bytes(2, 'little'),
               MOUSE: bytes([self._buttons(*self.latched.values(), *more)]) + bytes(6), SYSTEM: bytes([next((p.system for p in all_ if p.system), 0)])}
        for report, data in now.items():
            if data != self.last.get(report, bytes(LENGTHS[report])):
                self.last[report] = data
                self.emit(report, data)

    def _add(self, call, wait=0):
        self.queue.append((call, wait))
        if not self.running:
            self.running = True
            self._next(self.run)

    def _next(self, run):
        if not self.queue or run != self.run:
            self.running = bool(self.queue)
            if self.queue:
                self._next(self.run)
            return
        call, wait = self.queue.popleft()
        if wait:
            self.later(wait, lambda: (run == self.run and call(), self.later(self.GAP, lambda: self._next(run))))
        else:
            call()
            self.later(self.GAP, lambda: self._next(run))
