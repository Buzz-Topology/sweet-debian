#!/usr/bin/python3
"""Compares protocols.py with the Flipper Zero firmware's own encoder. Run compare.sh."""
import os, random, subprocess, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from irremote import irfile, protocols

random.seed(1)
cases = []
for name in protocols.NAMES:
    for a, c in [(0, 0), (0xffffffff, 0xffffffff), (1, 0), (0, 1), (0x04, 0x08)]:
        cases += [(name, a, c, n) for n in range(5)]
    cases += [(name, random.getrandbits(32), random.getrandbits(32), random.randrange(6)) for _ in range(2000)]
for path in sys.argv[2:]:                       # and every known button in the libraries
    cases += [(s.protocol, s.address, s.command, 1) for s in irfile.load(path) if s.protocol]
out = subprocess.run([sys.argv[1]], input='\n'.join('%s %x %x %d' % c for c in cases), text=True, capture_output=True, check=True).stdout.splitlines()
assert len(out) == len(cases), (len(out), len(cases))
bad = 0
for case, line in zip(cases, out):
    if line == 'unknown':
        sys.exit(f'the firmware does not know {case[0]}')
    hz, *want = [int(x) for x in line.split()]
    want = [abs(x) for x in want[1:]] if want and want[0] < 0 else [abs(x) for x in want]     # without the first pause
    got = protocols.encode(*case)
    if got != want or hz != protocols.carrier(case[0]):
        bad += 1
        if bad < 6:
            print('DIFFERENT', case, hz, protocols.carrier(case[0]), '\n  firmware', want[:80], '\n  this app', got[:80])
print(f'{len(cases)} signals compared in {len(protocols.NAMES)} protocols, {bad} different')
sys.exit(bad > 0)
