// Huawei Solar Plus — cardul „Acoperiș”: fețele acoperișului, orientarea, înclinarea și
// precizia detecției (din prognoza inclusă sau din Dynamic Battery, prin huawei_solar_plus/roof).
// Folosit pe pagina Fotovoltaic și ca card Lovelace: type: custom:huawei-solar-plus-roof-card
// Limba: română dacă Home Assistant e în română, altfel engleză.
let EN = false;
const tr = (ro, en) => (EN ? en : ro);
const nf = (x, d) => (isNaN(x) ? "–" : x.toLocaleString(EN ? "en-GB" : "ro-RO", { minimumFractionDigits: d, maximumFractionDigits: d }));
const CSS = `:host{display:block}ha-card{padding:16px;display:flex;flex-direction:column;gap:14px;height:100%;box-sizing:border-box}
.hd{display:flex;justify-content:space-between;align-items:center;gap:10px}
.t{font-size:16px;font-weight:500;display:flex;align-items:center;gap:8px}
.pill{font-size:12px;padding:3px 10px;border-radius:999px;display:flex;align-items:center;gap:6px;cursor:pointer;white-space:nowrap}
.pill i{width:7px;height:7px;border-radius:50%;background:currentColor}
.ok{background:rgba(29,158,117,.15);color:#1D9E75}.run{background:rgba(55,138,221,.15);color:#378ADD}.idle{background:var(--secondary-background-color);color:var(--secondary-text-color)}.bad{background:rgba(219,68,55,.15);color:#DB4437}.warn{background:rgba(239,159,39,.15);color:#C77C0E}
.hero{display:flex;align-items:flex-end;justify-content:space-between;gap:12px}
.big{font-size:36px;font-weight:500;line-height:1;cursor:pointer}.big small{font-size:15px;font-weight:400;color:var(--secondary-text-color);margin-left:4px}
.m{font-size:12px;color:var(--secondary-text-color)}
.yd{text-align:right;cursor:pointer}.yd b{font-size:20px;font-weight:500}
.bar{height:6px;border-radius:3px;background:var(--divider-color);overflow:hidden}.bar span{display:block;height:100%;border-radius:3px;transition:width .6s}
.sec{font-size:12px;color:var(--secondary-text-color);text-transform:uppercase;letter-spacing:.04em;margin-bottom:-6px}
.g4{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:8px}
.g3{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}
.g2{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
.roof{display:grid;grid-template-columns:minmax(220px,300px) 1fr;gap:18px;align-items:center}.rinfo{display:flex;flex-direction:column;gap:12px}@media(max-width:620px){.roof{grid-template-columns:1fr}}
.tile{background:var(--secondary-background-color);border-radius:12px;padding:10px 12px;display:flex;flex-direction:column;gap:6px;cursor:pointer;min-width:0}
.tile b{font-size:18px;font-weight:500}.tile b small{font-size:12px;font-weight:400;color:var(--secondary-text-color);margin-left:2px}
.chips{display:flex;flex-wrap:wrap;gap:6px}
.chip{font-size:12px;padding:4px 10px;border-radius:999px;display:flex;align-items:center;gap:6px;cursor:pointer;background:var(--secondary-background-color);color:var(--secondary-text-color)}
.chip ha-icon{--mdc-icon-size:16px}.chip.on{background:rgba(55,138,221,.15);color:#378ADD}.chip.w{background:rgba(239,159,39,.15);color:#C77C0E}.chip[hidden]{display:none}
.seg{display:flex;background:var(--secondary-background-color);border-radius:12px;padding:3px;gap:3px}
.seg button{flex:1;border:0;background:none;color:var(--primary-text-color);font:inherit;font-size:13px;padding:8px 6px;border-radius:9px;cursor:pointer;min-width:0}
.seg button.on{background:#378ADD;color:#fff}
.lbl{display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:6px}.lbl span{cursor:pointer}
.ctl{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:8px 0;border-top:1px solid var(--divider-color)}
.ctl .l{display:flex;align-items:center;gap:10px;cursor:pointer;min-width:0}.ctl ha-icon{color:var(--secondary-text-color)}.ctl .on ha-icon{color:#378ADD}
.sw{width:42px;height:24px;border-radius:12px;background:var(--divider-color);position:relative;cursor:pointer;flex:none;transition:background .2s}
.sw::after{content:"";position:absolute;top:3px;left:3px;width:18px;height:18px;border-radius:50%;background:#fff;transition:left .2s;box-shadow:0 1px 2px rgba(0,0,0,.3)}
.sw.on{background:#378ADD}.sw.on::after{left:21px}
.rng{display:flex;flex-direction:column;gap:4px;padding-top:8px;border-top:1px solid var(--divider-color)}
.rng .r{display:flex;justify-content:space-between;align-items:center}.rng .r span{cursor:pointer}
input[type=range]{width:100%;accent-color:#378ADD}
.set{border-top:1px solid var(--divider-color);padding-top:10px;display:flex;flex-direction:column;gap:12px}
.seth{display:flex;justify-content:space-between;align-items:center;cursor:pointer;font-size:14px;user-select:none}.seth ha-icon{color:var(--secondary-text-color);transition:transform .2s}
.set.closed .setb{display:none}.set:not(.closed) .seth .chev{transform:rotate(180deg)}
.setb{display:flex;flex-direction:column;gap:12px}
.ft{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:12px;color:var(--secondary-text-color);border-top:1px solid var(--divider-color);padding-top:10px}.ft span{cursor:pointer}
.top{display:flex;align-items:center;gap:16px}
.ring{position:relative;width:112px;height:112px;flex:none;cursor:pointer}
.ring svg{transform:rotate(-90deg)}.ring circle{fill:none;stroke-width:10}
.ring .c{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center}
.ring b{font-size:26px;font-weight:500;line-height:1}.ring span{font-size:11px;color:var(--secondary-text-color);margin-top:2px}
.sum{display:flex;flex-direction:column;gap:4px;min-width:0}.sum .h{font-size:15px;line-height:1.35}
.row{display:flex;flex-direction:column;gap:6px;cursor:pointer}
.rh{display:flex;justify-content:space-between;align-items:baseline;gap:8px}
.rh .n{display:flex;align-items:center;gap:8px;font-size:14px;flex-wrap:wrap}.rh ha-icon{--mdc-icon-size:20px}
.rh b{font-size:16px;font-weight:500;white-space:nowrap}
.trk{position:relative;height:8px;border-radius:4px;background:var(--divider-color);overflow:hidden}
.trk span{position:absolute;top:0;bottom:0;border-radius:4px;transition:all .6s}
.trk.mid::after{content:"";position:absolute;left:50%;top:-2px;bottom:-2px;width:2px;margin-left:-1px;background:var(--secondary-text-color);opacity:.5}
.sc{display:flex;justify-content:space-between;font-size:11px;color:var(--secondary-text-color)}`;

// ---------- Acoperiș: orientări, înclinare, precizia detecției ----------
const CARD = ["N", "NE", "E", "SE", "S", "SV", "V", "NV"];
const CARD_RO = { N: "nord", NE: "nord-est", E: "est", SE: "sud-est", S: "sud", SV: "sud-vest", V: "vest", NV: "nord-vest" };
const CARD_EN = { N: "north", NE: "north-east", E: "east", SE: "south-east", S: "south", SV: "south-west", V: "west", NV: "north-west" };
const dirName = (az) => (EN ? CARD_EN : CARD_RO)[dir(az)];
const dir = (az) => CARD[Math.round((((az % 360) + 360) % 360) / 45) % 8];
const esc = (x) => String(x ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
class HspRoofCard extends HTMLElement {
  setConfig(c) { this._cfg = c || {}; }
  getCardSize() { return 6; }
  setup() {}
  set hass(h) { const first = !this._h; this._h = h; const en = !String(h?.locale?.language || h?.language || "ro").toLowerCase().startsWith("ro"); const ch = en !== EN; EN = en; if (!first && ch) { this.build(); return; } if (first) { this.attachShadow({ mode: "open" }); this.build(); } }
  $(id) { return this.shadowRoot.getElementById(id); }
  html(x) { this.shadowRoot.innerHTML = `<style>${CSS}</style><ha-card>${x}</ha-card>`; }
  build() {
    clearInterval(this._t);
    this.html(`<div class="hd"><span class="t"><ha-icon icon="mdi:home-roof"></ha-icon>${tr("Acoperiș — orientarea panourilor", "Roof — panel orientation")}</span><span class="pill idle" id="src"><i></i><span id="srct">…</span></span></div>
<div class="roof"><div id="svg"></div><div class="rinfo"><div><div class="m">${tr("Precizia detecției", "Detection precision")}</div><div class="big" id="pr">–</div><div class="bar" style="margin-top:8px"><span id="prb"></span></div><div class="m" id="prm" style="margin-top:6px"></div></div><div id="pl" class="g2"></div><div class="m" id="note"></div></div></div>`);
    this._load();
    this._t = setInterval(() => this._load(), 10 * 60 * 1000);
  }
  disconnectedCallback() { clearInterval(this._t); this._t = null; }
  connectedCallback() { if (this._h && !this._t) { this._load(); this._t = setInterval(() => this._load(), 10 * 60 * 1000); } }
  async _load() {
    try { this._d = await this._h.callWS({ type: "huawei_solar_plus/roof" }); } catch (e) { this._d = null; }
    this.draw();
  }
  draw() {
    const d = this._d;
    if (!d || !d.planes?.length) { this.$("svg").innerHTML = ""; this.$("srct").textContent = tr("fără date", "no data"); this.$("note").textContent = tr("Nu există încă o prognoză cu panouri (prognoza inclusă sau Dynamic Battery).", "There is no forecast with panels yet (built-in forecast or Dynamic Battery)."); return; }
    const p = d.precision, pc = p == null ? 0 : p, col = pc >= 70 ? "#1D9E75" : pc >= 40 ? "#EF9F27" : "#DB4437";
    this.$("srct").textContent = d.source === "builtin" ? tr("prognoza inclusă", "built-in forecast") : "Dynamic Battery";
    this.$("pr").innerHTML = p == null ? "–" : p + "<small>%</small>";
    this.$("pr").style.color = p == null ? "" : col;
    const b = this.$("prb"); b.style.width = pc + "%"; b.style.background = col;
    const days = d.clear_days + (d.partly_clear_days ? tr(` (+${d.partly_clear_days} parțial)`, ` (+${d.partly_clear_days} partly)`) : "");
    this.$("prm").textContent = p == null
      ? tr(`Se învață: ${d.clear_days} din ${d.needed_days} zile senine necesare. Detecția se face în decursul mai multor zile însorite.`, `Learning: ${d.clear_days} of ${d.needed_days} clear days needed. Detection takes several sunny days.`)
      : tr(`din ${days} zile senine în ultimele 14`, `from ${days} clear days in the last 14`) + (d.shaded_hours?.length ? tr(" · umbră recunoscută la orele ", " · shade recognised at hours ") + `${d.shaded_hours.map((h) => { const t = new Date(); t.setUTCHours(+h, 0, 0, 0); return t.getHours(); }).sort((a, b) => a - b).join(", ")}` : "");
    this.$("pl").innerHTML = d.planes.map((q, i) => {
      const found = q.azimuth_found != null && (Math.abs(((q.azimuth_found - q.azimuth + 540) % 360) - 180) >= 15 || Math.abs(q.tilt_found - q.tilt) >= 10)
        ? `<div class="m" style="color:#C77C0E">${tr("detectat", "detected")}: ${Math.round(q.azimuth_found)}° ${dirName(q.azimuth_found)}, ${Math.round(q.tilt_found)}°</div>` : "";
      return `<div class="tile"><span class="m">${esc(q.name || (d.planes.length > 1 ? tr("Fața ", "Face ") + (i + 1) : tr("Panouri", "Panels")))} · ${nf(q.kwp, 1)} kWp</span>
<b>${Math.round(q.azimuth)}° <small>${dirName(q.azimuth)}</small></b><span class="m">${tr("înclinare", "tilt")} ${Math.round(q.tilt)}°${q.azimuth_pm != null ? ` · ±${Math.round(q.azimuth_pm)}°` : ""}</span>${found}</div>`;
    }).join("");
    const src = d.kwp_source === "optimizers" ? `${d.optimizers} ${tr("optimizatoare", "optimizers")}` : d.kwp_source === "inverter" ? tr("estimat din invertor", "estimated from inverter") : "";
    this.$("note").textContent = (d.source === "builtin" ? (d.learned ? tr("Orientarea e învățată din producția reală.", "The orientation is learned from real production.") : tr("Până la detecție: panouri spre sud, la 30°.", "Until detected: panels facing south, at 30°.")) : tr("Fețele și orientările setate în Dynamic Battery; detecția lui compară producția reală cu ele.", "Faces and orientations set in Dynamic Battery; its detection compares real production with them.")) + (src ? tr(` Puterea panourilor: ${nf(d.kwp, 1)} kWp (${src}).`, ` Panel power: ${nf(d.kwp, 1)} kWp (${src}).`) : "");
    this.$("svg").innerHTML = this.roofSvg(d.planes, pc / 100);
  }
  roofSvg(planes, conf) {
    // vedere de sus: nordul sus; fiecare față a acoperișului coboară spre azimutul ei
    const W = 280, C = 140, R = 124, op = (0.25 + 0.75 * conf).toFixed(2);
    const faces = planes.map((q, i) => {
      const n = Math.max(2, Math.min(36, Math.round(q.kwp / 0.45))), cols = Math.max(2, Math.ceil(Math.sqrt(n * 1.6))), rows = Math.ceil(n / cols);
      const fw = 124, fd = 40 + 26 * Math.cos((q.tilt * Math.PI) / 180), cw = (fw - 12) / cols, ch = (fd - 10) / rows;
      let cells = "";
      for (let k = 0; k < n; k++) { const x = -fw / 2 + 6 + (k % cols) * cw, y = 5 + Math.floor(k / cols) * ch; cells += `<rect x="${x + 1}" y="${y + 1}" width="${cw - 2}" height="${ch - 2}" rx="1.5" fill="#1f3b63" stroke="#5d8fd1" stroke-width=".6" opacity="${op}"/>`; }
      return `<g transform="translate(${C} ${C}) rotate(${q.azimuth - 180})"><rect x="${-fw / 2}" y="0" width="${fw}" height="${fd}" fill="${i % 2 ? "#8a5a44" : "#a0654b"}" stroke="#5b3a2c" stroke-width="1.2"/>${cells}
<line x1="0" y1="${fd + 4}" x2="0" y2="${fd + 18}" stroke="#EF9F27" stroke-width="2.5" marker-end="url(#ar)"/></g>`;
    }).join("");
    const ticks = ["N", "E", "S", EN ? "W" : "V"].map((t, i) => { const a = (i * 90 * Math.PI) / 180; return `<text x="${C + Math.sin(a) * (R + 4)}" y="${C - Math.cos(a) * (R + 4) + 4}" text-anchor="middle" font-size="12" font-weight="600" fill="${t === "N" ? "#DB4437" : "var(--secondary-text-color)"}">${t}</text>`; }).join("");
    return `<svg viewBox="0 0 ${W} ${W}" width="100%" style="max-width:300px" role="img" aria-label="${tr("Acoperiș cu panouri", "Roof with panels")}">
<defs><marker id="ar" markerWidth="8" markerHeight="8" refX="4" refY="4" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill="#EF9F27"/></marker></defs>
<circle cx="${C}" cy="${C}" r="${R - 8}" fill="none" stroke="var(--divider-color)" stroke-dasharray="3 4"/>${ticks}${faces}
<circle cx="${C}" cy="${C}" r="3" fill="#5b3a2c"/></svg>`;
  }
}

if (!customElements.get("huawei-solar-plus-roof-card")) customElements.define("huawei-solar-plus-roof-card", HspRoofCard);
window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === "huawei-solar-plus-roof-card"))
  window.customCards.push({ type: "huawei-solar-plus-roof-card", name: "Huawei Solar Plus — Roof", description: "Roof faces, orientation, tilt and detection precision." });
