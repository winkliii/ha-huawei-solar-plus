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

const CSS = `:host{display:block}ha-card{padding:16px;display:flex;flex-direction:column;gap:14px;height:100%;box-sizing:border-box}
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
.scene polygon.pn{cursor:pointer}.scene polygon.pn:hover{stroke:#fff;stroke-width:1.6}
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
.err{color:#DB4437;font-size:13px}`;

// ---------- 3D: proiecție oblică, casa rotită după orientarea reală a fețelor ----------
const EL = 30 * RAD; // cât de sus privim
function camera(az) {
  const a = az * RAD;
  return { d: [Math.sin(a), Math.cos(a)], r: [-Math.cos(a), Math.sin(a)] };
}
function proj(cam, p) {
  const depth = p[0] * cam.d[0] + p[1] * cam.d[1];
  return [p[0] * cam.r[0] + p[1] * cam.r[1], depth * Math.sin(EL) - p[2] * Math.cos(EL), depth];
}
function visible(cam, nrm) {
  return nrm[0] * cam.d[0] * Math.cos(EL) + nrm[1] * cam.d[1] * Math.cos(EL) + nrm[2] * Math.sin(EL) > 0.02;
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
<div class="scene" id="scene"></div>
<div class="det" id="det"></div>
<div class="leg" id="leg"></div>
<div class="info"><div><div class="m">${tr("Precizia detecției orientării", "Orientation detection precision")}</div><div class="big" id="pr">–</div><div class="bar" style="margin-top:8px"><span id="prb"></span></div><div class="m" id="prm" style="margin-top:6px"></div></div>
<div style="display:flex;flex-direction:column;gap:8px"><div id="pl" class="g2"></div><div class="m" id="note"></div></div></div>
<div class="ed" id="ed" hidden></div></ha-card>`;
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
    this.$("srct").textContent = d.roof.source === "builtin" ? tr("prognoza inclusă", "built-in forecast") : "Dynamic Battery";
    this.$("scene").innerHTML = this.scene(M);
    this.legend(M, d);
    this.precision(d.roof, M);
    this.tiles(M, d);
    if (this._ed) this.editor(d);
  }

  scene(M) {
    const all = M.buildings.flatMap((b) => b.planes);
    // camera din direcția medie a fețelor (ponderată cu kWp), puțin într-o parte, ca să se vadă panourile
    let sx = 0, sy = 0;
    for (const p of all) { const k = (p.kwp || 1) + 0.01; sx += Math.sin(p.azimuth * RAD) * k; sy += Math.cos(p.azimuth * RAD) * k; }
    const camAz = (all.length && Math.hypot(sx, sy) > 1e-6 ? Math.atan2(sx, sy) / RAD : 180) + 18;
    const cam = camera(camAz);
    const P = (p) => proj(cam, p);
    // clădirile una lângă alta, pe axa dreaptă a camerei
    const geos = [];
    let off = 0;
    M.buildings.forEach((b, i) => {
      const g0 = buildGeometry(b, 0, 0);
      const span = Math.max(g0.W, g0.D) * 1.15 + 3;
      if (i) off += span / 2;
      geos.push({ b, g: buildGeometry(b, cam.r[0] * off, cam.r[1] * off) });
      off += span / 2;
    });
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
    let comp = `<g><ellipse cx="${cxo}" cy="${cyo}" rx="${rr}" ry="${rr * Math.sin(EL)}" fill="none" stroke="var(--secondary-text-color)" stroke-width="${u / 10}"/>`;
    for (const [nm, az] of [["N", 0], ["E", 90], ["S", 180], [EN ? "W" : "V", 270]]) {
      const v = P([Math.sin(az * RAD), Math.cos(az * RAD), 0]);
      const x = cxo + v[0] * rr * 1.6, y = cyo + v[1] * rr * 1.6 / Math.max(0.3, Math.sin(EL)) * Math.sin(EL);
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
        out += `<polygon class="pn" data-i="${i}" points="${pts.map((q) => { const s = P(q); return s[0].toFixed(2) + "," + s[1].toFixed(2); }).join(" ")}" fill="${fill}" stroke="${stroke}" stroke-width="${sw}"${dash}><title>${esc(this.panelText(panels[i]))}</title></polygon>`;
      });
      u0 = u1;
    }
    return out;
  }

  panelText(o) {
    if (o.kind === "extra") return tr("Panou fără optimizator", "Panel without optimizer") + (o.plane?.name ? ` · ${o.plane.name}` : "");
    if (o.kind === "plain") return `${o.plane?.name || ""} · ${tr("estimat din kWp, fără date pe panou", "estimated from kWp, no per-panel data")}`;
    const pct = o.power != null && o.rated ? ` (${nf((o.power / o.rated) * 100, 0)} %)` : "";
    const st = o.status && o.status !== "running" ? ` · ${o.status}` : "";
    return `${tr("Șir", "String")} ${o.string}${o.position != null ? " · " + tr("poziția", "position") + " " + o.position : ""} · ${o.sn} · ${o.power != null ? nf(o.power, 0) + " W" : "–"}${pct}${o.voltage != null ? " · " + nf(o.voltage, 1) + " V" : ""}${o.temperature != null ? " · " + nf(o.temperature, 0) + " °C" : ""}${st}`;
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
      this.$("prm").textContent = tr(`Din istoricul optimizatoarelor${F.length ? `, pe fiecare panou: ${F.length} fețe găsite` : `, pe fiecare șir: ${L.length} șiruri`}, până la ${days} zile senine în ultimele ${this._d?.string_orient?.history_days || 90}.`, `From the optimizer history${F.length ? `, per panel: ${F.length} faces found` : `, per string: ${L.length} strings`}, up to ${days} clear days in the last ${this._d?.string_orient?.history_days || 90}.`);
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
      return `<div class="row"><span class="l">${tr("Invertor", "Inverter")} …${esc(String(list[0].inverter).slice(-4))} · ${tr("șir", "string")} ${list[0].string} · ${list.length} ${tr("panouri", "panels")} · ${nf(now, 0)} W${det}</span><select data-str="${esc(k)}">${mixed(k) ? `<option selected>— ${tr("pe mai multe fețe, din istoric", "on several faces, from history")} —</option>` : ""}${pOpts(mixed(k) ? null : strOn(k))}</select></div>`;
    }).join("");
    el.innerHTML = `<h4>${tr("Clădiri", "Buildings")}</h4>
${ed.buildings.map((b, i) => `<div class="row"><input data-bname="${i}" value="${esc(b.name)}" maxlength="40"><button class="btn" data-bdel="${i}"${ed.buildings.length < 2 ? " disabled" : ""} title="${tr("Șterge clădirea (fețele ei trec pe prima)", "Delete the building (its faces move to the first one)")}">✕</button></div>`).join("")}
<div class="row"><button class="btn" id="badd">＋ ${tr("Clădire nouă", "New building")}</button></div>
<h4>${tr("Fețele acoperișului", "Roof faces")}</h4>
${M.planes.length ? M.planes.map((p) => `<div class="row"><span class="l">${esc(p.name || p.id)} · ${Math.round(p.azimuth)}° ${dirName(p.azimuth)}, ${Math.round(p.tilt)}° · ${nf(p.kwp, 1)} kWp</span><select data-plane="${esc(p.id)}">${bOpts(bOf(p.id))}</select>
<span class="m">${tr("fără optimizator", "no optimizer")}</span><input type="number" min="0" max="500" data-extra="${esc(p.id)}" value="${+(ed.extra[p.id] || 0)}"></div>`).join("") : `<div class="m">${tr("Fețele vin din prognoză (prognoza inclusă sau Dynamic Battery). Adaugă-le acolo.", "Faces come from the forecast (built-in or Dynamic Battery). Add them there.")}</div>`}
${d.without_optimizer ? `<div class="m">${tr("La instalare ai spus", "At setup you said")}: ${d.without_optimizer} ${tr("panouri fără optimizator", "panels without optimizer")}.</div>` : ""}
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
    el.querySelectorAll("[data-str]").forEach((x) => x.addEventListener("change", () => { const k = x.dataset.str; for (const o of M.strings[k]) delete ed.panels[o.sn]; if (x.value) ed.strings[k] = x.value; else delete ed.strings[k]; this.draw(); }));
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
      const l = this._d.layout;
      this._ed = { buildings: l.buildings.map((b) => ({ ...b, planes: [...b.planes] })), strings: { ...l.strings }, panels: { ...(l.panels || {}) }, hidden: [...(l.hidden || [])], extra: { ...l.extra } };
      this.draw();
    } else if (id === "badd") {
      this._ed.buildings.push({ id: "n" + Date.now().toString(36), name: tr("Clădire", "Building") + " " + (this._ed.buildings.length + 1), planes: [] });
      this.draw();
    } else if (btn.dataset.bdel != null) {
      const ed = this._ed, i = +btn.dataset.bdel;
      if (ed.buildings.length < 2) return;
      const [gone] = ed.buildings.splice(i, 1);
      ed.buildings[0].planes.push(...gone.planes);
      this.draw();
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
        const res = await this._h.callWS({ type: "huawei_solar_plus/layout/save", buildings: ed.buildings.map((b) => ({ id: b.id, name: b.name, planes: b.planes })), strings: ed.strings, panels: ed.panels, hidden: ed.hidden, extra: ed.extra });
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
