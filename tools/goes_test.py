import urllib.request, re, struct, zlib, datetime as dt, io, random, concurrent.futures as cf, math
import numpy as np, h5py
from PIL import Image
H='https://noaa-enterprise-rainrate-pds.s3.amazonaws.com/'; BY=[0]
def g(u,a=None,b=None):
    r=urllib.request.Request(u,headers={} if a is None else {'Range':f'bytes={a}-{b}'}); d=urllib.request.urlopen(r,timeout=60).read(); BY[0]+=len(d); return d
def hour(t):
    x=g(H+f'?list-type=2&prefix=BLEND/RainRate-Blend-INST/{t:%Y/%m/%d/%H}/').decode(); o={}
    for k in re.findall(r'<Key>([^<]+)</Key>',x):
        m=re.search(r'GLB-(\d+)_.*_s(\d{12})\d*_e\d+_c(\d+)\.nc$',k)
        if m:
            v=(int(m[1]),m[3],k)
            if v>o.get(m[2],(0,)): o[m[2]]=v
    return o
CH,CW=813,2250
def index(b):
    """acha o no B-tree de blocos 813x2250 no comeco do arquivo"""
    out={}; p=b.find(b'TREE')
    while p>=0:
        if b[p+4]==1 and b[p+5]==0:
            n=struct.unpack_from('<H',b,p+6)[0]; q=p+24; loc={}; ok=0<n<=64 and q+n*40<=len(b)
            for i in range(n if ok else 0):
                sz,mask,r,c,e,adr=struct.unpack_from('<IIQQQQ',b,q+i*40)
                if r%CH or c%CW or e or mask or r>=6501 or c>=18000 or sz>4e6: ok=False;break
                loc[(r//CH)*8+c//CW]=(adr,sz)
            if ok and len(loc)==n: out.update(loc); last=p
        p=b.find(b'TREE',p+4)
    return (out,last) if len(out)==64 else (None,None)
now=dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
day=dt.datetime(2026,12,29,3); fr={}
with cf.ThreadPoolExecutor(8) as ex:
    for o in ex.map(hour,[day+dt.timedelta(hours=i) for i in range(24)]): fr.update(o)
print('horarios',len(fr),'por n satelites',{n:sum(v[0]==n for v in fr.values()) for n in range(1,6)},'bytes lista',BY[0])
# 1) estrutura igual em varios arquivos? confere com h5py
random.seed(1); pos=set()
for s in random.sample(sorted(fr),5):
    b=g(H+fr[s][2]); ix,p=index(b[:32768]); f=h5py.File(io.BytesIO(b)); v=f['RRQPE'][:]; bad=0
    if not ix: print(s,'INDICE NAO ACHADO'); continue
    pos.add(p)
    for c,(a,z) in ix.items():
        w=np.frombuffer(zlib.decompress(b[a:a+z]),'<i2').reshape(CH,CW); t=v[(c//8)*CH:(c//8)*CH+CH,(c%8)*CW:(c%8)*CW+CW]
        bad+=not (w[:t.shape[0],:t.shape[1]]==t).all()
    print(s,'GLB',fr[s][0],'pos btree',p,'blocos diferentes do h5py:',bad,'min addr',min(a for a,_ in ix.values()),'fill%',round((v==-9990).mean()*100,1),'max',v.max()/10)
P=min(pos); 
def val(s,la,lo,a=[]):
    k=H+fr[s][2]; ix,_=index(g(k,P,P+24+64*40+8)); 
    if not ix: ix,_=index(g(k,0,32767))
    r=round((70-la)/.02); c=round((lo+180)/.02)%18000; a,z=ix[(r//CH)*8+c//CW]; rr,cc=r%CH,c%CW
    need=min(rr+2,CH)*CW*2; part=int(min(z,z*min(rr+2,CH)/CH*1.25+4096)); d=zlib.decompressobj(); o=d.decompress(g(k,a,a+part-1))
    if len(o)<need and part<z: o+=d.decompress(g(k,a+part,a+z-1))
    w=np.frombuffer(o[:need],'<i2').reshape(-1,CW)[max(rr-1,0):rr+2,max(cc-1,0):cc+2]; w=w[w>=0]
    return w.mean()/10 if w.size else None
for n,la,lo in (('Nova Palma',-29.4717,-53.4689),('Santa Maria',-29.7114,-53.6882),('Passo Fundo',-28.2439,-52.3264),('Manaus',-3.1,-60.0),('Londres',51.5,-.12),('Delhi',28.6,77.2),('Jacarta',-6.2,106.8)):
    for st in (10,30):
        ts=[s for s in sorted(fr) if int(s[-2:])%st==0]; BY[0]=0
        with cf.ThreadPoolExecutor(6) as ex: v=list(ex.map(lambda s:val(s,la,lo),ts))
        T=[dt.datetime.strptime(s,'%Y%m%d%H%M') for s in ts]; tot=sum((x or 0)*min((T[i+1]-T[i]).seconds/3600 if i+1<len(T) else st/60,1) for i,x in enumerate(v))
        print(f'{n:12s} passo {st} min: {tot:6.1f} mm no dia 29 | sem dado {sum(x is None for x in v)}/{len(v)} | {BY[0]/1e6:.1f} MB')
