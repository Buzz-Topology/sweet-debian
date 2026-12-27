#!/usr/bin/python3
"""Records for one minute what the Backbone sends on all its channels. Only listens, changes nothing. Run with sudo.
Channels: input (normal buttons), raw (all HID reports), maker (the manufacturer's own USB interface)."""
import ctypes, errno, fcntl, glob, os, select, struct, sys, threading, time
SECONDS = float(sys.argv[1]) if len(sys.argv) > 1 else 60
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'backbone-record.txt')
USB = next((os.path.dirname(p) for p in glob.glob('/sys/bus/usb/devices/*/idVendor') if open(p).read().strip() == '358a'), None)
if not USB: sys.exit('The Backbone is not connected.')
out = open(OUT, 'w'); start = time.monotonic(); lock = threading.Lock(); count = {'input': 0, 'raw': 0, 'maker': 0}
def log(ch, text, show=True):
    line = f'{time.monotonic() - start:7.3f} {ch:5} {text}'
    with lock:
        if ch in count: count[ch] += 1
        out.write(line + '\n'); out.flush()
        if show: print(line, flush=True)
NAMES = {0x130: 'A', 0x131: 'B', 0x133: 'X', 0x134: 'Y', 0x13c: 'ORANGE'}
fds = {}
for d in glob.glob('/sys/class/input/event*'):
    if 'Backbone' in open(d + '/device/name').read():
        fds[os.open('/dev/input/' + os.path.basename(d), os.O_RDONLY | os.O_NONBLOCK)] = ('input', os.path.basename(d))
for d in glob.glob('/sys/class/hidraw/hidraw*'):
    if '358A' in os.path.realpath(d + '/device').upper():
        try: fds[os.open('/dev/' + os.path.basename(d), os.O_RDONLY | os.O_NONBLOCK)] = ('raw', os.path.basename(d))
        except OSError as e: log('note', f'{d}: {e.strerror}')

class Bulk(ctypes.Structure):
    _fields_ = [('ep', ctypes.c_uint), ('len', ctypes.c_uint), ('timeout', ctypes.c_uint), ('data', ctypes.c_void_p)]
CLAIM, RELEASE, BULK = 0x8004550f, 0x80045510, 0xc0000000 | ctypes.sizeof(Bulk) << 16 | 0x5502
stop = False
def maker():
    try:
        f = os.open('/dev/bus/usb/%03d/%03d' % tuple(int(open(f'{USB}/{n}').read()) for n in ('busnum', 'devnum')), os.O_RDWR)
        fcntl.ioctl(f, CLAIM, struct.pack('I', 2))
    except OSError as e: log('note', f'maker channel not available: {e.strerror}'); return
    log('note', 'maker channel open'); buf = ctypes.create_string_buffer(64)
    while not stop:
        try: n = fcntl.ioctl(f, BULK, Bulk(0x85, 64, 300, ctypes.addressof(buf)))
        except OSError as e:
            if e.errno == errno.ETIMEDOUT: continue
            log('note', f'maker channel: {e.strerror}'); break
        log('maker', buf.raw[:n].hex(' ') or '(empty)')
    try: fcntl.ioctl(f, RELEASE, struct.pack('I', 2))
    except OSError: pass
    os.close(f)
t = threading.Thread(target=maker); t.start()
print(f'''
Recording for {SECONDS:.0f} seconds. Please do this now, in the Steam session:
  1. Click the orange button 5 times, quickly
  2. Press A
  3. Hold the orange button for about half a second, 3 times
  4. Press B
''', flush=True)
last = {}
try:
    while time.monotonic() - start < SECONDS and fds:
        for f in select.select(list(fds), [], [], 0.3)[0]:
            ch, name = fds[f]
            try: data = os.read(f, 24 * 64 if ch == 'input' else 512)
            except OSError as e: log('note', f'{name}: {e.strerror}'); os.close(f); del fds[f]; continue
            if ch == 'input':
                for _s, _u, kind, code, value in struct.iter_unpack('qqHHi', data):
                    if kind == 1 and value != 2: log(ch, f"{name} {NAMES.get(code, hex(code))} {'down' if value else 'up'}")
                    elif kind not in (0, 1, 3, 4): log(ch, f'{name} type {kind} code {code:#x} value {value}')
            else:   # report 2 starts with the sticks and triggers, which never stand still
                key = data[11:] if data[:1] == b'\x02' else data
                if last.get((f, data[:1])) != key: last[f, data[:1]] = key; log(ch, f'{name} report {data[0]}: {key.hex(" ")}', False)
except KeyboardInterrupt: pass
stop = True; t.join()
log('note', f'end, {count}'); out.close(); os.chmod(OUT, 0o644); print('Finished. Tell Claude it is done.')
