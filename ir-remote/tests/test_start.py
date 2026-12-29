#!/usr/bin/python3
"""How the service gets known devices to take the keys after it has started: python3 test_start.py. Uses a bus and a pretend BlueZ of its own."""
import json, os, subprocess, sys, tempfile, time
if 'KEYS_TEST' not in os.environ:
    sys.exit(subprocess.run(['timeout', '58', 'dbus-run-session', '--', sys.executable, '-B', os.path.abspath(__file__)], env=os.environ | {'KEYS_TEST': '1'}).returncode)
os.environ['DBUS_SYSTEM_BUS_ADDRESS'] = os.environ['DBUS_SESSION_BUS_ADDRESS']
import socket
from gi.repository import Gio, GLib
here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, here + '/../irremote'); import gatt; V = GLib.Variant; run = tempfile.TemporaryDirectory(); folder = run.name; bus = Gio.bus_get_sync(Gio.BusType.SESSION)
TV, PC = '00:11:22:33:44:55', '00:00:00:00:00:02'; MEDIA = hex(gatt.Tree(None, None).reports[2].handle); all_ = []
control = lambda m, *a: bus.call_sync('org.bluez', '/test', 'test.Control', m, V('(s)', a) if a else None, None, 0, 3000, None)
do = lambda what: control('Do', what)
bluez = subprocess.Popen([sys.executable, '-B', here + '/fake_bluez.py', folder + '/air']); service = None


def log():
    l = json.loads(control('Log').unpack()[0]); all_.extend(l); return l


def start(): return subprocess.Popen([sys.executable, '-B', here + '/fake_service.py', folder])


class App:
    def __init__(self):
        self.s = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET); self.s.settimeout(.2); self.told = []; end = time.time() + 5
        while True:
            try: self.s.connect(folder + '/keys'); break
            except OSError:
                if time.time() > end: raise
                time.sleep(.02)

    def until(self, true, seconds=12):
        end = time.time() + seconds
        while time.time() < end:
            if self.told and true(self.told[-1]): return self.told[-1]
            try: self.told.append(json.loads(self.s.recv(65536)))
            except TimeoutError: pass
        raise SystemExit(f'not reached: {self.told}, log {log()}')

    def press(self):
        """Volume up, and who has taken it"""
        log(); self.s.send(bytes([2]) + b'\xe9\0'); time.sleep(.25); self.s.send(bytes([2]) + b'\0\0'); time.sleep(.25)
        l = [x[0] for x in log() if x[1:3] == [MEDIA, 'e900']]; return sorted({'report': 'TV', 'second': 'PC'}.get(x, 'nobody') for x in l)


try:
    for _ in range(100):
        try: log(); break
        except GLib.Error: time.sleep(.05)
    # a TV is connected when the service starts, for example during an update
    open(folder + '/hosts', 'w').write(TV + '\n'); do('visible'); do('known'); log(); service = start(); app = App(); app.until(lambda d: d['calm']); l = [x[:2] for x in log()]
    assert ['RegisterApplication', 'nobody there'] in l, ('a connected device has to leave before the keyboard is offered', l); assert l.index(['Disconnect']) < l.index(['RegisterApplication', 'nobody there'])
    assert not app.told[0]['calm'] and app.told[-1]['calm'], 'the app has to wait until the keyboard is there'
    t = time.time(); d = app.until(lambda d: d['links']); took = time.time() - t; time.sleep(.3); who = app.press(); assert who == ['TV'], ('the app says that the TV is connected, but the keys go to', who, [x for x in all_ if x[0] != 'report'])
    l = [x for x in all_ if x[0] in ('Disconnect', 'look again')]; assert not [x for x in l if 'while it was reading' in x], l
    print(f'a TV that is connected during an update: right, after {took:.1f} s'); all_.clear()
    # the same TV later: nothing has changed, so it is ready at once and is left alone
    do('disconnect'); app.until(lambda d: not d['links']); do('connect'); t = time.time(); app.until(lambda d: d['links']); assert time.time() - t < 1.5; time.sleep(1.5); log()
    assert not [x for x in all_ if x[0] in ('Disconnect', 'look again')], all_; assert app.press() == ['TV']; print('the same TV later: right'); do('disconnect'); app.until(lambda d: not d['links'])
    # a computer whose copy has lost the keyboard
    service.kill(); service.wait(); open(folder + '/hosts', 'w').write(TV + '\n' + PC + '\n'); all_.clear(); service = start(); app = App(); app.until(lambda d: d['calm']); assert not [x for x in log() if x[0] == 'Disconnect'], 'nobody was there'
    do('known second'); do('connect second'); t = time.time(); d = app.until(lambda d: d['links']); took = time.time() - t; assert d['links'] == [PC], d; who = app.press(); assert who == ['PC'], (who, all_)
    assert ['look again', 'LT', 'c000e300'] in all_ and not [x for x in all_ if x[0] == 'Disconnect'], all_; print(f'a computer that has lost the keyboard: right, after {took:.1f} s'); all_.clear()
    # both, with the service starting again; the computer knows the keyboard, so it is not told anything
    do('connect'); app.until(lambda d: len(d['links']) == 2); all_.clear(); service.kill(); service.wait(); service = start(); app = App(); t = time.time(); app.until(lambda d: len(d['links']) == 2, 20); took = time.time() - t; time.sleep(.3)
    who = app.press(); assert who == ['PC', 'TV'], (who, all_); assert ['look again', 'LT', 'c000e300'] not in all_, 'it had read the keyboard'; print(f'both after a restart of the service: right, after {took:.1f} s')
    # one that leaves whenever it is told something: this must not go on for ever
    do('disconnect'); do('disconnect second'); time.sleep(.3); service.kill(); service.wait(); do('touchy'); service = start(); app = App(); app.until(lambda d: d['calm']); all_.clear(); log(); all_.clear()
    do('connect'); d = app.until(lambda d: d['links'], 20); assert d['links'] == [TV]; time.sleep(1); log(); n = len([x for x in all_ if x[0] == 'look again']); assert n == 3, (n, all_); print('a device that leaves each time: right')
finally:
    bluez.kill(); service and service.kill()
