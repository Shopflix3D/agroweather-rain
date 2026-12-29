#!/usr/bin/env python3
"""Gera quadros de previsão de chuva (NOAA GFS) em projeção Web Mercator.

Fonte: NOAA GFS 0,25° (domínio público, EUA), bucket aberto
noaa-gfs-bdp-pds na AWS. Variável: PRATE (taxa de precipitação à superfície).
Saída: site/manifest.json + site/<ciclo>/fXXX.png (RGBA, 1536x1536, EPSG:3857).

Uso:  python tools/build_rain_frames.py --out site
      python tools/build_rain_frames.py --out site --demo   (dados sintéticos)
"""
import argparse
import json
import math
import os
import sys
import tempfile
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

import numpy as np
from PIL import Image

BASE = "https://noaa-gfs-bdp-pds.s3.amazonaws.com"
STEPS = list(range(3, 73, 3))          # +3 h ... +72 h, de 3 em 3 horas
SIZE = 1536                            # px (quadrado, Web Mercator; ~0,23 graus/px no equador, perto da grade nativa de 0,25 graus)
MAX_LAT = 85.0511287798                # limite do Web Mercator

# (mm/h, R, G, B, alfa) — mesma escala da legenda do app.
ANCHORS = [
    (0.05, 166, 227, 245, 0),
    (0.1, 166, 227, 245, 150),
    (0.5, 79, 195, 247, 185),
    (1.0, 33, 150, 243, 205),
    (2.0, 67, 160, 71, 215),
    (4.0, 253, 216, 53, 225),
    (8.0, 251, 140, 0, 230),
    (16.0, 229, 57, 53, 235),
    (32.0, 173, 20, 87, 240),
]


def log(msg):
    print(msg, flush=True)


def http_get(url, headers=None, method="GET", timeout=60):
    req = urllib.request.Request(url, headers=headers or {}, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read() if method == "GET" else b""


def exists(url):
    try:
        http_get(url, method="HEAD", timeout=30)
        return True
    except (urllib.error.HTTPError, urllib.error.URLError):
        return False


def grib_url(run, step):
    d = run.strftime("%Y%m%d")
    h = run.strftime("%H")
    return f"{BASE}/gfs.{d}/{h}/atmos/gfs.t{h}z.pgrb2.0p25.f{step:03d}"


def find_run(now):
    """Ciclo mais recente já completo até +72 h."""
    base = now.replace(minute=0, second=0, microsecond=0)
    base -= timedelta(hours=base.hour % 6)
    for back in range(0, 5):
        run = base - timedelta(hours=6 * back)
        if exists(grib_url(run, STEPS[-1]) + ".idx"):
            return run
    return None


def prate_range(idx_text):
    """Faixa de bytes da mensagem PRATE:surface no arquivo .idx."""
    lines = [l for l in idx_text.strip().split("\n") if l.strip()]
    for i, line in enumerate(lines):
        p = line.split(":")
        if len(p) >= 6 and p[3] == "PRATE" and p[4] == "surface":
            start = int(p[1])
            end = int(lines[i + 1].split(":")[1]) - 1 if i + 1 < len(lines) else None
            return start, end
    return None


def read_prate(run, step):
    """Devolve (valores mm/h em grade lat x lon, lats 1-D, lons 1-D)."""
    import pygrib  # importado aqui para o modo --demo não exigir a biblioteca

    url = grib_url(run, step)
    rng = prate_range(http_get(url + ".idx").decode("utf-8", "replace"))
    if rng is None:
        raise RuntimeError(f"PRATE não encontrado em {url}.idx")
    start, end = rng
    header = {"Range": f"bytes={start}-{end}" if end is not None else f"bytes={start}-"}
    data = http_get(url, headers=header, timeout=120)
    with tempfile.NamedTemporaryFile(suffix=".grb2", delete=False) as f:
        f.write(data)
        path = f.name
    try:
        grbs = pygrib.open(path)
        g = grbs[1]
        vals = np.ma.filled(g.values, 0.0).astype("float64")
        lats, lons = g.latlons()
        grbs.close()
    finally:
        os.unlink(path)
    lat1 = lats[:, 0]
    lon1 = lons[0, :]
    if lat1[0] < lat1[-1]:  # garante norte -> sul
        vals = vals[::-1, :]
        lat1 = lat1[::-1]
    return vals * 3600.0, lat1, lon1  # kg/m2/s -> mm/h


def mercator_axes():
    ys = (np.arange(SIZE) + 0.5) / SIZE
    merc = math.pi * (1 - 2 * ys)
    lat = np.degrees(2 * np.arctan(np.exp(merc)) - math.pi / 2)
    lon = (np.arange(SIZE) + 0.5) / SIZE * 360.0 - 180.0
    return np.clip(lat, -MAX_LAT, MAX_LAT), lon


def resample(rate, lat1, lon1):
    """Interpolação bicúbica (em raiz da taxa, para reduzir artefatos) da grade
    regular para a grade Web Mercator. Bem mais suave que a bilinear."""
    from scipy.ndimage import map_coordinates
    lat, lon = mercator_axes()
    dlat = abs(lat1[0] - lat1[1])
    dlon = abs(lon1[1] - lon1[0])
    fi = np.clip((lat1[0] - lat) / dlat, 0, len(lat1) - 1)
    fj = ((lon - lon1[0]) % 360.0) / dlon
    pad = 4
    base = np.sqrt(np.clip(rate, 0, None)).astype("float32")
    base = np.pad(base, ((pad, pad), (0, 0)), mode="edge")
    base = np.pad(base, ((0, 0), (pad, pad)), mode="wrap")
    ii, jj = np.meshgrid(fi + pad, fj + pad, indexing="ij")
    out = map_coordinates(base, [ii, jj], order=3, mode="nearest", prefilter=True)
    return np.clip(out, 0, None) ** 2


def colorize(rate):
    x = np.log10(np.maximum(rate, 1e-4))
    xs = [math.log10(a[0]) for a in ANCHORS]
    chans = [np.interp(x, xs, [a[k] for a in ANCHORS]) for k in (1, 2, 3, 4)]
    rgba = np.stack(chans, axis=-1).round().astype("uint8")
    ramp = np.clip((rate - 0.03) / 0.04, 0, 1)  # borda suave, sem corte seco
    rgba[..., 3] = (rgba[..., 3] * ramp).round().astype("uint8")
    return rgba


def save_png(rgba, path):
    img = Image.fromarray(rgba, "RGBA")
    img = img.quantize(colors=256, method=Image.Quantize.FASTOCTREE)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.save(path, optimize=True)


def demo_field(step):
    """Campo sintético só para testar o encanamento (nunca publicar)."""
    lat1 = np.linspace(90, -90, 721)
    lon1 = np.arange(0, 360, 0.25)
    LON, LAT = np.meshgrid(lon1, lat1)
    f = np.maximum(0, np.sin(np.radians(LON * 3 + step * 4)) * np.cos(np.radians(LAT * 4)) - 0.2)
    return (f ** 2) * 40.0, lat1, lon1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="site")
    ap.add_argument("--demo", action="store_true")
    args = ap.parse_args()

    now = datetime.now(timezone.utc)
    run = now.replace(minute=0, second=0, microsecond=0) if args.demo else find_run(now)
    if run is None:
        log("ERRO: nenhum ciclo GFS completo encontrado.")
        return 1
    tag = run.strftime("%Y%m%dT%H")
    log(f"Ciclo GFS: {run.isoformat()}")

    frames = []
    for step in STEPS:
        rate, lat1, lon1 = demo_field(step) if args.demo else read_prate(run, step)
        rgba = colorize(resample(rate, lat1, lon1))
        rel = f"{tag}/f{step:03d}.png"
        save_png(rgba, os.path.join(args.out, rel))
        valid = run + timedelta(hours=step)
        frames.append({"t": valid.strftime("%Y-%m-%dT%H:%M:%SZ"), "file": rel})
        log(f"  +{step:03d} h  max={rate.max():.1f} mm/h  -> {rel}")

    manifest = {
        "model": "NOAA GFS 0.25",
        "run": run.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "generated": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "bounds": [-MAX_LAT, -180.0, MAX_LAT, 180.0],
        "size": SIZE,
        "frames": frames,
    }
    with open(os.path.join(args.out, "manifest.json"), "w") as f:
        json.dump(manifest, f, separators=(",", ":"))
    with open(os.path.join(args.out, ".nojekyll"), "w") as f:
        f.write("")
    with open(os.path.join(args.out, "index.html"), "w") as f:
        f.write("<!doctype html><meta charset=utf-8><title>AgroWeather rain frames</title>"
                "<p>Previsão de chuva derivada do NOAA GFS (domínio público). "
                "Uso interno do app AgroWeather Live. Veja manifest.json.</p>")
    log(f"OK: {len(frames)} quadros.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
