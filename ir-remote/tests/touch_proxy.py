#!/usr/bin/python3
"""Stands between a program and its Wayland compositor and adds a touchscreen, for tests on a hidden screen: touch_proxy.py SOCKET
Lines on stdin: 'down ID X Y', 'move ID X Y [ID X Y ...]', 'up ID', in pixels of the program's window. 'ready' is printed when it listens."""
import array, os, selectors, socket, struct, sys, time
path = sys.argv[1]; real = os.environ['WAYLAND_DISPLAY']; real = real if real.startswith('/') else os.path.join(os.environ['XDG_RUNTIME_DIR'], real)
listener = socket.socket(socket.AF_UNIX); listener.bind(path); listener.listen(4); print('ready', flush=True)
client = listener.accept()[0]; server = socket.socket(socket.AF_UNIX); server.connect(real)
kinds, seats, touches, surface, serial = {1: 'wl_display'}, set(), set(), None, 900000; rest = {client: b'', server: b''}
fixed = lambda v: int(float(v) * 256)
msg = lambda obj, op, body: struct.pack('=IHH', obj, op, 8 + len(body)) + body


def string(b, o):
    n = struct.unpack_from('=I', b, o)[0]; return b[o + 4:o + 3 + n].decode(), o + 4 + (n + 3) // 4 * 4


def from_client(obj, op, b, raw):
    global surface
    k = kinds.get(obj)
    if k == 'wl_display' and op == 1: kinds[struct.unpack('=I', b)[0]] = 'wl_registry'
    elif k == 'wl_registry' and op == 0:
        name, o = string(b, 4); new = struct.unpack_from('=I', b, o + 4)[0]; kinds[new] = name
        if name == 'wl_seat': seats.add(new)
    elif k == 'xdg_wm_base' and op == 2: new, s = struct.unpack('=II', b); kinds[new] = ('xdg_surface', s)
    elif isinstance(k, tuple) and k[0] == 'xdg_surface' and op == 1: surface = k[1]
    elif k == 'wl_seat' and op == 2:                    # get_touch: the compositor has none, so it gets something harmless with the same number
        new = struct.unpack('=I', b)[0]; kinds[new] = 'wl_touch'; touches.add(new); return msg(1, 0, struct.pack('=I', new))
    elif k == 'wl_touch': return b''
    return raw


def from_server(obj, op, b, raw):
    if obj in touches: return b''
    if obj == 1 and op == 1:
        i = struct.unpack('=I', b)[0]
        if i in touches: return b''
        kinds.pop(i, None)
    if obj in seats and op == 0: return msg(obj, 0, struct.pack('=I', struct.unpack('=I', b)[0] | 4))
    return raw


def relay(a, b, change):
    data, more, _f, _a = a.recvmsg(65536, socket.CMSG_SPACE(28 * 4)); fds = array.array('i')
    for _l, _t, d in more: fds.frombytes(d[:len(d) // 4 * 4])
    if not data: sys.exit()
    buf, out = rest[a] + data, b''
    while len(buf) >= 8:
        obj, op, n = struct.unpack_from('=IHH', buf)
        if len(buf) < n: break
        out += change(obj, op, buf[8:n], buf[:n]); buf = buf[n:]
    rest[a] = buf
    if out or fds: b.sendmsg([out or b''], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, fds)] if fds else [])
    for f in fds: os.close(f)


def touch(line):
    global serial
    what, *a = line.split(); now = int(time.monotonic() * 1000) & 0xFFFFFFFF; serial += 1
    for t in touches:
        if what == 'down': o = msg(t, 0, struct.pack('=IIIiii', serial, now, surface, int(a[0]), fixed(a[1]), fixed(a[2])))
        elif what == 'up': o = msg(t, 1, struct.pack('=IIi', serial, now, int(a[0])))
        else: o = b''.join(msg(t, 2, struct.pack('=Iiii', now, int(a[i]), fixed(a[i + 1]), fixed(a[i + 2]))) for i in range(0, len(a), 3))
        client.sendall(o + msg(t, 3, b''))


s = selectors.DefaultSelector(); s.register(client, 1, lambda: relay(client, server, from_client)); s.register(server, 1, lambda: relay(server, client, from_server)); text = b''
def commands():
    global text
    d = os.read(0, 65536)
    if not d: sys.exit()
    text += d
    while b'\n' in text: l, text = text.split(b'\n', 1); touch(l.decode())
s.register(0, 1, commands)
while True:
    for k, _ in s.select(): k.data()
