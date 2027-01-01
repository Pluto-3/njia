// Runs demo/index.html's inline script against stand-ins for the DOM, Leaflet
// and fetch, and asserts what it draws and shows for each kind of API answer.
// Usage: node tests/js/demo_harness.mjs demo/index.html   (exits 1 on failure)
import assert from 'node:assert/strict';
import fs from 'node:fs';

const html = fs.readFileSync(process.argv[2], 'utf8');
const script = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1]).join('\n');

function boot({leaflet = true} = {}) {
  const els = {}, listeners = {}, drawn = [], st = {bounds: null, req: null, next: null};
  const el = id => els[id] ??= {id, value: '', textContent: '', innerHTML: '', className: '', style: {}, disabled: false,
    setAttribute(k, v) { this[k] = v; }, scrollIntoView() { st.scrolled = true; },
    addEventListener: (t, f) => { listeners[id + ':' + t] = f; }};
  const chain = o => Object.assign(o, {addTo() { drawn.push(o); return o; }, bindTooltip(t) { o.tip = t; return o; }});
  const L = {
    map: () => ({setView() { return this; }, fitBounds(b) { st.bounds = b; }}),
    tileLayer: () => chain({kind: 'tiles'}),
    layerGroup: () => chain({kind: 'group', clearLayers() { drawn.splice(0, drawn.length, ...drawn.filter(d => d.kind === 'tiles' || d.kind === 'group')); }}),
    polyline: (pts, o) => chain({kind: 'line', pts, color: o.color}),
    circleMarker: (p, o) => chain({kind: 'dot', p, fill: o.fillColor}),
  };
  const fetch = async (url, init) => { st.req = {url, init}; return st.next(); };
  const window = {matchMedia: () => ({matches: false})};
  const console = {error() {}};
  new Function('document', 'L', 'fetch', 'window', 'console', script)({getElementById: el}, leaflet ? L : undefined, fetch, window, console);
  el('key').value = ' k123 ';
  const submit = async next => { st.next = next; await listeners['f:submit']({preventDefault() {}}); };
  const shapes = kind => drawn.filter(d => d.kind === kind);
  return {els, st, submit, shapes, listeners};
}
const res = (status, body, raw) => () => ({ok: status < 300, status, json: async () => { if (raw) throw new SyntaxError('bad'); return body; }});
const wp = (lat, lng, q) => ({lat, lng, name: 'r', road_quality_score: q});
const ok = {
  route: {distance_km: 450.9, waypoints: [wp(-6.8, 39.28, .9), wp(-6.7, 38.9, .9), wp(-6.6, 38.3, .6), wp(-6.5, 37.7, .3), wp(-6.2, 35.74, .9)]},
  estimates: {transit_hours_min: 5.1, transit_hours_max: 7.3, fuel_litres: 171.2, fuel_cost_tzs: 547840},
  checkpoints: [{name: 'Vigwaza <b>', lat: -6.6, lng: 38.49, avg_wait_hours: 1}],
  risks: [{segment: 'Mikumi <i>', type: 'poor_road', severity: 'moderate'}],
  season: {name: 'Dry Season (Kiangazi)', risk_level: 'low'}, alternatives: [], meta: {data_freshness: 'x'},
};
const KIGALI = 'Destination is too far from the road network: 36 km to the nearest road (limit 25 km). Njia currently covers Tanzania, Kenya and Uganda.';
const checks = [];
const check = (name, fn) => checks.push([name, fn]);

check('200: request goes to /v1/route with a trimmed Bearer key', async () => {
  const p = boot(); await p.submit(res(200, ok));
  assert.equal(p.st.req.url, '/v1/route'); assert.equal(p.st.req.init.method, 'POST');
  assert.equal(p.st.req.init.headers.Authorization, 'Bearer k123');
});
check('200: one polyline per quality run, joined without gaps', async () => {
  const p = boot(); await p.submit(res(200, ok));
  const lines = p.shapes('line');
  assert.deepEqual(lines.map(l => [l.color, l.pts.length]), [['#00a05a', 3], ['#ffb400', 2], ['#e6261f', 2]]);
  lines.forEach((l, i) => i && assert.deepEqual(l.pts[0], lines[i - 1].pts.at(-1)));
  assert.equal(p.st.bounds.length, 5);
});
check('200: start, end and checkpoint dots; values escaped', async () => {
  const p = boot(); await p.submit(res(200, ok));
  assert.deepEqual(p.shapes('dot').map(d => d.fill), ['#0a5cff', '#111418', '#ffb400']);
  assert.match(p.els.cps.innerHTML, /Vigwaza &lt;b&gt;/);
  assert.match(p.els.risks.innerHTML, /Mikumi &lt;i&gt;: poor road, moderate/);
  assert.match(p.shapes('dot')[2].tip, /&lt;b&gt;/);
  assert.match(p.els.figs.innerHTML, /450\.9 km/);
});
check('422 Kigali: API message shown, map cleared', async () => {
  const p = boot(); await p.submit(res(200, ok)); await p.submit(res(422, {detail: KIGALI}));
  assert.equal(p.els.msg.className, 'err'); assert.equal(p.els.msg.textContent, KIGALI);
  assert.equal(p.shapes('line').length + p.shapes('dot').length, 0);
});
check('422 validation list: field names kept', async () => {
  const p = boot();
  await p.submit(res(422, {detail: [{loc: ['body', 'origin'], msg: 'String should have at least 2 characters'}, {loc: ['body'], msg: 'origin and destination must be different places'}]}));
  assert.equal(p.els.msg.textContent, 'origin: String should have at least 2 characters. origin and destination must be different places');
});
check('401, 429, 503 and a non-JSON 500', async () => {
  const p = boot();
  await p.submit(res(401, {detail: 'Invalid or inactive API key'})); assert.equal(p.els.msg.textContent, 'Invalid or inactive API key');
  await p.submit(res(429, null, true)); assert.equal(p.els.msg.textContent, 'This key has used its requests for today.');
  await p.submit(res(503, {detail: 'Geocoding service is unavailable. Please retry shortly.'})); assert.match(p.els.msg.textContent, /unavailable/);
  await p.submit(res(500, null, true)); assert.equal(p.els.msg.textContent, 'Request failed (500).');
});
check('network down: says so, clears the map, re-enables the button', async () => {
  const p = boot(); await p.submit(res(200, ok));
  await p.submit(() => { throw new TypeError('Failed to fetch'); });
  assert.equal(p.els.msg.textContent, 'Could not reach the Njia API. Is it running?');
  assert.equal(p.shapes('line').length, 0); assert.equal(p.els.go.disabled, false);
});
check('unreadable 200 is not reported as the server being down', async () => {
  const p = boot();
  await p.submit(res(200, null, true)); assert.match(p.els.msg.textContent, /could not read/);
  await p.submit(res(200, {...ok, route: {distance_km: 0, waypoints: []}})); assert.match(p.els.msg.textContent, /could not read/);
});
check('no Leaflet: form still works and shows the figures', async () => {
  const p = boot({leaflet: false});
  assert.match(p.els.msg.textContent, /map library did not load/);
  assert.ok(p.listeners['f:submit']);
  await p.submit(res(200, ok)); assert.match(p.els.figs.innerHTML, /450\.9 km/);
});

let failed = 0;
for (const [name, fn] of checks) {
  try { await fn(); console.log(`ok   ${name}`); }
  catch (e) { failed++; console.log(`FAIL ${name}\n     ${e.message.split('\n')[0]}`); }
}
process.exit(failed ? 1 : 0);
