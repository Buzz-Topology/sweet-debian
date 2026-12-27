# SPDX-License-Identifier: GPL-3.0-or-later
"""Turns the protocols of Flipper Zero .ir files into pulse timings.

The layouts and timings follow lib/infrared in the Flipper Zero firmware. tests/compare.sh checks this file against it.
A signal is a list of microseconds: on, off, on, ... It starts and ends with "on".
"""
from typing import NamedTuple


class Pulse(NamedTuple):
    """Bits told apart by the length of the pulse or of the pause after it."""
    mark: int
    space: int
    one: tuple
    zero: tuple
    stop: bool          # a last pulse, so that the last pause has an end
    carrier: int = 38000
    sends: int = 1      # how often a device wants to hear the code at least
    silence: int = 0    # pause before the code is sent again


_NEC = Pulse(9000, 4500, (560, 1690), (560, 560), True)
_SIRC = Pulse(2400, 600, (1200, 600), (600, 600), False, 40000, 3)
PULSE = {
    'NEC': _NEC, 'NECext': _NEC, 'NEC42': _NEC, 'NEC42ext': _NEC,
    'Samsung32': Pulse(4500, 4500, (550, 1650), (550, 550), True),
    'SIRC': _SIRC, 'SIRC15': _SIRC, 'SIRC20': _SIRC,
    'Kaseikyo': Pulse(3456, 1728, (432, 1296), (432, 432), True, silence=130000),
    'RCA': Pulse(4000, 4000, (500, 2000), (500, 1000), True, silence=8000),
    # The 33rd bit is the last pulse, and its pause counts too
    'Pioneer': Pulse(8500, 4225, (500, 1500), (500, 500), False, 40000, 2, 26000),
}
MANCHESTER = {'RC5': 888, 'RC5X': 888, 'RC6': 444}
NAMES = [*PULSE, *MANCHESTER]


def _reverse(value):
    return int(f'{value & 0xff:08b}'[::-1], 2)


def _bits(protocol, a, c, toggle):
    """The bits as a number, lowest bit first, and how many there are."""
    if protocol == 'NEC':
        a, c = a & 0xff, c & 0xff
        return a | (a ^ 0xff) << 8 | c << 16 | (c ^ 0xff) << 24, 32
    if protocol == 'NECext':
        return a & 0xffff | (c & 0xffff) << 16, 32
    if protocol == 'NEC42':
        a, c = a & 0x1fff, c & 0xff
        return a | (a ^ 0x1fff) << 13 | c << 26 | (c ^ 0xff) << 34, 42
    if protocol == 'NEC42ext':
        return a & 0x3ffffff | (c & 0xffff) << 26, 42
    if protocol == 'Samsung32':
        a, c = a & 0xff, c & 0xff
        return a | a << 8 | c << 16 | (c ^ 0xff) << 24, 32
    if protocol in ('SIRC', 'SIRC15', 'SIRC20'):
        n = {'SIRC': 5, 'SIRC15': 8, 'SIRC20': 13}[protocol]
        return c & 0x7f | (a & (1 << n) - 1) << 7, 7 + n
    if protocol == 'RCA':
        a, c = a & 0xf, c & 0xff
        return a | c << 4 | (a ^ 0xf) << 12 | (c ^ 0xff) << 16, 24
    if protocol == 'Pioneer':
        a, c = a & 0xff, c & 0xff
        return a | (a ^ 0xff) << 8 | c << 16 | (c ^ 0xff) << 24, 33
    if protocol == 'Kaseikyo':
        d = [a >> 8 & 0xff, a >> 16 & 0xff]
        parity = d[0] ^ d[1]
        d.append((parity & 0xf) ^ (parity >> 4) | (a >> 4 & 0xf) << 4)
        d.append(a & 0xf | (c & 0xf) << 4)
        d.append((a >> 24 & 3) << 6 | c >> 4 & 0xff)
        d.append(d[2] ^ d[3] ^ d[4])
        return int.from_bytes(bytes(d), 'little'), 48
    if protocol in ('RC5', 'RC5X'):
        v = 1 | (protocol == 'RC5') << 1 | toggle << 2
        v |= _reverse(a) >> 3 << 3 | _reverse(c) >> 2 << 8
        return v ^ 0x3fff, 14
    if protocol == 'RC6':
        return 1 | toggle << 4 | _reverse(a) << 5 | _reverse(c) << 13, 21
    raise ValueError(f'unknown protocol {protocol}')


def _join(parts):
    """Joins (on?, microseconds) pieces to on, off, on, ... without a pause at either end."""
    out, last = [], None
    for on, us in parts:
        if on == last:
            out[-1] += us
        elif out or on:
            out.append(us)
            last = on
    return out if last else out[:-1]


def _frame(protocol, address, command, toggle):
    bits, count = _bits(protocol, address, command, toggle)
    if protocol in MANCHESTER:
        half = MANCHESTER[protocol]
        parts = [(True, 2666), (False, 889)] if protocol == 'RC6' else []
        for i in range(count):
            one = bool(bits >> i & 1)
            us = half * 2 if protocol == 'RC6' and i == 4 else half     # the toggle bit of RC6 is twice as long
            parts += [(one, us), (not one, us)]
        return parts if parts[-1][0] else parts[:-1]     # the last pause isn't sent
    p = PULSE[protocol]
    parts = [(True, p.mark), (False, p.space)]
    for i in range(count):
        on, off = p.one if bits >> i & 1 else p.zero
        parts += [(True, on), (False, off)]
    if p.stop:
        parts.append((True, p.zero[0]))
    return parts


def carrier(protocol):
    return 36000 if protocol in MANCHESTER else PULSE[protocol].carrier


def least_sends(protocol):
    return 1 if protocol in MANCHESTER else PULSE[protocol].sends


def encode(protocol, address, command, sends=0, toggle=False):
    """The signal for one press. More sends are what a remote does while the button is held."""
    sends = max(sends, least_sends(protocol))
    frame = _frame(protocol, address, command, toggle)
    length = sum(us for _, us in frame)
    parts = list(frame)
    for n in range(1, sends):
        if protocol.startswith('NEC'):
            pause = 110000 - (length if n == 1 else 9000 + 2250 + 560)
            parts += [(False, pause), (True, 9000), (False, 2250), (True, 560)]
        elif protocol == 'Samsung32':
            parts += [(False, 46000 if n == 1 else 97000), (True, 4500), (False, 4500), (True, 550), (False, 1650), (True, 550)]
        elif protocol.startswith('SIRC'):
            # Sony counts 45 ms from start to start. The pause after the last bit is part of it.
            parts += [(False, 45000 - (length - 600) - 600), *frame]
        else:
            pause = 27000 if protocol in MANCHESTER else PULSE[protocol].silence
            parts += [(False, pause), *frame]
    return _join(parts)
