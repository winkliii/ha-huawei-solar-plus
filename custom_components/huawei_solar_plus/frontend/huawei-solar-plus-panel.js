// Huawei Solar Plus — pagina „Fotovoltaic” din bara laterală.
// Cardurile (Azi, Putere acum, Invertor, Stație de încărcare) își găsesc singure entitățile
// integrării după tipul lor (translation_key), deci merg la orice instalare, oricum s-ar numi entitățile.
const PLATFORM = "huawei_solar_plus";

const nf = (x, d) => (isNaN(x) ? "–" : x.toLocaleString("ro-RO", { minimumFractionDigits: d, maximumFractionDigits: d }));
const pf = (w) =>
  isNaN(w)
    ? "–"
    : Math.abs(w) >= 1000
      ? nf(Math.abs(w) / 1000, 2) + " kW"
      : Math.round(Math.abs(w)).toLocaleString("ro-RO") + " W";

// ---------- prognoza de producție (altă integrare) ----------
// Ordinea: Dynamic Battery (prognoză cu învățare), Solcast, Forecast.Solar (se adună pe toate intrările).
const FORECASTS = [
  { p: "solar_forecast_free", name: "Dynamic Battery", today: "forecast_today", tom: "forecast_tomorrow", rem: "forecast_remaining_today", peak: "peak_forecast_today", peakt: "peak_time_today", cal: "calibration_factor" },
  { p: "solcast_solar", name: "Solcast", today: "total_kwh_forecast_today", tom: "total_kwh_forecast_tomorrow", rem: "forecast_remaining_today", peak: "peak_w_today", peakt: "peak_w_time_today" },
  { p: "forecast_solar", name: "Forecast.Solar", today: "energy_production_today", tom: "energy_production_tomorrow", rem: "energy_production_today_remaining", peakt: "power_highest_peak_time_today", sum: true },
  { p: "open_meteo_solar_forecast", name: "Open-Meteo Solar", today: "energy_production_today", tom: "energy_production_tomorrow", rem: "energy_production_today_remaining", sum: true },
  { p: "huawei_solar_plus", name: "Prognoză inclusă", today: "forecast_today", tom: "forecast_tomorrow", rem: "forecast_remaining_today", peak: "peak_forecast_today", peakt: "peak_time_today", cal: "calibration_factor" },
];
function resolveForecasts(hass) {
  const found = [];
  for (const f of FORECASTS) {
    const ids = {};
    for (const [id, e] of Object.entries(hass.entities || {})) {
      if (e.platform !== f.p || !hass.states[id]) continue;
      for (const k of ["today", "tom", "rem", "peak", "peakt", "cal"]) if (f[k] && e.translation_key === f[k]) (ids[k] = ids[k] || []).push(id);
    }
    if (ids.today) found.push({ ...f, ids });
  }
  return found;
}

// ---------- găsirea entităților ----------
function resolve(hass) {
  const byKey = {};
  for (const [id, e] of Object.entries(hass.entities || {})) {
    if (e.platform !== PLATFORM || !e.translation_key || e.hidden) continue;
    const dev = hass.devices?.[e.device_id];
    (byKey[e.translation_key] = byKey[e.translation_key] || []).push({ id, model: dev?.model || "", dev: e.device_id });
  }
  const first = (key, pred) => {
    const list = (byKey[key] || []).filter((x) => hass.states[x.id]);
    return (pred ? list.find(pred) : null)?.id || list[0]?.id || null;
  };
  const inv = (x) => /^SUN2000/i.test(x.model) && !/-P\d|W-P/i.test(x.model);
  const agg = (x) => x.model === "Batteries";
  const M = {
    // EMMA
    e_pv: first("pv_output_power"),
    e_load: first("load_power"),
    e_bat: first("battery_charge_discharge_power"),
    e_soc: first("state_of_capacity"),
    e_grid: first("active_power_built_in_energy") || first("active_power_external_energy") || first("feed_in_power"),
    d_pv: first("pv_yield_today"),
    d_load: first("consumption_today"),
    d_imp: first("supply_from_grid_today"),
    d_exp: first("feed_in_to_grid_today"),
    d_chg: first("energy_charged_today") || first("storage_current_day_charge_capacity", agg),
    d_dis: first("energy_discharged_today") || first("storage_current_day_discharge_capacity", agg),
    // invertor
    i_st: first("device_status", inv),
    i_p: first("input_power", inv),
    i_ac: first("active_power", inv),
    i_y: first("daily_yield_energy", inv),
    i_ab: first("line_voltage_a_b", inv),
    i_t: first("internal_temperature", inv),
    i_der: first("active_power_fixed_value_derating", inv),
    pv: Object.keys(byKey)
      .filter((k) => /^pv_\d\d_voltage$/.test(k))
      .sort()
      .map((k) => first(k, inv))
      .filter(Boolean),
    // baterii
    b_p: first("storage_charge_discharge_power", agg),
    b_soc: first("storage_state_of_capacity", agg),
    b_max: first("storage_maximum_charge_power", agg),
    b_chg: first("storage_maximum_charging_power", agg),
    b_bk: first("storage_backup_power_state_of_charge", agg),
    // contor
    m_p: first("active_power", (x) => /meter|DTSU|DDSU|YDS/i.test(x.model)),
    // stație
    c_st: first("charger_gun_work_status"),
  };
  M.c = {
    st: M.c_st,
    p: first("charger_gun_output_power"),
    ses: first("charger_session_energy"),
    veh: first("charger_vehicle_connected"),
    wait: first("charger_charging_wait_reason"),
    rated: first("charger_rated_power"),
    v: ["a", "b", "c"].map((f) => first(`charger_gun_phase_${f}_voltage`)),
    a: ["a", "b", "c"].map((f) => first(`charger_gun_phase_${f}_current`)),
    t: first("charger_temperature"),
    tc: first("charger_gun_temperature"),
    tot: first("charger_total_energy_charged") || first("charger_gun_total_energy_charged"),
    wifi: first("charger_wifi_signal_strength"),
    lock: first("charger_gun_lock_status"),
    meth: first("charger_charging_method"),
    mode: first("charger_gun_work_mode"),
    lockm: first("charger_gun_lock_control_mode"),
    sw: [
      [first("charger_single_three_phase_switch"), "mdi:sine-wave", "Comutare automată faze (1 / 3)"],
      [first("charger_dynamic_power_control"), "mdi:home-lightning-bolt", "Control dinamic după consumul casei"],
      [first("charger_random_delay_charging"), "mdi:timer-sand", "Pornire cu întârziere aleatoare"],
    ].filter((x) => x[0]),
    rg: [
      [first("charger_gun_max_current"), "Curent maxim de încărcare", "A"],
      [first("charger_surplus_power_start_threshold"), "Pornește de la surplus PV de", "kW"],
      [first("charger_max_power_from_grid"), "Putere maximă luată din rețea", "kW"],
      [first("charger_dynamic_power_threshold"), "Limită putere dinamică", "kW"],
      [first("charger_orderly_charging_power"), "Putere la încărcarea programată", "kW"],
    ].filter((x) => x[0]),
    brk: first("charger_main_breaker_capacity"),
    met: first("charger_meter_connect_status"),
    pmin: first("charger_min_charging_power"),
    pmax: first("charger_max_charging_power"),
  };
  M.fc = resolveForecasts(hass);
  return M;
}

// ---------- stil comun (același ca pe pagina Fotovoltaic) ----------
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

class Base extends HTMLElement {
  setup(M) { this.M = M; }
  set hass(h) { this._h = h; if (!this._b) { this._b = true; this.attachShadow({ mode: "open" }); this.build(); this.shadowRoot.querySelectorAll("[data-e]").forEach((el) => el.addEventListener("click", (ev) => { ev.stopPropagation(); if (el.dataset.e) this.more(el.dataset.e); })); } this.upd(); }
  s(e) { return e ? this._h.states[e] : undefined; }
  v(e) { return parseFloat(this.s(e)?.state); }
  more(e) { this.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId: e }, bubbles: true, composed: true })); }
  $(id) { return this.shadowRoot.getElementById(id); }
  html(x) { this.shadowRoot.innerHTML = `<style>${CSS}</style><ha-card>${x}</ha-card>`; }
}

// ---------- Azi ----------
class HspAzi extends Base {
  build() {
    const M = this.M, t = (id, e, n) => (e ? `<div class="tile" data-e="${e}"><span class="m">${n}</span><b id="${id}"></b></div>` : "");
    this.html(`<span class="t"><ha-icon icon="mdi:calendar-today"></ha-icon>Azi</span>
<div class="g4">${t("pv", M.d_pv || M.i_y, "Produs de panouri")}${t("ld", M.d_load, "Consum casă")}${t("im", M.d_imp, "Cumpărat din rețea")}${t("ex", M.d_exp, "Trimis în rețea")}${t("ch", M.d_chg, "Încărcat în baterie")}${t("ds", M.d_dis, "Descărcat din baterie")}</div>
<div class="m" id="au"></div>`);
  }
  upd() {
    const M = this.M, k = (id, e) => { const el = this.$(id); if (el) el.innerHTML = nf(this.v(e), 1) + "<small>kWh</small>"; };
    k("pv", M.d_pv || M.i_y); k("ld", M.d_load); k("im", M.d_imp); k("ex", M.d_exp); k("ch", M.d_chg); k("ds", M.d_dis);
    const pv = this.v(M.d_pv || M.i_y), ex = this.v(M.d_exp), ld = this.v(M.d_load), im = this.v(M.d_imp);
    const parts = [];
    if (pv > 0 && !isNaN(ex)) parts.push("autoconsum " + nf(Math.max(0, Math.min(100, ((pv - ex) / pv) * 100)), 0) + "% din producție");
    if (ld > 0 && !isNaN(im)) parts.push("casa acoperită " + nf(Math.max(0, Math.min(100, ((ld - im) / ld) * 100)), 0) + "% fără rețea");
    this.$("au").textContent = parts.join(" · ");
  }
}

// ---------- Putere acum ----------
class HspPutere extends Base {
  build() {
    const M = this.M, C = 2 * Math.PI * 46; this._C = C;
    const row = (id, e, icon, name, mid) => `<div class="row" data-e="${e || ""}"><div class="rh"><span class="n"><ha-icon icon="${icon}"></ha-icon><span>${name}</span><span class="m" id="${id}d"></span></span><b id="${id}v"></b></div><div class="trk${mid ? " mid" : ""}"><span id="${id}b"></span></div><div class="sc"><span id="${id}l"></span><span id="${id}r"></span></div></div>`;
    const soc = M.e_soc || M.b_soc;
    this.html(`<span class="t"><ha-icon icon="mdi:lightning-bolt"></ha-icon>Putere acum</span>
<div class="top">${soc ? `<div class="ring" data-e="${soc}"><svg width="112" height="112" viewBox="0 0 112 112"><circle cx="56" cy="56" r="46" stroke="var(--divider-color)"/><circle id="arc" cx="56" cy="56" r="46" stroke-linecap="round" stroke-dasharray="${C}" stroke-dashoffset="${C}" style="transition:stroke-dashoffset .6s,stroke .6s"/></svg><div class="c"><b id="soc"></b><span>baterie</span></div></div>` : ""}
<div class="sum"><div class="h" id="h"></div><div class="m" id="hs"></div></div></div>
${row("pv", M.e_pv || M.i_p, "mdi:solar-panel", "Panouri", false)}
${M.e_bat || M.b_p ? row("bat", M.e_bat || M.b_p, "mdi:home-battery", "Baterie", true) : ""}
${row("gr", M.m_p || M.e_grid || M.e_load, "mdi:transmission-tower", "Rețea", true)}
${M.e_load || (M.i_ac && M.m_p) ? row("ld", M.e_load || M.i_ac, "mdi:home-lightning-bolt", "Casa", false) : ""}`);
  }
  bar(id, w, max, mid, col) {
    const b = this.$(id + "b"); if (!b) return; const f = Math.min(1, Math.abs(w || 0) / (max || 1));
    if (!mid) { b.style.left = "0"; b.style.width = f * 100 + "%"; } else { const half = f * 50; b.style.width = half + "%"; b.style.left = (w < 0 ? 50 - half : 50) + "%"; }
    b.style.background = col;
  }
  upd() {
    const M = this.M;
    const pv = this.v(M.e_pv || M.i_p), bat = this.v(M.e_bat || M.b_p), ld = this.v(M.e_load);
    // rețea: pozitiv = trimite. Cu EMMA din bilanț (panouri − casă − încărcare baterie), altfel din contor.
    let gr = NaN;
    if (M.e_load && !isNaN(pv) && !isNaN(ld)) gr = pv - ld - (isNaN(bat) ? 0 : bat);
    else if (M.m_p) gr = this.v(M.m_p);
    // fără EMMA: casa = ieșirea AC a invertorului − ce trimite contorul în rețea
    const ldx = M.e_load ? ld : M.i_ac && M.m_p ? this.v(M.i_ac) - this.v(M.m_p) : NaN;
    const der = this.s(M.i_der), pvMax = parseFloat(der?.attributes?.max) || Math.max(5000, pv || 0), bMax = this.v(M.b_max) || 5000;
    const soc = this.v(M.e_soc || M.b_soc), a = this.$("arc");
    if (a) {
      const sc = soc >= 75 ? "#1D9E75" : soc >= 45 ? "#EF9F27" : soc >= 20 ? "#E8710A" : "#DB4437";
      this.$("soc").textContent = isNaN(soc) ? "–" : Math.round(soc) + "%"; a.style.stroke = sc; a.style.strokeDashoffset = this._C * (1 - Math.min(100, Math.max(0, soc || 0)) / 100);
    }
    const kw = (w) => nf(w / 1000, 1) + " kW";
    this.$("pvv").textContent = pf(pv); this.$("pvl").textContent = "0"; this.$("pvr").textContent = kw(pvMax); this.bar("pv", pv, pvMax, false, "#EF9F27");
    if (this.$("batv")) {
      const act = Math.abs(bat) >= 20; this.$("batv").textContent = act ? pf(bat) : "–";
      this.$("batd").textContent = !act ? "în repaus" : bat > 0 ? "se încarcă" : "se descarcă";
      this.$("batl").textContent = "descarcă " + kw(bMax); this.$("batr").textContent = "încarcă " + kw(bMax);
      this.bar("bat", bat, bMax, true, bat > 0 ? "#1D9E75" : "#E8710A");
    }
    const gAct = Math.abs(gr) >= 30; this.$("grv").textContent = gAct ? pf(gr) : "–"; this.$("grd").textContent = isNaN(gr) ? "" : !gAct ? "echilibru" : gr > 0 ? "trimite" : "ia din rețea";
    this.$("grl").textContent = "ia " + kw(pvMax); this.$("grr").textContent = "trimite " + kw(pvMax); this.bar("gr", gr, pvMax, true, gr > 0 ? "#378ADD" : "#DB4437");
    if (this.$("ldv")) { this.$("ldv").textContent = pf(ldx); this.$("ldl").textContent = "0"; this.$("ldr").textContent = kw(pvMax); this.bar("ld", ldx, pvMax, false, "#9B59B6"); }
    const pvOn = pv >= 50; let h;
    if (gr < -30 && !pvOn && !(bat < -20)) h = "Casa ia curent din rețea";
    else if (gr < -30) h = "Casa ia și din rețea " + pf(gr);
    else if (gr > 30) h = "Trimiți " + pf(gr) + " în rețea";
    else if (bat < -20) h = "Casa merge pe baterie";
    else if (pvOn) h = "Casa merge pe panouri";
    else h = "Totul e în repaus";
    this.$("h").textContent = h;
    const parts = []; if (pvOn) parts.push("panourile dau " + pf(pv)); if (bat > 20) parts.push("bateria se încarcă cu " + pf(bat)); if (bat < -20) parts.push("bateria dă " + pf(bat));
    this.$("hs").textContent = parts.length ? parts.join(", ").replace(/^./, (c) => c.toUpperCase()) : isNaN(soc) ? "" : "Bateria are " + Math.round(soc) + "%";
  }
}

// ---------- Invertor ----------
class HspInvertor extends Base {
  build() {
    const M = this.M;
    this.html(`<div class="hd"><span class="t"><ha-icon icon="mdi:solar-power-variant"></ha-icon>Invertor</span><span class="pill" id="st" data-e="${M.i_st || ""}"><i></i><span></span></span></div>
<div><div class="hero"><div data-e="${M.i_p || ""}"><div class="big" id="p"></div><div class="m">putere de la panouri acum</div></div><div class="yd" data-e="${M.i_y || ""}"><b id="y"></b><div class="m">produs azi</div></div></div>
<div class="bar" style="margin-top:10px"><span id="pb" style="background:linear-gradient(90deg,#EF9F27,#1D9E75)"></span></div></div>
${M.pv.length ? `<div class="sec">Șiruri panouri</div><div class="g3">${M.pv.map((e, i) => `<div class="tile" data-e="${e}"><span class="m">Șir PV ${i + 1}</span><b id="pv${i}"></b><div class="bar"><span id="pvb${i}" style="background:#EF9F27"></span></div></div>`).join("")}</div>` : ""}
<div class="g2">${M.i_ab ? `<div class="tile" data-e="${M.i_ab}"><span class="m">Tensiune rețea A-B</span><b id="ab"></b></div>` : ""}${M.i_t ? `<div class="tile" data-e="${M.i_t}"><span class="m">Temperatură internă</span><b id="t"></b><div class="bar"><span id="tb"></span></div></div>` : ""}</div>
${M.b_chg ? `<div class="rng"><div class="r"><span data-e="${M.b_chg}">Putere maximă încărcare baterie</span><b id="chgv"></b></div><input type="range" id="chg" min="0" max="7500" step="100"></div>` : ""}`);
    const c = this.$("chg");
    if (c) {
      c.addEventListener("input", () => { this._drag = true; this.$("chgv").textContent = nf(+c.value, 0) + " W"; });
      c.addEventListener("change", () => { this._drag = false; this._h.callService("number", "set_value", { entity_id: M.b_chg, value: +c.value }); });
    }
  }
  upd() {
    const M = this.M, st = this.s(M.i_st)?.state || "unavailable", pill = this.$("st");
    const ok = /on-grid|grid connected|normal/i.test(st), idle = /standby|stand-by|shutdown|off|no irradiation|initializ/i.test(st);
    pill.className = "pill " + (ok ? "ok" : idle ? "idle" : "bad"); pill.querySelector("span").textContent = st === "unavailable" ? "indisponibil" : st;
    const p = this.v(M.i_p), der = this.s(M.i_der), max = parseFloat(der?.attributes?.max) || 10000;
    this.$("p").innerHTML = isNaN(p) ? "–" : p >= 1000 ? nf(p / 1000, 2) + "<small>kW</small>" : nf(p, 0) + "<small>W</small>";
    this.$("pb").style.width = Math.min(100, Math.max(0, ((p || 0) / max) * 100)) + "%";
    this.$("y").textContent = nf(this.v(M.i_y), 2) + " kWh";
    M.pv.forEach((e, i) => { const v = this.v(e); this.$("pv" + i).innerHTML = nf(v, 1) + "<small>V</small>"; this.$("pvb" + i).style.width = Math.min(100, Math.max(0, ((v || 0) / 600) * 100)) + "%"; });
    if (this.$("ab")) this.$("ab").innerHTML = nf(this.v(M.i_ab), 1) + "<small>V</small>";
    if (this.$("t")) {
      const t = this.v(M.i_t), tc = t >= 65 ? "#DB4437" : t >= 50 ? "#EF9F27" : "#1D9E75";
      this.$("t").innerHTML = `<span style="color:${tc}">${nf(t, 1)}</span><small>°C</small>`; const tb = this.$("tb"); tb.style.width = Math.min(100, Math.max(0, ((t || 0) / 80) * 100)) + "%"; tb.style.background = tc;
    }
    const el = this.$("chg");
    if (el && !this._drag) {
      const s = this.s(M.b_chg), c = parseFloat(s?.state);
      if (s) { el.max = s.attributes.max ?? 7500; el.min = s.attributes.min ?? 0; el.disabled = s.state === "unavailable" || s.attributes.read_only; }
      if (!isNaN(c)) el.value = c; this.$("chgv").textContent = nf(c, 0) + " W";
    }
  }
}

// ---------- Stație de încărcare ----------
const ST_RO = { standby: "liberă", standby_plugged: "mașină conectată", scheduled_waiting: "așteaptă programarea", charging: "încarcă", charging_ended: "încărcare terminată", fault: "defect", orderly_waiting: "așteaptă la rând", upgrading: "se actualizează", charging_starting: "pornește încărcarea", alarm: "alarmă", green_power_waiting: "așteaptă surplus PV", green_power_charging: "încarcă din PV", unavailable: "indisponibilă", unknown: "necunoscut" };
const WAIT_RO = { waiting_for_ev: "așteaptă mașina", household_power_excessive: "consumul casei e prea mare", insufficient_green_power: "surplus PV prea mic", phase_switching: "comută fazele" };
const METH_RO = { immediate_charging: "imediat", scheduled_charging: "programat", next_trip_charging: "pentru următoarea plecare" };
const MODE_RO = { fast_charging: "Rapid", green_power_priority: "Prioritate PV" };
const LOCK_RO = { always_locked: "Mereu blocat", lock_during_charging: "Blocat la încărcare", lock_when_plugged: "Blocat când e conectat" };

class HspStatie extends Base {
  build() {
    const C = this.M.c;
    this.html(`<div class="hd"><span class="t"><ha-icon icon="mdi:ev-station"></ha-icon>Stație de încărcare</span><span class="pill" id="st" data-e="${C.st}"><i></i><span></span></span></div>
<div><div class="hero"><div><div class="big" id="p" data-e="${C.p || ""}"></div><div class="m">putere de încărcare acum</div></div><div class="yd" data-e="${C.ses || ""}"><b id="ses"></b><div class="m">sesiunea aceasta</div></div></div>
<div class="bar" style="margin-top:10px"><span id="pb" style="background:linear-gradient(90deg,#378ADD,#1D9E75)"></span></div></div>
<div class="chips"><span class="chip" id="veh" data-e="${C.veh || ""}"><ha-icon icon="mdi:car-electric"></ha-icon><span></span></span>
<span class="chip" id="lk" data-e="${C.lock || ""}"><ha-icon icon="mdi:lock"></ha-icon><span></span></span>
<span class="chip" id="mt" data-e="${C.meth || ""}"><ha-icon icon="mdi:calendar-clock"></ha-icon><span></span></span>
<span class="chip w" id="wt" data-e="${C.wait || ""}" hidden><ha-icon icon="mdi:timer-outline"></ha-icon><span></span></span></div>
<div class="sec">Faze</div>
<div class="g3">${["L1", "L2", "L3"].map((f, i) => `<div class="tile" data-e="${C.a[i] || ""}"><span class="m">${f} · <span id="v${i}"></span></span><b id="a${i}"></b></div>`).join("")}</div>
<div class="g2"><div class="tile" data-e="${C.t || ""}"><span class="m">Temperatură stație</span><b id="t"></b></div><div class="tile" data-e="${C.tot || ""}"><span class="m">Încărcat în total</span><b id="tot"></b></div></div>
${C.mode ? `<div><div class="lbl"><span class="m" data-e="${C.mode}">Mod de lucru</span></div><div class="seg" id="mode"></div></div>` : ""}
<div class="set closed" id="set"><div class="seth" id="seth"><span style="display:flex;align-items:center;gap:8px"><ha-icon icon="mdi:cog-outline"></ha-icon>Setări stație</span><ha-icon class="chev" icon="mdi:chevron-down"></ha-icon></div><div class="setb">
${C.lockm ? `<div><div class="lbl"><span class="m" data-e="${C.lockm}">Blocarea cablului</span></div><div class="seg" id="lockm"></div></div>` : ""}
<div class="g2"><div class="tile" data-e="${C.tc || ""}"><span class="m">Temperatură conector</span><b id="tc"></b></div><div class="tile" data-e="${C.wifi || ""}"><span class="m">Semnal Wi-Fi</span><b id="wifi"></b></div></div>
<div>${C.sw.map(([e, ic, n], i) => `<div class="ctl"><span class="l" id="swl${i}" data-e="${e}"><ha-icon icon="${ic}"></ha-icon><span>${n}</span></span><span class="sw" id="sw${i}"></span></div>`).join("")}</div>
${C.rg.map(([e, n], i) => `<div class="rng"><div class="r"><span data-e="${e}">${n}</span><b id="rgv${i}"></b></div><input type="range" id="rg${i}"></div>`).join("")}
<div class="ft"><span data-e="${C.rated || ""}" id="frt"></span><span data-e="${C.brk || ""}" id="fbr"></span><span data-e="${C.met || ""}" id="fmt"></span></div>
</div></div>`);
    const r = this.shadowRoot;
    this.$("seth").addEventListener("click", () => this.$("set").classList.toggle("closed"));
    C.sw.forEach(([e], i) => this.$("sw" + i).addEventListener("click", () => this._h.callService("switch", "toggle", { entity_id: e })));
    C.rg.forEach(([e, , u], i) => {
      const c = this.$("rg" + i);
      c.addEventListener("input", () => { this._drag = i; this.$("rgv" + i).textContent = nf(+c.value, u === "A" ? 0 : 1) + " " + u; });
      c.addEventListener("change", () => { this._drag = null; this._h.callService("number", "set_value", { entity_id: e, value: +c.value }); });
    });
    [["mode", C.mode], ["lockm", C.lockm]].forEach(([id, e]) => {
      const el = this.$(id); if (!el) return;
      el.addEventListener("click", (ev) => { const b = ev.target.closest("button"); if (b && !b.classList.contains("on")) this._h.callService("select", "select_option", { entity_id: e, option: b.dataset.o }); });
    });
  }
  seg(id, e, ro) {
    const el = this.$(id); if (!el) return; const s = this.s(e), opts = s?.attributes.options || [], k = opts.join("|");
    if (el.dataset.k !== k) { el.dataset.k = k; el.innerHTML = opts.map((o) => `<button data-o="${o}">${ro[o] || o}</button>`).join(""); }
    el.querySelectorAll("button").forEach((b) => b.classList.toggle("on", b.dataset.o === s?.state));
  }
  upd() {
    const C = this.M.c, st = this.s(C.st)?.state || "unavailable", pill = this.$("st");
    const cls = /charging$|charging_starting/.test(st) ? "run" : /fault|alarm|unavailable|unknown/.test(st) ? "bad" : /waiting|plugged|ended/.test(st) ? "warn" : st === "standby" ? "idle" : "ok";
    pill.className = "pill " + cls; pill.querySelector("span").textContent = ST_RO[st] || st;
    const p = this.v(C.p), pr = this.v(C.rated) || 7.4;
    this.$("p").innerHTML = nf(p, 2) + "<small>kW</small>"; this.$("pb").style.width = Math.min(100, Math.max(0, ((p || 0) / pr) * 100)) + "%";
    const ses = this.v(C.ses); this.$("ses").textContent = isNaN(ses) ? "–" : nf(ses, 2) + " kWh";
    const veh = this.s(C.veh)?.state === "on"; this.$("veh").classList.toggle("on", veh); this.$("veh").querySelector("span").textContent = veh ? "mașină conectată" : "nicio mașină";
    const lk = this.s(C.lock)?.state === "locked"; this.$("lk").classList.toggle("on", lk); this.$("lk").querySelector("ha-icon").setAttribute("icon", lk ? "mdi:lock" : "mdi:lock-open-variant"); this.$("lk").querySelector("span").textContent = lk ? "cablu blocat" : "cablu deblocat";
    const mt = this.s(C.meth)?.state; this.$("mt").querySelector("span").textContent = "pornire: " + (METH_RO[mt] || mt || "–");
    const w = this.s(C.wait)?.state, wt = this.$("wt"); wt.hidden = !w || ["none", "unavailable", "unknown", "0"].includes(w); wt.querySelector("span").textContent = WAIT_RO[w] || w;
    C.a.forEach((e, i) => { this.$("a" + i).innerHTML = nf(this.v(e), 1) + "<small>A</small>"; this.$("v" + i).textContent = nf(this.v(C.v[i]), 0) + " V"; });
    const tcol = (x) => (x >= 60 ? "#DB4437" : x >= 45 ? "#EF9F27" : "inherit");
    [["t", C.t], ["tc", C.tc]].forEach(([id, e]) => { const x = this.v(e); this.$(id).innerHTML = `<span style="color:${tcol(x)}">${nf(x, 1)}</span><small>°C</small>`; });
    this.$("tot").innerHTML = nf(this.v(C.tot), 1) + "<small>kWh</small>";
    const wf = this.v(C.wifi); this.$("wifi").innerHTML = !wf ? "<small>prin cablu / fără date</small>" : nf(wf, 0) + "<small>dBm</small>";
    this.seg("mode", C.mode, MODE_RO); this.seg("lockm", C.lockm, LOCK_RO);
    C.sw.forEach(([e], i) => { const on = this.s(e)?.state === "on"; this.$("sw" + i).classList.toggle("on", on); this.$("swl" + i).classList.toggle("on", on); });
    C.rg.forEach(([e, , u], i) => {
      if (this._drag === i) return; const s = this.s(e), el = this.$("rg" + i), v = parseFloat(s?.state);
      if (s) { el.min = s.attributes.min ?? 0; el.max = s.attributes.max ?? 100; el.step = s.attributes.step ?? 1; }
      if (!isNaN(v)) el.value = v; el.disabled = !s || s.state === "unavailable";
      this.$("rgv" + i).textContent = isNaN(v) ? "–" : nf(v, u === "A" ? 0 : 1) + " " + u;
    });
    this.$("frt").textContent = "Putere nominală " + nf(pr, 1) + " kW (" + nf(this.v(C.pmin), 1) + "–" + nf(this.v(C.pmax), 1) + " kW)";
    this.$("fbr").textContent = C.brk ? "Siguranță principală " + nf(this.v(C.brk), 0) + " A" : "";
    this.$("fmt").textContent = C.met ? "Contor extern: " + (this.s(C.met)?.state === "connected" ? "conectat" : "neconectat") : "";
  }
}

// ---------- Prognoză producție ----------
const DB_INSTALL = "https://my.home-assistant.io/redirect/hacs_repository/?owner=winkliii&repository=DynamicBattery&category=integration";
class HspPrognoza extends Base {
  build() {
    const M = this.M, f = M.fc[0];
    if (!f) {
      this.html(`<span class="t"><ha-icon icon="mdi:weather-sunny-alert"></ha-icon>Prognoză producție</span>
<div class="m" style="font-size:14px;line-height:1.5">Prognoza inclusă e oprită și nu ai altă prognoză. Pornește-o din opțiunile integrării (Prognoză producție → Automat) sau instalează <b>Dynamic Battery</b>: gratuită, P10 / P50 / P90 din Open-Meteo, învață din producția ta.</div>
<a href="${DB_INSTALL}" target="_blank" rel="noreferrer" style="align-self:flex-start;background:#378ADD;color:#fff;text-decoration:none;padding:8px 14px;border-radius:10px;font-size:14px">Instalează Dynamic Battery</a>`);
      return;
    }
    const one = (k) => f.ids[k]?.[0] || "";
    this.html(`<div class="hd"><span class="t"><ha-icon icon="mdi:weather-partly-cloudy"></ha-icon>Prognoză producție</span><span class="pill ok" data-e="${one("today")}"><i></i><span>${f.name}</span></span></div>
<div><div class="hero"><div data-e="${M.d_pv || M.i_y || ""}"><div class="big" id="pr"></div><div class="m" id="prm">produs azi</div></div><div class="yd" data-e="${one("today")}"><b id="fc"></b><div class="m">prognoză azi</div></div></div>
<div class="bar" style="margin-top:10px"><span id="fb" style="background:linear-gradient(90deg,#EF9F27,#1D9E75)"></span></div></div>
<div class="g3"><div class="tile" data-e="${one("rem")}"><span class="m">Rămas azi</span><b id="rem"></b></div><div class="tile" data-e="${one("tom")}"><span class="m">Mâine</span><b id="tom"></b></div><div class="tile" data-e="${one("peak") || one("peakt")}"><span class="m">Vârf azi</span><b id="pk"></b></div></div>
<div class="m" id="src"></div>`);
  }
  sumOf(f, k) { const l = f.ids[k] || []; if (!l.length) return NaN; const vals = l.map((id) => this.v(id)).filter((x) => !isNaN(x)); if (!vals.length) return NaN; return f.sum ? vals.reduce((a, b) => a + b, 0) : vals[0]; }
  upd() {
    const M = this.M, f = M.fc[0]; if (!f) return;
    const pr = this.v(M.d_pv || M.i_y), fc = this.sumOf(f, "today");
    this.$("pr").innerHTML = nf(pr, 1) + "<small>kWh</small>";
    this.$("fc").textContent = nf(fc, 1) + " kWh";
    this.$("fb").style.width = Math.min(100, Math.max(0, fc > 0 ? ((pr || 0) / fc) * 100 : 0)) + "%";
    this.$("prm").textContent = fc > 0 && !isNaN(pr) ? "produs azi · " + nf(Math.min(999, (pr / fc) * 100), 0) + "% din prognoză" : "produs azi";
    this.$("rem").innerHTML = nf(this.sumOf(f, "rem"), 1) + "<small>kWh</small>";
    this.$("tom").innerHTML = nf(this.sumOf(f, "tom"), 1) + "<small>kWh</small>";
    const pk = this.sumOf(f, "peak"), pt = this.s(f.ids.peakt?.[0])?.state, t = pt && !isNaN(Date.parse(pt)) ? new Date(pt).toLocaleTimeString("ro-RO", { hour: "2-digit", minute: "2-digit" }) : "";
    this.$("pk").innerHTML = (isNaN(pk) ? "" : pf(pk) + " ") + (t ? `<small>la ${t}</small>` : isNaN(pk) ? "–" : "");
    const bits = [];
    const cal = this.v(f.ids.cal?.[0]);
    if (!isNaN(cal)) bits.push("corecție învățată din producția ta ×" + nf(cal, 2));
    const others = M.fc.slice(1).map((o) => o.name + " " + nf(this.sumOf(o, "today"), 1)).filter((x) => !/–$/.test(x));
    if (others.length) bits.push("altele azi: " + others.join(" · ") + " kWh");
    this.$("src").textContent = bits.join(" · ");
  }
}

// ---------- Acoperiș: orientări, înclinare, precizia detecției ----------
const CARD = ["N", "NE", "E", "SE", "S", "SV", "V", "NV"];
const CARD_RO = { N: "nord", NE: "nord-est", E: "est", SE: "sud-est", S: "sud", SV: "sud-vest", V: "vest", NV: "nord-vest" };
const dir = (az) => CARD[Math.round((((az % 360) + 360) % 360) / 45) % 8];
const esc = (x) => String(x ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
class HspAcoperis extends Base {
  build() {
    this.html(`<div class="hd"><span class="t"><ha-icon icon="mdi:home-roof"></ha-icon>Acoperiș — orientarea panourilor</span><span class="pill idle" id="src"><i></i><span id="srct">…</span></span></div>
<div class="roof"><div id="svg"></div><div class="rinfo"><div><div class="m">Precizia detecției</div><div class="big" id="pr">–</div><div class="bar" style="margin-top:8px"><span id="prb"></span></div><div class="m" id="prm" style="margin-top:6px"></div></div><div id="pl" class="g2"></div><div class="m" id="note"></div></div></div>`);
    this._load();
    this._t = setInterval(() => this._load(), 10 * 60 * 1000);
  }
  disconnectedCallback() { clearInterval(this._t); }
  async _load() {
    try { this._d = await this._h.callWS({ type: "huawei_solar_plus/roof" }); } catch (e) { this._d = null; }
    this.draw();
  }
  upd() {}
  draw() {
    const d = this._d;
    if (!d || !d.planes?.length) { this.$("svg").innerHTML = ""; this.$("srct").textContent = "fără date"; this.$("note").textContent = "Nu există încă o prognoză cu panouri (prognoza inclusă sau Dynamic Battery)."; return; }
    const p = d.precision, pc = p == null ? 0 : p, col = pc >= 70 ? "#1D9E75" : pc >= 40 ? "#EF9F27" : "#DB4437";
    this.$("srct").textContent = d.source === "builtin" ? "prognoza inclusă" : "Dynamic Battery";
    this.$("pr").innerHTML = p == null ? "–" : p + "<small>%</small>";
    this.$("pr").style.color = p == null ? "" : col;
    const b = this.$("prb"); b.style.width = pc + "%"; b.style.background = col;
    const days = d.clear_days + (d.partly_clear_days ? ` (+${d.partly_clear_days} parțial)` : "");
    this.$("prm").textContent = p == null
      ? `Se învață: ${d.clear_days} din ${d.needed_days} zile senine necesare. Detecția se face în decursul mai multor zile însorite.`
      : `din ${days} zile senine în ultimele 14` + (d.shaded_hours?.length ? ` · umbră recunoscută la orele ${d.shaded_hours.map((h) => { const t = new Date(); t.setUTCHours(+h, 0, 0, 0); return t.getHours(); }).sort((a, b) => a - b).join(", ")}` : "");
    this.$("pl").innerHTML = d.planes.map((q, i) => {
      const found = q.azimuth_found != null && (Math.abs(((q.azimuth_found - q.azimuth + 540) % 360) - 180) >= 15 || Math.abs(q.tilt_found - q.tilt) >= 10)
        ? `<div class="m" style="color:#C77C0E">detectat: ${Math.round(q.azimuth_found)}° ${CARD_RO[dir(q.azimuth_found)]}, ${Math.round(q.tilt_found)}°</div>` : "";
      return `<div class="tile"><span class="m">${esc(q.name || (d.planes.length > 1 ? "Fața " + (i + 1) : "Panouri"))} · ${nf(q.kwp, 1)} kWp</span>
<b>${Math.round(q.azimuth)}° <small>${CARD_RO[dir(q.azimuth)]}</small></b><span class="m">înclinare ${Math.round(q.tilt)}°${q.azimuth_pm != null ? ` · ±${Math.round(q.azimuth_pm)}°` : ""}</span>${found}</div>`;
    }).join("");
    const src = d.kwp_source === "optimizers" ? `${d.optimizers} optimizatoare` : d.kwp_source === "inverter" ? "estimat din invertor" : "";
    this.$("note").textContent = (d.source === "builtin" ? (d.learned ? "Orientarea e învățată din producția reală." : "Până la detecție: panouri spre sud, la 30°.") : "Fețele și orientările setate în Dynamic Battery; detecția lui compară producția reală cu ele.") + (src ? ` Puterea panourilor: ${nf(d.kwp, 1)} kWp (${src}).` : "");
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
    const ticks = ["N", "E", "S", "V"].map((t, i) => { const a = (i * 90 * Math.PI) / 180; return `<text x="${C + Math.sin(a) * (R + 4)}" y="${C - Math.cos(a) * (R + 4) + 4}" text-anchor="middle" font-size="12" font-weight="600" fill="${t === "N" ? "#DB4437" : "var(--secondary-text-color)"}">${t}</text>`; }).join("");
    return `<svg viewBox="0 0 ${W} ${W}" width="100%" style="max-width:300px" role="img" aria-label="Acoperiș cu panouri">
<defs><marker id="ar" markerWidth="8" markerHeight="8" refX="4" refY="4" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill="#EF9F27"/></marker></defs>
<circle cx="${C}" cy="${C}" r="${R - 8}" fill="none" stroke="var(--divider-color)" stroke-dasharray="3 4"/>${ticks}${faces}
<circle cx="${C}" cy="${C}" r="3" fill="#5b3a2c"/></svg>`;
  }
}

for (const [n, c] of [["hsp-acoperis", HspAcoperis], ["hsp-prognoza", HspPrognoza], ["hsp-azi", HspAzi], ["hsp-putere", HspPutere], ["hsp-invertor", HspInvertor], ["hsp-statie", HspStatie]]) {
  if (!customElements.get(n)) customElements.define(n, c);
}

// ---------- pagina ----------
const PANEL_CSS = `:host{display:block;min-height:100vh;background:var(--primary-background-color);color:var(--primary-text-color)}
.toolbar{height:var(--header-height,56px);display:flex;align-items:center;gap:8px;padding:0 12px;background:var(--app-header-background-color,var(--primary-background-color));color:var(--app-header-text-color,var(--primary-text-color));border-bottom:var(--app-header-border-bottom,none);font-size:20px;position:sticky;top:0;z-index:2}
.wrap{max-width:1400px;margin:0 auto;padding:16px;display:grid;grid-template-columns:repeat(auto-fill,minmax(340px,1fr));gap:16px;align-items:start}
.full{grid-column:1/-1}
.empty{padding:32px;text-align:center;color:var(--secondary-text-color)}`;

class HuaweiSolarPlusPanel extends HTMLElement {
  set narrow(v) { this._narrow = v; if (this._menu) this._menu.narrow = v; }
  set panel(p) { this._panel = p; }
  set hass(h) {
    this._h = h;
    if (!this._root) {
      this._root = this.attachShadow({ mode: "open" });
      this._root.innerHTML = `<style>${PANEL_CSS}</style><div class="toolbar"><ha-menu-button></ha-menu-button><span id="title"></span></div><div class="wrap" id="wrap"></div>`;
      this._menu = this._root.querySelector("ha-menu-button");
      this._menu.narrow = this._narrow;
    }
    this._menu.hass = h;
    this._root.getElementById("title").textContent = this._panel?.title || "Fotovoltaic";
    // Reface cardurile doar când se schimbă setul de entități (o entitate nouă / scoasă).
    const sig = Object.keys(h.entities || {}).filter((k) => h.entities[k].platform === PLATFORM).length + "|" + Object.keys(h.states).length;
    if (sig !== this._sig) { this._sig = sig; this._render(); }
    for (const c of this._cards || []) c.hass = h;
  }
  _render() {
    const M = resolve(this._h), wrap = this._root.getElementById("wrap");
    wrap.innerHTML = ""; this._cards = [];
    const add = (tag, full) => { const el = document.createElement(tag); el.setup(M); if (full) el.classList.add("full"); wrap.appendChild(el); this._cards.push(el); };
    if (M.d_pv || M.i_y) add("hsp-azi", true);
    if (M.e_pv || M.i_p) add("hsp-putere");
    if (M.i_st || M.i_p) add("hsp-invertor");
    add("hsp-prognoza");
    if (M.c.st) add("hsp-statie");
    add("hsp-acoperis", true);
    if (!this._cards.length) wrap.innerHTML = `<div class="empty full">Nu am găsit încă entități Huawei Solar Plus. Așteaptă prima citire a dispozitivelor.</div>`;
  }
}
if (!customElements.get("huawei-solar-plus-panel")) customElements.define("huawei-solar-plus-panel", HuaweiSolarPlusPanel);
