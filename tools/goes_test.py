"""Teste: chuva estimada GOES-19 (NOAA Enterprise RRQPE BLEND global 2 km, NOAA, dominio publico) em Nova Palma/RS.
Le todas as imagens desde 00:00 local (03 UTC) e compara com METAR de aeroportos proximos."""
import concurrent.futures as cf, datetime as dt, json, os, re, sys, urllib.request
import numpy as np, netCDF4
from PIL import Image, ImageDraw
B = 'https://noaa-enterprise-rainrate-pds.s3.amazonaws.com/'
PTS = {'Nova Palma': (-29.4717, -53.4689), 'Santa Maria (SBSM)': (-29.7114, -53.6882), 'Passo Fundo (SBPF)': (-28.2439, -52.3264)}
BOX = (-34.0, -26.5, -58.0, -49.0)  # lat min, lat max, lon min, lon max
N = 500
OUT = sys.argv[1]; os.makedirs(OUT, exist_ok=True)

def get(u, t=90):
    r = urllib.request.Request(u, headers={'User-Agent': 'AgroWeatherLive-test support@shopflix3d.com'})
    return urllib.request.urlopen(r, timeout=t).read()

def keys(d):
    x = get(f'{B}?list-type=2&prefix=BLEND/RainRate-Blend-INST/{d:%Y/%m/%d/%H}/').decode()
    best = {}
    for k in re.findall(r'<Key>(.*?)</Key><LastModified>(.*?)</LastModified>.*?<Size>(\d+)</Size>', x):
        t = re.search(r'_s(\d{12})', k[0])
        if t and k[0].endswith('.nc'):
            o = best.get(t[1]); best[t[1]] = k if o is None or k[0] > o[0] else o
            first[t[1]] = min(first.get(t[1], k[1]), k[1])
    return list(best.values())
first = {}

glat = np.linspace(BOX[1], BOX[0], N)[:, None] * np.ones((1, N)); glon = np.linspace(BOX[2], BOX[3], N)[None, :] * np.ones((N, 1))

def rc(lat, lon, flip=False):
    i = np.rint((70 - np.asarray(lat, 'f8')) / .02).astype(int); j = np.rint((np.asarray(lon, 'f8') + 180) / .02).astype(int) % 18000 - 3000
    return (6500 - i if flip else i), j
FLIP = False
I0 = (0, 6501)
def read(key):
    ds = netCDF4.Dataset('m', memory=get(B + key)); v = ds['RRQPE']; v.set_auto_maskandscale(False)
    r = v[I0[0]:I0[1], 3000:9000]; fv = getattr(v, '_FillValue', None); sc = float(getattr(v, 'scale_factor', 1)); of = float(getattr(v, 'add_offset', 0)); u = v.units
    f = np.full((6501, 6000), np.nan, 'f4'); p = r.astype('f4') * sc + of
    if fv is not None: p[r == fv] = np.nan
    p[p < 0] = np.nan; f[I0[0]:I0[1]] = p; ds.close(); return f, None, u

def one(k):
    key, mod, size = k; f, q, u = read(key)
    s = re.search(r'_s(\d{12})', key)[1]; t = dt.datetime.strptime(s, '%Y%m%d%H%M')
    lag = (dt.datetime.fromisoformat(first[s][:19]) - t).total_seconds() / 60; r = {}
    for n, (la, lo) in PTS.items():
        i, j = rc(la, lo, FLIP); w = f[i-2:i+3, j-2:j+3]; w5 = f[i-5:i+6, j-5:j+6]
        r[n] = [float(f[i, j]), float(np.nanmean(w)) if np.isfinite(w).any() else np.nan, float(np.nanmax(w5)) if np.isfinite(w5).any() else np.nan]
    return t, lag, int(size), r, f[rc(glat, glon, FLIP)], u

now = dt.datetime.utcnow(); loc = now - dt.timedelta(hours=3)
st = loc.replace(hour=0, minute=0, second=0, microsecond=0) + dt.timedelta(hours=3)
ks = []; h = st
while h <= now: ks += keys(h); h += dt.timedelta(hours=1)
print(len(ks), 'arquivos'); res = []; errs = []
# orientacao da grade: compara com o arquivo do GOES-19, que traz Latitude/Longitude
kb = ks[-3][0]; s0 = re.search(r'_s(\d{12})', kb)[1]; T = dt.datetime.strptime(s0, '%Y%m%d%H%M')
gx = get(f'{B}?list-type=2&prefix=G19/ABI-L2-FLDK-RainfallRate/{T:%Y/%m/%d/%H}/').decode()
gk = [k for k in re.findall(r'<Key>(.*?)</Key>', gx) if '_s' + s0 in k][0]
g = netCDF4.Dataset('m', memory=get(B + gk)); gr = np.ma.filled(g['RRQPE'][:].astype('f4'), np.nan); la = np.ma.filled(g['Latitude'][:], np.nan); lo = np.ma.filled(g['Longitude'][:], np.nan)
ok = np.isfinite(gr) & (np.abs(la) < 40) & (lo > -100) & (lo < -40); fb = read(kb)[0]; cor = []
for fl in (False, True):
    z = fb[rc(la[ok], lo[ok], fl)]; m = np.isfinite(z); cor.append(np.corrcoef(z[m], gr[ok][m])[0, 1])
del gr, la, lo, ok, fb, g; FLIP = bool(cor[1] > cor[0]); I0 = (800, 1800) if FLIP else (4700, 5700); print('correlacao GOES-19 x BLEND (normal, invertida):', cor)
with cf.ProcessPoolExecutor(4, mp_context=__import__('multiprocessing').get_context('fork')) as ex:
    for f in [ex.submit(one, k) for k in ks]:
        try: res.append(f.result())
        except Exception as e: errs.append(repr(e))
res.sort(key=lambda r: r[0])
ts = [r[0] for r in res]; L = []; w = L.append
w(f'gerado {now:%F %H:%M} UTC; arquivos {len(ks)}, lidos {len(res)}, erros {errs[:3]}')
w(f'periodo {ts[0]} a {ts[-1]} UTC; unidade {res[-1][5]}; tamanho medio {np.mean([r[2] for r in res])/1e6:.2f} MB')
lg = [r[1] for r in res]; w(f'atraso inicio da varredura -> disponivel (min): mediana {np.median(lg):.1f}, max {max(lg):.1f}')
dts = np.array([min((ts[i+1]-ts[i]).total_seconds()/3600, .5) if i+1 < len(ts) else 1/6 for i in range(len(ts))])
for n in PTS:
    a = np.array([r[3][n] for r in res]); w(f'\n## {n}\nacumulado hoje (mm): pixel {np.nansum(a[:,0]*dts):.1f} | media 5x5 {np.nansum(a[:,1]*dts):.1f} | max 11x11 {np.nansum(a[:,2]*dts):.1f} | nan {int(np.isnan(a[:,0]).sum())}')
    w('hora local: mm (pixel / media 5x5) pico mm/h')
    for hh in range(24):
        m = np.array([(t - dt.timedelta(hours=3)).hour == hh for t in ts])
        if m.any(): w(f'{hh:02d}h  {np.nansum(a[m,0]*dts[m]):5.1f} / {np.nansum(a[m,1]*dts[m]):5.1f}   {np.nanmax(np.append(a[m,0],0)):5.1f}')
try: w('\n## METAR\n' + get('https://aviationweather.gov/api/data/metar?ids=SBSM,SBPF&format=raw&hours=24').decode())
except Exception as e: w('METAR falhou ' + repr(e))
open(OUT + '/report.txt', 'w').write('\n'.join(L)); print('\n'.join(L))
acc = np.nansum([r[4]*d for r, d in zip(res, dts)], axis=0)
def pic(z, lv, fn):
    C = [(40,46,40),(166,227,245),(79,195,247),(33,150,243),(67,160,71),(253,216,53),(251,140,0),(229,57,53),(173,20,87)]
    im = Image.fromarray(np.array(C, 'uint8')[np.digitize(np.nan_to_num(z), lv)]); d = ImageDraw.Draw(im)
    for n, (la, lo) in PTS.items():
        px = (lo-BOX[2])/(BOX[3]-BOX[2])*N; py = (BOX[1]-la)/(BOX[1]-BOX[0])*N
        d.ellipse([px-4,py-4,px+4,py+4], outline=(255,255,255), width=2); d.text((px+7,py-6), n, fill=(255,255,255))
    im.save(fn)
pic(acc, [.5,2,5,10,20,35,50,80], OUT + '/acumulado.png'); pic(res[-1][4], [.1,.5,1,2,4,8,16,32], OUT + '/agora.png')
