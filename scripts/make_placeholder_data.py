"""Make FAKE placeholder data so the map can be built before the real numbers exist.

The blocks are rough one-mile boxes along a hand-drawn Rio Grande line, with
random values. Nothing here is real. Replace it with build_web_data.py output.

Run:  python3 scripts/make_placeholder_data.py
Writes: data/blocks.geojson, data/yearly.csv, data/meta.json
"""
import csv
import json
import math
import random
from pathlib import Path

random.seed(2026)
OUT = Path(__file__).resolve().parent.parent / "data"

# Rough river line, north to south (lon, lat). Approximate only.
LINE = [
    (-106.317, 35.618), (-106.44, 35.43), (-106.55, 35.31), (-106.68, 35.09),
    (-106.70, 34.91), (-106.77, 34.66), (-106.83, 34.42), (-106.88, 34.06),
    (-106.87, 33.92), (-106.99, 33.70),
]
REACHES = [(1, "Cochiti"), (3, "Angostura"), (5, "Isleta"), (10, "San Acacia")]  # by line segment index
MILE_KM = 1.609
YEARS = list(range(2017, 2027))


def to_xy(lon, lat, lat0=34.6):
    return lon * 111.32 * math.cos(math.radians(lat0)), lat * 110.57


def to_lonlat(x, y, lat0=34.6):
    return x / (111.32 * math.cos(math.radians(lat0))), y / 110.57


pts = [to_xy(*p) for p in LINE]
# Walk the line in one-mile steps.
samples, seg_idx = [pts[0]], [0]
carry = 0.0
for i in range(len(pts) - 1):
    (x0, y0), (x1, y1) = pts[i], pts[i + 1]
    L = math.hypot(x1 - x0, y1 - y0)
    d = MILE_KM - carry
    while d <= L:
        samples.append((x0 + (x1 - x0) * d / L, y0 + (y1 - y0) * d / L))
        seg_idx.append(i)
        d += MILE_KM
    carry = L - (d - MILE_KM)

n_miles = len(samples) - 1
rm_top = 51.3 + n_miles
features, yearly = [], []
for k in range(n_miles):
    (ax, ay), (bx, by) = samples[k], samples[k + 1]
    L = math.hypot(bx - ax, by - ay)
    nx, ny = -(by - ay) / L, (bx - ax) / L  # left-hand normal
    reach = next(name for cut, name in REACHES if seg_idx[k] < cut)
    for bank, sign in (("east", -1), ("west", 1)):
        w1, w2 = 0.03 * sign, (0.03 + random.uniform(0.25, 0.7)) * sign
        ring = [(ax + nx * w1, ay + ny * w1), (bx + nx * w1, by + ny * w1),
                (bx + nx * w2, by + ny * w2), (ax + nx * w2, ay + ny * w2)]
        ring = [to_lonlat(x, y) for x, y in ring]
        ring.append(ring[0])
        rm_start = round(rm_top - k, 1)
        block_id = f"RM{rm_start:05.1f}{bank[0].upper()}"
        base = random.uniform(0.15, 0.65)
        sd = random.uniform(0.02, 0.06)
        vals = {y: max(0.05, random.gauss(base, sd)) for y in YEARS[:-1]}
        # 2026: worse in the drying reaches, plus noise
        hit = 0.35 if reach in ("Isleta", "San Acacia") else 0.08
        vals[2026] = max(0.05, base * (1 - random.uniform(0, hit)))
        b = list(vals.values())[:-1]
        mean = sum(b) / len(b)
        sdev = (sum((v - mean) ** 2 for v in b) / (len(b) - 1)) ** 0.5
        props = {
            "block_id": block_id, "rm_start": rm_start, "rm_end": round(rm_start - 1, 1),
            "bank": bank, "reach": reach,
            "baseline_mean": round(mean, 3), "baseline_sd": round(sdev, 3),
            "baseline_min": round(min(b), 3), "baseline_max": round(max(b), 3),
            "ndvi_2026": round(vals[2026], 3),
            "pct_of_normal": round(100 * vals[2026] / mean, 1),
            "z_2026": round((vals[2026] - mean) / sdev, 2),
        }
        features.append({"type": "Feature", "properties": props,
                         "geometry": {"type": "Polygon",
                                      "coordinates": [[[round(x, 5), round(y, 5)] for x, y in ring]]}})
        yearly += [{"block_id": block_id, "year": y, "ndvi": round(v, 3)} for y, v in vals.items()]

OUT.mkdir(exist_ok=True)
(OUT / "blocks.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": features}))
with open(OUT / "yearly.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["block_id", "year", "ndvi"])
    w.writeheader()
    w.writerows(yearly)
(OUT / "meta.json").write_text(json.dumps({
    "placeholder": True,
    "window": "July-August",
    "baseline_years": "2017-2025",
    "sparse_threshold": 0.2,
    "z_flag": -2.0,
    "generated_by": "scripts/make_placeholder_data.py",
}, indent=2))
print(f"{len(features)} placeholder blocks written to {OUT}")
