# Middle Rio Grande bosque: 2026 summer greenness

A public map for water and bosque land managers. It shows how green each one-mile block of the Middle Rio Grande bosque (levee to levee, each bank separately) was in July–August 2026, compared with that block's own 2017–2025 average. The data is Sentinel-2 satellite NDVI.

**Status:** skeleton with **placeholder data**. The blocks and numbers in `data/` are fake until `scripts/build_web_data.py` replaces them.

## How it works

It's a static site: plain HTML, CSS and JavaScript plus small data files, with no server code. The analysis is done ahead of time on the desktop, and the browser just draws the results.

- `index.html`, `css/`, `js/app.js`: the page. It uses [MapLibre GL JS](https://maplibre.org/) (vendored in `vendor/`, BSD license) and USGS National Map basemaps (public domain, no API key).
- `data/blocks.geojson`: one polygon per public block, with baseline stats and 2026 values.
- `data/yearly.csv`: July–August NDVI per block per year, for the chart.
- `data/meta.json`: the "sparse vegetation" cutoff, the outline threshold, and a placeholder flag.

## Design decisions

- **Map color:** 2026 July–August NDVI as a **percent of the block's 2017–2025 average**.
- **Red outline:** blocks more than 2 standard deviations below their own mean (a standardized anomaly), so readers can tell "big drop" from "unusual drop."
- **Sparse vegetation:** blocks whose normal greenness is very low are gray, because percentages exaggerate change there.
- **Pueblo lands are excluded** from this public version. `build_web_data.py` drops them before writing any file.

## Updating the data

```
python3 scripts/build_web_data.py --blocks <rm_blocks.gpkg> --summary <block summary> --yearly <yearly file>
```

Check the `COLUMNS` mapping at the top of the script against the step-1 output files first.

## Viewing locally

```
python3 -m http.server 8000
# then open http://localhost:8000
```

## Publishing

GitHub Pages: Settings → Pages → Deploy from a branch → `main`, folder `/ (root)`.
