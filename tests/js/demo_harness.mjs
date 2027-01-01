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
  const doc = {getElementById: el, documentElement: {}, title: ''};
  const window = {matchMedia: () => ({matches: false})};
  const console = {error() {}};
  new Function('document', 'L', 'fetch', 'window', 'console', script)(doc, leaflet ? L : undefined, fetch, window, console);
  el('key').value = ' k123 ';
  const submit = async next => { st.next = next; await listeners['f:submit']({preventDefault() {}}); };
  const shapes = kind => drawn.filter(d => d.kind === kind);
  const speak = lang => { el('language').value = lang; listeners['language:change'](); };
  return {els, st, submit, shapes, listeners, doc, speak};
}
const res = (status, body, raw) => () => ({ok: status < 300, status, json: async () => { if (raw) throw new SyntaxError('bad'); return body; }});
const wp = (lat, lng, q) => ({lat, lng, name: 'r', road_quality_score: q});
const ok = {
  route: {distance_km: 450.9, waypoints: [wp(-6.8, 39.28, .9), wp(-6.7, 38.9, .9), wp(-6.6, 38.3, .6), wp(-6.5, 37.7, .3), wp(-6.2, 35.74, .9)]},
  origin: {query: 'dar', name: 'Dar <u>', lat: -6.8, lng: 39.28, notice: null},
  destination: {query: 'x', name: 'Dodoma, Tanzania', lat: -6.2, lng: 35.74, notice: 'Close & near'},
  estimates: {transit_hours_min: 5.1, transit_hours_max: 7.3, border_wait_hours: 1, border_waits_unknown: 0,
    total_hours_min: 6.1, total_hours_max: 8.3, fuel_litres: 171.2, fuel_cost_tzs: 547840},
  checkpoints: [{name: 'Vigwaza <b>', lat: -6.6, lng: 38.49, avg_wait_hours: 1, crossed: true}],
  risks: [{segment: 'Mikumi <i>', type: 'poor_road', severity: 'moderate'}],
  season: {name: 'Dry Season (Kiangazi)', risk_level: 'low', warning: null}, alternatives: [], notices: [], meta: {data_freshness: 'x'},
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
  assert.equal(p.els.msg.textContent, 'origin: String should have at least 2 characters. origin and destination must be different places.');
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

check('place names read by the API are shown, with any notice, escaped', async () => {
  const p = boot(); await p.submit(res(200, ok));
  assert.match(p.els.places.innerHTML, /From: <b>Dar &lt;u&gt;<\/b>/);
  assert.match(p.els.places.innerHTML, /Dodoma, Tanzania<\/b> <span class="n">Close &amp; near/);
});
check('driving, border waits and total are separate figures', async () => {
  const p = boot(); await p.submit(res(200, ok));
  for (const f of ['<b>5.1–7.3 h</b><span>Driving time', '<b>1 h</b><span>Border waits', '<b>6.1–8.3 h</b><span>Total time']) assert.ok(p.els.figs.innerHTML.includes(f), f);
});
check('a border with no wait data is said, not counted as zero', async () => {
  const p = boot();
  const post = {name: 'Tarakea', lat: -3, lng: 37.5, avg_wait_hours: null, crossed: true};
  await p.submit(res(200, {...ok, checkpoints: [post], estimates: {...ok.estimates, border_wait_hours: 0, border_waits_unknown: 1}}));
  assert.match(p.els.cps.innerHTML, /Tarakea, wait not known/);
  assert.match(p.els.figs.innerHTML, /<b>wait not known<\/b><span>Border waits/);
  assert.match(p.els.figs.innerHTML, /6\.1–8\.3 h plus unknown<\/b><span>Total time/);
});
check('a post at the end of the trip is marked as not crossed', async () => {
  const p = boot();
  await p.submit(res(200, {...ok, checkpoints: [{name: 'Tunduma', lat: -9.3, lng: 32.7, avg_wait_hours: 14, crossed: false}]}));
  assert.match(p.els.cps.innerHTML, /Tunduma, about 14 h wait \(at the border, not crossed on this trip\)/);
});
check('a trip under an hour is shown in minutes', async () => {
  const p = boot();
  await p.submit(res(200, {...ok, estimates: {...ok.estimates, transit_hours_min: 0.03, transit_hours_max: 0.04}}));
  assert.match(p.els.figs.innerHTML, /<b>2 min<\/b><span>Driving time/);
});
check('rain is shown as a warning', async () => {
  const p = boot();
  await p.submit(res(200, {...ok, season: {name: 'Masika', risk_level: 'high', warning: 'Allow extra.'}}));
  assert.equal(p.els.msg.className, 'warn'); assert.equal(p.els.msg.textContent, 'Masika: high seasonal risk. Allow extra.');
});
check('other routes are asked for, drawn and listed; none is said', async () => {
  const p = boot(); await p.submit(res(200, ok));
  assert.equal(JSON.parse(p.st.req.init.body).alternatives, 2); assert.match(p.els.alts.innerHTML, /None found/);
  const other = {...ok.route, distance_km: 500.5, checkpoints: [{name: 'Busia <s>'}], estimates: {...ok.estimates, total_hours_min: 9, total_hours_max: 12}};
  await p.submit(res(200, {...ok, alternatives: [other]}));
  assert.match(p.els.alts.innerHTML, /500\.5 km, 9–12 h: Busia &lt;s&gt;/);
  assert.equal(p.shapes('line').filter(l => l.color === '#7a8594').length, 1);
});
check('Kiswahili: every label and message changes, and nothing is missing', async () => {
  const p = boot(); await p.submit(res(200, ok));
  const ids = [...html.matchAll(/id="(t_\w+)"/g)].map(m => m[1]);
  p.speak('en'); const en = Object.fromEntries(ids.map(i => [i, p.els[i].textContent]));
  await p.submit(res(200, ok)); const figs = p.els.figs.innerHTML;
  p.speak('sw');
  assert.equal(p.doc.documentElement.lang, 'sw'); assert.equal(p.els.out.style.display, 'none');
  for (const i of ids) assert.ok(p.els[i].textContent && p.els[i].textContent !== en[i], i);
  assert.equal(p.els.go.textContent, 'Tafuta njia');
  await p.submit(res(200, {...ok, checkpoints: [{...ok.checkpoints[0], avg_wait_hours: null, crossed: false}]}));
  assert.equal(JSON.parse(p.st.req.init.body).language, 'sw');
  assert.notEqual(p.els.figs.innerHTML, figs);
  const shown = ['figs', 'places', 'cps', 'risks', 'alts'].map(i => p.els[i].innerHTML).join() + p.els.msg.textContent;
  assert.doesNotMatch(shown, /undefined|wait|Distance|poor road|moderate|None/);
  const errors = [[401, {detail: 'Invalid or inactive API key'}], [429, {detail: 'Daily limit'}], [500, null], [422, {detail: [{loc: ['body', 'origin'], type: 'string_too_short', msg: 'Andika jina.'}]}]];
  for (const [status, body] of errors) { await p.submit(res(status, body)); assert.doesNotMatch(p.els.msg.textContent, /undefined|Invalid|limit|failed|Type/); }
  await p.submit(() => { throw new TypeError('Failed to fetch'); }); assert.match(p.els.msg.textContent, /Imeshindikana/);
});

let failed = 0;
for (const [name, fn] of checks) {
  try { await fn(); console.log(`ok   ${name}`); }
  catch (e) { failed++; console.log(`FAIL ${name}\n     ${e.message.split('\n')[0]}`); }
}
process.exit(failed ? 1 : 0);
