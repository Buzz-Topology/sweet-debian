#!/usr/bin/python3
# buzz.py COUNT MILLISECONDS: buzzes the phone's motor directly. No sound.
import fcntl,glob,os,struct,sys,time
dev=next('/dev/input/'+os.path.basename(p) for p in glob.glob('/sys/class/input/event*') if 'aw8695' in open(p+'/device/name').read())
n,ms=int(sys.argv[1]),min(int(sys.argv[2]),2000); fd=os.open(dev,os.O_RDWR)
b=bytearray(struct.pack('HhHHHHHxxHH28x',0x50,-1,0,0,0,ms,0,0xffff,0xffff)); fcntl.ioctl(fd,0x40304580,b); i=struct.unpack_from('h',b,2)[0]
for k in range(n): os.write(fd,struct.pack('llHHi',0,0,0x15,i,1)); time.sleep(ms/1000+1.5)
print(n,'buzzes sent to',dev)
