# SPDX-License-Identifier: GPL-3.0-or-later
"""Favorites and the look of the buttons, kept in one small JSON file."""
import json
import os
import re

DEFAULTS = {'size': 100, 'shape': 'round', 'names': False, 'columns': 0, 'vibrate': 'off', 'awake': False, 'favorites': [], 'hosts': [], 'pointer': 100, 'scroll': 100, 'natural': True,
            'targets': {}}      # remote: address of the only device that gets its keys
SHAPES = ('round', 'square')
VIBRATE = ('off', 'light', 'medium', 'strong')
SMALLEST, LARGEST = 70, 160


class Settings(dict):
    def __init__(self, path):
        super().__init__(DEFAULTS, favorites=[], hosts=[], targets={})
        self.path = path
        try:
            with open(path, encoding='utf-8') as f:
                read = json.load(f)
        except (OSError, ValueError):
            read = {}
        if isinstance(read, dict) and read.get('vibrate') is True:      # from the first version
            read['vibrate'] = 'medium'
        for k, v in read.items() if isinstance(read, dict) else ():
            if k in DEFAULTS and type(v) is type(DEFAULTS[k]):      # a damaged entry falls back to the default
                self[k] = v
        self['size'] = max(SMALLEST, min(LARGEST, self['size']))
        self['columns'] = self['columns'] if self['columns'] in (2, 3, 4, 5) else 0
        self['shape'] = self['shape'] if self['shape'] in SHAPES else 'round'
        self['vibrate'] = self['vibrate'] if self['vibrate'] in VIBRATE else 'off'
        self['pointer'], self['scroll'] = max(30, min(300, self['pointer'])), max(30, min(300, self['scroll']))
        for k in ('favorites', 'hosts'):
            self[k] = list(dict.fromkeys(f for f in self[k] if isinstance(f, str)))
        self['targets'] = {k: v for k, v in self['targets'].items() if isinstance(v, str) and re.fullmatch('[0-9A-F]{2}(:[0-9A-F]{2}){5}', v)}

    def save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + '.new'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(self, f, indent=1)
        os.replace(tmp, self.path)

    def star(self, name, on):
        """name is the path inside the folder of remotes"""
        self['favorites'] = [f for f in self['favorites'] if f != name] + ([name] if on else [])

    def moved(self, old, new=None):
        """Keeps a favorite and the chosen device when a remote gets another name, and drops them when it is gone."""
        if (target := self['targets'].pop(old, None)) and new:
            self['targets'][new] = target
        self['favorites'] = [f if f != old else new for f in self['favorites'] if f != old or new]


def css(s):
    """The part of the style that depends on the settings"""
    px = lambda n: f'{round(n * s["size"] / 100)}px'
    corner = '999px' if s['shape'] == 'round' else px(12)
    return f'''
.remote button {{ min-height: {px(50)}; min-width: {px(50)}; padding: {px(8)} {px(8)}; font-size: {s['size']}%; border-radius: {px(12)}; }}
.remote button image {{ -gtk-icon-size: {px(24)}; }}
.remote button.round {{ border-radius: {corner}; min-height: {px(56)}; min-width: {px(56)}; }}
.remote button.color {{ min-width: {px(44)}; }}
.remote button.extra {{ min-width: {px(64) if not s['columns'] else '0px'}; padding: {px(8)} {px(8) if not s['columns'] else '4px'}; }}
.remote button.bt {{ min-width: 0; padding: {px(8)} {px(2)}; border-radius: {px(33) if s['shape'] == 'round' else px(12)}; }}
.remote .rocker {{ border-radius: {px(32) if s['shape'] == 'round' else px(12)}; }}
.remote .rocker button {{ min-height: {px(56)}; min-width: {px(64)}; border-radius: {px(32) if s['shape'] == 'round' else px(12)}; }}
.remote .rocker label.caption {{ margin: {px(4)} {px(8)}; }}
'''
