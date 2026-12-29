import urllib.request, datetime as dt, re
def g(u):
    try: return urllib.request.urlopen(u, timeout=60).read().decode('utf8','replace')
    except Exception as e: return 'ERR '+repr(e)
def ls(b, p='', d='/', host=None):
    x = g((host or f'https://{b}.s3.amazonaws.com/')+f'?list-type=2&delimiter={d}&prefix={p}')
    return (x[:150] if x.startswith('ERR') else ''), re.findall(r'<Prefix>([^<]+)<', x)[(1 if p else 0):], re.findall(r'<Key>(.*?)</Key><LastModified>(.*?)<', x)
n = dt.datetime.now(dt.timezone.utc); print('agora', n)
print('goes19', ls('noaa-goes19')[1])
print('306', ls('noaa-goes19','ABI-L2-RRQPEF/2026/306/')[1][-3:])
for h in ls('noaa-goes19','ABI-L2-RRQPEF/2026/306/')[1][-1:]: print(ls('noaa-goes19',h)[2][-2:])
print('GCS', ls('', f'ABI-L2-RRQPEF/{n:%Y/%j}/', host='https://storage.googleapis.com/gcp-public-data-goes-19')) 
for b in ('noaa-ghe-pds','noaa-nesdis-enterprise-pds','noaa-himawari9','noaa-gmgsi-pds','noaa-nesdis-blendedrr-pds'):
    print('\n', b, ls(b)[0], ls(b)[1][:40], ls(b)[2][:3])
b='noaa-ghe-pds'
for p in ('rain_rate/','rain_rate/%Y/','rain_rate/%Y/%m/','rain_rate/%Y/%m/%d/'):
    r = ls(b, n.strftime(p)); print(p, r[0], r[1][-3:], len(r[2]), r[2][-3:])
r = ls('noaa-himawari9', n.strftime('AHI-L2-FLDK-RainfallRate/%Y/%m/%d/')); print('him', r[0], r[1][-3:])
