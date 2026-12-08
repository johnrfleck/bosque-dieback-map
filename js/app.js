import { Map, NavigationControl, ScaleControl, Popup } from '../vendor/maplibre-gl/maplibre-gl.mjs';

// ---- Color scale: 2026 greenness as % of the block's 2017-2025 average ----
const BINS = [
  { max: 60, color: '#8c510a', label: 'Below 60%' },
  { max: 75, color: '#d8b365', label: '60–75%' },
  { max: 90, color: '#f6e8c3', label: '75–90%' },
  { max: 110, color: '#c7eae5', label: '90–110% (about normal)' },
  { max: Infinity, color: '#5ab4ac', label: 'Above 110%' },
];
const SPARSE_COLOR = '#bdbdbd';
const NODATA_COLOR = '#ffffff';

const BASEMAPS = {
  imagery: 'https://basemap.nationalmap.gov/arcgis/rest/services/USGSImageryOnly/MapServer/tile/{z}/{y}/{x}',
  topo: 'https://basemap.nationalmap.gov/arcgis/rest/services/USGSTopo/MapServer/tile/{z}/{y}/{x}',
};

const [blocks, yearlyText, meta] = await Promise.all([
  fetch('data/blocks.geojson').then(r => r.json()),
  fetch('data/yearly.csv').then(r => r.text()),
  fetch('data/meta.json').then(r => r.json()),
]);

document.getElementById('placeholder-banner').hidden = !meta.placeholder;

// Derive display fields once, in the browser, from the published numbers.
for (const f of blocks.features) {
  const p = f.properties;
  p.nodata = p.nodata === true || p.pct_of_normal == null;
  p.sparse = !p.nodata && p.baseline_mean < meta.sparse_threshold;
  p.flag = !p.nodata && !p.sparse && p.z_2026 <= meta.z_flag;
  p.color = p.nodata ? NODATA_COLOR : p.sparse ? SPARSE_COLOR : BINS.find(b => p.pct_of_normal < b.max).color;
  p.label = (p.name || `RM ${p.rm_end}–${p.rm_start}, ${p.bank} bank`) + (p.refuge ? ` (${p.refuge})` : '');
  p.status = p.nodata ? 'Not enough clear satellite views' : p.sparse ? 'Sparse vegetation' : `${p.pct_of_normal}% of normal`;
}
const byId = Object.fromEntries(blocks.features.map(f => [f.properties.block_id, f]));

const yearly = {};
for (const line of yearlyText.trim().split('\n').slice(1)) {
  const [id, year, ndvi, lowN] = line.split(',');
  if (ndvi !== '') (yearly[id] ||= []).push({ year: +year, ndvi: +ndvi, lowN: lowN === '1' });
}

// ---- Legend ----
document.getElementById('legend').innerHTML = BINS.map(b =>
  `<div class="legend-row"><span class="swatch" style="background:${b.color}"></span>${b.label}</div>`).join('');

// ---- Map ----
// All outer-ring vertices of a Polygon or MultiPolygon.
const ringPts = g => g.type === 'Polygon' ? g.coordinates[0] : g.coordinates.flatMap(poly => poly[0]);
const bounds = blocks.features.reduce((bb, f) => {
  for (const [x, y] of ringPts(f.geometry)) {
    bb[0] = Math.min(bb[0], x); bb[1] = Math.min(bb[1], y);
    bb[2] = Math.max(bb[2], x); bb[3] = Math.max(bb[3], y);
  }
  return bb;
}, [180, 90, -180, -90]);

const map = new Map({
  container: 'map',
  bounds,
  fitBoundsOptions: { padding: 30 },
  style: {
    version: 8,
    sources: {
      basemap: {
        type: 'raster', tiles: [BASEMAPS.imagery], tileSize: 256, maxzoom: 16,
        attribution: 'Basemap: <a href="https://www.usgs.gov/programs/national-geospatial-program/national-map">USGS The National Map</a>',
      },
      blocks: { type: 'geojson', data: blocks, promoteId: 'block_id' },
    },
    layers: [
      { id: 'basemap', type: 'raster', source: 'basemap' },
      {
        id: 'blocks-fill', type: 'fill', source: 'blocks',
        paint: { 'fill-color': ['get', 'color'], 'fill-opacity': 0.8 },
      },
      {
        id: 'blocks-line', type: 'line', source: 'blocks',
        paint: { 'line-color': '#444', 'line-width': 0.4 },
      },
      {
        id: 'blocks-flag', type: 'line', source: 'blocks', filter: ['==', ['get', 'flag'], true],
        paint: { 'line-color': '#b00020', 'line-width': 2 },
      },
      {
        id: 'blocks-selected', type: 'line', source: 'blocks',
        paint: {
          'line-color': '#000',
          'line-width': ['case', ['boolean', ['feature-state', 'selected'], false], 3, 0],
        },
      },
    ],
  },
});
map.addControl(new NavigationControl({ showCompass: false }));
map.addControl(new ScaleControl({ unit: 'imperial' }));

document.getElementById('basemap').addEventListener('change', e => {
  map.getSource('basemap').setTiles([BASEMAPS[e.target.value]]);
});

const hover = new Popup({ closeButton: false, closeOnClick: false });
map.on('mousemove', 'blocks-fill', e => {
  map.getCanvas().style.cursor = 'pointer';
  const p = e.features[0].properties;
  hover.setLngLat(e.lngLat)
    .setHTML(`<strong>${p.label}</strong><br>${p.status}`)
    .addTo(map);
});
map.on('mouseleave', 'blocks-fill', () => { map.getCanvas().style.cursor = ''; hover.remove(); });
map.on('click', 'blocks-fill', e => select(e.features[0].properties.block_id, false));

// ---- Selection and detail panel ----
let selected = null;
function select(id, fly = true) {
  const f = byId[id];
  if (!f) return;
  if (selected) map.setFeatureState({ source: 'blocks', id: selected }, { selected: false });
  selected = id;
  map.setFeatureState({ source: 'blocks', id }, { selected: true });
  if (fly) {
    const c = ringPts(f.geometry);
    const lon = c.reduce((s, p) => s + p[0], 0) / c.length;
    const lat = c.reduce((s, p) => s + p[1], 0) / c.length;
    map.flyTo({ center: [lon, lat], zoom: 13 });
  }
  const p = f.properties;
  document.getElementById('detail').hidden = false;
  document.getElementById('detail-title').textContent = `${p.label} (${p.reach} reach)`;
  document.getElementById('detail-summary').textContent = p.nodata
    ? 'Not enough clear (cloud-free) July–August satellite views to compare 2026 with this block\'s normal.'
    : p.sparse
    ? `Sparse vegetation: average summer NDVI ${p.baseline_mean.toFixed(2)}, too low for a meaningful percentage.`
    : `Summer 2026 greenness was ${p.pct_of_normal}% of this block's 2017–2025 average` +
      (p.flag ? ', well outside its normal range.' : '.');
  if (p.baseline_mean != null) drawChart(yearly[id] || [], p);
  else document.getElementById('chart').innerHTML = '';
  history.replaceState(null, '', `#${id}`);
  document.getElementById('detail').scrollIntoView({ behavior: 'smooth', block: 'nearest' });
}

function drawChart(rows, p) {
  const W = 340, H = 180, m = { l: 36, r: 10, t: 10, b: 24 };
  const years = rows.map(r => r.year);
  const vals = rows.map(r => r.ndvi).concat([p.baseline_min, p.baseline_max]);
  const y0 = Math.max(0, Math.min(...vals) - 0.05), y1 = Math.max(...vals) + 0.05;
  const x0 = Math.min(...years) - 0.5, x1 = Math.max(...years) + 0.5;
  const sx = x => m.l + (x - x0) / (x1 - x0) * (W - m.l - m.r);
  const sy = y => H - m.b - (y - y0) / (y1 - y0) * (H - m.t - m.b);
  const band = (lo, hi, fill) =>
    `<rect x="${sx(x0)}" width="${sx(x1) - sx(x0)}" y="${sy(hi)}" height="${sy(lo) - sy(hi)}" fill="${fill}"/>`;
  const ticks = [y0, (y0 + y1) / 2, y1].map(v =>
    `<text x="${m.l - 4}" y="${sy(v) + 4}" text-anchor="end">${v.toFixed(2)}</text>`).join('');
  const xt = years.filter(y => y % 2 === 0 || y === 2026).map(y =>
    `<text x="${sx(y)}" y="${H - 6}" text-anchor="middle">${y}</text>`).join('');
  const dots = rows.map(r =>
    `<circle cx="${sx(r.year)}" cy="${sy(r.ndvi)}" r="${r.year === 2026 ? 5 : 3.5}" fill="${r.lowN ? '#fff' : r.year === 2026 ? '#b00020' : '#333'}" stroke="${r.year === 2026 ? '#b00020' : '#333'}" stroke-width="1.5"><title>${r.year}: ${r.ndvi.toFixed(3)}${r.lowN ? ' (fewer than 3 clear views)' : ''}</title></circle>`).join('');
  const sd = p.baseline_sd;
  document.getElementById('chart').innerHTML = `
    <svg viewBox="0 0 ${W} ${H}" font-size="10" fill="#57606a" role="img" aria-label="Yearly summer NDVI for this block">
      ${band(p.baseline_min, p.baseline_max, '#e8eef3')}
      ${band(p.baseline_mean - sd, p.baseline_mean + sd, '#c9d6e1')}
      <line x1="${sx(x0)}" x2="${sx(x1)}" y1="${sy(p.baseline_mean)}" y2="${sy(p.baseline_mean)}" stroke="#7a8b99" stroke-dasharray="3 3"/>
      ${ticks}${xt}${dots}
      <text x="10" y="${m.t + 4}" transform="rotate(-90 10 ${m.t + 4})" text-anchor="end">NDVI</text>
    </svg>`;
}

// ---- Hardest-hit list ----
const worst = blocks.features.map(f => f.properties).filter(p => !p.sparse && !p.nodata)
  .sort((a, b) => a.pct_of_normal - b.pct_of_normal).slice(0, 15);
document.getElementById('worst').innerHTML = worst.map(p =>
  `<li data-id="${p.block_id}">${p.label}: ${p.pct_of_normal}%</li>`).join('');
document.getElementById('worst').addEventListener('click', e => {
  const id = e.target.closest('li')?.dataset.id;
  if (id) select(id);
});

// ---- Search: "150 E", "RM 150 east", "150.3 w" ----
document.getElementById('search').addEventListener('submit', e => {
  e.preventDefault();
  const msg = document.getElementById('search-msg');
  const m = document.getElementById('search-input').value.match(/([\d.]+)\s*([ew])/i);
  if (!m) { msg.textContent = 'Type a river mile and a bank, like "150 E".'; return; }
  const rm = +m[1], bank = m[2].toLowerCase() === 'e' ? 'east' : 'west';
  const hit = blocks.features.find(f => f.properties.bank === bank &&
    rm <= f.properties.rm_start && rm > f.properties.rm_end);
  if (hit) { msg.textContent = ''; select(hit.properties.block_id); }
  else msg.textContent = `No public block at RM ${rm} ${bank} bank.`;
});

// ---- Shareable links: index.html#RM150.3E opens that block ----
map.on('load', () => { if (location.hash) select(decodeURIComponent(location.hash.slice(1))); });
