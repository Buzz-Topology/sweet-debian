#!/usr/bin/python3
"""The part of the service that borrows BlueZ's connection, with another process in the place of BlueZ. Uses no Bluetooth, and no root."""
import importlib.machinery, importlib.util, os, socket, struct, subprocess, sys, time
here = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(here, '..', 'irremote'))
loader = importlib.machinery.SourceFileLoader('keys', os.path.join(here, '..', 'bluetooth-service', 'infrared-remote-keys'))
m = importlib.util.module_from_spec(importlib.util.spec_from_loader('keys', loader)); loader.exec_module(m)
mine, theirs = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET); other, theirs2 = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
child = subprocess.Popen(['sleep', '30'], pass_fds=[theirs.fileno(), theirs2.fileno()]); inode = os.readlink(f'/proc/self/fd/{theirs.fileno()}'); real = m.libc.getpeername


def peer(fd, name, size):                   # only one of the two is an attribute channel
    good = os.readlink(f'/proc/self/fd/{fd}') == inode
    name.raw = struct.pack('<HH6sHB', socket.AF_BLUETOOTH, 0, bytes.fromhex('554433221100'), 4 if good else 5, 1).ljust(128, b'\0'); size._obj.value = 14; return 0


class Libc:
    getpeername, send, syscall = staticmethod(peer), m.libc.send, m.libc.syscall


m.libc = Libc; before = len(os.listdir('/proc/self/fd')); time.sleep(.2)
try: found = m.channels(child.pid)
except PermissionError: print('pidfd_getfd is not allowed here'); child.kill(); sys.exit(1)
assert [a for a, _ in found] == ['00:11:22:33:44:55'], found; assert len(os.listdir('/proc/self/fd')) == before + 1, 'something stays open'
gone = []; link = m.Link(found[0][1], lambda: gone.append(1)); link.send(b'\x1b\x0a\x0f' + bytes(8)); assert mine.recv(64) == b'\x1b\x0a\x0f' + bytes(8)
for i in range(400): link.send(bytes([i % 256]) * 8)      # the other side is slow
loop = m.GLib.MainLoop(); got = []
w = m.GLib.io_add_watch(mine.fileno(), 0, m.GLib.IO_IN, lambda *_: (got.append(mine.recv(64)[0]), True)[1]); m.GLib.timeout_add(900, loop.quit); loop.run(); m.GLib.source_remove(w)
assert len(got) >= 200 and got == [i % 256 for i in range(len(got))], (len(got), 'in order'); assert not link.queue and not link.waiting
child.kill(); child.wait(); theirs.close(); mine.shutdown(socket.SHUT_RDWR); m.GLib.timeout_add(200, loop.quit); loop.run(); assert gone; link.close(); link.close()
print('borrowing the connection: right')

# the speed: a pretend kernel answers, with other messages in between
import threading
def kernel(s, now, wrong=0):
    said = []
    def run():
        while d := s.recv(64):
            op, i, n = struct.unpack_from('<HHH', d); said.append((op, i, d[6:6 + n])); s.send(struct.pack('<HHHI', 0x26, i, 4, 7)); s.send(struct.pack('<HHHHB', 1, i + 1, 3, op, 0))
            s.send(struct.pack('<HHHHB', 2, i, 3, op, wrong) if wrong else struct.pack('<HHHHB', 1, i, 3 + 12, op, 0) + (struct.pack('<III', 0x7fff, 0x7ffe, now) if op == 0x44 else b''))
    threading.Thread(target=run, daemon=True).start(); return said
def speed(now, wrong=0):
    a, b = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET); a.settimeout(2); said = kernel(b, now, wrong); r = m.slow(a, 0); a.close(); return r, said
r, said = speed(0x1fff); assert r and said == [(0x44, 0, b''), (0x45, 0, struct.pack('<I', 0x07ff))], said
r, said = speed(0x07ff); assert not r and len(said) == 1, 'already set'
try: speed(0x1fff, 20); raise SystemExit('an error was not noticed')
except OSError as e: assert '20' in str(e)
print('setting the speed: right')
