import urllib.request, datetime as dt, re
def g(u):
    try: return urllib.request.urlopen(u, timeout=60).read().decode()
    except Exception as e: return 'ERR '+repr(e)
n = dt.datetime.now(dt.timezone.utc)
for b in ('noaa-goes19','noaa-goes18','noaa-goes16'):
    x = g(f'https://{b}.s3.amazonaws.com/?list-type=2&delimiter=/')
    print(b, re.findall(r'<Prefix>(ABI-L2-R[^<]*)<', x), x[:120] if 'ABI' not in x else '')
    for p in (f'ABI-L2-RRQPEF/', f'ABI-L2-RRQPEF/{n:%Y}/', f'ABI-L2-RRQPEF/{n:%Y/%j}/'):
        x = g(f'https://{b}.s3.amazonaws.com/?list-type=2&delimiter=/&prefix={p}'); print(p, re.findall(r'<Prefix>([^<]*)<', x)[-3:])
x = g(f'https://noaa-goes19.s3.amazonaws.com/?list-type=2&prefix=ABI-L2-RRQPEF/{n - dt.timedelta(hours=2):%Y/%j/%H}/'); print(x[:900])
