#!/usr/bin/python3
# watch.py: waits for the next game started with ../play, records it until it ends and sums up what happened.
# Records times, speeds and counters only.
import os,sys,time,glob,subprocess,threading,re
H=os.path.dirname(os.path.realpath(__file__)); log=H+'/game.log'
if os.path.exists(log): os.remove(log)
open(H+'/log-next','w').close()
G=glob.glob('/sys/class/devfreq/*gpu*')[0]+'/cur_freq'; C=['/sys/devices/system/cpu/cpu%d/cpufreq/scaling_cur_freq'%c for c in (0,6)]
rd=lambda p:open(p).read()
end=time.time()+float(sys.argv[1] if len(sys.argv)>1 else 1800)
while not os.path.exists(log):
    if time.time()>end: os.path.exists(H+'/log-next') and os.remove(H+'/log-next'); sys.exit('no game was started')
    time.sleep(1)
def alive(): return subprocess.run(['pgrep','-x','gamescope-log|gamescope-wl'],capture_output=True).returncode==0
errs=[]; top=subprocess.Popen(['pw-top','-b'],stdout=subprocess.PIPE,text=True,errors='replace')
def sound():
    for l in top.stdout:
        f=l.split()
        if len(f)>9 and f[0]=='R' and ('.exe' in l or 'Speaker' in l or 'Headphones' in l): errs.append((time.monotonic(),f[-1],f[2],int(f[8]) if f[8].isdigit() else 0))
threading.Thread(target=sound,daemon=True).start()
def stat(): return [[int(x) for x in l.split()[1:9]] for l in rd('/proc/stat').splitlines() if re.match(r'cpu\d',l)]
S=[]; a=stat(); t0=time.monotonic()
while alive():
    time.sleep(.5); b=stat(); use=[1-(y[3]+y[4]-x[3]-x[4])/max(1,sum(y)-sum(x)) for x,y in zip(a,b)]; a=b
    S.append((time.monotonic(),int(rd(G))//10**6,*(int(rd(c))//1000 for c in C),max(use),sum(use)/len(use)))
    if time.monotonic()-t0>900: break
top.kill()
L=[x.split() for x in open(log)]; T=sorted({int(x[0]) for x in L}); r=int(L[-1][1]) or 8333333
print('game time %.0f s, %d pictures'%((T[-1]-T[0])/1e9,len(T)))
print(' from   fps  usual  uneven  >50ms  longest | GPU MHz  cpu0  cpu6  busiest core  all cores')
for s in range(0,int((T[-1]-T[0])/1e9)+1,10):
    w=[t for t in T if s*1e9<=t-T[0]<(s+10)*1e9]; d=[(y-x)/r for x,y in zip(w,w[1:])]
    if len(d)<5: continue
    k=[round(x) for x in d]; m=max(set(k),key=k.count); q=[x for x in S if s<=x[0]-T[0]/1e9<s+10] or [(0,)*6]; av=lambda i:sum(x[i] for x in q)/len(q)
    print('%5d %5.0f %6d %6.0f%% %6d %6.0fms | %7.0f %5.0f %5.0f %11.0f%% %9.0f%%'%(s,len(d)/((w[-1]-w[0])/1e9),m,100*sum(x!=m for x in k)/len(k),sum(x*r>5e7 for x in d),max(d)*r/1e6,av(1),av(2),av(3),100*av(4),100*av(5)))
n={}
for t,name,q,e in errs: n.setdefault(name,[]).append((t,q,e))
for k,v in n.items(): print('sound',k,'blocks',sorted({x[1] for x in v}),'errors',v[0][2],'->',v[-1][2],'in %.0f s'%(v[-1][0]-v[0][0]))
