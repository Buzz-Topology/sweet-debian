#!/usr/bin/python3
"""The service in bluetooth-service/ for test_bluetooth.py: a socket in the folder ARGUMENT takes the place of BlueZ's connection."""
import importlib.machinery, importlib.util, os, socket, sys
here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(here, '..', 'irremote'))
path = os.path.join(here, '..', 'bluetooth-service', 'infrared-remote-keys')
loader = importlib.machinery.SourceFileLoader('keys', path); m = importlib.util.module_from_spec(importlib.util.spec_from_loader('keys', loader)); loader.exec_module(m)
folder = sys.argv[1]; m.SOCKET, m.HOSTS, TV = folder + '/keys', folder + '/hosts', '00:11:22:33:44:55'
PC = '00:00:00:00:00:02'; m.encrypted = lambda adapter: {a for a, n in ((TV, '/air'), (PC, '/air2')) if os.path.exists(folder + n)}


def bus_say(what):
    m.Gio.bus_get_sync(m.Gio.BusType.SYSTEM).call_sync('org.bluez', '/test', 'test.Control', 'Do', m.V('(s)', (what,)), None, 0, 3000, None); return True


def channels(pid):
    found = []
    for a, n in ((TV, '/air'), (PC, '/air2')):
        if os.path.exists(folder + n): s = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET); s.connect(folder + n); found.append((a, s.detach()))
    return found


def received(adapter):                      # grows while a pretend device reads
    return os.path.getsize(folder + '/air.traffic') if os.path.exists(folder + '/air.traffic') else 0


m.calm = lambda adapter: bus_say('calm'); m.channels, m.received = channels, received; service = m.Service(); m.GLib.MainLoop().run()
