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

import sys,os; os.makedirs('out',exist_ok=True)
now=dt.datetime.now(dt.timezone.utc).replace(tzinfo=None); fr={}
mid=(now-dt.timedelta(hours=3)).replace(hour=0,minute=0,second=0,microsecond=0)+dt.timedelta(hours=3)
h=mid.replace(minute=0)
while h<=now: fr.update(hour(h)); h+=dt.timedelta(hours=1)
ok=[s for s in sorted(fr) if fr[s][0]>=5]; last=ok[-1]
print('agora',now,'mais nova completa',last,'atraso min',round((now-dt.datetime.strptime(last,'%Y%m%d%H%M')).total_seconds()/60))
b=g(H+fr[last][2]); ix,_=index(b[:32768]); C={}
def chunk(i):
    if i not in C: a,z=ix[i]; C[i]=np.frombuffer(zlib.decompress(b[a:a+z]),'<i2').reshape(CH,CW)
    return C[i]
def at(r,c):
    c=c%18000; o=np.zeros(r.shape); ok=(r>=0)&(r<6501); R=np.clip(r,0,6500)
    for i in np.unique((R//CH)*8+c//CW):
        m=((R//CH)*8+c//CW==i)&ok; v=chunk(i)[R[m]%CH,c[m]%CW]; o[m]=np.where(v>0,v/10,0)
    return o
SC=[(.1,0xA6E3F5),(.5,0x4FC3F7),(1,0x2196F3),(2,0x43A047),(4,0xFDD835),(8,0xFB8C00),(16,0xE53935),(32,0xAD1457)]
def pal(v):
    out=np.zeros(v.shape+(4,)); L=np.log(np.maximum(v,1e-3)); xs=[math.log(a) for a,_ in SC]
    for k in range(3): out[...,k]=np.interp(L,xs,[(c>>(16-8*k))&255 for _,c in SC])
    out[...,3]=np.where(v<.05,0,np.where(v<.1,(v-.05)/.05*.55,np.clip(.55+(v-.1)/.9*.35,.55,.9)))*255; return out.round().astype('uint8')
def tile(z,x,y):
    n=1<<z; i=np.arange(256); m=np.pi*(1-2*(y+(i+.5)/256)/n); gr=(70-np.degrees(np.arctan(np.sinh(m))))/.02; gc=((x%n)+(i+.5)/256)/n*18000
    gr,gc=np.meshgrid(gr,gc,indexing='ij'); sp=18000/n/256; k=0 if sp<=1.5 else min(max(math.ceil(sp),2),4)
    if not k:
        r=np.floor(gr).astype(int); c=np.floor(gc).astype(int); a=gr-r; d=gc-c
        return (at(r,c)*(1-d)+at(r,c+1)*d)*(1-a)+(at(r+1,c)*(1-d)+at(r+1,c+1)*d)*a
    return sum(at(np.rint(gr+((p+.5)/k-.5)*sp).astype(int),np.rint(gc+((q+.5)/k-.5)*sp).astype(int)) for p in range(k) for q in range(k))/k/k
def base(z,x,y): return Image.open(io.BytesIO(g(f'https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/BlueMarble_ShadedRelief_Bathymetry/default/GoogleMapsCompatible_Level8/{z}/{y}/{x}.jpeg'))).convert('RGB')
def mosaic(z,lat,lon,w,h,fn,scale=1):
    n=1<<z; X=(lon+180)/360*n; Y=(1-math.asinh(math.tan(math.radians(lat)))/math.pi)/2*n; im=Image.new('RGBA',(w*256,h*256)); x0=round(X-w/2); y0=round(Y-h/2)
    x0=max(0,x0); y0=max(0,y0)
    for i in range(w):
        for j in range(h):
            q=np.array(base(z,x0+i,y0+j))*.55; t=Image.fromarray(q.astype('uint8')).convert('RGBA'); t.alpha_composite(Image.fromarray(pal(tile(z,x0+i,y0+j)),'RGBA')); im.paste(t,(i*256,j*256))
    from PIL import ImageDraw; d=ImageDraw.Draw(im); a=(X-x0)*256; e=(Y-y0)*256; d.ellipse([a-6,e-6,a+6,e+6],fill=(229,57,53),outline='white',width=2); im.convert('RGB').save(fn)
mosaic(7,-29.4717,-53.4689,3,4,'out/z7.png'); mosaic(5,-20,-53.4689,3,3,'out/z5.png'); mosaic(2,0,0,4,4,'out/z2.png')
print('blocos lidos z2',len(C))
i=(4974//CH)*8+6327//CW; print('Nova Palma agora mm/h', chunk(i)[4973%CH:4976%CH,6326%CW:6329%CW].mean()/10)
