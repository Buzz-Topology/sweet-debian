# SPDX-License-Identifier: GPL-3.0-or-later
"""The Bluetooth keyboard as other devices see it: a HID service and a battery, offered to BlueZ over D-Bus.
Used by the app, and by the service in bluetooth-service/, which has its own copy."""
import glob
import os

from gi.repository import Gio, GLib

try:
    from . import hid
except ImportError:                 # the copy of the service
    import hid

BASE = '/io/github/sweetdebian/InfraredRemote'
OM, PROPS = 'org.freedesktop.DBus.ObjectManager', 'org.freedesktop.DBus.Properties'
SERVICE, CHAR, DESC = (f'org.bluez.Gatt{n}1' for n in ('Service', 'Characteristic', 'Descriptor'))
# Fixed addresses, because Android only asks for them once, when it pairs. Below 256, because Android 11 keeps only 8 bits of them.
FIRST = {0x1812: 0xC0, 0x180F: 0xE0}
XML = f'''<node>
<interface name="{OM}"><method name="GetManagedObjects"><arg type="a{{oa{{sa{{sv}}}}}}" direction="out"/></method></interface>
<interface name="{SERVICE}"><property name="UUID" type="s" access="read"/><property name="Primary" type="b" access="read"/>
 <property name="Handle" type="q" access="read"/></interface>
<interface name="{CHAR}">
 <method name="ReadValue"><arg type="a{{sv}}" direction="in"/><arg type="ay" direction="out"/></method>
 <method name="WriteValue"><arg type="ay" direction="in"/><arg type="a{{sv}}" direction="in"/></method>
 <method name="StartNotify"/><method name="StopNotify"/>
 <property name="UUID" type="s" access="read"/><property name="Service" type="o" access="read"/><property name="Flags" type="as" access="read"/>
 <property name="Handle" type="q" access="read"/>
 <property name="Value" type="ay" access="read"/><property name="Notifying" type="b" access="read"/></interface>
<interface name="{DESC}">
 <method name="ReadValue"><arg type="a{{sv}}" direction="in"/><arg type="ay" direction="out"/></method>
 <property name="UUID" type="s" access="read"/><property name="Characteristic" type="o" access="read"/><property name="Flags" type="as" access="read"/>
 <property name="Handle" type="q" access="read"/></interface>
</node>'''
V = GLib.Variant


def uuid(n):
    return f'0000{n:04x}-0000-1000-8000-00805f9b34fb'


def battery():
    for p in glob.glob('/sys/class/power_supply/*/capacity'):
        try:
            with open(os.path.join(os.path.dirname(p), 'type')) as t, open(p) as c:
                if t.read().strip() == 'Battery':
                    return max(0, min(100, int(c.read())))
        except (OSError, ValueError):
            pass
    return 100


class Part:
    """A service, characteristic or descriptor"""

    def __init__(self, path, kind, number, handle, flags=(), value=b'', parent=''):
        self.path, self.kind, self.number, self.handle, self.flags, self.value, self.parent = path, kind, number, handle, list(flags), bytes(value), parent
        self.on = False                     # whether somebody listens

    def props(self):
        p = {'UUID': V('s', uuid(self.number)), 'Handle': V('q', self.handle)}
        if self.kind == SERVICE:
            return p | {'Primary': V('b', True)}
        p['Flags'] = V('as', self.flags)
        if self.kind == DESC:
            return p | {'Characteristic': V('o', self.parent)}
        return p | {'Service': V('o', self.parent), 'Value': V('ay', self.value), 'Notifying': V('b', self.on)}


class Tree:
    """used(path of the device) is called when a device reads the keyboard, listening(part) when one starts or stops to listen."""

    def __init__(self, used, listening):
        self.used, self.listening = used, listening
        self.parts, self.reports, self.bus, self.next = [], {}, None, 0
        self.info = {i.name: i for i in Gio.DBusNodeInfo.new_for_xml(XML).interfaces}
        s = self._add(SERVICE, 0x1812, name='hid').path
        self._add(CHAR, 0x2A4A, ['encrypt-read'], b'\x11\x01\x00\x03', s, 'information')
        self._add(CHAR, 0x2A4B, ['encrypt-read'], hid.REPORT_MAP, s, 'map')
        self._add(CHAR, 0x2A4C, ['write-without-response'], b'\0', s, 'control')
        self._add(CHAR, 0x2A4E, ['encrypt-read', 'write-without-response'], b'\1', s, 'protocol')
        for n, length in hid.LENGTHS.items():
            self.reports[n] = self._add(CHAR, 0x2A4D, ['encrypt-read', 'notify'], bytes(length), s, f'report{n}')
            self._add(DESC, 0x2908, ['encrypt-read'], bytes([n, 1]), self.reports[n].path, 'reference')
        lamps = self._add(CHAR, 0x2A4D, ['encrypt-read', 'encrypt-write', 'write-without-response'], b'\0', s, 'lamps')
        self._add(DESC, 0x2908, ['encrypt-read'], bytes([hid.KEYBOARD, 2]), lamps.path, 'reference')
        b = self._add(SERVICE, 0x180F, name='battery').path
        self.level = self._add(CHAR, 0x2A19, ['encrypt-read', 'notify'], bytes([battery()]), b, 'level')

    def _add(self, kind, number, flags=(), value=b'', parent='', name=''):
        """BlueZ needs an address for the declaration before a characteristic, and one after it for 'notify'."""
        if kind == SERVICE:
            handle = FIRST[number]
        else:
            handle = self.next + (kind == CHAR)
        self.next = handle + 1 + ('notify' in flags)
        p = Part(f'{parent or BASE}/{name}', kind, number, handle, flags, value, parent)
        self.parts.append(p)
        return p

    def export(self, bus):
        self.bus = bus
        tree = lambda *a: a[-1].return_value(V('(a{oa{sa{sv}}})', ({p.path: {p.kind: p.props()} for p in self.parts},)))
        bus.register_object(BASE, self.info[OM], tree, None, None)
        for p in self.parts:
            bus.register_object(p.path, self.info[p.kind], lambda *a, p=p: self._asked(p, a[4], a[5], a[6]), lambda *a, p=p: p.props().get(a[4]), None)

    def notify(self, part, data):
        part.value = bytes(data)
        if part.on and self.bus:
            self.bus.emit_signal(None, part.path, PROPS, 'PropertiesChanged', V('(sa{sv}as)', (CHAR, {'Value': V('ay', part.value)}, [])))

    def reset(self):
        for p in self.parts:
            p.on = False

    def _asked(self, part, method, args, call):
        if method in ('ReadValue', 'WriteValue'):
            options = args.unpack()[-1]
            if method == 'ReadValue':
                if part.path.startswith(BASE + '/hid'):
                    self.used(options.get('device', ''))
                if part is self.level:
                    part.value = bytes([battery()])
                return call.return_value(V('(ay)', (part.value[options.get('offset', 0):],)))
        else:
            part.on = method == 'StartNotify'
            self.listening(part)
        call.return_value(None)
