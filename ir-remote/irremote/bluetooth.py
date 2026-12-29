# SPDX-License-Identifier: GPL-3.0-or-later
"""Makes the phone a Bluetooth keyboard, media remote and mouse (HID over GATT), with BlueZ and without root.

The other device connects to the phone. It can only pair while pair() is on, and gets keys only while it is connected.
If the service in bluetooth-service/ is installed, it holds the keyboard, and the keys go through it. Without it, Android devices have to be
paired again after each start of the app."""
import json
import os
import socket
import time
import zlib

from gi.repository import Gio, GLib

from . import gatt, hid
from .gatt import BASE, OM, PROPS, V, uuid

BLUEZ, SERVICE = 'org.bluez', '/run/infrared-remote-keys/socket'
ADAPTER, DEVICE, GATT, ADV, AGENTS = (f'org.bluez.{n}1' for n in ('Adapter', 'Device', 'GattManager', 'LEAdvertisingManager', 'AgentManager'))
ADVERT, AGENT = 'org.bluez.LEAdvertisement1', 'org.bluez.Agent1'
XML = f'''<node>
<interface name="{ADVERT}"><method name="Release"/>
 <property name="Type" type="s" access="read"/><property name="ServiceUUIDs" type="as" access="read"/><property name="LocalName" type="s" access="read"/>
 <property name="Appearance" type="q" access="read"/><property name="Discoverable" type="b" access="read"/>
 <property name="MinInterval" type="u" access="read"/><property name="MaxInterval" type="u" access="read"/></interface>
<interface name="{AGENT}"><method name="Release"/><method name="Cancel"/>
 <method name="RequestPinCode"><arg type="o" direction="in"/><arg type="s" direction="out"/></method>
 <method name="DisplayPinCode"><arg type="o" direction="in"/><arg type="s" direction="in"/></method>
 <method name="RequestPasskey"><arg type="o" direction="in"/><arg type="u" direction="out"/></method>
 <method name="DisplayPasskey"><arg type="o" direction="in"/><arg type="u" direction="in"/><arg type="q" direction="in"/></method>
 <method name="RequestConfirmation"><arg type="o" direction="in"/><arg type="u" direction="in"/></method>
 <method name="RequestAuthorization"><arg type="o" direction="in"/></method>
 <method name="AuthorizeService"><arg type="o" direction="in"/><arg type="s" direction="in"/></method></interface>
</node>'''


class Keyboard:
    """changed() is called when something about the connection is different. ask(kind, device, number, answer) has to ask the person:
    kind is 'compare', 'allow' or 'show'. answer is None for 'show', and ask(None, ...) closes the question."""

    def __init__(self, changed, ask, hosts=()):
        self.changed, self.ask = changed, ask
        self.hosts = list(hosts)            # addresses of devices that have used this keyboard
        self.objects, self.adapter = {}, None
        self.bus, self.error, self.registered = None, '', False
        self.wanted, self.pairing, self.pairable_before = False, False, None
        self.advert, self.advert_busy = None, False           # None or whether it is visible for everyone
        self.last = None                    # (path, time) of the last connection. The chip is not visible any more since then, but BlueZ does not say so
        self.waits = False
        self.agent_id, self.advert_id = 0, 0
        self.service, self.links, self.old = None, [], False     # the service, the devices it is connected to, whether it is outdated
        self.target, self.can_choose = '', False        # address of the only device that gets the keys; whether the service can do that
        self.calm = False                   # the service has set the speed and offers the keyboard, so the phone can become visible
        self.away = False                   # the service has just ended, and may be starting again
        self.before = set()                 # paths of the devices that were known already when pairing began
        self.refused = {}                   # address: how often a device that is not paired here has connected and gone again
        self.info = {i.name: i for i in Gio.DBusNodeInfo.new_for_xml(XML).interfaces}
        self.tree = gatt.Tree(self._used, lambda _part: (self._update(), self.changed()))
        Gio.bus_get(Gio.BusType.SYSTEM, None, self._got_bus)

    def send(self, report, data):
        if self.service:
            try:
                self.service.send(bytes([report]) + bytes(data))
            except OSError:
                pass                        # _service_says notices when it is gone
        else:
            self.tree.notify(self.tree.reports[report], data)

    def choose(self, address):
        """The keys are only for this device from now on, or for all with ''"""
        if address != self.target:
            self.target = address
            self._tell_target()
            self.changed()

    def _tell_target(self):
        if self.service:
            try:
                self.service.send(b'\0' + bytes.fromhex(self.target.replace(':', '')))
            except OSError:
                pass

    # ---- the service
    def _connect_service(self):
        if self.service or not os.path.exists(SERVICE):
            return
        s = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET | socket.SOCK_NONBLOCK)
        try:
            s.connect(SERVICE)
        except OSError as e:
            s.close()
            self.error = f'The Bluetooth service does not answer: {e.strerror}'
            GLib.timeout_add(2000, lambda: (self._update(), self.changed(), False)[2])
            return
        self.service, self.error, self.calm = s, '', False
        self._tell_target()
        GLib.io_add_watch(s.fileno(), GLib.PRIORITY_DEFAULT, GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR, self._service_says, s)

    def _service_says(self, _fd, _what, s):
        try:
            d = s.recv(65536)
        except BlockingIOError:
            return True
        except OSError:
            d = b''
        if s is not self.service:
            return False
        if d:
            d = json.loads(d)
            self.hosts, self.links, self.old = d['hosts'], d['links'], d['map'] != zlib.crc32(hid.REPORT_MAP)
            self.calm, self.can_choose = d.get('calm', True), d.get('choose', False)
        else:
            self._leave_service()
            self.away = True
            GLib.timeout_add(1500, self._back)
        self._update()
        self.changed()
        return bool(d)

    def _back(self, tries=8):
        if tries and not os.path.exists(SERVICE):       # not yet
            GLib.timeout_add(1000, self._back, tries - 1)
            return False
        self.away = False
        self._update()
        self.changed()
        return False

    def _leave_service(self):
        if self.service:
            self.service.close()
        self.service, self.links, self.can_choose = None, [], False

    def _used(self, path):
        a = self.device(path).get('Address')
        if a and a not in self.hosts:
            self.hosts.append(a)
            self.changed()

    # ---- state
    def device(self, path):
        return self.objects.get(path, {}).get(DEVICE, {})

    def name(self, path):
        d = self.device(path)
        return d.get('Alias') or d.get('Address') or 'A device'

    def powered(self):
        return bool(self.adapter and self.objects.get(self.adapter, {}).get(ADAPTER, {}).get('Powered'))

    def ready(self):
        """Somebody listens to the keys, or the chosen device does."""
        if self.service:
            return self.target in self.links if self.target and self.can_choose else bool(self.links)
        listening = any(self.tree.reports[r].on for r in (hid.KEYBOARD, hid.MEDIA))
        return listening and any(on for _p, _n, on in self.known())     # BlueZ does not say that a paired device has gone

    def gets_keys(self, path):
        return self.device(path).get('Address') in self.links if self.service else self.ready() and bool(self.device(path).get('Connected'))

    def preparing(self):
        """A device is connected, and the service is still getting it to take the keys."""
        return bool(self.service) and not self.ready() and any(on for p, _n, on in self.known() if not self.can_choose or self.target in ('', self.device(p)['Address']))

    def known(self):
        """[(path, name, connected)] of the devices that have used this keyboard"""
        out = [(p, self.name(p), bool(o[DEVICE].get('Connected'))) for p, o in self.objects.items()
               if DEVICE in o and o[DEVICE].get('Address') in self.hosts and o[DEVICE].get('Paired')]
        return sorted(out, key=lambda x: (not x[2], x[1].lower()))

    def state(self):
        if self.error:
            return 'error'
        if not self.adapter:
            return 'none'
        if not self.powered():
            return 'off'
        return 'ready' if self.ready() else 'waiting'

    def paired(self):
        """Name of the device that has just been paired and gets the keys. Others may be connected, or come back, in the meantime."""
        return next((n for p, n, _on in self.known() if p not in self.before and self.gets_keys(p)), None) if self.pairing else None

    def strangers(self):
        """Names of the devices that try again and again without being paired here. They mostly still have an old pairing."""
        names = {o[DEVICE].get('Address'): self.name(p) for p, o in self.objects.items() if DEVICE in o}
        return [names.get(a, a) for a, n in self.refused.items() if n > 1]

    # ---- what the app can do
    def want(self, on):
        """Lets known devices connect, as long as a Bluetooth remote is open"""
        self.wanted = on
        self._update()

    def turn_on(self):
        self._set(self.adapter, ADAPTER, 'Powered', V('b', True))

    def pair(self, on):
        if on == self.pairing or not self.adapter:
            return
        self.pairing = on
        if on:
            self.refused.clear()
            self.before = {p for p, _n, _on in self.known()}
            self.pairable_before = bool(self.objects[self.adapter][ADAPTER].get('Pairable'))
            self.agent_id = self._export(BASE + '/agent', AGENT, self._agent)
            self._call('/org/bluez', AGENTS, 'RegisterAgent', V('(os)', (BASE + '/agent', 'DisplayYesNo')),
                       lambda _r: self._call('/org/bluez', AGENTS, 'RequestDefaultAgent', V('(o)', (BASE + '/agent',))))
            self._set(self.adapter, ADAPTER, 'Pairable', V('b', True))
        else:
            self._call('/org/bluez', AGENTS, 'UnregisterAgent', V('(o)', (BASE + '/agent',)), quiet=True)
            if self.agent_id:
                self.bus.unregister_object(self.agent_id)
                self.agent_id = 0
            if not self.pairable_before:
                self._set(self.adapter, ADAPTER, 'Pairable', V('b', False))
            self.ask(None, '', 0, None)
        self._update()

    def disconnect(self, path):
        self._call(path, DEVICE, 'Disconnect')

    def forget(self, path):
        address = self.device(path).get('Address')
        self.hosts = [h for h in self.hosts if h != address]
        self._call(self.adapter, ADAPTER, 'RemoveDevice', V('(o)', (path,)))
        self.changed()

    def close(self):
        """Leaves Bluetooth as it was"""
        self.wanted = False
        if self.bus and self.adapter:
            self.pair(False)
            self._update()
            if self.registered:             # not with the service
                self.registered = False
                self._call(self.adapter, GATT, 'UnregisterApplication', V('(o)', (BASE,)), quiet=True)
            self.bus.flush_sync(None)
        self._leave_service()

    # ---- D-Bus
    def _fail(self, text):
        self.error = text
        self.changed()

    def _call(self, path, iface, method, args=None, then=None, quiet=False, failed=None):
        def done(bus, result):
            try:
                r = bus.call_finish(result)
            except GLib.Error as e:
                if failed:
                    failed(e)
                elif not quiet:
                    print(f'{method}: {e.message}')
                return
            if then:
                then(r)
        self.bus.call(BLUEZ, path, iface, method, args, None, Gio.DBusCallFlags.NONE, 20000, None, done)

    def _set(self, path, iface, name, value, tries=8):
        def failed(e):
            if tries and 'org.bluez.Error.Busy' in e.message:       # for a moment, after Bluetooth was turned on or off
                GLib.timeout_add(500, lambda: (self._set(path, iface, name, value, tries - 1), False)[1])
            else:
                print(f'Set {name}: {e.message}')
        self._call(path, PROPS, 'Set', V('(ssv)', (iface, name, value)), failed=failed)

    def _export(self, path, iface, method, get=None):
        return self.bus.register_object(path, self.info[iface], method, get, None)

    def _got_bus(self, _s, result):
        try:
            self.bus = Gio.bus_get_finish(result)
        except GLib.Error as e:
            return self._fail(e.message)
        self.tree.export(self.bus)
        self.bus.signal_subscribe(BLUEZ, PROPS, 'PropertiesChanged', None, None, Gio.DBusSignalFlags.NONE, self._props)
        self.bus.signal_subscribe(BLUEZ, OM, 'InterfacesAdded', None, None, Gio.DBusSignalFlags.NONE, self._added)
        self.bus.signal_subscribe(BLUEZ, OM, 'InterfacesRemoved', None, None, Gio.DBusSignalFlags.NONE, self._removed)
        Gio.bus_watch_name_on_connection(self.bus, BLUEZ, Gio.BusNameWatcherFlags.NONE, lambda *_: self._read(), lambda *_: self._gone())

    def _read(self):
        def got(r):
            self.error = ''
            self.objects = {p: dict(i) for p, i in r.unpack()[0].items()}
            self._pick()
        self._call('/', OM, 'GetManagedObjects', None, got, failed=lambda e: self._fail('Bluetooth does not answer.'))

    def _gone(self):
        self.objects, self.adapter, self.registered, self.advert, self.pairing = {}, None, False, None, False
        self.tree.reset()
        self.changed()

    def _pick(self):
        if not self.adapter:
            self.adapter = next((p for p, o in sorted(self.objects.items()) if GATT in o and ADV in o and ADAPTER in o), None)
        self._update()
        self.changed()

    def _props(self, _b, _s, path, _i, _n, args):
        iface, new, gone = args.unpack()
        if iface not in (ADAPTER, DEVICE) or path not in self.objects:
            return
        d = self.objects[path].setdefault(iface, {})
        d.update(new)
        for g in gone:
            d.pop(g, None)
        if iface == DEVICE and new.get('Connected'):
            self.last = path, time.monotonic()
        if iface == DEVICE and (a := d.get('Address')):
            if d.get('Paired'):
                self.refused.pop(a, None)
            elif new.get('Connected') is False:
                self.refused[a] = self.refused.get(a, 0) + 1
        if {'Powered', 'Connected', 'Paired', 'Alias'} & new.keys():
            if path == self.adapter and new.get('Powered') is False:
                self.advert = None
            self._update()
            self.changed()

    def _added(self, _b, _s, _p, _i, _n, args):
        path, new = args.unpack()
        self.objects.setdefault(path, {}).update(new)
        if ADAPTER in new or GATT in new:
            self._pick()

    def _removed(self, _b, _s, _p, _i, _n, args):
        path, names = args.unpack()
        for n in names:
            self.objects.get(path, {}).pop(n, None)
        if path == self.adapter and ADAPTER in names:
            self._gone()
        elif DEVICE in names and path in self.objects:
            self.changed()

    def _settled(self):
        """Whether the last device to connect is done with it, or gone. The chip lost one that was still busy when the next one came."""
        path, start = self.last or ('', 0)
        if not self.device(path).get('Connected'):
            return True
        busy = (self.pairing and any(o[DEVICE].get('Connected') and not o[DEVICE].get('Paired') for o in self.objects.values() if DEVICE in o)
                or self.service and any(on and not self.gets_keys(p) for p, _n, on in self.known()))
        return time.monotonic() - start > (20 if busy else 3)

    def _update(self):
        """Brings the registration and the advertisement to where they should be"""
        if not self.powered():
            return
        if (self.wanted or self.pairing) and self.bus and not self.away:
            self._connect_service()
        if (self.wanted or self.pairing) and not self.service and not self.registered and not self.away and not os.path.exists(SERVICE):
            self.registered = True

            def failed(e):
                self.registered = False
                self._fail(f'The keyboard could not be set up: {e.message}')
            self._call(self.adapter, GATT, 'RegisterApplication', V('(oa{sv})', (BASE, {})), failed=failed)
        there = [on for _p, _n, on in self.known()]
        missing = not there or not all(there) or not self.service and not self.ready()  # one being there must not keep the others away
        goal = True if self.pairing else False if self.wanted and missing else None
        if self.away or self.service and not self.calm:        # nobody should connect while there is no keyboard
            goal = None
        if self.advert_busy or goal == self.advert and (self.last is None or goal is None):
            return
        if goal is not None and not self._settled():        # visible again for the others in a moment
            if not self.waits:
                self.waits = True
                GLib.timeout_add(300, self._wait)
            return
        self.advert_busy = True

        def after(*_):
            self.advert_busy = False
            self._update()
        if self.advert is not None:
            self.advert = None
            self._call(self.adapter, ADV, 'UnregisterAdvertisement', V('(o)', (BASE + '/advert',)), after, failed=after)
            return
        self.advert, self.last = goal, None
        if not self.advert_id:
            self.advert_id = self._export(BASE + '/advert', ADVERT, lambda *a: a[-1].return_value(None), lambda *a: self._advert()[a[4]])

        def failed(e):
            self.advert, self.advert_busy = None, False         # tried again at the next change
            print('RegisterAdvertisement:', e.message)
            if self.pairing:
                self._fail(f'The phone could not be made visible: {e.message}')
        self._call(self.adapter, ADV, 'RegisterAdvertisement', V('(oa{sv})', (BASE + '/advert', {})), after, failed=failed)

    def _wait(self):
        self.waits = False
        self._update()
        return False

    def _advert(self):
        name = self.objects.get(self.adapter, {}).get(ADAPTER, {}).get('Alias', 'Remote')
        while len(name.encode()) > 18:              # what fits next to the rest
            name = name[:-1]
        return {'Type': V('s', 'peripheral'), 'ServiceUUIDs': V('as', [uuid(0x1812)]), 'LocalName': V('s', name),
                'Appearance': V('q', 0x03C1), 'Discoverable': V('b', bool(self.advert)),
                'MinInterval': V('u', 20), 'MaxInterval': V('u', 30)}       # ms. TVs listen for a moment only: with BlueZ's 1.28 s it can take minutes

    def _agent(self, _b, _s, _p, _i, method, args, call):
        args = args.unpack()
        no = lambda: call.return_dbus_error('org.bluez.Error.Rejected', 'Rejected')

        def answer(ok):
            if ok:
                self.before.discard(args[0])        # paired again: the other side had forgotten it
                call.return_value(None)
            else:
                no()
        if method == 'RequestConfirmation':
            self.ask('compare', self.name(args[0]), args[1], answer)
        elif method == 'RequestAuthorization':
            self.ask('allow', self.name(args[0]), 0, answer)
        elif method == 'DisplayPasskey':
            self.ask('show', self.name(args[0]), args[1], None)
            call.return_value(None)
        elif method == 'AuthorizeService':
            answer(bool(self.device(args[0]).get('Paired')))
        elif method in ('RequestPinCode', 'RequestPasskey', 'DisplayPinCode'):
            no()
        else:
            self.ask(None, '', 0, None)
            call.return_value(None)
