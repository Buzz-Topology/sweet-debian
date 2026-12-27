#!/usr/bin/python3
"""Checks sending without a transmitter: what would be written, holding, stopping, and long signals."""
import glob, os, sys, threading, time
here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(here, '..'))
from irremote import irfile, transmit
from irremote.protocols import NAMES

lib = os.path.join(here, '..', 'library')
too_long = 0
for p in glob.glob(lib + '/*.ir'):
    for s in irfile.load(p):
        want = s.pulses()
        try:
            parts = transmit.split(want)
        except ValueError:
            too_long += 1; continue
        back = []
        for part, pause in parts:
            assert len(part) % 2 == 1 and len(part) <= 1023 and sum(part) < 1_000_000 and min(part) > 0, (p, s.name)
            back += part + ([pause] if pause else [])
        assert back == want, (p, s.name)
print('library signals that cannot be sent:', too_long)

wrote, when = [], []
transmit.find = lambda: '/dev/null'
transmit.fcntl.ioctl = lambda *a: 0
transmit.Transmitter._write = staticmethod(lambda fd, p: (when.append(time.monotonic()), wrote.append(list(p)), time.sleep(sum(p) / 1e6)))
errors = []; t = transmit.Transmitter(errors.append)
for name in NAMES:
    s = irfile.Signal('x', name, 4, 8); wrote.clear(); when.clear()
    t.press(s); time.sleep(0.45); t.release(); time.sleep(0.25)
    n = len(wrote); assert n >= 3, (name, n); time.sleep(0.15); assert len(wrote) == n, 'still sending after release'
    whole = s.pulses(transmit.signal_sends(s) + 2, t.toggle)
    a, b, c = wrote[:3]; assert whole[:len(a)] == a and whole[len(a) + 1:len(a) + 1 + len(b)] == b and whole[-len(c):] == c, name
    gap = when[1] - when[0] - sum(a) / 1e6; assert abs(gap - whole[len(a)] / 1e6) < 0.02, (name, gap, whole[len(a)])
print('holding works for', len(NAMES), 'protocols')
one = irfile.load(lib + '/tv.ir')[:20]; steps, ends = [], []; done = threading.Event()
t.try_all(one, 0.05, steps.append, lambda s: (ends.append(s), done.set())); time.sleep(0.6); t.stop(); assert done.wait(1)
assert 1 < len(steps) < 20 and ends == [True]; done.clear()
t.try_all(one[:3], 0.01, steps.append, lambda s: (ends.append(s), done.set())); assert done.wait(3) and ends == [True, False]
tv = irfile.load(lib + '/tv.ir'); hit = next(s for s in tv if (s.protocol, s.address, s.command) == ('NEC', 4, 8))
print('Vizio:', sorted(s.name for s in irfile.device_of(tv, hit)))
bad = []; got = irfile.parse('Filetype: IR signals file\nVersion: 1\n#\nname: A\ntype: parsed\nprotocol: Foo\naddress: 00 00 00 00\ncommand: 00 00 00 00\n#\nname: B: x\ntype: raw\nfrequency: 38000\nduty_cycle: 0.33\ndata: 1 2 3\n#\nname: C\ntype: raw\n', bad)
assert [s.name for s in got] == ['B: x'] and len(bad) == 2, (got, bad); print('problems reported:', bad)
for text in ('', 'hello', 'Filetype: Flipper SubGhz Key File\nVersion: 1\n'):
    try: irfile.parse(text); raise SystemExit('accepted ' + repr(text))
    except irfile.BadFile: pass
assert not errors, errors
print('all fine')
