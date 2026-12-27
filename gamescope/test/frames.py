import sys
for f in sys.argv[1:]:
    l=[x.split() for x in open(f)]; t=sorted({int(a) for a,_ in l}); r=int(l[-1][1]) or 8333333
    t=[x for x in t if x>t[0]+15*10**8 and x<t[-1]-3*10**8]; d=[round((b-a)/r) for a,b in zip(t,t[1:])]; c={}
    for x in d: c[x]=c.get(x,0)+1
    print(f.split('/')[-1],'refresh %.1f Hz, %.1f pictures/s, uneven: %.1f%%'%(1e9/r,len(d)/((t[-1]-t[0])/1e9),100*sum(x!=2 for x in d)/len(d)),'refreshes per picture:',dict(sorted(c.items())))
