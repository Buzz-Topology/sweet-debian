# SPDX-License-Identifier: GPL-3.0-or-later
"""Reads and writes Flipper Zero .ir files (remotes and universal libraries)."""
from dataclasses import dataclass, field
import os
import re

from . import protocols

HEADERS = ('IR signals file', 'IR library file')


class BadFile(ValueError):
    pass


@dataclass
class Signal:
    name: str
    protocol: str = ''              # empty for raw signals
    address: int = 0
    command: int = 0
    frequency: int = 38000
    duty_cycle: float = 0.33
    data: list = field(default_factory=list)

    def code(self):
        """What is sent, without the name, to find the same signal again."""
        return (self.protocol, self.address, self.command) if self.protocol else (self.frequency, tuple(self.data))

    def carrier(self):
        return protocols.carrier(self.protocol) if self.protocol else self.frequency

    def pulses(self, sends=0, toggle=False):
        if self.protocol:
            return protocols.encode(self.protocol, self.address, self.command, sends, toggle)
        one = self.data if len(self.data) % 2 else self.data[:-1]       # a pause at the end says nothing
        out = list(one)
        for _ in range(1, sends):
            out += [self.data[-1] if len(self.data) % 2 == 0 and self.data[-1] > 10000 else 100000, *one]
        return out


def _hex(text):
    parts = text.split()
    if len(parts) != 4:
        raise ValueError('expected 4 bytes')
    return int.from_bytes(bytes(int(p, 16) for p in parts), 'little')


def _signal(f):
    if f.get('type') == 'parsed':
        if f['protocol'] not in protocols.NAMES:
            raise ValueError(f'unknown protocol {f["protocol"]}')
        return Signal(f['name'], f['protocol'], _hex(f['address']), _hex(f['command']))
    if f.get('type') == 'raw':
        data = [int(x) for x in f['data'].split()]
        hz, duty = int(f['frequency']), float(f['duty_cycle'])
        if not data or min(data) <= 0 or max(data) > 1000000 or len(data) > 4096:
            raise ValueError('impossible timings')
        if not 10000 <= hz <= 100000 or not 0 < duty <= 1:
            raise ValueError('impossible carrier')
        return Signal(f['name'], frequency=hz, duty_cycle=duty, data=data)
    raise ValueError('neither "parsed" nor "raw"')


def parse(text, problems=None):
    """All signals. Buttons that can't be used are left out and described in problems, if that is a list."""
    lines = [l.strip() for l in text.lstrip('\ufeff').splitlines()]
    pairs = [(n, *map(str.strip, l.split(':', 1))) for n, l in enumerate(lines, 1) if ':' in l and not l.startswith('#')]
    if not pairs or pairs[0][1] != 'Filetype' or pairs[0][2] not in HEADERS:
        raise BadFile('This is not a Flipper Zero infrared file.')
    out, block = [], {}

    def finish():
        if block:
            try:
                out.append(_signal(block))
            except (KeyError, ValueError) as e:
                if problems is not None:
                    what = f'"{e.args[0]}" is missing' if isinstance(e, KeyError) else str(e)
                    problems.append(f'{block.get("name", "?")} (line {block["line"]}): {what}')

    for n, key, value in pairs[1:]:
        if key == 'Version' and not block:
            continue
        if key == 'name':
            finish()
            block = {'line': n}
        if block:
            block[key] = value
    finish()
    return out


def load(path, problems=None):
    if os.path.getsize(path) > 8_000_000:
        raise BadFile('This file is too large for a remote.')
    with open(path, encoding='utf-8', errors='replace') as f:
        return parse(f.read(), problems)


def dump(signals):
    out = ['Filetype: IR signals file', 'Version: 1']
    for s in signals:
        out += ['#', f'name: {s.name}']
        if s.protocol:
            word = lambda v: ' '.join(f'{b:02X}' for b in v.to_bytes(4, 'little'))
            out += ['type: parsed', f'protocol: {s.protocol}', f'address: {word(s.address)}', f'command: {word(s.command)}']
        else:
            out += ['type: raw', f'frequency: {s.frequency}', f'duty_cycle: {s.duty_cycle:.6f}', 'data: ' + ' '.join(map(str, s.data))]
    return '\n'.join(out) + '\n'


def save(path, signals):
    """Writes next to the old file first, so that a full disk can't destroy it."""
    tmp = path + '.new'
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(dump(signals))
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def file_name(name):
    """A safe file name for a remote, without the folder."""
    return (re.sub(r'[^\w .()+-]', '_', name).strip(' .') or 'Remote')[:80] + '.ir'


def groups(signals):
    """Splits a universal library into single devices.

    Libraries don't say where a device ends. Signals next to each other belong together as long as no button name comes
    twice and, for known protocols, the address stays the same.
    """
    out = []
    for s in signals:
        last = out[-1] if out else None
        fits = last and s.name not in {x.name for x in last} and s.protocol == last[-1].protocol and s.address == last[-1].address
        if fits:
            last.append(s)
        else:
            out.append([s])
    return out


def device_of(signals, hit):
    """All buttons of a library that belong to the same device as the code that worked."""
    if hit.protocol:
        same = [s for s in signals if (s.protocol, s.address) == (hit.protocol, hit.address)]
    else:
        same = next((g for g in groups(signals) if any(s is hit for s in g)), [hit])
    out = {hit.name: hit}
    for s in same:
        out.setdefault(s.name, s)
    return list(out.values())
