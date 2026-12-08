"""Turn the step-1 block NDVI outputs into the small files the web map reads.

Run on the Mac, from this repo's folder, with the Python that has geopandas:

    python3 scripts/build_web_data.py \
        --blocks  ~/Code/water-data-app/datasets/mrg_levee_corridor/current/<file>.gpkg \
        --summary ~/Code/water-data-app/research/bosque_restart/step1_block_ndvi/<block summary file> \
        --yearly  ~/Code/water-data-app/research/bosque_restart/step1_block_ndvi/<yearly Jul-Aug file>

Writes data/blocks.geojson, data/yearly.csv and data/meta.json, replacing the placeholders.

Pueblo blocks are dropped here, before anything is written, so they never reach the
public site. Column names are set in COLUMNS below; adjust them once the step-1 file
layout is final.
"""
import argparse
import json
from pathlib import Path

import geopandas as gpd
import pandas as pd

# Map our web field names to the step-1 column names. Edit to match the real files.
COLUMNS = {
    "block_id": "block_id",
    "rm_start": "rm_start",
    "rm_end": "rm_end",
    "bank": "bank",
    "reach": "reach",
    "land": "land",               # pueblo blocks have land == "pueblo"
    "baseline_mean": "base_mean",
    "baseline_sd": "base_sd",
    "baseline_min": "base_min",
    "baseline_max": "base_max",
    "ndvi_2026": "ndvi_2026",
    "pct_of_normal": "pct_of_mean_2026",
    "z_2026": "z_2026",
    "year": "year",
    "ndvi": "ndvi_jul_aug",
}
SPARSE_THRESHOLD = 0.20   # baseline mean NDVI below this is shown as "sparse vegetation" (to be set from real data)
Z_FLAG = -2.0             # outline blocks this many standard deviations below their mean
SIMPLIFY_M = 5            # simplify outlines to ~5 m before publishing, to keep the file small

OUT = Path(__file__).resolve().parent.parent / "data"
C = COLUMNS


def read_table(path, layer=None):
    path = Path(path).expanduser()
    if path.suffix in (".gpkg", ".shp", ".geojson"):
        return gpd.read_file(path, layer=layer)
    if path.suffix == ".parquet":
        return pd.read_parquet(path)
    return pd.read_csv(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--blocks", required=True, help="block polygons (GeoPackage)")
    ap.add_argument("--layer", default="rm_blocks")
    ap.add_argument("--summary", required=True, help="one row per block: baseline stats and 2026 values")
    ap.add_argument("--yearly", required=True, help="one row per block per year: July-Aug NDVI")
    args = ap.parse_args()

    geo = read_table(args.blocks, args.layer)
    summ = read_table(args.summary)
    if isinstance(summ, gpd.GeoDataFrame):
        summ = pd.DataFrame(summ.drop(columns="geometry"))

    # Keep only the geometry and id from the polygons; everything else comes from the summary.
    geo = geo[[C["block_id"], C["land"], "geometry"]]
    gdf = geo.merge(summ.drop(columns=[C["land"]], errors="ignore"), on=C["block_id"], how="inner")

    pueblo = gdf[C["land"]].astype(str).str.lower().eq("pueblo")
    print(f"Dropping {pueblo.sum()} pueblo blocks; keeping {(~pueblo).sum()}.")
    gdf = gdf[~pueblo]
    public_ids = set(gdf[C["block_id"]])

    gdf["geometry"] = gdf.geometry.simplify(SIMPLIFY_M, preserve_topology=True)
    gdf = gdf.to_crs(4326)
    keep = ["block_id", "rm_start", "rm_end", "bank", "reach", "baseline_mean", "baseline_sd",
            "baseline_min", "baseline_max", "ndvi_2026", "pct_of_normal", "z_2026"]
    out = gdf.rename(columns={C[k]: k for k in keep})[keep + ["geometry"]]
    for col in ["baseline_mean", "baseline_sd", "baseline_min", "baseline_max", "ndvi_2026"]:
        out[col] = out[col].round(3)
    out["pct_of_normal"] = out["pct_of_normal"].round(1)
    out["z_2026"] = out["z_2026"].round(2)

    OUT.mkdir(exist_ok=True)
    out.to_file(OUT / "blocks.geojson", driver="GeoJSON", COORDINATE_PRECISION=5)

    yr = read_table(args.yearly)
    yr = yr.rename(columns={C["block_id"]: "block_id", C["year"]: "year", C["ndvi"]: "ndvi"})
    yr = yr[yr["block_id"].isin(public_ids)][["block_id", "year", "ndvi"]]
    yr["ndvi"] = yr["ndvi"].round(3)
    yr.sort_values(["block_id", "year"]).to_csv(OUT / "yearly.csv", index=False)

    (OUT / "meta.json").write_text(json.dumps({
        "placeholder": False,
        "window": "July-August",
        "baseline_years": "2017-2025",
        "sparse_threshold": SPARSE_THRESHOLD,
        "z_flag": Z_FLAG,
        "generated_by": "scripts/build_web_data.py",
    }, indent=2))
    print(f"Wrote {len(out)} blocks and {len(yr)} yearly rows to {OUT}")


if __name__ == "__main__":
    main()
