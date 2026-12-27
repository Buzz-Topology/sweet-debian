# ir-send.py ADDRESS COMMAND [TIMES] [SECONDS BETWEEN]: sends a NEC remote control code through the infrared LED.
# Vizio TVs use address 0x04: power 0x08, mute 0x09, volume up 0x02, volume down 0x03.
import fcntl, os, struct, sys, time
addr, cmd = int(sys.argv[1], 0), int(sys.argv[2], 0)
times = int(sys.argv[3]) if len(sys.argv) > 3 else 1
gap = float(sys.argv[4]) if len(sys.argv) > 4 else 1
code = addr | (addr ^ 0xff) << 8 | cmd << 16 | (cmd ^ 0xff) << 24
p = [9000, 4500]
for i in range(32):
    p += [560, 1690 if code >> i & 1 else 560]
p.append(560)
fd = os.open('/dev/lirc0', os.O_RDWR)
fcntl.ioctl(fd, 0x40046913, struct.pack('I', 38000))      # LIRC_SET_SEND_CARRIER
for n in range(times):
    if n: time.sleep(gap)
    os.write(fd, struct.pack('%dI' % len(p), *p))
    print(time.strftime('%T'), 'sent', hex(addr), hex(cmd), flush=True)
