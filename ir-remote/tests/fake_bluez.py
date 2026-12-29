#!/usr/bin/python3
"""A stand-in for BlueZ with pretend devices, for test_bluetooth.py and test_start.py. They are as difficult as the real ones:
- The TV is like Android 11. It asks for the keys once, when it is paired. At its first connection after the keyboard was offered anew it copies the list
  of services again, and from then on ignores the keys until it has connected once more. The same happens when it is told to look again.
- The second device is like a Linux computer. It reads the keyboard at every connection, but only if its copy of the list has it. It does not notice that
  something was changed while it was away, and has to be told while it is connected.
- The phone's chip stops being visible with every connection, until the advertisement is registered again or that device leaves.
- The chip loses a device that is still setting up its connection when another one connects. The TV then stayed away."""
import json, os, socket, sys
from gi.repository import Gio, GLib
V = GLib.Variant; OM = 'org.freedesktop.DBus.ObjectManager'; PR = 'org.freedesktop.DBus.Properties'
XML = f'''<node><interface name="{OM}"><method name="GetManagedObjects"><arg type="a{{oa{{sa{{sv}}}}}}" direction="out"/></method></interface>
<interface name="{PR}"><method name="Set"><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="v" direction="in"/></method></interface>
<interface name="org.bluez.Adapter1"><method name="RemoveDevice"><arg type="o" direction="in"/></method></interface>
<interface name="org.bluez.Device1"><method name="Disconnect"/></interface>
<interface name="org.bluez.GattManager1"><method name="RegisterApplication"><arg type="o" direction="in"/><arg type="a{{sv}}" direction="in"/></method><method name="UnregisterApplication"><arg type="o" direction="in"/></method></interface>
<interface name="org.bluez.LEAdvertisingManager1"><method name="RegisterAdvertisement"><arg type="o" direction="in"/><arg type="a{{sv}}" direction="in"/></method><method name="UnregisterAdvertisement"><arg type="o" direction="in"/></method></interface>
<interface name="org.bluez.AgentManager1"><method name="RegisterAgent"><arg type="o" direction="in"/><arg type="s" direction="in"/></method><method name="RequestDefaultAgent"><arg type="o" direction="in"/></method><method name="UnregisterAgent"><arg type="o" direction="in"/></method></interface>
<interface name="test.Control"><method name="Do"><arg type="s" direction="in"/></method><method name="Log"><arg type="s" direction="out"/></method></interface></node>'''
info = {i.name: i for i in Gio.DBusNodeInfo.new_for_xml(XML).interfaces}; D, CHAR, APP = 'org.bluez.Device1', 'org.bluez.GattCharacteristic1', '/io/github/sweetdebian/InfraredRemote'
bus = Gio.bus_get_sync(Gio.BusType.SESSION); H = '/org/bluez/hci0'; TV, PC = H + '/dev_TV', H + '/dev_LT'
state = {H: {'org.bluez.Adapter1': {'Alias': V('s', 'sweet'), 'Powered': V('b', True), 'Pairable': V('b', False)}, 'org.bluez.GattManager1': {}, 'org.bluez.LEAdvertisingManager1': {}}}
log, client, keyboard, parts, subs, air = [], None, None, {}, [], {}
near, news, deaf, copy, busy = set(), set(), set(), set(), {}   # devices that connect when they can; were away when something changed; ignore keys; know the keyboard; until when they read
since = {}                      # when they have connected
radio = {'advert': False, 'on': False, 'by': None, 'always': False}     # registered; visible now; the device that ended it; visible without the app
SERVICE = len(sys.argv) > 1       # the keyboard belongs to the service: then the keys come over a socket in place of the radio
now = lambda: round(GLib.get_monotonic_time() / 1000); is_ = lambda d, what: d in state and state[d][D][what].unpack(); later = lambda ms, call, *a: GLib.timeout_add(ms, lambda: (call(*a), False)[1])


def ask(path, iface, method, args=None, then=lambda r: None, who=None):
    def done(b, r):
        try: then(b.call_finish(r))
        except GLib.Error as e: log.append(['refused', method, Gio.DBusError.get_remote_error(e)])
    bus.call(who or (keyboard if '/hid' in path or '/battery' in path or method == 'GetManagedObjects' else client), path, iface, method, args, None, 0, 20000, None, done)


def changed(path, iface, props):
    state[path][iface].update(props); bus.emit_signal(None, path, PR, 'PropertiesChanged', V('(sa{sv}as)', (iface, props, [])))


def got(_b, _s, path, _i, _n, args):
    part = parts.get(path)
    if part is not None and 'Value' in args.unpack()[1]: log.append(['report', path.rsplit('/', 1)[1], bytes(args.unpack()[1]['Value']).hex(), now()])


# ---- the radio
def copies(d, ms):
    """The device reads the list of services for so long. Ending the connection now would leave it with half of it."""
    busy[d] = now() + ms

    def more():
        with open(sys.argv[1] + '.traffic', 'ab') as f: f.write(b'.')
        return now() < busy[d]
    if SERVICE: GLib.timeout_add(50, more)


def over_air(fd, _what, s, dev):
    d = s.recv(64)
    if not d: return False
    handle = int.from_bytes(d[1:3], 'little'); name = next((p.rsplit('/', 1)[1] for p, x in parts.items() if x['Handle'] == handle), hex(handle))
    if d[0] == 0x1B and handle == 8:        # "service changed"
        log.append(['look again', dev[-2:], d[3:].hex()]); copies(dev, 900); news.discard(dev)
        if radio.get('touchy'): later(30, disconnect, dev); later(30, news.add, dev)
        elif dev == TV: deaf.add(TV)
        else: copy.add(PC); later(500, reads)
    elif d[0] == 0x1B and d[2] == 0: log.append(['ignored' if dev in deaf else 'report' if dev == TV else 'second', name, d[3:].hex(), now()])
    return True


def open_channel(dev):
    name = sys.argv[1] + ('' if dev == TV else '2'); door = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET); door.bind(name); door.listen(4); a = air[dev] = {'door': door, 'name': name, 's': []}
    def comes(*_):
        s = door.accept()[0]; a['s'].append(s); GLib.io_add_watch(s.fileno(), 0, GLib.IO_IN | GLib.IO_HUP, over_air, s, dev); return True
    a['w'] = GLib.io_add_watch(door.fileno(), 0, GLib.IO_IN, comes)


def close_channel(dev):
    if a := air.pop(dev, None):
        GLib.source_remove(a['w']); a['door'].close(); os.unlink(a['name'])
        for s in a['s']:
            try: s.shutdown(socket.SHUT_RDWR)
            except OSError: pass


def meet():
    for d in (TV, PC):
        if (radio['on'] or radio['always']) and d in near and is_(d, 'Paired') and not is_(d, 'Connected'): connect(d)


def reads():
    """The computer sets up the keyboard, if its copy has one"""
    if not is_(PC, 'Connected'): return
    o = V('(a{sv})', ({'device': V('o', PC)},)); ask(APP + '/battery/level', CHAR, 'ReadValue', o)
    if PC in copy: ask(APP + '/hid/information', CHAR, 'ReadValue', o, lambda _r: deaf.discard(PC))


def joins(d):
    radio.update(on=False, by=d); since[d] = now()
    for o in (TV, PC):
        if o != d and is_(o, 'Connected') and now() - since[o] < 1000 and not radio['always']: log.append(['lost', o[-2:]]); near.discard(o); disconnect(o)


def connect(d, first=False):
    joins(d)
    if SERVICE: open_channel(d)
    changed(d, D, {'Connected': V('b', True)}); told = d in news; news.discard(d)
    if d == PC:
        deaf.add(PC); copies(PC, 600); return later(300, reads)
    if SERVICE and not first:               # it asked for the keys when it was paired, and never again
        if told: deaf.add(TV); copies(TV, 1900)
        else: deaf.discard(TV)
        return
    deaf.discard(TV)

    def listen(o):
        opt = V('(a{sv})', ({'device': V('o', TV)},))
        for p, i in o.unpack()[0].items():
            for n, props in i.items():
                if n == CHAR:
                    parts[p] = props
                    if props['UUID'].startswith('00002a4b'):
                        whole = []
                        def more(r):            # in pieces, as over the air
                            got_ = bytes(r.unpack()[0]); whole.append(got_[:100])
                            if len(got_) > 100: ask(p_map, CHAR, 'ReadValue', V('(a{sv})', ({'device': V('o', TV), 'offset': V('q', 100 * len(whole))},)), more)
                            else: log.append(['map', b''.join(whole).hex()])
                        p_map = p; ask(p, n, 'ReadValue', opt, more)
                    if 'notify' in props['Flags'] and ('/hid/' not in p or props['Handle'] < 256):      # Android 11 keeps only 8 bits of these addresses
                        ask(p, n, 'StartNotify')
        subs.append(bus.signal_subscribe(keyboard, PR, 'PropertiesChanged', None, None, 0, got))
    ask(APP, OM, 'GetManagedObjects', None, listen)


def disconnect(d):
    if not is_(d, 'Connected'): return
    close_channel(d)
    if d == TV:
        for p, x in parts.items():
            if 'notify' in x['Flags']: ask(p, CHAR, 'StopNotify')
        while subs: bus.signal_unsubscribe(subs.pop())
    changed(d, D, {'Connected': V('b', False)})
    if radio['by'] == d: radio.update(on=radio['advert'], by=None)      # the kernel turns it on again
    later(120, meet)


def new(d, name, address, paired=False, on=False):
    state[d] = {D: {'Alias': V('s', name), 'Address': V('s', address), 'Paired': V('b', paired), 'Connected': V('b', on)}}
    bus.emit_signal(None, '/', OM, 'InterfacesAdded', V('(oa{sa{sv}})', (d, state[d])))


def second():
    """A laptop is paired while the TV is connected. It stays connected and reads the keyboard."""
    if not radio['on']: return log.append(['second does not find the phone'])
    new(PC, 'Second laptop', '00:00:00:00:00:02'); joins(PC); changed(PC, D, {'Connected': V('b', True)}); near.add(PC)

    def accepted(_r):
        log.append(['second paired']); copy.add(PC)
        if SERVICE: open_channel(PC)
        changed(PC, D, {'Paired': V('b', True)}); reads()
    later(150, ask, APP + '/agent', 'org.bluez.Agent1', 'RequestConfirmation', V('(ou)', (PC, 815)), accepted)


def do(what):
    if what == 'pair':
        if not radio['on']: return log.append(['the TV does not find the phone'])
        new(TV, 'Test TV', '00:11:22:33:44:55'); near.add(TV)
        ask(APP + '/agent', 'org.bluez.Agent1', 'RequestConfirmation', V('(ou)', (TV, 4711)), lambda r: (log.append(['paired']), changed(TV, D, {'Paired': V('b', True)}), connect(TV, True)))
    elif what == 'stranger':                # a computer with an old pairing: connects and leaves at once
        old = H + '/dev_PC'; new(old, 'Old laptop', '66:55:44:33:22:11')
        for on in (True, False, True, False): changed(old, D, {'Connected': V('b', on)})
    elif what == 'known':                   # paired earlier, and connected while no keyboard is offered
        new(TV, 'Test TV', '00:11:22:33:44:55', True, True); near.add(TV); open_channel(TV)
    elif what == 'known second':            # the laptop: paired earlier, not connected, and its copy has lost the keyboard
        new(PC, 'Second laptop', '00:00:00:00:00:02', True); near.add(PC)
    elif what == 'visible': radio['always'] = True; later(120, meet)
    elif what == 'touchy': radio['touchy'] = True       # devices leave whenever they are told to look again
    elif what == 'calm': log.append(['calm'])
    elif what == 'second': second()
    elif what == 'forgets': copy.discard(PC)
    elif what.split()[0] == 'connect': near.add(PC if 'second' in what else TV); later(120, meet)
    elif what.split()[0] == 'disconnect': d = PC if 'second' in what else TV; near.discard(d); disconnect(d)
    elif what in ('off', 'on'):
        if what == 'off': radio.update(advert=False, on=False); near.clear(); disconnect(TV); disconnect(PC)
        changed(H, 'org.bluez.Adapter1', {'Powered': V('b', what == 'on')})


def called(_b, sender, path, iface, method, args, call):
    global client, keyboard
    a = args.unpack()
    if method == 'GetManagedObjects': return call.return_value(V('(a{oa{sa{sv}}})', (state,)))
    if method == 'Log':
        call.return_value(V('(s)', (json.dumps(log),))); log.clear(); return
    if method == 'Do':
        call.return_value(None); return do(a[0])
    if method == 'Set':
        log.append(['set', a[1], a[2]]); changed(path, a[0], {a[1]: args.get_child_value(2).get_variant()})
    elif method == 'RegisterAdvertisement':
        client = sender; radio.update(advert=True, on=True, by=None); later(120, meet)
        ask(a[0], PR, 'GetAll', V('(s)', ('org.bluez.LEAdvertisement1',)), lambda r: log.append(['advert', r.unpack()[0]]))
    elif method == 'UnregisterAdvertisement': client = sender; radio.update(advert=False, on=False); log.append([method])
    elif method == 'Disconnect':            # takes a moment, and is answered when it is done
        log.append([method] if now() >= busy.get(path, 0) else [method, 'while it was reading']); GLib.timeout_add(200, lambda: (disconnect(path), call.return_value(None), False)[2]); return
    elif method == 'RemoveDevice':
        disconnect(a[0]); near.discard(a[0]); state.pop(a[0]); bus.emit_signal(None, '/', OM, 'InterfacesRemoved', V('(oas)', (a[0], [D])))
    elif method == 'RegisterApplication':
        keyboard = sender; there = [p for p in state if p != H and is_(p, 'Connected')]
        log.append([method, 'too early' if there else 'nobody there', sender])      # a device that is there may keep a list without the keyboard
        news.update(d for d in (TV, PC) if d in state); deaf.update(there)
    else:
        client = sender; log.append([method])
    call.return_value(None)


for path, names in {'/': [OM], H: [PR, 'org.bluez.Adapter1', 'org.bluez.GattManager1', 'org.bluez.LEAdvertisingManager1'], '/org/bluez': ['org.bluez.AgentManager1'], TV: [D], PC: [D], '/test': ['test.Control']}.items():
    for n in names: bus.register_object(path, info[n], called, None, None)
Gio.bus_own_name_on_connection(bus, 'org.bluez', 0, None, None)
GLib.MainLoop().run()
