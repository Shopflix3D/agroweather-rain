import urllib.request, re, datetime as dt, h5py, io, time
H='https://noaa-enterprise-rainrate-pds.s3.amazonaws.com/'
g=lambda u,h={}: urllib.request.urlopen(urllib.request.Request(u,headers=h),timeout=90)
n=dt.datetime.now(dt.timezone.utc)-dt.timedelta(hours=1)
x=g(H+f'?list-type=2&prefix=BLEND/RainRate-Blend-INST/{n:%Y/%m/%d/%H}/').read().decode()
ks=re.findall(r'<Key>(.*?)</Key><LastModified>(.*?)<',x); print(*ks,sep='\n'); k=ks[-1][0]
r=g(H+k); print(dict(r.headers)); b=r.read(); f=h5py.File(io.BytesIO(b)); print('len',len(b))
for m,d in f.items():
    if not hasattr(d,'shape'): continue
    print(m,d.shape,d.dtype,d.chunks,d.compression,d.compression_opts,d.shuffle,d.fletcher32,dict(d.attrs).get('_FillValue'),dict(d.attrs).get('scale_factor'))
v=f['RRQPE']; nc=v.id.get_num_chunks(); print('chunks',nc)
cs=[v.id.get_chunk_info(i) for i in range(nc)]; print([ (c.chunk_offset,c.byte_offset,c.size) for c in cs[:12]]); print('tot',sum(c.size for c in cs),'max',max(c.size for c in cs)); print('btree', v.id.get_create_plist().get_layout(), 'superblock', b[8], f.libver)
for c in cs:
    a=c.chunk_offset; h=v.chunks
    if a[0]<=4974<a[0]+h[0] and a[1]<=6327<a[1]+h[1]: print('Nova Palma chunk',a,c.byte_offset,c.size)
r=g(H+k,{'Range':'bytes=0-99','Origin':'https://x.com'}); print(r.status,len(r.read()))
