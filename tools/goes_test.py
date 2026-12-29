import urllib.request, datetime as dt, re, io, contextlib
H='https://noaa-enterprise-rainrate-pds.s3.amazonaws.com/'
def g(u):
    try: return urllib.request.urlopen(u, timeout=90).read()
    except Exception as e: return ('ERR '+repr(e)).encode()
def ls(p=''):
    x=g(H+f'?list-type=2&delimiter=/&prefix={p}').decode()
    return re.findall(r'<Prefix>([^<]+)<',x)[(1 if p else 0):], re.findall(r'<Key>(.*?)</Key><LastModified>(.*?)<.*?<Size>(\d+)<',x), re.search('IsTruncated>(\w+)',x)
n=dt.datetime.now(dt.timezone.utc); print('agora',n)
import netCDF4
top=ls(); print(top)
for t in top[0]:
    p=t; 
    while True:
        d,k,tr=ls(p)
        if not d: break
        print(p, len(d), d[:2], d[-2:]); p=d[-1]
    print('  FIM',p,len(k),tr and tr[1]); [print('   ',i) for i in k[-4:]]
    nc=[i for i in k if i[0].endswith('.nc')]
    if nc:
        try:
            ds=netCDF4.Dataset('m',memory=g(H+nc[-1][0])); print({a:len(b) for a,b in ds.dimensions.items()})
            for v in ds.variables.values(): print('   ',v.name,v.dimensions,v.dtype,getattr(v,'units',''),getattr(v,'long_name','')[:80], 'scale',getattr(v,'scale_factor',None))
            print({a:str(ds.getncattr(a))[:150] for a in ds.ncattrs()})
        except Exception as e: print('erro',repr(e))
r=g('https://registry.opendata.aws/noaa-enterprise-rainrate/').decode('utf8','replace'); t=re.sub(r'<[^>]+>',' ',r); t=re.sub(r'\s+',' ',t); i=t.find('License'); print('REG',t[:200],'...',t[i:i+500])
