# SPDX-License-Identifier: GPL-3.0-or-later
"""Bluetooth remotes: small JSON files (.btremote) with rows of buttons.

{"type": "bluetooth remote", "version": 1, "rows": [
  {"buttons": [{"name": "Play", "icon": "media-playback-start-symbolic", "send": ["Play/Pause"]}, {"blank": true}, ...]},
  {"touchpad": 220, "gestures": {"up3": ["Super"], "tap4": []}}, {"typing": true}]}
send is a list: "Ctrl+C" is a combination, {"text": "..."} is typed, {"wait": 300} is a pause in milliseconds."""
from dataclasses import dataclass, field
import json
import os

from . import hid

EXT = '.btremote'
# what a touchpad sends if nothing else is chosen: touches and swipes with that many fingers, and one step of zoom
GESTURES = {'tap2': ['Right click'], 'tap3': ['Middle click'], 'tap4': [], 'apart': ['Ctrl+Scroll up'], 'together': ['Ctrl+Scroll down'],
            'left3': ['Mouse forward'], 'right3': ['Mouse back'], 'up3': ['Super'], 'down3': ['Super+D'],
            'left4': [], 'right4': [], 'up4': [], 'down4': []}
COLORS = ('', 'accent', 'red', 'green', 'yellow', 'blue')


class BadRemote(ValueError):
    pass


@dataclass(eq=False)
class Button:
    name: str = ''
    icon: str = ''
    send: list = field(default_factory=list)
    color: str = ''
    width: int = 1
    latch: bool = False         # stays down until the next key, for Shift and the like
    blank: bool = False


@dataclass(eq=False)
class Row:
    buttons: list = field(default_factory=list)
    touchpad: int = 0           # height
    typing: bool = False
    gestures: dict = field(default_factory=dict)        # only those that differ from GESTURES

    def gesture(self, name):
        return self.gestures.get(name, GESTURES[name])


def label(send):
    """What a button sends, for people"""
    out = []
    for s in send:
        out.append(s.replace('+', ' + ') if isinstance(s, str) else f'“{s["text"].rstrip(chr(10))}”' + (' + Enter' if s['text'].endswith(chr(10)) else '') if 'text' in s else f'{s["wait"]} ms')
    return ', '.join(out)


def _step(s):
    if isinstance(s, str):
        hid.press(s)                                # tells what is wrong with it
        return '+'.join(hid.split(s))
    if isinstance(s, dict) and isinstance(s.get('text'), str) and len(s['text']) <= 2000:
        return {'text': s['text']}
    if isinstance(s, dict) and type(s.get('wait')) is int:
        return {'wait': max(10, min(10000, s['wait']))}
    raise BadRemote('A button sends something unknown.')


def _button(b):
    if not isinstance(b, dict):
        raise BadRemote('A button is damaged.')
    width = b.get('width', 1)
    width = max(1, min(12, width)) if type(width) is int else 1
    if b.get('blank'):
        return Button(blank=True, width=width)
    send = b.get('send', [])
    if not isinstance(send, list) or len(send) > 50:
        raise BadRemote('A button is damaged.')
    send = [_step(s) for s in send]
    latch = b.get('latch') is True and len(send) == 1 and isinstance(send[0], str)
    text = lambda k: b[k][:60] if isinstance(b.get(k), str) else ''
    return Button(text('name'), text('icon'), send, text('color') if b.get('color') in COLORS else '', width, latch)


def parse(text):
    try:
        d = json.loads(text)
    except ValueError:
        raise BadRemote('This is not a Bluetooth remote.') from None
    if not isinstance(d, dict) or d.get('type') != 'bluetooth remote' or not isinstance(d.get('rows'), list):
        raise BadRemote('This is not a Bluetooth remote.')
    rows = []
    for r in d['rows'][:100]:
        if not isinstance(r, dict):
            raise BadRemote('A row is damaged.')
        if r.get('typing'):
            rows.append(Row(typing=True))
        elif type(r.get('touchpad')) is int:
            own = r.get('gestures') if isinstance(r.get('gestures'), dict) else {}
            try:
                own = {k: [_step(s) for s in v] for k, v in own.items() if k in GESTURES and isinstance(v, list) and len(v) <= 50}
            except ValueError as e:
                raise BadRemote(str(e)) from None
            rows.append(Row(touchpad=max(100, min(600, r['touchpad'])), gestures={k: v for k, v in own.items() if v != GESTURES[k]}))
        elif isinstance(r.get('buttons'), list):
            try:
                rows.append(Row([_button(b) for b in r['buttons'][:24]]))
            except ValueError as e:
                raise BadRemote(str(e)) from None
        else:
            raise BadRemote('A row is damaged.')
    return rows


def dump(rows):
    def button(b):
        if b.blank:
            return {'blank': True} | ({'width': b.width} if b.width > 1 else {})
        d = {'name': b.name, 'icon': b.icon, 'send': b.send, 'color': b.color, 'width': b.width if b.width > 1 else 0, 'latch': b.latch}
        return {k: v for k, v in d.items() if v}
    lines = [json.dumps({'typing': True} if r.typing else {'touchpad': r.touchpad} | ({'gestures': r.gestures} if r.gestures else {}) if r.touchpad else {'buttons': [button(b) for b in r.buttons]},
                        ensure_ascii=False) for r in rows]
    return '{"type": "bluetooth remote", "version": 1, "rows": [\n  ' + ',\n  '.join(lines) + '\n]}\n'


def load(path):
    if os.path.getsize(path) > 1_000_000:
        raise BadRemote('This file is too large for a remote.')
    with open(path, encoding='utf-8', errors='replace') as f:
        return parse(f.read())


def save(path, rows):
    """Writes next to the old file first, so that a full disk can't destroy it."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + '.new', 'w', encoding='utf-8') as f:
        f.write(dump(rows))
        f.flush()
        os.fsync(f.fileno())
    os.replace(path + '.new', path)
