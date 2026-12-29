"""Teste: chuva estimada GOES-19 (ABI-L2-RRQPEF, NOAA, dominio publico) em Nova Palma/RS.
Le todas as imagens desde 00:00 local (03 UTC) e compara com METAR de aeroportos proximos."""
import concurrent.futures as cf, datetime as dt, json, os, re, sys, urllib.request
import numpy as np, netCDF4
from PIL import Image, ImageDraw
B = 'https://noaa-goes19.s3.amazonaws.com/'
PTS = {'Nova Palma': (-29.4717, -53.4689), 'Santa Maria (SBSM)': (-29.7114, -53.6882), 'Passo Fundo (SBPF)': (-28.2439, -52.3264)}
BOX = (-34.0, -26.5, -58.0, -49.0)  # lat min, lat max, lon min, lon max
N = 500
OUT = sys.argv[1]; os.makedirs(OUT, exist_ok=True)

def get(u, t=90):
    r = urllib.request.Request(u, headers={'User-Agent': 'AgroWeatherLive-test support@shopflix3d.com'})
    return urllib.request.urlopen(r, timeout=t).read()

def keys(d):
    x = get(f'{B}?list-type=2&prefix=ABI-L2-RRQPEF/{d:%Y/%j/%H}/').decode()
    return re.findall(r'<Key>(.*?)</Key><LastModified>(.*?)</LastModified>.*?<Size>(\d+)</Size>', x)

def ll2xy(lat, lon, p):
    a, b = p.semi_major_axis, p.semi_minor_axis; H = p.perspective_point_height + a
    e2 = (a*a - b*b) / (a*a); la = np.radians(lat); dl = np.radians(lon - p.longitude_of_projection_origin)
    pc = np.arctan((b*b) / (a*a) * np.tan(la)); rc = b / np.sqrt(1 - e2 * np.cos(pc)**2)
    sx = H - rc*np.cos(pc)*np.cos(dl); sy = -rc*np.cos(pc)*np.sin(dl); sz = rc*np.sin(pc)
    return np.arcsin(-sy / np.sqrt(sx**2 + sy**2 + sz**2)), np.arctan(sz / sx)

glat = np.linspace(BOX[1], BOX[0], N)[:, None] * np.ones((1, N)); glon = np.linspace(BOX[2], BOX[3], N)[None, :] * np.ones((N, 1))

def one(k):
    key, mod, size = k
    ds = netCDF4.Dataset('m', memory=get(B + key))
    v = ds['RRQPE'][:]; x = np.array(ds['x'][:], 'f8'); y = np.array(ds['y'][:], 'f8'); p = ds['goes_imager_projection']
    def ij(lat, lon):
        X, Y = ll2xy(np.asarray(lat, 'f8'), np.asarray(lon, 'f8'), p)
        return np.rint((Y - y[0]) / (y[1] - y[0])).astype(int), np.rint((X - x[0]) / (x[1] - x[0])).astype(int)
    f = np.ma.filled(v.astype('f4'), np.nan)
    s = re.search(r'_s(\d{11})', key)[1]; t = dt.datetime.strptime(s, '%Y%j%H%M')
    lag = (dt.datetime.fromisoformat(mod[:19]) - t).total_seconds() / 60
    r = {}
    for n, (la, lo) in PTS.items():
        i, j = ij(la, lo); c = f[i, j]; w = f[i-2:i+3, j-2:j+3]; w5 = f[i-5:i+6, j-5:j+6]
        r[n] = [float(c), float(np.nanmean(w)), float(np.nanmax(w5))]
    gi, gj = ij(glat, glon)
    return t, lag, int(size), r, f[gi, gj], v.units

now = dt.datetime.utcnow(); loc = now - dt.timedelta(hours=3)
st = loc.replace(hour=0, minute=0, second=0, microsecond=0) + dt.timedelta(hours=3)
ks = []; h = st
while h <= now: ks += keys(h); h += dt.timedelta(hours=1)
print(len(ks), 'arquivos'); res = []; errs = []
with cf.ThreadPoolExecutor(4) as ex:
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
