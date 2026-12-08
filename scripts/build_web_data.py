"""Turn the step-1 block NDVI outputs into the small files the web map reads.

Run from this repo's folder, with a Python that has geopandas:

    python3 scripts/build_web_data.py --step1 <water-data-app>/research/bosque_restart/step1_block_ndvi

Reads   <step1>/data/rm_blocks_ids.gpkg       (layer rm_blocks: block polygons, EPSG:26913)
        <step1>/data/summary_jul_aug_wide.csv (one row per block: baseline stats and 2026 values)
        <step1>/data/summary_jul_aug_long.csv (one row per block per year, July-August)
Writes  data/blocks.geojson, data/yearly.csv, data/meta.json  (replacing whatever is there)

Pueblo blocks (land == "pueblo") are dropped here, before anything is written, so they
never reach the public site.
"""
import argparse
import json
from datetime import date
from pathlib import Path

import geopandas as gpd
import pandas as pd

SPARSE_THRESHOLD = 0.15   # baseline mean NDVI below this: "sparse vegetation" (provisional, set from the data)
Z_FLAG = -2.0             # outline blocks this many standard deviations below their own mean
MIN_BASE_YEARS = 5        # fewer baseline years than this: "not enough data"
SIMPLIFY_M = 5            # simplify outlines to ~5 m before publishing, to keep the file small

# Reach boundaries, RM 2022 (Angostura Diversion ~210, Isleta Diversion ~169.3, San Acacia Diversion ~116).
REACHES = [(210.0, "Cochiti"), (169.3, "Angostura"), (116.0, "Isleta"), (-1, "San Acacia")]

OUT = Path(__file__).resolve().parent.parent / "data"


def reach_for(rm_mid):
    return next(name for cut, name in REACHES if rm_mid >= cut)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--step1", required=True, help="the step1_block_ndvi folder")
    args = ap.parse_args()
    d = Path(args.step1).expanduser() / "data"

    geo = gpd.read_file(d / "rm_blocks_ids.gpkg", layer="rm_blocks")
    wide = pd.read_csv(d / "summary_jul_aug_wide.csv")
    long = pd.read_csv(d / "summary_jul_aug_long.csv")

    pueblo = geo["land"].astype(str).str.lower().eq("pueblo")
    print(f"Dropping {pueblo.sum()} pueblo blocks; keeping {(~pueblo).sum()}.")
    geo = geo[~pueblo]

    gdf = geo[["block_id", "rm_hi", "rm_lo", "bank", "refuge", "acres", "geometry"]].merge(
        wide[["block_id", "base_mean", "base_sd", "base_min", "base_max", "n_base_years",
              "ndvi_2026", "n_dates_2026", "low_n_2026", "pct_of_mean_2026", "z_2026"]],
        on="block_id", how="left")

    gdf["reach"] = [reach_for((a + b) / 2) for a, b in zip(gdf.rm_hi, gdf.rm_lo)]
    gdf["name"] = [f"RM {lo:g}–{hi:g}, {bank} bank" for hi, lo, bank in zip(gdf.rm_hi, gdf.rm_lo, gdf.bank)]
    gdf["refuge"] = gdf["refuge"].fillna("")
    gdf["nodata"] = gdf.pct_of_mean_2026.isna() | (gdf.n_base_years.fillna(0) < MIN_BASE_YEARS)

    gdf["geometry"] = gdf.geometry.simplify(SIMPLIFY_M, preserve_topology=True)
    gdf = gdf.to_crs(4326)
    out = gdf.rename(columns={
        "rm_hi": "rm_start", "rm_lo": "rm_end",
        "base_mean": "baseline_mean", "base_sd": "baseline_sd",
        "base_min": "baseline_min", "base_max": "baseline_max",
        "pct_of_mean_2026": "pct_of_normal",
    })
    for col in ["baseline_mean", "baseline_sd", "baseline_min", "baseline_max", "ndvi_2026"]:
        out[col] = out[col].round(3)
    out["pct_of_normal"] = out["pct_of_normal"].round(1)
    out["z_2026"] = out["z_2026"].round(2)
    out = out.sort_values(["rm_start", "bank"], ascending=[False, True])

    OUT.mkdir(exist_ok=True)
    out.to_file(OUT / "blocks.geojson", driver="GeoJSON", COORDINATE_PRECISION=5)

    yr = long[long.block_id.isin(set(out.block_id)) & long.ndvi.notna()][["block_id", "year", "ndvi", "low_n"]].copy()
    yr["ndvi"] = yr["ndvi"].round(3)
    yr["low_n"] = yr["low_n"].astype(str).str.lower().isin(["true", "1"]).astype(int)
    yr.sort_values(["block_id", "year"]).to_csv(OUT / "yearly.csv", index=False)

    (OUT / "meta.json").write_text(json.dumps({
        "placeholder": False,
        "window": "July-August",
        "baseline_years": "2017-2025",
        "sparse_threshold": SPARSE_THRESHOLD,
        "z_flag": Z_FLAG,
        "built": date.today().isoformat(),
        "generated_by": "scripts/build_web_data.py",
    }, indent=2))

    ok = out[~out.nodata]
    print(f"Wrote {len(out)} blocks ({out.nodata.sum()} without enough data) and {len(yr)} yearly rows.")
    print(f"Sparse (baseline mean < {SPARSE_THRESHOLD}): {(ok.baseline_mean < SPARSE_THRESHOLD).sum()}")
    print(f"Flagged (z <= {Z_FLAG}): {(ok.z_2026 <= Z_FLAG).sum()}")
    print("baseline_mean quantiles:", ok.baseline_mean.quantile([0, .05, .1, .25, .5, .75, 1]).round(3).to_dict())
    print("pct_of_normal quantiles:", ok.pct_of_normal.quantile([0, .1, .25, .5, .75, .9, 1]).round(1).to_dict())


if __name__ == "__main__":
    main()
