// Huawei Solar Plus — cardul „Acoperiș”: clădirile în 3D, fețele acoperișului după orientarea și înclinarea
// lor, fiecare panou după optimizatorul lui (colorat după puterea de acum) și precizia detecției orientării.
// Date: huawei_solar_plus/layout (clădiri, fețe, optimizatoare); la o integrare mai veche doar huawei_solar_plus/roof.
// Folosit pe pagina Fotovoltaic și ca card Lovelace: type: custom:huawei-solar-plus-roof-card

// Limba: română dacă Home Assistant e în română, altfel engleză.
let EN = false;
const tr = (ro, en) => (EN ? en : ro);
const nf = (x, d) => (x == null || isNaN(x) ? "–" : Number(x).toLocaleString(EN ? "en-GB" : "ro-RO", { minimumFractionDigits: d, maximumFractionDigits: d }));
const esc = (x) => String(x ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const CARD = ["N", "NE", "E", "SE", "S", "SV", "V", "NV"];
const CARD_RO = { N: "nord", NE: "nord-est", E: "est", SE: "sud-est", S: "sud", SV: "sud-vest", V: "vest", NV: "nord-vest" };
const CARD_EN = { N: "north", NE: "north-east", E: "east", SE: "south-east", S: "south", SV: "south-west", V: "west", NV: "north-west" };
const dir = (az) => CARD[Math.round((((az % 360) + 360) % 360) / 45) % 8];
const dirName = (az) => (EN ? CARD_EN : CARD_RO)[dir(az)];
const RAD = Math.PI / 180;
// numele invertorului din Home Assistant (preluat din integrarea veche / dat de om), altfel seria
const invName = (o) => (o.inverter_name ? esc(o.inverter_name) : tr("Invertor", "Inverter") + " …" + esc(String(o.inverter).slice(-4)));
// Două fețe pe aceeași direcție cu înclinări clar diferite = de obicei două clădiri (casă + garaj).
// Întoarce propunerea: perechile, fața mai abruptă pe clădirea 1, cea mai plată pe clădirea 2, restul pe clădirea 1.
function splitProposal(F) {
  const big = (F || []).filter((f) => (f.panels || []).length >= 2 && f.tilt != null);
  const pairs = [];
  for (let i = 0; i < big.length; i++) for (let j = i + 1; j < big.length; j++) {
    const a = big[i], b = big[j];
    if (Math.abs(wrap180(a.azimuth - b.azimuth)) <= 30 && Math.abs(a.tilt - b.tilt) >= 8) pairs.push(a.tilt >= b.tilt ? [a, b] : [b, a]);
  }
  if (!pairs.length) return null;
  const B = new Set(pairs.map((p) => p[1].id));
  for (const p of pairs) B.delete(p[0].id);
  if (!B.size) return null;
  return { pairs, B };
}
const dupDir = (ms) => ms.some((f, i) => f.tilt == null && ms.some((g, j) => j !== i && g.tilt == null && Math.abs(wrap180(f.azimuth - g.azimuth)) <= 15));
const wrap180 = (x) => ((((x + 180) % 360) + 360) % 360) - 180;
// Orientarea învățată din istoricul optimizatoarelor pentru șirurile unei fețe (medie ponderată cu kWp).
function faceLearned(keys, learned) {
  let sx = 0, sy = 0, t = 0, w = 0, pr = 0, days = 0;
  for (const k of keys) {
    const s = learned[k];
    if (!s || s.azimuth == null) continue;
    const kw = s.kwp || 1;
    sx += Math.sin(s.azimuth * RAD) * kw; sy += Math.cos(s.azimuth * RAD) * kw; t += (s.tilt ?? 0) * kw; pr += (s.precision ?? 0) * kw; w += kw;
    days = Math.max(days, s.clear_days || 0);
  }
  if (!w) return null;
  return { azimuth: ((Math.atan2(sx, sy) / RAD) + 360) % 360, tilt: t / w, precision: Math.round(pr / w), clear_days: days };
}


// ---------- harta din satelit (Esri World Imagery, gratuit, fără cheie) ----------
const TILE = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/";
// ortofoto ANCPI (România, gratuit): serviciul cere un dreptunghi în metri Web Mercator
const ANCPI = "https://geoportal.ancpi.ro/server/rest/services/ortofoto_mozaic_vt_2024/MapServer/export";
const SOURCES = {
  ancpi: { name: "ANCPI (România)", max: 21, credit: "ANCPI — ortofotoplan", url: (z, x, y) => {
    const n = 2 ** z, R = 20037508.342789244, t = (2 * R) / n;
    const x0 = -R + x * t, y1 = R - y * t;
    return `${ANCPI}?bbox=${x0},${y1 - t},${x0 + t},${y1}&bboxSR=3857&imageSR=3857&size=256,256&format=jpg&f=image`;
  } },
  esri: { name: "Esri", max: 19, credit: "Esri, Maxar, Earthstar Geographics", url: (z, x, y) => TILE + z + "/" + y + "/" + x },
};
const TILES = new Map();
function tileImg(src, z, x, y, redraw) {
  const k = src + "/" + z + "/" + y + "/" + x;
  let im = TILES.get(k);
  if (!im) { im = new Image(); im.onload = redraw; im.src = SOURCES[src].url(z, x, y); TILES.set(k, im); }
  return im;
}
const worldPx = (lat, lon, z) => {
  const n = 256 * 2 ** z, s = Math.sin(lat * RAD);
  return [((lon + 180) / 360) * n, (0.5 - Math.log((1 + s) / (1 - s)) / (4 * Math.PI)) * n];
};
const worldLL = (x, y, z) => {
  const n = 256 * 2 ** z, lon = (x / n) * 360 - 180;
  const lat = Math.atan(Math.sinh(Math.PI * (1 - (2 * y) / n))) / RAD;
  return [lat, lon];
};
// metri locali (est, nord) față de primul punct
// cel mai mare zoom cu poză în locul ăsta (Esri dă o dală gri „Map data not yet available”, ~2,5 kB)
const MAXZ = new Map();
async function maxZoom(lat, lon, redraw) {
  const k = lat.toFixed(3) + "," + lon.toFixed(3);
  if (MAXZ.has(k)) return MAXZ.get(k);
  MAXZ.set(k, 18);
  for (let z = 19; z >= 17; z--) {
    const [x, y] = worldPx(lat, lon, z).map((v) => Math.floor(v / 256));
    try {
      const b = await (await fetch(TILE + z + "/" + y + "/" + x)).blob();
      if (b.size > 4000) { MAXZ.set(k, z); break; }
    } catch (e) { break; }
  }
  redraw();
  return MAXZ.get(k);
}
const toM = (a, b) => [(b[1] - a[1]) * 111320 * Math.cos(a[0] * RAD), (b[0] - a[0]) * 110540];
// 3 puncte: streașina (A, B) și un punct spre coamă (C) → colțurile feței și direcția în care coboară
function markGeom(pts) {
  const [A, B, C] = pts;
  const ab = toM(A, B), ac = toM(A, C), L = Math.hypot(ab[0], ab[1]) || 1;
  const u = [ab[0] / L, ab[1] / L];
  let nrm = [-u[1], u[0]];
  const h = ac[0] * nrm[0] + ac[1] * nrm[1]; // cât urcă spre coamă
  if (h < 0) nrm = [-nrm[0], -nrm[1]];
  const down = [-nrm[0], -nrm[1]]; // panta coboară dinspre coamă spre streașină
  const az = ((Math.atan2(down[0], down[1]) / RAD) + 360) % 360;
  return { az, up: [nrm[0] * Math.abs(h), nrm[1] * Math.abs(h)] };
}
function corners(pts) {
  const g = markGeom(pts), [A, B] = pts;
  const off = (p, m) => [p[0] + m[1] / 110540, p[1] + m[0] / (111320 * Math.cos(p[0] * RAD))];
  return [A, B, off(B, g.up), off(A, g.up)];
}

const CSS = `:host{display:block}ha-card{position:relative;padding:16px;display:flex;flex-direction:column;gap:14px;height:100%;box-sizing:border-box}
.hd{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap}
.t{font-size:16px;font-weight:500;display:flex;align-items:center;gap:8px}
.hr{display:flex;gap:8px;align-items:center}
.pill{font-size:12px;padding:3px 10px;border-radius:999px;display:flex;align-items:center;gap:6px;white-space:nowrap;background:var(--secondary-background-color);color:var(--secondary-text-color)}
.pill i{width:7px;height:7px;border-radius:50%;background:currentColor}
.btn{font:inherit;font-size:13px;border:0;border-radius:10px;padding:7px 12px;cursor:pointer;background:var(--secondary-background-color);color:var(--primary-text-color)}
.btn.p{background:#378ADD;color:#fff}.btn:disabled{opacity:.5;cursor:default}
.m{font-size:12px;color:var(--secondary-text-color)}
.big{font-size:30px;font-weight:500;line-height:1}.big small{font-size:14px;font-weight:400;color:var(--secondary-text-color);margin-left:4px}
.bar{height:6px;border-radius:3px;background:var(--divider-color);overflow:hidden}.bar span{display:block;height:100%;border-radius:3px;transition:width .6s}
.scene{width:100%;overflow:hidden;border-radius:12px;background:linear-gradient(180deg,rgba(120,170,230,.10),rgba(120,170,230,0) 60%)}
.scene svg{display:block;width:100%;height:auto;max-height:520px}
.scene{position:relative;cursor:grab;touch-action:pan-y;user-select:none}.scene:active{cursor:grabbing}.scene polygon.pn{cursor:pointer}
.tip{position:absolute;pointer-events:none;z-index:2;background:rgba(20,24,32,.92);color:#fff;font-size:12px;line-height:1.35;padding:6px 9px;border-radius:8px;white-space:nowrap;box-shadow:0 2px 8px rgba(0,0,0,.35)}.tip b{font-size:14px;font-weight:500}.tip[hidden]{display:none}
.det{font-size:13px;min-height:18px}.det a{color:#378ADD;cursor:pointer}
.info{display:grid;grid-template-columns:minmax(180px,260px) 1fr;gap:16px;align-items:start}@media(max-width:620px){.info{grid-template-columns:1fr}}
.g2{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:8px}
.tile{background:var(--secondary-background-color);border-radius:12px;padding:10px 12px;display:flex;flex-direction:column;gap:4px;min-width:0}
.tile b{font-size:17px;font-weight:500}.tile b small{font-size:12px;font-weight:400;color:var(--secondary-text-color);margin-left:2px}
.leg{display:flex;align-items:center;gap:8px;flex-wrap:wrap;font-size:12px;color:var(--secondary-text-color)}
.leg .gr{width:120px;height:8px;border-radius:4px;background:linear-gradient(90deg,#18202e,#2154a0,#40a0d6,#facc28)}
.leg .sq{width:12px;height:12px;border-radius:2px;display:inline-block;box-sizing:border-box}
.ed{border-top:1px solid var(--divider-color);padding-top:12px;display:flex;flex-direction:column;gap:12px}
.ed[hidden]{display:none}
.ed h4{margin:0;font-size:13px;font-weight:500;color:var(--secondary-text-color);text-transform:uppercase;letter-spacing:.04em}
.row{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.row .l{flex:1 1 200px;min-width:0;font-size:14px}
.ed input,.ed select{font:inherit;font-size:14px;padding:6px 8px;border-radius:8px;border:1px solid var(--divider-color);background:var(--card-background-color,var(--primary-background-color));color:var(--primary-text-color)}
.ed input[type=number]{width:72px}
.err{color:#DB4437;font-size:13px}
.ask{margin:10px 0;padding:10px 12px;border-radius:12px;background:rgba(239,159,39,.12);border:1px solid rgba(239,159,39,.45);font-size:14px;display:flex;flex-wrap:wrap;gap:8px;align-items:center}.ask[hidden]{display:none}.ask span{flex:1 1 260px}
.sat{position:relative;border-radius:12px;overflow:hidden;background:#1b2230;touch-action:none}.sat canvas{display:block;width:100%;height:380px;cursor:grab}.sat.mk canvas{cursor:crosshair}
.sat .zb{position:absolute;right:8px;top:8px;display:flex;flex-direction:column;gap:4px}.sat .zb button{width:32px;height:32px;border:0;border-radius:8px;background:rgba(0,0,0,.6);color:#fff;font-size:18px;cursor:pointer}
.sat .cr{position:absolute;left:6px;bottom:4px;font-size:10px;color:#fff;text-shadow:0 0 3px #000}
.sat .hint{position:absolute;left:8px;top:8px;right:48px;font-size:13px;color:#fff;background:rgba(0,0,0,.6);border-radius:8px;padding:6px 10px}`;

// ---------- 3D: proiecție oblică, casa rotită după orientarea reală a fețelor ----------
const EL = 30 * RAD; // cât de sus privim
function camera(az, el = EL) {
  const a = az * RAD;
  return { d: [Math.sin(a), Math.cos(a)], r: [-Math.cos(a), Math.sin(a)], el };
}
function proj(cam, p) {
  const depth = p[0] * cam.d[0] + p[1] * cam.d[1];
  return [p[0] * cam.r[0] + p[1] * cam.r[1], depth * Math.sin(cam.el) - p[2] * Math.cos(cam.el), depth];
}
function visible(cam, nrm) {
  return nrm[0] * cam.d[0] * Math.cos(cam.el) + nrm[1] * cam.d[1] * Math.cos(cam.el) + nrm[2] * Math.sin(cam.el) > 0.02;
}
const SUN = (() => { const v = [0.45, -0.35, 0.82], l = Math.hypot(...v); return v.map((x) => x / l); })();
function shade(rgb, nrm) {
  const k = 0.62 + 0.38 * Math.max(0, nrm[0] * SUN[0] + nrm[1] * SUN[1] + nrm[2] * SUN[2]);
  return `rgb(${rgb.map((c) => Math.round(c * k)).join(",")})`;
}
const lerp = (a, b, t) => a.map((x, i) => x + (b[i] - x) * t);
function mix(stops, t) {
  t = Math.max(0, Math.min(1, t));
  const k = t * (stops.length - 1), i = Math.min(stops.length - 2, Math.floor(k)), f = k - i;
  return `rgb(${lerp(stops[i], stops[i + 1], f).map(Math.round).join(",")})`;
}
const PV_STOPS = [[24, 32, 46], [33, 84, 160], [64, 160, 214], [250, 204, 40]];

// O clădire: fețele ei (planuri din prognoză) puse pe laturile unui acoperiș în două ape, în patru ape sau plat.
// Latura principală = fața cu cei mai mulți kWp; celelalte fețe merg pe latura cea mai apropiată ca orientare.
function buildGeometry(b, cx, cn) {
  const planes = b.planes;
  const main = planes.slice().sort((x, y) => (y.kwp || 0) - (x.kwp || 0))[0];
  const theta = main ? main.azimuth : 180;
  const tilt = main ? main.tilt : 30;
  const flat = planes.length > 0 && planes.every((p) => p.tilt < 8);
  const slots = { f: [], bk: [], rt: [], lt: [] };
  for (const p of planes) {
    const rel = wrap180(p.azimuth - theta);
    slots[Math.abs(rel) <= 45 ? "f" : Math.abs(rel) >= 135 ? "bk" : rel > 0 ? "rt" : "lt"].push(p);
  }
  const s = Math.max(0.85, Math.min(1.9, Math.sqrt(Math.max(b.panelCount, 8) / 22)));
  const D = 8 * s, W = 11.5 * s, H = 3;
  const t = Math.max(12, Math.min(42, tilt)) * RAD;
  const R = flat ? 0 : (D / 2) * Math.tan(t);
  const hip = !flat && (slots.rt.length > 0 || slots.lt.length > 0);
  const L = hip ? Math.max(0.4, W / 2 - D / 2) : W / 2;
  const fa = [Math.sin(theta * RAD), Math.cos(theta * RAD)], fb = [Math.cos(theta * RAD), -Math.sin(theta * RAD)];
  const w = (a, bb, z) => [cx + a * fa[0] + bb * fb[0], cn + a * fa[1] + bb * fb[1], z];
  const nl = (a, bb, z) => [a * fa[0] + bb * fb[0], a * fa[1] + bb * fb[1], z];
  const faces = [];
  const wall = (pts, nrm) => faces.push({ kind: "wall", pts: pts.map((q) => w(...q)), nrm: nl(...nrm) });
  const roof = (pts, nrm, slot) => faces.push({ kind: "roof", pts: pts.map((q) => w(...q)), nrm: nl(...nrm), slot, planes: slots[slot] });
  const hD = D / 2, hW = W / 2;
  wall([[hD, -hW, 0], [hD, hW, 0], [hD, hW, H], [hD, -hW, H]], [1, 0, 0]);
  wall([[-hD, hW, 0], [-hD, -hW, 0], [-hD, -hW, H], [-hD, hW, H]], [-1, 0, 0]);
  if (flat || hip) {
    wall([[hD, hW, 0], [-hD, hW, 0], [-hD, hW, H], [hD, hW, H]], [0, 1, 0]);
    wall([[-hD, -hW, 0], [hD, -hW, 0], [hD, -hW, H], [-hD, -hW, H]], [0, -1, 0]);
  } else {
    wall([[hD, hW, 0], [-hD, hW, 0], [-hD, hW, H], [0, hW, H + R], [hD, hW, H]], [0, 1, 0]);
    wall([[-hD, -hW, 0], [hD, -hW, 0], [hD, -hW, H], [0, -hW, H + R], [-hD, -hW, H]], [0, -1, 0]);
  }
  // acoperiș: primele două puncte = streașina, ultimele două = coama (vârful, la triunghi)
  const st = Math.sin(t), ct = Math.cos(t);
  if (flat) {
    faces.push({ kind: "roof", pts: [[hD, -hW, H], [hD, hW, H], [-hD, hW, H], [-hD, -hW, H]].map((q) => w(...q)), nrm: [0, 0, 1], slot: "f", planes: planes.slice(), flat: true });
  } else {
    roof([[hD, -hW, H], [hD, hW, H], [0, L, H + R], [0, -L, H + R]], [st, 0, ct], "f");
    roof([[-hD, hW, H], [-hD, -hW, H], [0, -L, H + R], [0, L, H + R]], [-st, 0, ct], "bk");
    if (hip) {
      roof([[hD, hW, H], [-hD, hW, H], [0, L, H + R], [0, L, H + R]], [0, st, ct], "rt");
      roof([[-hD, -hW, H], [hD, -hW, H], [0, -L, H + R], [0, -L, H + R]], [0, -st, ct], "lt");
    }
  }
  const foot = [[hD + 0.6, -hW - 0.6, 0], [hD + 0.6, hW + 0.6, 0], [-hD - 0.6, hW + 0.6, 0], [-hD - 0.6, -hW - 0.6, 0]].map((q) => w(...q));
  return { faces, foot, W, D, center: [cx, cn], top: H + R };
}

// Punct pe fața acoperișului: u de-a lungul streșinii, v în sus pe pantă (bilinear: merge și la trapez / triunghi).
function facePoint(f, u, v) {
  const [p0, p1, p2, p3] = f.pts;
  return lerp(lerp(p0, p1, u), lerp(p3, p2, u), v);
}
function gridFor(n, lenU, lenV) {
  let best = null;
  for (let r = 1; r <= n; r++) {
    const c = Math.ceil(n / r), cw = lenU / c, ch = lenV / r;
    const score = Math.abs(Math.log(ch / cw / (1.76 / 1.13)));
    if (!best || score < best.score) best = { r, c, score };
  }
  return best;
}

class HspRoofCard extends HTMLElement {
  setConfig(c) { this._cfg = c || {}; }
  getCardSize() { return 9; }
  setup() {}
  set hass(h) {
    const first = !this._h; this._h = h;
    const en = !String(h?.locale?.language || h?.language || "ro").toLowerCase().startsWith("ro");
    const ch = en !== EN; EN = en;
    if (first) { this.attachShadow({ mode: "open" }); this.shadowRoot.addEventListener("click", (e) => this._click(e)); this.build(); }
    else if (ch) this.build();
  }
  $(id) { return this.shadowRoot.getElementById(id); }
  build() {
    clearInterval(this._t);
    this.shadowRoot.innerHTML = `<style>${CSS}</style><ha-card>
<div class="hd"><span class="t"><ha-icon icon="mdi:home-roof"></ha-icon>${tr("Acoperiș — clădiri și panouri", "Roof — buildings and panels")}</span>
<span class="hr"><span class="pill" id="src"><i></i><span id="srct">…</span></span><button class="btn" id="edit" hidden>✎ ${tr("Clădiri", "Buildings")}</button></span></div>
<div class="scene" id="scene"></div><div class="tip" id="tip" hidden></div>
<div class="det" id="det"></div>
<div class="ask" id="split" hidden></div>
<div class="leg" id="leg"></div>
<div class="info"><div><div class="m">${tr("Precizia detecției orientării", "Orientation detection precision")}</div><div class="big" id="pr">–</div><div class="bar" style="margin-top:8px"><span id="prb"></span></div><div class="m" id="prm" style="margin-top:6px"></div></div>
<div style="display:flex;flex-direction:column;gap:8px"><div id="pl" class="g2"></div><div class="m" id="note"></div></div></div>
<div class="ed" id="ed" hidden></div></ha-card>`;
    const sc = this.$("scene"), tip = this.$("tip");
    sc.addEventListener("pointermove", (e) => {
      const pn = e.target.closest?.("polygon.pn");
      if (!pn) { tip.hidden = true; return; }
      const o = this._panels?.[+pn.dataset.i]; if (!o) { tip.hidden = true; return; }
      tip.innerHTML = this.todayText(o); tip.hidden = false;
      const card = sc.parentElement.getBoundingClientRect(), r = sc.getBoundingClientRect();
      let x = e.clientX - card.left + 14, y = e.clientY - card.top + 14;
      const tw = tip.offsetWidth; if (x + tw > card.width - 8) x = e.clientX - card.left - tw - 14;
      tip.style.left = x + "px"; tip.style.top = y + "px"; void r;
    });
    sc.addEventListener("pointerleave", () => { tip.hidden = true; });
    // rotirea casei: tragi stânga / dreapta (în jur) și sus / jos (cât de sus privești); dublu clic = înapoi
    let rot = null;
    sc.addEventListener("pointerdown", (e) => { rot = { x: e.clientX, y: e.clientY, yaw: this._yaw || 0, el: this._el ?? EL }; sc.setPointerCapture(e.pointerId); });
    sc.addEventListener("pointermove", (e) => {
      if (!rot || !this._m) return;
      const dx = e.clientX - rot.x, dy = e.clientY - rot.y;
      if (Math.abs(dx) + Math.abs(dy) < 3) return;
      tip.hidden = true;
      this._yaw = (rot.yaw - dx * 0.5) % 360;
      this._el = Math.max(8 * RAD, Math.min(80 * RAD, rot.el + dy * 0.005));
      sc.innerHTML = this.scene(this._m);
    });
    const stop = () => { rot = null; };
    sc.addEventListener("pointerup", stop); sc.addEventListener("pointercancel", stop);
    sc.addEventListener("dblclick", () => { this._yaw = 0; this._el = EL; if (this._m) sc.innerHTML = this.scene(this._m); });
    this._load();
    this._t = setInterval(() => { if (!this._ed) this._load(); }, 60 * 1000);
  }
  disconnectedCallback() { clearInterval(this._t); this._t = null; }
  connectedCallback() { if (this._h && !this._t) { this._load(); this._t = setInterval(() => { if (!this._ed) this._load(); }, 60 * 1000); } }
  async _load() {
    let d = null;
    try { d = await this._h.callWS({ type: "huawei_solar_plus/layout" }); }
    catch (e) {
      // integrare mai veche: doar fețele, o singură clădire, fără optimizatoare
      try {
        const roof = await this._h.callWS({ type: "huawei_solar_plus/roof" });
        if (roof) {
          (roof.planes || []).forEach((p, i) => { p.id = p.id || "p" + i; });
          d = { roof, layout: { buildings: [{ id: "b1", name: tr("Casa", "House"), planes: (roof.planes || []).map((p) => p.id) }], strings: {}, extra: {} }, optimizers: [], without_optimizer: 0, panel_wp: 450, admin: false, old: true };
        }
      } catch (e2) { d = null; }
    }
    this._d = d;
    this.draw();
  }

  // ---------- modelul: clădiri → fețe → panouri ----------
  model(d, lay) {
    const planes = (d.roof?.planes || []).map((p, i) => ({ ...p, id: p.id || "p" + i }));
    const byId = Object.fromEntries(planes.map((p) => [p.id, p]));
    const strings = {};
    for (const o of d.optimizers || []) (strings[o.key] = strings[o.key] || []).push(o);
    const wp = d.panel_wp || 450;
    const panelsOf = (p) => {
      const list = [];
      const pan = lay.panels || {};
      for (const o of d.optimizers || []) {
        const own = byId[pan[o.sn]] ? pan[o.sn] : (lay.strings || {})[o.key];
        if (own === p.id) list.push({ ...o, kind: "opt" });
      }
      list.sort((a, b) => (a.string - b.string) || ((a.position ?? 999) - (b.position ?? 999)));
      const extra = +(lay.extra || {})[p.id] || 0;
      for (let i = 0; i < extra; i++) list.push({ kind: "extra", rated: wp });
      // fără șir alocat (sau fără optimizatoare): panouri estimate din kWp-ul feței
      if (!list.length) {
        const n = Math.max(1, Math.min(80, Math.round(((p.kwp || 0) * 1000) / wp)));
        for (let i = 0; i < n; i++) list.push({ kind: "plain" });
      }
      return list;
    };
    const learned = d.string_orient?.strings || {};
    const keysOf = (p) => Object.entries(lay.strings || {}).filter(([, pid]) => pid === p.id).map(([k]) => k);
    const buildings = (lay.buildings || []).map((b) => {
      const ps = (b.planes || []).map((id) => byId[id]).filter(Boolean).map((p) => ({ ...p, name: p.detected ? tr(`Fața ${p.id.slice(3)} (detectată)`, `Face ${p.id.slice(3)} (detected)`) : p.name, panels: panelsOf(p), learned: p.detected ? { azimuth: p.azimuth, tilt: p.tilt, precision: p.precision } : faceLearned(keysOf(p), learned) }));
      return { ...b, planes: ps, panelCount: ps.reduce((s, p) => s + p.panels.length, 0) };
    });
    // medianele pe șir, pentru panourile care produc mult sub vecini
    const med = {};
    for (const [k, list] of Object.entries(strings)) {
      const v = list.map((o) => o.power).filter((x) => x != null).sort((a, b) => a - b);
      med[k] = v.length ? v[Math.floor(v.length / 2)] : null;
    }
    const placed = (o) => byId[(lay.panels || {})[o.sn]] || byId[(lay.strings || {})[o.key]];
    const unassigned = Object.keys(strings).filter((k) => !strings[k].some(placed));
    return { planes, buildings, strings, med, unassigned, learned };
  }

  draw() {
    const d = this._d;
    if (!d || !d.roof) {
      this.$("scene").innerHTML = ""; this.$("srct").textContent = tr("fără date", "no data");
      this.$("note").textContent = tr("Nu există încă o prognoză cu panouri (prognoza inclusă sau Dynamic Battery).", "There is no forecast with panels yet (built-in forecast or Dynamic Battery).");
      return;
    }
    const lay = this._ed || d.layout;
    const M = (this._m = this.model(d, lay));
    this.$("edit").hidden = !d.admin;
    this.askSplit(d, lay);
    this.$("srct").textContent = d.roof.source === "builtin" ? tr("prognoza inclusă", "built-in forecast") : "Dynamic Battery";
    this.$("scene").innerHTML = this.scene(M);
    this.legend(M, d);
    this.precision(d.roof, M);
    this.tiles(M, d);
    if (this._ed) this.editor(d);
  }

  // unde e clădirea: punctul pus pe hartă, altfel mijlocul fețelor ei marcate pe hartă
  buildingPos(b, editing) {
    if (b.pos?.length === 2) return b.pos;
    const marked = (editing ? this._ed?.marked : this._d?.marked) || [];
    const ids = new Set((b.planes || []).map((p) => (typeof p === "string" ? p : p.id)));
    const pts = marked.filter((f) => ids.has(f.id)).flatMap((f) => f.pts || []);
    return pts.length ? [pts.reduce((a, q) => a + q[0], 0) / pts.length, pts.reduce((a, q) => a + q[1], 0) / pts.length] : null;
  }

  openEditor() {
    this._dbFaces = null;
    this._h.callWS({ type: "solar_forecast_free/roof_faces" }).then((r) => {
      const F = (r?.faces || []).filter((f) => f.azimuth != null && (f.pts || []).length >= 3);
      if (F.length && this._ed) { this._dbFaces = F; this.draw(); }
    }).catch(() => {});
    const l = this._d.layout;
    this._ed = { buildings: l.buildings.map((b) => ({ ...b, planes: [...b.planes] })), strings: { ...l.strings }, panels: { ...(l.panels || {}) }, hidden: [...(l.hidden || [])], extra: { ...l.extra }, marked: (this._d.marked || []).map((f) => ({ ...f, pts: (f.pts || []).map((p) => [...p]) })) };
    // fețele găsite din istoric: se pot corecta pe loc (clădirea, numărul de panouri, direcția)
    if (!this._ed.marked.length) {
      const F = this._d.string_orient?.faces || [];
      this._ed.marked = (this._d.roof?.planes || []).filter((p) => p.detected).map((p, i) => ({ id: p.id, name: tr("Fața", "Face") + " " + (i + 1), azimuth: p.azimuth, tilt: null, count: (F.find((f) => f.id === p.id)?.panels || []).length, pts: [], fromDetect: true }));
    }
  }

  askSplit(d, lay) {
    const el = this.$("split");
    const P = d.admin && !this._ed && !(d.marked || []).length && (lay.buildings || []).length === 1 && !localStorage.getItem("hsp_split_no") ? splitProposal(d.string_orient?.faces) : null;
    if (!P) { el.hidden = true; return; }
    const pr = P.pairs[0], dn = dirName(pr[0].azimuth);
    el.innerHTML = `<span>🏠🏠 ${tr(`Am găsit două fețe spre ${dn} cu înclinări diferite (${Math.round(pr[0].tilt)}° și ${Math.round(pr[1].tilt)}°). Panourile sunt pe două clădiri (de exemplu casă și garaj)?`, `I found two ${dn}-facing faces with different tilts (${Math.round(pr[0].tilt)}° and ${Math.round(pr[1].tilt)}°). Are the panels on two buildings (e.g. house and garage)?`)}</span><button class="btn" id="bsplit">${tr("Da, fă a doua clădire", "Yes, add the second building")}</button><button class="btn" id="bsplitno">${tr("Nu, e una singură", "No, just one")}</button>`;
    el.hidden = false;
  }

  openSplit() {
    const P = splitProposal(this._d.string_orient?.faces);
    this.openEditor();
    const ed = this._ed;
    if (P) {
      // fețele cu un singur panou se adaugă la cea mai apropiată față (după direcție)
      const big = ed.marked.filter((f) => f.count >= 2), small = ed.marked.filter((f) => f.count < 2);
      for (const f of small) {
        const near = big.reduce((a, g) => (!a || Math.abs(wrap180(g.azimuth - f.azimuth)) < Math.abs(wrap180(a.azimuth - f.azimuth)) ? g : a), null);
        if (near) near.count += f.count;
      }
      if (big.length) ed.marked = big;
      const keep = new Set(ed.marked.map((f) => f.id));
      const all = [...new Set(ed.buildings.flatMap((b) => b.planes))];
      const b2 = { id: "n" + Date.now().toString(36), name: tr("Clădire 2", "Building 2"), planes: all.filter((id) => keep.has(id) && P.B.has(id)) };
      ed.buildings[0].planes = all.filter((id) => !keep.has(id) ? !id.startsWith("det") : !P.B.has(id));
      ed.buildings.push(b2);
    }
    this.$("split").hidden = true;
    this.draw();
    this.$("ed")?.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  scene(M) {
    const all = M.buildings.flatMap((b) => b.planes);
    // camera din direcția medie a fețelor (ponderată cu kWp), puțin într-o parte, ca să se vadă panourile
    let sx = 0, sy = 0;
    for (const p of all) { const k = (p.kwp || 1) + 0.01; sx += Math.sin(p.azimuth * RAD) * k; sy += Math.cos(p.azimuth * RAD) * k; }
    const camAz = (all.length && Math.hypot(sx, sy) > 1e-6 ? Math.atan2(sx, sy) / RAD : 180) + 18;
    const cam = camera(camAz + (this._yaw || 0), this._el ?? EL);
    const P = (p) => proj(cam, p);
    // clădirile una lângă alta, pe axa dreaptă a camerei
    const geos = [];
    const at = M.buildings.map((b) => this.buildingPos(b));
    if (M.buildings.length > 1 && at.every(Boolean)) {
      // clădirile la locul lor real (metri spre est / nord față de mijloc); depărtate cât să nu se suprapună
      const toM = (q) => [(q[1] - at[0][1]) * 111320 * Math.cos(at[0][0] * RAD), (q[0] - at[0][0]) * 111320];
      const xy = at.map(toM), r = M.buildings.map((b) => { const g0 = buildGeometry(b, 0, 0); return Math.max(g0.W, g0.D) * 0.6; });
      const mx = xy.reduce((a, q) => a + q[0], 0) / xy.length, my = xy.reduce((a, q) => a + q[1], 0) / xy.length;
      let k = 1;
      for (let i = 0; i < xy.length; i++) for (let j = i + 1; j < xy.length; j++) {
        const dd = Math.hypot(xy[i][0] - xy[j][0], xy[i][1] - xy[j][1]) || 0.01;
        k = Math.max(k, (r[i] + r[j] + 1.5) / dd);
      }
      M.buildings.forEach((b, i) => geos.push({ b, g: buildGeometry(b, (xy[i][0] - mx) * k, (xy[i][1] - my) * k) }));
    } else {
      let off = 0;
      M.buildings.forEach((b, i) => {
        const g0 = buildGeometry(b, 0, 0);
        const span = Math.max(g0.W, g0.D) * 1.15 + 3;
        if (i) off += span / 2;
        geos.push({ b, g: buildGeometry(b, cam.r[0] * off, cam.r[1] * off) });
        off += span / 2;
      });
    }
    geos.sort((x, y) => P([x.g.foot[0][0], x.g.foot[0][1], 0])[2] - P([y.g.foot[0][0], y.g.foot[0][1], 0])[2]);
    let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
    const ext = (q) => { minX = Math.min(minX, q[0]); maxX = Math.max(maxX, q[0]); minY = Math.min(minY, q[1]); maxY = Math.max(maxY, q[1]); };
    const pts2 = (pts) => pts.map((q) => { const s = P(q); ext(s); return s[0].toFixed(2) + "," + s[1].toFixed(2); }).join(" ");
    let out = "";
    const panels = (this._panels = []);
    for (const { g } of geos) out += `<polygon points="${pts2(g.foot)}" fill="rgba(0,0,0,.18)"/>`;
    const labels = [];
    for (const { b, g } of geos) {
      const faces = g.faces.filter((f) => visible(cam, f.nrm)).map((f) => ({ ...f, depth: f.pts.reduce((s, q) => s + P(q)[2], 0) / f.pts.length }));
      faces.sort((a, c) => (a.kind === c.kind ? a.depth - c.depth : a.kind === "wall" ? -1 : 1));
      for (const f of faces) {
        const fill = f.kind === "wall" ? shade([222, 212, 196], f.nrm) : shade([150, 78, 58], f.nrm);
        out += `<polygon points="${pts2(f.pts)}" fill="${fill}" stroke="rgba(60,35,25,.7)" stroke-width=".08" stroke-linejoin="round"/>`;
        if (f.kind === "roof" && f.planes.length) out += this.facePanels(f, M, P, panels);
      }
      const s = P([g.center[0], g.center[1], g.top + 1.4]);
      ext(s);
      labels.push([s, b.name]);
    }
    const pad = 1.5, w = maxX - minX + 2 * pad, h = maxY - minY + 2 * pad + 2.5, u = w / 40;
    for (const [s, name] of labels) out += `<text x="${s[0].toFixed(2)}" y="${s[1].toFixed(2)}" text-anchor="middle" font-size="${u.toFixed(2)}" font-weight="600" fill="var(--primary-text-color)" stroke="var(--card-background-color,#1c1c1c)" stroke-width="${(u / 3).toFixed(2)}" paint-order="stroke">${esc(name)}</text>`;
    // busola, în colțul din stânga sus: direcțiile reale proiectate pe sol
    const x0 = minX - pad, y0 = minY - pad - 2.5, cxo = x0 + w - 2.6 * u, cyo = y0 + h - 2.2 * u, rr = 1.5 * u;
    let comp = `<g><ellipse cx="${cxo}" cy="${cyo}" rx="${rr}" ry="${rr * Math.sin(cam.el)}" fill="none" stroke="var(--secondary-text-color)" stroke-width="${u / 10}"/>`;
    for (const [nm, az] of [["N", 0], ["E", 90], ["S", 180], [EN ? "W" : "V", 270]]) {
      const v = P([Math.sin(az * RAD), Math.cos(az * RAD), 0]);
      const x = cxo + v[0] * rr * 1.6, y = cyo + v[1] * rr * 1.6 / Math.max(0.3, Math.sin(cam.el)) * Math.sin(cam.el);
      comp += `<text x="${x.toFixed(2)}" y="${(y + u * 0.35).toFixed(2)}" text-anchor="middle" font-size="${(u * 0.9).toFixed(2)}" font-weight="700" fill="${nm === "N" ? "#DB4437" : "var(--secondary-text-color)"}">${nm}</text>`;
      if (nm === "N") comp += `<line x1="${cxo}" y1="${cyo}" x2="${(cxo + v[0] * rr).toFixed(2)}" y2="${(cyo + v[1] * rr).toFixed(2)}" stroke="#DB4437" stroke-width="${(u / 5).toFixed(2)}" stroke-linecap="round"/>`;
    }
    comp += "</g>";
    return `<svg viewBox="${x0.toFixed(2)} ${y0.toFixed(2)} ${w.toFixed(2)} ${h.toFixed(2)}" role="img" aria-label="${tr("Clădiri cu panouri", "Buildings with panels")}">${out}${comp}</svg>`;
  }

  facePanels(f, M, P, panels) {
    let out = "";
    const lenU = Math.hypot(...f.pts[1].map((x, i) => x - f.pts[0][i]));
    const mid0 = lerp(f.pts[0], f.pts[1], 0.5), mid1 = lerp(f.pts[3], f.pts[2], 0.5);
    const lenV = Math.hypot(...mid1.map((x, i) => x - mid0[i]));
    const tri = f.slot === "rt" || f.slot === "lt";
    const total = f.planes.reduce((s, p) => s + p.panels.length, 0) || 1;
    // mai multe fețe pe aceeași latură își împart streașina după numărul de panouri
    const uStart = tri ? 0.22 : 0.05, uEnd = tri ? 0.78 : 0.95;
    const v0 = f.flat ? 0.08 : 0.07, v1 = tri ? 0.5 : f.flat ? 0.92 : 0.9;
    let u0 = uStart;
    for (const p of f.planes) {
      const n = p.panels.length; if (!n) continue;
      const u1 = u0 + ((uEnd - uStart) * n) / total;
      const gr = gridFor(n, lenU * (u1 - u0), lenV * (v1 - v0));
      const cu = (u1 - u0) / gr.c, cv = (v1 - v0) / gr.r, gu = cu * 0.07, gv = cv * 0.06;
      p.panels.forEach((o, k) => {
        const r = Math.floor(k / gr.c), c = k % gr.c;
        const a = u0 + c * cu + gu, b = u0 + (c + 1) * cu - gu, e = v0 + r * cv + gv, t = v0 + (r + 1) * cv - gv;
        const pts = [facePoint(f, a, e), facePoint(f, b, e), facePoint(f, b, t), facePoint(f, a, t)].map((q) => [q[0], q[1], q[2] + 0.03]);
        const i = panels.length;
        panels.push({ ...o, plane: p });
        let fill = "#2a4d7a", stroke = "#7fa6d6", sw = 0.04, dash = "";
        if (o.kind === "extra") { fill = "#5b6573"; stroke = "#9aa4b1"; }
        else if (o.kind === "opt") {
          if (o.power == null || o.status === "offline" || o.status === "faulty") {
            fill = "#3a3f47"; stroke = o.status === "faulty" ? "#DB4437" : "#6b7280"; dash = ' stroke-dasharray=".15 .1"';
          } else {
            fill = mix(PV_STOPS, o.power / (o.rated || 450));
            const m = M.med[o.key];
            if (m != null && m > 40 && o.power < 0.6 * m) { stroke = "#DB4437"; sw = 0.14; }
          }
        }
        out += `<polygon class="pn" data-i="${i}" points="${pts.map((q) => { const s = P(q); return s[0].toFixed(2) + "," + s[1].toFixed(2); }).join(" ")}" fill="${fill}" stroke="${stroke}" stroke-width="${sw}"${dash}></polygon>`;
      });
      u0 = u1;
    }
    return out;
  }

  // producția de azi: panoul (optimizatorul lui) sau șirul, unde nu sunt optimizatoare
  todayText(o) {
    const d = this._d || {}, t = d.today || {};
    if (o.kind === "opt") {
      const k = t[o.sn];
      const multi = new Set((d.optimizers || []).map((x) => x.inverter)).size > 1;
      return `<b>${k != null ? nf(k, 2) + " kWh" : "–"}</b> ${tr("azi", "today")}<br>${o.name ? esc(o.name) : tr("Panou", "Panel")}${multi ? " · " + invName(o) : ""} · ${tr("șir", "string")} ${o.string}${o.position != null ? " · " + tr("poziția", "pos.") + " " + o.position : ""}<br>${tr("acum", "now")} ${o.power != null ? nf(o.power, 0) + " W" : "–"}`;
    }
    const free = (d.pv_strings || []).filter((s) => !s.optimizers && s.today_kwh != null);
    if (!free.length) return `${esc(o.plane?.name || "")}<br>${tr("fără date pe panou sau pe șir", "no panel or string data")}`;
    const sum = free.reduce((a, s) => a + s.today_kwh, 0);
    const rows = free.map((s) => `${free.some((x) => x.inverter !== s.inverter) ? invName(s) + " · " : ""}PV${s.string}: ${nf(s.today_kwh, 2)} kWh${s.power != null ? " · " + nf(s.power, 0) + " W" : ""}`).join("<br>");
    return `<b>${nf(sum, 2)} kWh</b> ${tr("azi", "today")} · ${free.length > 1 ? tr("șirurile fără optimizatoare", "strings without optimizers") : tr("șirul", "the string")}<br>${rows}`;
  }

  panelText(o) {
    if (o.kind === "extra") return tr("Panou fără optimizator", "Panel without optimizer") + (o.plane?.name ? ` · ${o.plane.name}` : "");
    if (o.kind === "plain") return `${o.plane?.name || ""} · ${tr("estimat din kWp, fără date pe panou", "estimated from kWp, no per-panel data")}`;
    const pct = o.power != null && o.rated ? ` (${nf((o.power / o.rated) * 100, 0)} %)` : "";
    const st = o.status && o.status !== "running" ? ` · ${o.status}` : "";
    return `${o.name ? esc(o.name) + " · " : ""}${new Set((this._d?.optimizers || []).map((x) => x.inverter)).size > 1 ? invName(o) + " · " : ""}${tr("Șir", "String")} ${o.string}${o.position != null ? " · " + tr("poziția", "position") + " " + o.position : ""} · ${o.sn} · ${o.power != null ? nf(o.power, 0) + " W" : "–"}${pct}${o.voltage != null ? " · " + nf(o.voltage, 1) + " V" : ""}${o.temperature != null ? " · " + nf(o.temperature, 0) + " °C" : ""}${st}`;
  }

  legend(M, d) {
    const opts = d.optimizers || [];
    let x = "";
    if (opts.length) {
      const now = opts.reduce((s, o) => s + (o.power || 0), 0);
      x += `<span>0 W</span><span class="gr"></span><span>${tr("putere nominală", "rated power")}</span>`;
      x += `<span class="sq" style="background:#3a3f47;border:1px dashed #6b7280"></span><span>${tr("fără date / oprit", "no data / off")}</span>`;
      x += `<span class="sq" style="border:2px solid #DB4437"></span><span>${tr("mult sub vecinii din șir", "well below its string")}</span>`;
      if (Object.values((this._ed || d.layout).extra || {}).some((v) => +v)) x += `<span class="sq" style="background:#5b6573"></span><span>${tr("fără optimizator", "no optimizer")}</span>`;
      x += `<span style="margin-left:auto">${opts.length} ${tr("optimizatoare", "optimizers")} · ${tr("acum", "now")} <b>${now >= 1000 ? nf(now / 1000, 2) + " kW" : nf(now, 0) + " W"}</b></span>`;
      if (M.unassigned.length) x += `<span style="color:#C77C0E;width:100%">${tr("Șiruri fără față de acoperiș", "Strings without a roof face")}: ${M.unassigned.length} — ${tr("le pui din ✎ Clădiri", "set them in ✎ Buildings")}</span>`;
    } else if (d.old) {
      x = `<span>${tr("Panourile pe optimizatoare și clădirile apar după actualizarea integrării Huawei Solar Plus.", "Panels per optimizer and buildings appear after updating the Huawei Solar Plus integration.")}</span>`;
    } else {
      x = `<span>${tr("Nu s-au găsit optimizatoare: panourile sunt desenate după puterea fețelor.", "No optimizers found: panels are drawn from the face power.")}</span>`;
    }
    this.$("leg").innerHTML = x;
  }

  precision(d, M) {
    const F = this._d?.string_orient?.faces || [];
    const L = (F.length ? F.map((f) => ({ ...f, clear_days: Math.max(0, ...Object.values(M?.learned || {}).map((s) => s.clear_days || 0)) })) : Object.values(M?.learned || {})).filter((s) => s.precision != null);
    if (L.length) {
      const w = L.reduce((a, s) => a + (s.kwp || 1), 0), p = Math.round(L.reduce((a, s) => a + s.precision * (s.kwp || 1), 0) / w);
      const col = p >= 70 ? "#1D9E75" : p >= 40 ? "#EF9F27" : "#DB4437", days = Math.max(...L.map((s) => s.clear_days || 0));
      this.$("pr").innerHTML = p + "<small>%</small>"; this.$("pr").style.color = col;
      const b = this.$("prb"); b.style.width = p + "%"; b.style.background = col;
      this.$("prm").textContent = tr(`Din istoricul optimizatoarelor${F.length ? `, pe fiecare panou: ${F.length} fețe găsite` : `, pe fiecare șir: ${L.length} șiruri`}, până la ${days} zile senine în ultimele ${this._d?.string_orient?.history_days || 90}${this._d?.string_orient?.skipped_days ? ` (${this._d.string_orient.skipped_days} zile lăsate deoparte: ora producției decalată — ceasul Home Assistant greșit atunci)` : ""}${this._d?.string_orient?.clipped_hours ? ` · ${this._d.string_orient.clipped_hours} ore lăsate deoparte: invertorul limita puterea (mai multe panouri decât duce)` : ""}.`, `From the optimizer history${F.length ? `, per panel: ${F.length} faces found` : `, per string: ${L.length} strings`}, up to ${days} clear days in the last ${this._d?.string_orient?.history_days || 90}${this._d?.string_orient?.skipped_days ? ` (${this._d.string_orient.skipped_days} days left out: production hour shifted — Home Assistant clock wrong then)` : ""}${this._d?.string_orient?.clipped_hours ? ` · ${this._d.string_orient.clipped_hours} hours left out: the inverter was capping the power (more panels than it takes)` : ""}.`);
      return;
    }
    const p = d.precision, pc = p == null ? 0 : p, col = pc >= 70 ? "#1D9E75" : pc >= 40 ? "#EF9F27" : "#DB4437";
    this.$("pr").innerHTML = p == null ? "–" : p + "<small>%</small>";
    this.$("pr").style.color = p == null ? "" : col;
    const b = this.$("prb"); b.style.width = pc + "%"; b.style.background = col;
    const days = (d.clear_days ?? 0) + (d.partly_clear_days ? tr(` (+${d.partly_clear_days} parțial)`, ` (+${d.partly_clear_days} partly)`) : "");
    this.$("prm").textContent = p == null
      ? tr(`Se învață: ${d.clear_days ?? 0} din ${d.needed_days ?? 3} zile senine necesare. Detecția se face în decursul mai multor zile însorite.`, `Learning: ${d.clear_days ?? 0} of ${d.needed_days ?? 3} clear days needed. Detection takes several sunny days.`)
      : tr(`din ${days} zile senine în ultimele 14`, `from ${days} clear days in the last 14`) + (d.shaded_hours?.length ? tr(" · umbră recunoscută la orele ", " · shade recognised at hours ") + d.shaded_hours.map((h) => { const t = new Date(); t.setUTCHours(+h, 0, 0, 0); return t.getHours(); }).sort((a, b) => a - b).join(", ") : "");
  }

  tiles(M, d) {
    const r = d.roof;
    this.$("pl").innerHTML = M.buildings.flatMap((b) => b.planes.map((q) => {
      const found = q.azimuth_found != null && (Math.abs(wrap180(q.azimuth_found - q.azimuth)) >= 15 || Math.abs((q.tilt_found ?? q.tilt) - q.tilt) >= 10)
        ? `<span class="m" style="color:#C77C0E">${tr("detectat", "detected")}: ${Math.round(q.azimuth_found)}° ${dirName(q.azimuth_found)}, ${Math.round(q.tilt_found ?? q.tilt)}°</span>` : "";
      const opt = q.panels.filter((o) => o.kind === "opt"), now = opt.reduce((s, o) => s + (o.power || 0), 0);
      const cnt = q.panels.filter((o) => o.kind !== "plain").length;
      const lq = q.learned, off = lq && (Math.abs(wrap180(lq.azimuth - q.azimuth)) >= 15 || Math.abs(lq.tilt - q.tilt) >= 10);
      const lrn = lq ? `<span class="m" style="${off ? "color:#C77C0E" : "color:#1D9E75"}">${tr("din optimizatoare", "from optimizers")}: ${Math.round(lq.azimuth)}° ${dirName(lq.azimuth)}, ${Math.round(lq.tilt)}° · ${lq.precision} %</span>` : "";
      return `<div class="tile"><span class="m">${M.buildings.length > 1 && b.name !== q.name ? esc(b.name) + " · " : ""}${esc(q.name || tr("Panouri", "Panels"))} · ${nf(q.kwp, 1)} kWp</span>
<b>${Math.round(q.azimuth)}° <small>${dirName(q.azimuth)}</small></b><span class="m">${tr("înclinare", "tilt")} ${Math.round(q.tilt)}°${q.azimuth_pm != null ? ` · ±${Math.round(q.azimuth_pm)}°` : ""}${cnt ? ` · ${cnt} ${tr("panouri", "panels")}` : ""}${opt.length ? ` · ${tr("acum", "now")} ${nf(now / 1000, 2)} kW` : ""}</span>${lrn}${lq ? "" : found}</div>`;
    })).join("");
    const src = r.kwp_source === "optimizers" ? `${r.optimizers} ${tr("optimizatoare", "optimizers")}` : r.kwp_source === "inverter" ? tr("estimat din invertor", "estimated from inverter") : "";
    this.$("note").textContent = (r.source === "builtin" ? (r.learned ? tr("Orientarea e învățată din producția reală.", "The orientation is learned from real production.") : tr("Până la detecție: panouri spre sud, la 30°.", "Until detected: panels facing south, at 30°.")) : tr("Fețele și orientările setate în Dynamic Battery; detecția lui compară producția reală cu ele.", "Faces and orientations set in Dynamic Battery; its detection compares real production with them.")) + (src ? tr(` Puterea panourilor: ${nf(r.kwp, 1)} kWp (${src}).`, ` Panel power: ${nf(r.kwp, 1)} kWp (${src}).`) : "");
  }

  // ---------- editorul: clădiri, fețe, șiruri, panouri fără optimizator ----------
  editor(d) {
    const ed = this._ed, M = this._m, el = this.$("ed");
    el.hidden = false;
    const bOpts = (sel) => `<option value=""${sel ? "" : " selected"}>— ${tr("nu afișa", "hide")} —</option>` + ed.buildings.map((b) => `<option value="${esc(b.id)}"${b.id === sel ? " selected" : ""}>${esc(b.name)}</option>`).join("");
    const pOpts = (sel) => `<option value="">— ${tr("nealocat", "unassigned")} —</option>` + M.planes.map((p) => `<option value="${esc(p.id)}"${p.id === sel ? " selected" : ""}>${esc(p.name || p.id)} (${Math.round(p.azimuth)}° ${dirName(p.azimuth)})</option>`).join("");
    const bOf = (pid) => ed.buildings.find((b) => b.planes.includes(pid))?.id;
    const onOf = (o) => ed.panels[o.sn] || ed.strings[o.key];
    const strOn = (k) => onOf(M.strings[k][0]);
    const mixed = (k) => new Set(M.strings[k].map(onOf)).size > 1;
    const strs = Object.entries(M.strings).map(([k, list]) => {
      const now = list.reduce((s, o) => s + (o.power || 0), 0);
      const s = M.learned[k], det = s && s.azimuth != null ? ` · <span style="color:#1D9E75">${tr("detectat", "detected")} ${Math.round(s.azimuth)}° ${dirName(s.azimuth)}, ${Math.round(s.tilt)}° (${s.precision ?? "–"} %)</span>` : "";
      return `<div class="row"><span class="l">${invName(list[0])} · ${tr("șir", "string")} ${list[0].string} · ${list.length} ${tr("panouri", "panels")} · ${nf(now, 0)} W${det}</span><select data-str="${esc(k)}">${mixed(k) ? `<option selected>— ${tr("pe mai multe fețe, din istoric", "on several faces, from history")} —</option>` : ""}${pOpts(mixed(k) ? null : strOn(k))}</select></div>`;
    }).join("");
    el.innerHTML = `<h4>${tr("Clădiri", "Buildings")}</h4>
${ed.buildings.map((b, i) => `<div class="row"><input data-bname="${i}" value="${esc(b.name)}" maxlength="40"><button class="btn" data-bpos="${i}" title="${tr("Apasă, apoi dă clic pe clădire pe harta din satelit", "Press, then click the building on the satellite map")}">📍 ${b.pos ? tr("pe hartă ✓", "on map ✓") : tr("pune pe hartă", "place on map")}</button><button class="btn" data-bdel="${i}"${ed.buildings.length < 2 ? " disabled" : ""} title="${tr("Șterge clădirea (fețele ei trec pe prima)", "Delete the building (its faces move to the first one)")}">✕</button></div>`).join("")}
<div class="row"><button class="btn" id="badd">＋ ${tr("Clădire nouă", "New building")}</button></div>
<h4>${tr("Fețele acoperișului", "Roof faces")}</h4>
${M.planes.filter((p) => !p.marked && !p.detected).length ? M.planes.filter((p) => !p.marked && !p.detected).map((p) => `<div class="row"><span class="l">${esc(p.name || p.id)} · ${Math.round(p.azimuth)}° ${dirName(p.azimuth)}, ${Math.round(p.tilt)}° · ${nf(p.kwp, 1)} kWp</span><select data-plane="${esc(p.id)}">${bOpts(bOf(p.id))}</select>
<span class="m">${tr("fără optimizator", "no optimizer")}</span><input type="number" min="0" max="500" data-extra="${esc(p.id)}" value="${+(ed.extra[p.id] || 0)}"></div>`).join("") : ed.marked.length ? "" : `<div class="m">${tr("Fețele vin din prognoză (prognoza inclusă sau Dynamic Battery). Adaugă-le acolo.", "Faces come from the forecast (built-in or Dynamic Battery). Add them there.")}</div>`}
${d.without_optimizer ? `<div class="m">${tr("La instalare ai spus", "At setup you said")}: ${d.without_optimizer} ${tr("panouri fără optimizator", "panels without optimizer")}.</div>` : ""}
<h4>${tr("Fețele cu panouri", "Faces with panels")}</h4>
${this._dbFaces?.length ? `<div class="row"><button class="btn" id="bdbfaces">⇩ ${tr(`Preia fețele din Dynamic Battery (${this._dbFaces.length})`, `Take the faces from Dynamic Battery (${this._dbFaces.length})`)}</button><span class="m">${tr("fețele marcate pe harta din Dynamic Battery", "the faces marked on the Dynamic Battery map")}</span></div>` : ""}
${ed.marked.some((f) => f.fromDetect) ? `<div class="m">${tr("Fețele de mai jos sunt găsite din istoricul optimizatoarelor. Alege clădirea fiecăreia și corectează numărul de panouri (și direcția, dacă știi); la salvare panourile se împart din nou după numerele tale. Sau marchează fețele pe hartă.", "The faces below were found from the optimizer history. Pick each one's building and correct the panel count (and direction, if you know it); on save the panels are split again by your counts. Or mark the faces on the map.")}</div>` : ""}
<div class="m">${tr("Pentru fiecare față cu panouri: apasă „＋ Față pe hartă”, apoi pe streașină la un capăt, la celălalt capăt și un punct spre coamă. Scrie câte panouri are. Autodetecția ia direcția de pe hartă și numărul de panouri, iar din istoric află ce panou e pe fiecare față și înclinarea.", "For each face with panels: press “＋ Face on map”, then on the eave at one end, at the other end and one point towards the ridge. Enter how many panels it has. The detection takes the direction from the map and the panel count; from the history it finds which panel is on each face and the tilt.")}</div>
<div class="sat" id="sat"><canvas></canvas><div class="zb"><button data-z="1">+</button><button data-z="-1">−</button></div><div class="cr" id="satcr"></div></div>
<div class="row"><button class="btn" id="bmark">＋ ${tr("Față pe hartă", "Face on map")}</button><span class="m">${tr("Poza", "Image")}</span><select id="satsrc">${Object.entries(SOURCES).map(([k, v]) => `<option value="${k}">${v.name}</option>`).join("")}</select><span class="m" id="bmarkm"></span></div>
${ed.marked.map((f, i) => `<div class="row"><input data-mname="${i}" value="${esc(f.name)}" maxlength="40" style="width:140px"><span class="m">${tr("direcția", "direction")}</span><input type="number" min="0" max="359" data-maz="${i}" value="${Math.round(f.azimuth)}" style="width:64px"><span class="m">° ${dirName(f.azimuth)}${f.pts?.length ? "" : " · " + tr("din istoric", "from history")}</span><span class="m">${tr("panouri", "panels")}</span><input type="number" min="0" max="500" data-mcount="${i}" value="${f.count}"><span class="m">${tr("înclinare", "tilt")}</span><input type="number" min="0" max="90" data-mtilt="${i}" value="${f.tilt ?? ""}" placeholder="${tr("din istoric", "from history")}" style="width:96px"><select data-plane="${esc(f.id)}">${bOpts(bOf(f.id))}</select><button class="btn" data-mdel="${i}">✕</button></div>`).join("")}
${ed.marked.length ? `<div class="m">${tr("Total marcat", "Marked in total")}: ${ed.marked.reduce((a, f) => a + (+f.count || 0), 0)} ${tr("panouri", "panels")} · ${tr("optimizatoare", "optimizers")}: ${(d.optimizers || []).length}${dupDir(ed.marked) ? " · " + tr("două fețe pe aceeași direcție: scrie înclinarea aproximativă ca să le deosebesc sigur (altfel panourile mai înclinate merg pe fața mai mare)", "two faces in the same direction: enter an approximate tilt to tell them apart (otherwise the steeper panels go to the bigger face)") : ""}</div>` : ""}
${strs ? `<h4>${tr("Șirurile de optimizatoare", "Optimizer strings")}</h4>${strs}<div class="row"><button class="btn" id="bdetect">⟳ ${tr("Detectează orientarea din istoric", "Detect orientation from history")}</button><span class="m" id="bdetm">${d.string_orient?.at ? tr("ultima dată: ", "last: ") + new Date(d.string_orient.at).toLocaleString(EN ? "en-GB" : "ro-RO") : ""}</span></div>` : ""}
<div class="row"><button class="btn p" id="bsave">${tr("Salvează", "Save")}</button><button class="btn" id="bcancel">${tr("Renunță", "Cancel")}</button><span class="err" id="berr"></span></div>`;
    el.querySelectorAll("[data-bname]").forEach((x) => x.addEventListener("change", () => { ed.buildings[+x.dataset.bname].name = x.value.trim() || tr("Clădire", "Building"); this.draw(); }));
    el.querySelectorAll("[data-plane]").forEach((x) => x.addEventListener("change", () => {
      const pid = x.dataset.plane;
      ed.buildings.forEach((b) => { b.planes = b.planes.filter((q) => q !== pid); });
      ed.buildings.find((b) => b.id === x.value)?.planes.push(pid);
      ed.hidden = ed.hidden.filter((h) => h !== pid); if (!x.value) ed.hidden.push(pid);
      this.draw();
    }));
    el.querySelectorAll("[data-extra]").forEach((x) => x.addEventListener("change", () => { ed.extra[x.dataset.extra] = Math.max(0, Math.min(500, parseInt(x.value, 10) || 0)); this.draw(); }));
    el.querySelectorAll("[data-maz]").forEach((x) => x.addEventListener("change", () => { ed.marked[+x.dataset.maz].azimuth = ((+x.value % 360) + 360) % 360; this.draw(); }));
    el.querySelectorAll("[data-mname]").forEach((x) => x.addEventListener("change", () => { ed.marked[+x.dataset.mname].name = x.value.trim(); }));
    el.querySelectorAll("[data-mcount]").forEach((x) => x.addEventListener("change", () => { ed.marked[+x.dataset.mcount].count = Math.max(0, Math.min(500, parseInt(x.value, 10) || 0)); this.draw(); }));
    el.querySelectorAll("[data-mtilt]").forEach((x) => x.addEventListener("change", () => { const v = x.value === "" ? null : Math.max(0, Math.min(90, +x.value)); ed.marked[+x.dataset.mtilt].tilt = v; this.draw(); }));
    this.satMount(el.querySelector("#sat"), d);
    el.querySelectorAll("[data-str]").forEach((x) => x.addEventListener("change", () => { const k = x.dataset.str; for (const o of M.strings[k]) delete ed.panels[o.sn]; if (x.value) ed.strings[k] = x.value; else delete ed.strings[k]; this.draw(); }));
  }

  satMount(box, d) {
    if (!box) return;
    const cv = box.querySelector("canvas");
    const home = d.home || {};
    if (!this._sat) {
      const lat = +home.latitude || 46, lon = +home.longitude || 24;
      this._sat = { lat, lon, z: 19, src: localStorage.getItem("hsp_sat_src2") || "esri" };
    }
    const sel = box.parentElement.querySelector("#satsrc");
    if (sel) { sel.value = this._sat.src; sel.addEventListener("change", () => { this._sat.src = sel.value; localStorage.setItem("hsp_sat_src2", sel.value); this.satDraw(); }); }
    this._satBox = box; this._satCv = cv;
    let drag = null;
    const xy = (e) => { const r = cv.getBoundingClientRect(); return [(e.clientX - r.left) * (cv.width / r.width), (e.clientY - r.top) * (cv.height / r.height)]; };
    const ll = (p) => { const S = this._sat, Z = this.satZ(), c = worldPx(S.lat, S.lon, Z); return worldLL(c[0] + p[0] - cv.width / 2, c[1] + p[1] - cv.height / 2, Z); };
    cv.addEventListener("pointerdown", (e) => {
      if (this._mk) return;
      drag = { p: xy(e), c: worldPx(this._sat.lat, this._sat.lon, this.satZ()), moved: false }; cv.setPointerCapture(e.pointerId);
    });
    cv.addEventListener("pointermove", (e) => {
      if (this._mk) { this._hover = xy(e); this.satDraw(); return; }
      if (!drag) return;
      const p = xy(e), S = this._sat; drag.moved = true;
      [S.lat, S.lon] = worldLL(drag.c[0] - (p[0] - drag.p[0]), drag.c[1] - (p[1] - drag.p[1]), this.satZ()); this.satDraw();
    });
    cv.addEventListener("pointerup", (e) => {
      const moved = drag?.moved;
      drag = null;
      if (this._place != null && !moved) {
        const b = this._ed?.buildings[this._place];
        if (b) b.pos = ll(xy(e));
        this._place = null; this.draw(); return;
      }
      if (!this._mk) return;
      this._mk.push(ll(xy(e)));
      if (this._mk.length === 3) {
        const pts = this._mk, g = markGeom(pts), ed = this._ed, id = "m" + Date.now().toString(36);
        ed.marked.push({ id, name: tr("Față", "Face") + " " + (ed.marked.length + 1), azimuth: g.az, tilt: null, count: 0, pts });
        ed.buildings[0].planes.push(id);
        this._mk = null; this.draw();
        setTimeout(() => this.$("ed")?.querySelector(`[data-mcount="${ed.marked.length - 1}"]`)?.focus(), 0);
        return;
      }
      this.satDraw();
    });
    cv.addEventListener("wheel", (e) => { e.preventDefault(); const S = this._sat; S.z = Math.max(15, Math.min(21, S.z + (e.deltaY < 0 ? 1 : -1))); this.satDraw(); }, { passive: false });
    this.satDraw();
  }

  // ANCPI: o singură poză pentru ce se vede (serverul lor e lent și răspunde uneori 502/503)
  // poza ANCPI a zonei casei, descărcată și păstrată de Home Assistant (serverul ANCPI pică des)
  orthoKept() {
    const O = this._ortho;
    if (O?.ready || O?.busy || O?.off) return O;
    const home = this._d?.home || {};
    if (!this._h || home.latitude == null) return O;
    const st = (this._ortho = { ...(O || {}), busy: true });
    this._h.callWS({ type: "huawei_solar_plus/ortho", latitude: +home.latitude, longitude: +home.longitude }).then((r) => {
      if (!r.available) { st.off = true; st.busy = false; return; }
      Object.assign(st, r, { busy: false });
      if (r.ready) {
        const im = new Image();
        im.onload = () => { st.im = im; this.satDraw(); };
        im.src = r.url;
      } else if (!r.failed) {
        clearTimeout(this._orthoT);
        this._orthoT = setTimeout(() => { if (this._ed && this._ortho === st) { st.busy = false; this.satDraw(); } }, 60000);
      }
      this.satDraw();
    }).catch(() => { st.off = true; st.busy = false; });
    return st;
  }

  ancpiDraw(g, S, x0, y0, w, h) {
    const R = 20037508.342789244, n = 256 * 2 ** this.satZ(), m = (2 * R) / n; // metri pe pixel
    const box = [-R + x0 * m, R - (y0 + h) * m, -R + (x0 + w) * m, R - y0 * m];
    const O = this.orthoKept();
    if (O?.im?.naturalWidth) {
      const b = O.box;
      g.drawImage(O.im, (b[0] + R) / m - x0, (R - b[3]) / m - y0, (b[2] - b[0]) / m, (b[3] - b[1]) / m);
      // toată vederea e în poza păstrată: nu mai întreb serverul ANCPI
      if (box[0] >= b[0] && box[1] >= b[1] && box[2] <= b[2] && box[3] <= b[3]) return;
    }
    const A = this._anc;
    if (A?.im?.naturalWidth) {
      const sx = (A.box[2] - A.box[0]) / m, sy = (A.box[3] - A.box[1]) / m;
      g.drawImage(A.im, (A.box[0] + R) / m - x0, (R - A.box[3]) / m - y0, sx, sy);
    }
    const inside = (b) => b && box[0] >= b[0] && box[1] >= b[1] && box[2] <= b[2] && box[3] <= b[3];
    if (A && A.z === S.z && (A.loading ? inside(A.want) : inside(A.box) && A.im?.naturalWidth)) return;
    clearTimeout(this._ancT);
    this._ancT = setTimeout(() => {
      const pad = [(box[2] - box[0]) / 4, (box[3] - box[1]) / 4]; // puțin mai mare, pentru mutări mici
      const bb = [box[0] - pad[0], box[1] - pad[1], box[2] + pad[0], box[3] + pad[1]];
      const pw = Math.min(2048, Math.round(w * 1.5)), ph = Math.min(2048, Math.round(h * 1.5));
      const url = `${ANCPI}?bbox=${bb.join(",")}&bboxSR=3857&imageSR=3857&size=${pw},${ph}&format=jpg&f=image`;
      const old = this._anc;
      const st = { z: S.z, want: bb, im: old?.im, box: old?.box, loading: true, tries: 0 };
      this._anc = st;
      const im = new Image();
      im.onload = () => { if (this._anc === st) { st.im = im; st.box = bb; st.loading = false; this.satDraw(); } };
      im.onerror = () => {
        if (this._anc !== st) return;
        if (++st.tries < 4) setTimeout(() => { if (this._anc === st) im.src = url + "&r=" + st.tries; }, 1500 * st.tries);
        else { st.loading = false; this.satDraw(); }
      };
      im.src = url;
    }, 350);
  }

  // zoomul în pixeli de ecran (pe ecranele dense canvas-ul are mai mulți pixeli decât CSS)
  satZ() { return this._sat.z + Math.log2(window.devicePixelRatio || 1); }

  satDraw() {
    const cv = this._satCv, S = this._sat;
    if (!cv || !S || !cv.isConnected) return;
    const w = Math.round(cv.clientWidth * (window.devicePixelRatio || 1)) || 800, h = Math.round(380 * (window.devicePixelRatio || 1));
    if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; }
    if (S.maxz == null) { S.maxz = 18; maxZoom(S.lat, S.lon, () => this.satDraw()).then((z) => { S.maxz = z; this.satDraw(); }); }
    const cap = S.maxz ?? 18;
    const Z = this.satZ(), g = cv.getContext("2d"), tz = Math.min(Math.ceil(Z - 0.01), cap), k = 2 ** (Z - tz);
    g.imageSmoothingQuality = "high";
    const c = worldPx(S.lat, S.lon, Z), x0 = c[0] - w / 2, y0 = c[1] - h / 2;
    g.fillStyle = "#1b2230"; g.fillRect(0, 0, w, h);
    const ts = 256 * k, redraw = () => this.satDraw();
    // Esri se vede mereu (imediat); ANCPI vine peste ea când răspunde serverul lor
    for (let tx = Math.floor(x0 / ts); tx <= Math.floor((x0 + w) / ts); tx++)
      for (let ty = Math.floor(y0 / ts); ty <= Math.floor((y0 + h) / ts); ty++) {
        const im = tileImg("esri", tz, tx, ty, redraw);
        if (im.complete && im.naturalWidth) g.drawImage(im, tx * ts - x0, ty * ts - y0, ts, ts);
      }
    if (S.src === "ancpi") this.ancpiDraw(g, S, x0, y0, w, h);
    const px = (p) => { const q = worldPx(p[0], p[1], Z); return [q[0] - x0, q[1] - y0]; };
    const dpr = window.devicePixelRatio || 1;
    g.lineWidth = 2 * dpr; g.font = `${13 * dpr}px sans-serif`;
    (this._ed?.marked || []).forEach((f) => {
      if (!f.pts || f.pts.length < 3) return;
      const cs = corners(f.pts).map(px);
      g.beginPath(); cs.forEach((p, i) => (i ? g.lineTo(...p) : g.moveTo(...p))); g.closePath();
      g.fillStyle = "rgba(250,204,40,.28)"; g.fill(); g.strokeStyle = "#facc28"; g.stroke();
      // săgeata pantei: de la coamă spre streașină
      const top = [(cs[2][0] + cs[3][0]) / 2, (cs[2][1] + cs[3][1]) / 2], bot = [(cs[0][0] + cs[1][0]) / 2, (cs[0][1] + cs[1][1]) / 2];
      g.beginPath(); g.moveTo(...top); g.lineTo(...bot); g.stroke();
      const a = Math.atan2(bot[1] - top[1], bot[0] - top[0]), L = 9 * dpr;
      g.beginPath(); g.moveTo(...bot); g.lineTo(bot[0] - L * Math.cos(a - 0.5), bot[1] - L * Math.sin(a - 0.5)); g.lineTo(bot[0] - L * Math.cos(a + 0.5), bot[1] - L * Math.sin(a + 0.5)); g.closePath(); g.fillStyle = "#facc28"; g.fill();
      const mid = [(top[0] + bot[0]) / 2, (top[1] + bot[1]) / 2], t = `${f.name || ""} · ${f.count || 0}`;
      g.fillStyle = "rgba(0,0,0,.65)"; const tw = g.measureText(t).width; g.fillRect(mid[0] - tw / 2 - 4 * dpr, mid[1] - 10 * dpr, tw + 8 * dpr, 18 * dpr);
      g.fillStyle = "#fff"; g.fillText(t, mid[0] - tw / 2, mid[1] + 4 * dpr);
    });
    (this._ed?.buildings || []).forEach((b) => {
      const q = this.buildingPos(b, true); if (!q) return;
      const p = px(q);
      g.fillStyle = "#e0413a"; g.beginPath(); g.arc(p[0], p[1], 6 * dpr, 0, 7); g.fill();
      const t = b.name || ""; g.fillStyle = "rgba(0,0,0,.65)"; const tw = g.measureText(t).width;
      g.fillRect(p[0] + 8 * dpr, p[1] - 10 * dpr, tw + 8 * dpr, 18 * dpr); g.fillStyle = "#fff"; g.fillText(t, p[0] + 12 * dpr, p[1] + 4 * dpr);
    });
    if (this._mk) {
      const pts = this._mk.map(px);
      if (this._hover) pts.push(this._hover);
      g.strokeStyle = "#5fd1ff"; g.fillStyle = "#5fd1ff";
      g.beginPath(); pts.forEach((p, i) => (i ? g.lineTo(...p) : g.moveTo(...p))); g.stroke();
      this._mk.map(px).forEach((p) => { g.beginPath(); g.arc(p[0], p[1], 4 * dpr, 0, 7); g.fill(); });
    }
    this._satBox?.classList.toggle("mk", !!this._mk || this._place != null);
    const A = this._anc, anc = S.src === "ancpi";
    const cr = this._satBox?.querySelector("#satcr");
    const O = this._ortho;
    const kept = anc && O?.im?.naturalWidth;
    const waitSrv = anc && O && O.available && !O.ready ? " · " + (O.failed ? tr("ANCPI n-a răspuns deloc (serverul lor e căzut)", "ANCPI never answered (their server is down)") : tr(`Home Assistant descarcă ortofoto ANCPI (încercarea ${O.tries || 1}; serverul lor e lent, revine singur)`, `Home Assistant is downloading the ANCPI orthophoto (try ${O.tries || 1}; their server is slow, it retries by itself)`)) : "";
    if (cr) cr.textContent = kept || (anc && A?.im?.naturalWidth) ? SOURCES.ancpi.credit : SOURCES.esri.credit + (waitSrv || (anc ? " · " + (A?.loading ? tr("se încarcă ortofoto ANCPI…", "loading ANCPI orthophoto…") : tr("ANCPI nu răspunde acum", "ANCPI is not answering now")) : ""));
    let hint = this._satBox?.querySelector(".hint");
    const txt = this._place != null ? tr(`Dă clic pe „${this._ed?.buildings[this._place]?.name || ""}” pe hartă`, `Click "${this._ed?.buildings[this._place]?.name || ""}" on the map`) : this._mk ? [tr("Apasă pe streașină, la un capăt al panourilor", "Click on the eave, at one end of the panels"), tr("…acum la celălalt capăt al streașinii", "…now at the other end of the eave"), tr("…și un punct spre coamă (sus pe pantă)", "…and one point towards the ridge (up the slope)")][this._mk.length] : "";
    if (txt && !hint) { hint = document.createElement("div"); hint.className = "hint"; this._satBox.appendChild(hint); }
    if (hint) { hint.textContent = txt; hint.hidden = !txt; }
    const bm = this.$("bmark"); if (bm) bm.textContent = this._mk ? "✕ " + tr("Renunță la marcare", "Stop marking") : "＋ " + tr("Față pe hartă", "Face on map");
  }

  async _click(e) {
    const t = e.target;
    const pn = t.closest?.("polygon.pn");
    if (pn) {
      const o = this._panels[+pn.dataset.i];
      this.$("det").innerHTML = esc(this.panelText(o)) + (o.entity ? ` · <a data-more="${esc(o.entity)}">${tr("detalii", "details")}</a>` : "");
      return;
    }
    if (t.dataset?.more) { this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId: t.dataset.more }, bubbles: true, composed: true })); return; }
    const btn = t.closest?.("button");
    if (!btn) return;
    const id = btn.id;
    if (id === "edit") {
      if (this._ed) { this._ed = null; this.$("ed").hidden = true; this.draw(); return; }
      this.openEditor();
      this.draw();
    } else if (btn.dataset.bpos != null) {
      this._mk = null; this._place = +btn.dataset.bpos; this.satDraw();
      this._satBox?.scrollIntoView({ behavior: "smooth", block: "center" });
    } else if (id === "bsplitno") {
      localStorage.setItem("hsp_split_no", "1"); this.$("split").hidden = true;
    } else if (id === "bsplit") {
      this.openSplit();
    } else if (id === "badd") {
      this._ed.buildings.push({ id: "n" + Date.now().toString(36), name: tr("Clădire", "Building") + " " + (this._ed.buildings.length + 1), planes: [] });
      this.draw();
    } else if (btn.dataset.bdel != null) {
      const ed = this._ed, i = +btn.dataset.bdel;
      if (ed.buildings.length < 2) return;
      const [gone] = ed.buildings.splice(i, 1);
      ed.buildings[0].planes.push(...gone.planes);
      this.draw();
    } else if (id === "bdbfaces") {
      const ed = this._ed, wp = this._d.panel_wp || 450, ids = [];
      ed.marked = this._dbFaces.map((f, i) => {
        const id = ("db" + i + "_" + String(f.id || "").replace(/[^a-z0-9]/gi, "")).slice(0, 30);
        ids.push(id);
        return { id, name: (f.name || "").slice(0, 40), azimuth: ((+f.azimuth % 360) + 360) % 360, tilt: f.tilt ?? null, count: f.count ?? (f.kwp ? Math.round((f.kwp * 1000) / wp) : 0), pts: (f.pts || []).slice(0, 3) };
      });
      // pe clădirea dată de Dynamic Battery (după nume), altfel pe prima
      ed.buildings.forEach((b) => (b.planes = []));
      this._dbFaces.forEach((f, i) => {
        let b = f.building && ed.buildings.find((x) => x.name === f.building);
        if (!b && f.building) { b = { id: "n" + Date.now().toString(36) + i, name: String(f.building).slice(0, 40), planes: [] }; ed.buildings.push(b); }
        (b || ed.buildings[0]).planes.push(ids[i]);
      });
      this.draw();
    } else if (id === "bmark") {
      this._mk = this._mk ? null : [];
      this.satDraw();
    } else if (btn.dataset.mdel != null) {
      const [gone] = this._ed.marked.splice(+btn.dataset.mdel, 1);
      this._ed.buildings.forEach((b) => { b.planes = b.planes.filter((q) => q !== gone.id); });
      this.draw();
    } else if (btn.dataset.z != null) {
      const S = this._sat; if (!S) return;
      S.z = Math.max(15, Math.min(21, S.z + +btn.dataset.z)); this.satDraw();
    } else if (id === "bdetect") {
      btn.disabled = true; this.$("bdetm").textContent = tr("se calculează din istoric, panou cu panou… (1–3 minute)", "working through the history, panel by panel… (1–3 minutes)");
      try {
        const res = await this._h.callWS({ type: "huawei_solar_plus/string_orient/run" });
        this._d = { ...this._d, string_orient: res.string_orient, optimizers: res.optimizers };
        this.draw();
      } catch (err) { btn.disabled = false; this.$("bdetm").textContent = tr("Nu s-a putut: ", "Failed: ") + (err?.message || err); }
    } else if (id === "bcancel") {
      this._ed = null; this.$("ed").hidden = true; this.draw();
    } else if (id === "bsave") {
      btn.disabled = true;
      try {
        const ed = this._ed;
        const res = await this._h.callWS({ type: "huawei_solar_plus/layout/save", buildings: ed.buildings.map((b) => ({ id: b.id, name: b.name, planes: b.planes, ...(b.pos ? { pos: b.pos } : {}) })), strings: ed.strings, panels: ed.panels, hidden: ed.hidden, extra: ed.extra, marked: ed.marked.map((f) => ({ id: f.id, name: f.name || "", azimuth: Math.round(f.azimuth * 10) / 10, tilt: f.tilt ?? null, count: +f.count || 0, pts: f.pts })) });
        this._ed = null; this.$("ed").hidden = true;
        this._d = { ...res, admin: this._d.admin };
        this.draw();
      } catch (err) { btn.disabled = false; this.$("berr").textContent = tr("Nu s-a salvat: ", "Not saved: ") + (err?.message || err); }
    }
  }
}

if (!customElements.get("huawei-solar-plus-roof-card")) customElements.define("huawei-solar-plus-roof-card", HspRoofCard);
window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === "huawei-solar-plus-roof-card"))
  window.customCards.push({ type: "huawei-solar-plus-roof-card", name: "Huawei Solar Plus — Roof", description: "Buildings in 3D, roof faces, every panel from its optimizer and the orientation detection precision." });
