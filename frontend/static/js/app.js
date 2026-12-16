"use strict";
const $ = s => document.querySelector(s);
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
let me = null, timer = null, charts = [], seq = 0, known = null;
if (window.Chart) { Chart.defaults.color = "#8497b8"; Chart.defaults.borderColor = "#1b2a47"; }
let ctl = (() => { try { return localStorage.getItem("sh360.ctl") === "auto" ? "auto" : "manual"; } catch (e) { return "manual"; } })();
const paintCtl = () => document.querySelectorAll("#ctl [data-ctl]").forEach(b => b.classList.toggle("on", b.dataset.ctl === ctl));
function setCtl(v) { ctl = v; try { localStorage.setItem("sh360.ctl", v); } catch (e) {} if (AUTO) AUTO.abort = true; paintCtl(); render(); }
const sleep = ms => new Promise(r => setTimeout(r, ms));
let AUTO = null, liveTimer = null;
const stage = (title, scn) => `<section class="box stage"><div class="stage-h"><h2>${title}</h2><span class="live">EN DIRECT</span></div>${scn}</section>`;
const stepsHTML = () => AUTO ? `${AUTO.steps.map(s => `<li class="${s.s}"><i class="bi bi-${s.s === "run" ? "arrow-repeat" : s.s === "ok" ? "check-circle-fill" : s.s === "ko" ? "x-circle-fill" : "circle"}"></i>${esc(s.t)}</li>`).join("")}` : "";
function autoPaint() { const el = $("#autosteps"); if (el) el.innerHTML = stepsHTML(); const b = $("#autogo"); if (b) b.disabled = !!AUTO?.busy; const s = $("#autostop"); if (s) s.classList.toggle("d-none", !AUTO?.busy); }
async function sceneRefresh() {
  const [p, arg] = route(); if (!document.querySelector(".scene") || !me) return;
  try {
    if (p === "room") Scene.mount("room" + arg, Scene.roomState(await api("/rooms/" + encodeURIComponent(arg))));
    else if (p === "zone") Scene.mount("z" + arg, Scene.zoneState(await api("/zones/" + arg), arg));
  } catch (e) { /* prochain cycle */ }
}
async function runScenario(steps) {
  if (AUTO?.busy) return toast("Un scénario est déjà en cours", true);
  AUTO = {busy: true, abort: false, steps: steps.map(s => ({t: s.t, s: "todo"}))}; autoPaint();
  for (let i = 0; i < steps.length && !AUTO.abort; i++) {
    AUTO.steps[i].s = "run"; autoPaint();
    try { await steps[i].run?.(); await sceneRefresh(); AUTO.steps[i].s = "ok"; }
    catch (e) { AUTO.steps[i].s = "ko"; AUTO.steps[i].t += " : " + e.message; autoPaint(); toast(e.message, true); break; }
    autoPaint(); await sleep(steps[i].wait ?? 1300);
  }
  AUTO.busy = false; autoPaint(); render(true);
}
const roomSteps = (n, card) => {
  const sim = (type, value) => api(`/simulation/rooms/${n}`, "POST", {type, value});
  return [
    {t: "Initialisation : porte fermée, aucun mouvement", run: async () => { await sim("door", false).catch(() => {}); await sim("motion", false).catch(() => {}); }, wait: 700},
    {t: `Carte ${card} présentée au lecteur RFID`, run: async () => { Scene.swipe(); const r = await api(`/simulation/rooms/${n}`, "POST", {type: "card", card_id: card}); if (!r.granted) throw new Error("accès refusé (" + r.reason + ")"); }, wait: 2300},
    {t: "Carte valide : la serrure se déverrouille", wait: 1200},
    {t: "Le client ouvre la porte", run: () => sim("door", true), wait: 1600},
    {t: "Il entre : mouvement détecté, la lampe s'allume", run: () => sim("motion", true), wait: 2600},
    {t: "La porte se referme", run: () => sim("door", false), wait: 1600},
    {t: "Séjour dans la chambre…", wait: 5000},
    {t: "Plus de mouvement : la lampe s'éteint", run: () => sim("motion", false), wait: 1200},
  ];
};
const zoneSteps = code => {
  const sim = (type, value) => api(`/simulation/zones/${code}`, "POST", {type, value});
  return code === "restaurant" ? [
    {t: "Initialisation : zone au repos (22 °C, pas de fumée)", run: async () => { await sim("smoke", false).catch(() => {}); await sim("temp", 22).catch(() => {}); await sim("motion", false).catch(() => {}); }, wait: 800},
    {t: "Un client entre : mouvement détecté, lumière allumée", run: () => sim("motion", true), wait: 2400},
    {t: "La salle chauffe (29 °C) : la climatisation démarre", run: () => sim("temp", 29), wait: 3200},
    {t: "Départ de fumée en cuisine", run: () => sim("smoke", true), wait: 4000},
    {t: "Fumée dissipée : alerte close, sirène arrêtée", run: () => sim("smoke", false), wait: 2000},
    {t: "La salle refroidit (23 °C) : la climatisation s'arrête", run: () => sim("temp", 23), wait: 2600},
    {t: "Le client part : lumière éteinte", run: () => sim("motion", false), wait: 1200},
  ] : [
    {t: "Initialisation : bassin à 100 cm, eau à 27 °C", run: async () => { await sim("smoke", false).catch(() => {}); await sim("temp", 27).catch(() => {}); await sim("level", 100).catch(() => {}); await sim("motion", false).catch(() => {}); }, wait: 800},
    {t: "Un nageur entre : mouvement détecté, éclairage allumé", run: () => sim("motion", true), wait: 2600},
    {t: "Eau trop chaude (32 °C) : voyant d'avertissement", run: () => sim("temp", 32), wait: 3000},
    {t: "Niveau d'eau bas (20 cm) : alerte", run: () => sim("level", 20), wait: 3200},
    {t: "Fumée dans le local technique : sirène", run: () => sim("smoke", true), wait: 3800},
    {t: "Fumée dissipée : sirène arrêtée", run: () => sim("smoke", false), wait: 1800},
    {t: "Remise à niveau (100 cm) et eau refroidie (27 °C)", run: async () => { await sim("level", 100); await sim("temp", 27); }, wait: 2800},
    {t: "Fin de baignade : éclairage éteint", run: () => sim("motion", false), wait: 1200},
  ];
};
const noSim = `<p class="modehint mb-0">Le pilotage automatique par scénario n'est disponible qu'en mode SIMULATION. En mode Packet Tracer, les équipements réagissent aux vrais capteurs.</p>`;
const autoStepsBox = () => `<ul class="steps" id="autosteps">${stepsHTML()}</ul>`;

async function api(path, method = "GET", body) {
  const res = await fetch("/api" + path, {method, headers: {"Content-Type": "application/json", "X-Requested-With": "SmartHotel"},
    body: body ? JSON.stringify(body) : undefined});
  const data = await res.json().catch(() => ({}));
  if (res.status === 401 && path !== "/auth/login") { showLogin(); }
  if (!res.ok) throw new Error(Array.isArray(data.detail) ? data.detail.map(d => d.loc.at(-1) + " : " + d.msg).join(" ; ") : data.detail || "Erreur " + res.status);
  return data;
}
function toast(msg, bad) { const d = document.createElement("div"); d.textContent = msg; if (bad) d.className = "bad"; $("#toast").append(d); setTimeout(() => d.remove(), 5000); }
async function act(fn, okMsg) { try { const r = await fn(); toast(r?.message || okMsg || "Enregistré"); render(); } catch (e) { toast(e.message, true); } }
const admin = () => me.role === "Administrator";
const when = v => v ? new Date(v).toLocaleString("fr-FR") : "—";
const pill = (text, cls = "") => `<span class="pill ${cls}">${esc(text)}</span>`;
const state = (v, yes, no, yc = "info", nc = "") => v === true ? pill(yes, yc) : v === false ? pill(no, nc) : pill("Inconnu", "warn");
const conn = c => c === "online" ? pill("En ligne", "good") : c === "offline" ? pill("Hors ligne", "bad") : pill("Sans connexion");
const rfid = v => v === "valid" ? pill("Valide", "good") : v === "invalid" ? pill("Refusé", "bad") : v === "waiting" ? pill("En attente") : pill("Inconnu", "warn");
const table = (head, rows) => `<div class="scroll"><table class="table"><thead><tr>${head.map(h => `<th>${h}</th>`).join("")}</tr></thead><tbody>${rows.join("") || `<tr><td colspan="${head.length}" class="text-secondary">Aucune donnée</td></tr>`}</tbody></table></div>`;
const tr = cells => `<tr>${cells.map(c => `<td>${c}</td>`).join("")}</tr>`;
const KEY = {motion: "motion", smoke: "smoke", temp: "temp", level: "level", light: "on", ac: "on", siren: "on", warning: "on"};
const ZI = {motion: "person-walking", light: "lightbulb", temp: "thermometer-half", ac: "snow", smoke: "cloud-haze2", siren: "megaphone", level: "water", warning: "exclamation-triangle"};
const ZL = {motion: "Détecteur de mouvement", light: "Éclairage", temp: "Capteur de température", ac: "Climatisation", smoke: "Détecteur de fumée", siren: "Sirène", level: "Capteur de niveau d'eau", warning: "Voyant d'avertissement"};
const ACT = ["light", "ac", "siren", "warning"];
const dur = s => s < 60 ? s + " s" : s < 3600 ? Math.floor(s / 60) + " min" : Math.floor(s / 3600) + " h " + Math.floor(s % 3600 / 60) + " min";
const btn = (label, action, data = "", cls = "btn-outline-primary") => `<button class="btn btn-sm ${cls}" data-act="${action}" ${data}>${label}</button>`;

/* ---------- formulaire générique ---------- */
function form(title, fields, submit) {
  const d = $("#dlg");
  d.innerHTML = `<form method="dialog"><h2>${esc(title)}</h2>${fields.map(f => {
    if (f.type === "select") return `<label class="form-label mt-2">${f.label}</label><select class="form-select" name="${f.name}">${f.options.map(([v, t]) => `<option value="${esc(v)}" ${String(v) === String(f.value ?? "") ? "selected" : ""}>${esc(t)}</option>`).join("")}</select>`;
    if (f.type === "checkbox") return `<label class="form-check mt-3"><input class="form-check-input" type="checkbox" name="${f.name}" ${f.value ? "checked" : ""}> ${f.label}</label>`;
    return `<label class="form-label mt-2">${f.label}</label><input class="form-control" name="${f.name}" type="${f.type || "text"}" ${f.type === "number" ? 'step="any"' : ""} value="${esc(f.value)}" ${f.required ? "required" : ""}>`;
  }).join("")}<div class="d-flex gap-2 justify-content-end mt-3"><button type="button" class="btn btn-light" id="cancel">Annuler</button><button class="btn btn-primary">Valider</button></div></form>`;
  d.querySelector("#cancel").onclick = () => d.close();
  d.querySelector("form").onsubmit = async e => {
    e.preventDefault();
    const values = {};
    fields.forEach(f => { const el = e.target.elements[f.name]; values[f.name] = f.type === "checkbox" ? el.checked : el.value; });
    try { await submit(values); d.close(); toast("Enregistré"); render(); } catch (err) { toast(err.message, true); }
  };
  d.showModal();
}
const num = v => v === "" || v == null ? null : Number(v);

/* ---------- connexion ---------- */
function showLogin() {
  clearInterval(timer); clearInterval(liveTimer); $("#shell").classList.add("d-none");
  const a = $("#auth"); a.classList.remove("d-none");
  a.innerHTML = `<form class="box"><h1>SmartHotel 360</h1><p class="text-secondary small">Intelligent Hotel Management System</p>
    <input class="form-control mb-2" name="username" placeholder="Utilisateur" required autocomplete="username">
    <input class="form-control mb-3" name="password" type="password" placeholder="Mot de passe" required autocomplete="current-password">
    <button class="btn btn-primary w-100">Se connecter</button><p class="text-danger small mt-2" id="err"></p></form>`;
  a.querySelector("form").onsubmit = async e => {
    e.preventDefault();
    try { me = await api("/auth/login", "POST", {username: e.target.username.value, password: e.target.password.value}); start(); }
    catch (err) { $("#err").textContent = err.message; }
  };
}
function showPassword() {
  const a = $("#auth"); a.classList.remove("d-none"); $("#shell").classList.add("d-none");
  a.innerHTML = `<form class="box"><h2>Changez le mot de passe temporaire</h2>
    <input class="form-control mb-2" name="current" type="password" placeholder="Mot de passe actuel" required>
    <input class="form-control mb-2" name="new" type="password" placeholder="Nouveau (10 caractères minimum)" minlength="10" required>
    <input class="form-control mb-3" name="again" type="password" placeholder="Confirmez" required>
    <button class="btn btn-primary w-100">Enregistrer</button><p class="text-danger small mt-2" id="err"></p></form>`;
  a.querySelector("form").onsubmit = async e => {
    e.preventDefault(); const f = e.target.elements;
    if (f.new.value !== f.again.value) return $("#err").textContent = "Les deux saisies diffèrent";
    try { me = await api("/auth/password", "POST", {current: f.current.value, new: f.new.value}); start(); }
    catch (err) { $("#err").textContent = err.message; }
  };
}

/* ---------- navigation ---------- */
const PAGES = [["dashboard","Dashboard","speedometer2"],["rooms","Chambres","door-closed"],["zone/restaurant","Restaurant","cup-hot"],["zone/pool","Piscine","water"],["alerts","Alertes","bell"],["rfid","Accès RFID","credit-card-2-front"],
  ["devices","Équipements IoT","cpu"],["rules","Règles d'automatisation","lightning-charge"],["history","Historique","clock-history"],
  ["network","Réseau","diagram-3"],["settings","Réglages","gear"]];
const ZN = {restaurant: "Restaurant", pool: "Piscine"};
const route = () => (location.hash.slice(2) || "dashboard").split("/");

function start() {
  if (me.must_change_password) return showPassword();
  $("#auth").classList.add("d-none"); $("#shell").classList.remove("d-none");
  $("#who").textContent = `${me.username} · ${me.role}`;
  $("#nav").innerHTML = PAGES.map(([id, label, icon]) => `<a href="#/${id}" data-page="${id}"><i class="bi bi-${icon}"></i>${label}</a>`).join("");
  known = null; paintCtl(); render(); pollAlerts(); clearInterval(timer); clearInterval(liveTimer); liveTimer = setInterval(sceneRefresh, 1500);
  timer = setInterval(() => {
    const [p] = route();
    pollAlerts();
    if (!AUTO?.busy && ["dashboard","rooms","room","devices","zone","alerts"].includes(p) && !$("#dlg").open && !["INPUT","SELECT"].includes(document.activeElement?.tagName)) render(true);
  }, 3000);
}
async function render(silent) {
  const [page, arg] = route(), mine = ++seq;
  const key = page === "room" ? "rooms" : page === "zone" ? "zone/" + arg : page;
  document.querySelectorAll("#nav a").forEach(a => a.classList.toggle("active", a.dataset.page === key));
  $("#title").textContent = page === "room" ? `Room ${arg}` : (PAGES.find(p => p[0] === key) || PAGES[0])[1];
  try {
    const mode = await api("/mode");
    const view = await (VIEWS[page] || VIEWS.dashboard)(arg);
    if (mine !== seq) return;
    // Rafraîchissement automatique : ne jamais remplacer la page pendant une saisie ou un formulaire.
    if (silent && ($("#dlg").open || ["INPUT", "SELECT"].includes(document.activeElement?.tagName))) return;
    const m = $("#mode"); m.textContent = mode.label;
    m.className = "mode " + (mode.mode === "simulation" ? "simulation" : mode.label.endsWith("DISCONNECTED") ? "down" : "up");
    charts.forEach(c => c.destroy()); charts = [];
    $("#view").innerHTML = view.html; view.after?.(silent);
  } catch (e) { if (!silent) toast(e.message, true); }
}
function chart(id, type, labels, data, label, colors, animate) {
  charts.push(new Chart($(id), {type, data: {labels, datasets: [{label, data, backgroundColor: colors, borderColor: type === "line" ? "#38d6ff" : "#0d1628", tension: .3}]},
    options: {maintainAspectRatio: false, animation: animate ? {} : false, plugins: {legend: {display: type === "doughnut"}}, scales: type === "doughnut" ? {} : {y: {beginAtZero: true}}}}));
}

function chartXY(id, pts, label, lines, animate) {
  const now = Date.now(), min = now - 24 * 3600e3;
  const data = pts.map(p => ({x: new Date(p.t).getTime(), y: p.v}));
  const guide = ([name, y], i) => ({label: `${name} (${y})`, data: [{x: min, y}, {x: now, y}], borderColor: i ? "#e0a030" : "#d1454d", borderDash: [6, 4], pointRadius: 0, borderWidth: 1.5});
  charts.push(new Chart($(id), {type: "line", data: {datasets: [{label, data, borderColor: "#38d6ff", backgroundColor: "#38d6ff22", fill: true, stepped: "before", pointRadius: 2}, ...lines.map(guide)]},
    options: {maintainAspectRatio: false, animation: animate ? {} : false, parsing: false,
      plugins: {legend: {position: "bottom"}, tooltip: {callbacks: {title: i => new Date(i[0].parsed.x).toLocaleString("fr-FR")}}},
      scales: {x: {type: "linear", min, max: now, ticks: {maxTicksLimit: 7, callback: v => new Date(v).toLocaleTimeString("fr-FR", {hour: "2-digit", minute: "2-digit"})}}}}}));
}
/* Notifications visuelles : nouvelle alerte = bannière rouge, clôture = bannière neutre, cloche = compteur. */
async function pollAlerts() {
  try {
    const list = await api("/alerts?active=true"), now = new Map(list.map(a => [a.id, a]));
    if (known) {
      list.filter(a => !known.has(a.id)).forEach(a => toast(`${a.severity === "critical" ? "ALERTE" : "Attention"} · ${a.zone} : ${a.message}`, true));
      [...known].filter(([id]) => !now.has(id)).forEach(([, a]) => toast(`Alerte clôturée · ${a.zone} : ${a.message}`));
    }
    known = now;
    $("#bellN").textContent = list.length || "";
    $("#bell").classList.toggle("ring", list.length > 0);
    $("#bell").classList.toggle("crit", list.some(a => a.severity === "critical"));
  } catch (e) { /* le prochain cycle réessaiera */ }
}

/* ---------- pages ---------- */
let filtersState = {};
const VIEWS = {
  async dashboard() {
    const d = await api("/dashboard");
    const sim = d.mode === "simulation" ? " (données simulées)" : "";
    const kpis = [["Chambres", d.total_rooms, "building", ""], ["Occupées", d.occupied, "person-check", "c-violet"], ["Disponibles", d.available, "door-open", "c-green"],
      ["Avec activité", d.active_rooms, "activity", ""], ["Lampes allumées", d.lights_on, "lightbulb", "c-amber"], ["Portes ouvertes", d.doors_open, "box-arrow-right", "c-amber"],
      ["Lecteurs RFID connectés", d.readers_online, "broadcast", "c-green"], ["Équipements hors ligne", d.offline, "wifi-off", d.offline ? "c-red" : "c-green"],
      ["Alertes actives", d.alerts_active, "exclamation-octagon", d.alerts_active ? "c-red" : "c-green"]];
    const zonesHtml = `<div class="grid two">${d.zones.map(z => `<a class="box zonecard ${z.alerts_active ? "alarm" : ""}" href="#/zone/${z.code}"><i class="bi bi-${z.code === "pool" ? "water" : "cup-hot"}"></i>
      <div><b>${esc(z.name)}</b><span>${z.online}/${z.total} équipements en ligne</span></div>${z.alerts_active ? pill(z.alerts_active + " alerte(s)", "bad") : pill("Aucune alerte", "good")}</a>`).join("")}</div>`;
    const box = (title, id) => `<section class="box"><h2>${title}</h2><div class="chart"><canvas id="${id}"></canvas></div></section>`;
    const pct = Math.round(100 * d.occupied / Math.max(d.total_rooms, 1));
    return {html: `<section class="hero"><div><h2>Vue d'ensemble de l'hôtel</h2><p>${d.mode === "simulation" ? "Données simulées : aucun équipement réel n'est interrogé." : "Données remontées par les contrôleurs Packet Tracer."}</p></div>
      <div class="meter"><div><span class="big">${pct}%</span><small>taux d'occupation</small></div><div><span class="big">${d.online}/${d.online + d.offline}</span><small>équipements en ligne</small></div></div></section>
      <div class="grid">${kpis.map(([l, v, i, c]) => `<div class="box kpi ${c}"><i class="bi bi-${i}"></i><div><b>${v}</b><span>${l}</span></div></div>`).join("")}</div>
      ${zonesHtml}
      <div class="grid two">${box("Activité des chambres, 24 h" + sim, "c1")}${box(`Énergie d'éclairage ESTIMÉE : ${d.energy_total_wh} Wh (${d.lamp_watts} W supposés par lampe)`, "c2")}
      ${box("Accès RFID autorisés / refusés" + sim, "c3")}${box("État des équipements IoT" + sim, "c4")}</div>`,
      after: silent => {
        chart("#c1", "bar", Object.keys(d.activity), Object.values(d.activity), "Événements", "#38d6ff", !silent);
        chart("#c2", "line", d.energy.map(e => new Date(e.hour).getHours() + " h"), d.energy.map(e => e.wh), "Wh estimés", "#8b7bff", !silent);
        chart("#c3", "doughnut", ["Autorisés", "Refusés"], [d.access.granted, d.access.denied], "Accès", ["#34d399", "#ff5d6c"], !silent);
        chart("#c4", "doughnut", ["En ligne", "Hors ligne"], [d.online, d.offline], "Équipements", ["#38d6ff", "#33415f"], !silent);
      }};
  },

  async zone(code) {
    const name = ZN[code] || code;
    const [z, h, ev] = await Promise.all([api(`/zones/${code}`), api(`/zones/${code}/history?hours=24`), api(`/events?limit=14&room=${encodeURIComponent(name)}`)]);
    window.cache = {zone: z};
    const sim = z.mode === "simulation", v = z.values, rule = c => z.rules.find(r => r.code === c);
    const devCard = d => {
      const t = d.type, val = d.state[KEY[t]], on = d.connection === "online";
      let text = "—", cls = "";
      if (on && val != null) {
        if (t === "temp") text = val.toFixed(1) + " °C"; else if (t === "level") text = val + " cm";
        else if (t === "motion") { text = val ? "Mouvement" : "Aucun mouvement"; cls = val ? "act" : ""; }
        else if (t === "smoke") { text = val ? "FUMÉE DÉTECTÉE" : "Aucune fumée"; cls = val ? "no" : "ok"; }
        else { text = val ? "ON" : "OFF"; cls = val ? (t === "siren" ? "no" : "act") : ""; }
      } else if (on) text = "Inconnu";
      const num = ["temp", "level"].includes(t);
      return `<article class="box dev ${cls} ${on ? "" : "gone"}"><div class="dtop"><i class="bi bi-${ZI[t]}"></i><div><b>${esc(d.name)}</b><small>${ZL[t]}</small></div>${conn(d.connection)}</div>
        <div class="dval ${num ? "num" : ""}">${text}</div><div class="dmeta">${esc(d.ip_address || "IP non renseignée")} · ${d.updated ? "maj " + when(d.updated) : "jamais mis à jour"}</div>
        ${ctl === "manual" && ACT.includes(t) ? `<div class="btn-group w-100 mt-2">${btn("ON", "zcmd", `data-zone="${code}" data-kind="${t}" data-action="on"`, "btn-outline-primary")}${btn("OFF", "zcmd", `data-zone="${code}" data-kind="${t}" data-action="off"`, "btn-outline-primary")}</div>` : ""}
        ${sim && ctl === "manual" ? `<div class="mt-2">${btn(on ? "Simuler une panne" : "Reconnecter", "zsim", `data-zone="${code}" data-type="online" data-value="${!on}" data-device="${d.id}"`, "btn-light")}</div>` : ""}</article>`;
    };
    const bars = z.alerts.map(a => `<div class="alertbar ${a.severity}"><i class="bi bi-exclamation-octagon-fill"></i><div><b>${esc(a.message)}</b><small>Ouverte à ${when(a.opened_at)}, depuis ${dur(a.seconds)}</small></div></div>`).join("")
      + (z.smoke_blind ? `<div class="alertbar warning"><i class="bi bi-eye-slash-fill"></i><div><b>Détecteur de fumée hors ligne</b><small>La fumée ne peut pas être détectée tant qu'il n'est pas reconnecté.</small></div></div>` : "");
    const plabel = {high: "Seuil haut (°C)", low: "Seuil bas (°C)", min_cm: "Niveau minimum (cm)", max_c: "Température max (°C)"};
    const params = r => Object.entries(r.params).map(([k, x]) => `${plabel[k]} : <b>${x}</b>`).join("<br>") || "—";
    const zb = (label, type, value, cls = "btn-outline-primary") => btn(label, "zsim", `data-zone="${code}" data-type="${type}" data-value="${value}"`, cls);
    const bench = sim && ctl === "manual" ? `<section class="box manualp"><h2>Banc de simulation (manuel)</h2><div class="d-flex flex-wrap gap-2">${zb("Mouvement", "motion", true)}${zb("Fin du mouvement", "motion", false)}${zb("Fumée détectée", "smoke", true, "btn-outline-danger")}${zb("Fumée absente", "smoke", false)}</div>
      <div class="input-group mt-3"><span class="input-group-text">Température °C</span><input class="form-control" id="zt" type="number" step="any" value="${v.temp ?? ""}">${btn("Appliquer", "zsimnum", `data-zone="${code}" data-type="temp" data-input="zt"`, "btn-primary")}</div>
      ${code === "pool" ? `<div class="input-group mt-2"><span class="input-group-text">Niveau d'eau cm</span><input class="form-control" id="zl" type="number" step="any" value="${v.level ?? ""}">${btn("Appliquer", "zsimnum", `data-zone="${code}" data-type="level" data-input="zl"`, "btn-primary")}</div>` : ""}</section>` : "";
    const hasLevel = code === "pool";
    return {html: `<section class="hero"><div><h2>${esc(z.name)}</h2><p>${sim ? "Données simulées" : "Données remontées par les contrôleurs Packet Tracer"} · ${z.devices.filter(d => d.connection === "online").length}/${z.devices.length} équipements en ligne</p></div>
        <div class="meter">${v.temp != null ? `<div><span class="big">${v.temp.toFixed(1)}°</span><small>température</small></div>` : ""}${hasLevel && v.level != null ? `<div><span class="big">${v.level}</span><small>niveau (cm)</small></div>` : ""}<div><span class="big">${z.alerts.length}</span><small>alerte(s) active(s)</small></div></div></section>
      ${bars}${stage(esc(z.name) + " · simulation en direct", code === "pool" ? Scene.pool() : Scene.restaurant())}
      ${ctl === "auto" ? `<section class="box autop mb-3"><h2><i class="bi bi-robot"></i> Mode automatique</h2><p class="modehint">Aucun bouton : les capteurs sont pilotés par un scénario et les équipements (lumière, ${code === "pool" ? "voyant, " : "climatisation, "}sirène) réagissent seuls selon les règles ci-dessous.</p>
        ${sim ? `<div class="d-flex gap-2">${btn("<i class=\"bi bi-play-fill\"></i> Lancer le scénario", "autozone", `id="autogo" data-zone="${code}"`, "btn-primary")}${btn("Arrêter", "autostop", 'id="autostop"', "btn-outline-danger d-none")}</div>${autoStepsBox()}` : noSim}</section>` : ""}
      <div class="grid zdevs">${z.devices.map(devCard).join("")}</div>
      <div class="grid two"><section class="box"><h2>Température, 24 h</h2><div class="chart"><canvas id="zc1"></canvas></div></section>
        ${hasLevel ? `<section class="box"><h2>Niveau d'eau, 24 h</h2><div class="chart"><canvas id="zc2"></canvas></div></section>` : bench}</div>
      ${hasLevel ? `<div class="grid two">${bench}</div>` : ""}
      <section class="box mb-3"><h2>Règles d'automatisation</h2>${table(["Règle", "Description", "Paramètres", "État", ""], z.rules.map(r => tr([`<b>${esc(r.name)}</b>`, esc(r.description), params(r),
        r.critical ? pill("Sécurité", "info") : r.enabled ? pill("Active", "good") : pill("Désactivée"), admin() ? btn("Modifier", "zrule", `data-id="${r.id}"`) : ""])))}</section>
      ${z.commands.length ? `<section class="box mb-3"><h2>Commandes envoyées au contrôleur</h2>${table(["Équipement", "Valeur", "Statut", "Heure"], z.commands.map(c => tr([esc(c.device), esc(c.value), pill(c.status, c.status === "confirmed" ? "good" : ["failed", "timeout"].includes(c.status) ? "bad" : "warn"), when(c.at)])))}</section>` : ""}
      <section class="box"><div class="d-flex justify-content-between"><h2>Journal des événements</h2><a href="#/history">Tout l'historique →</a></div>
      ${table(["Heure", "Équipement", "Événement", "Ancienne", "Nouvelle", "Résultat", "Auteur"], ev.events.map(e => tr([when(e.at), esc(e.device), esc(e.kind), esc(e.old), esc(e.new), esc(e.result), esc(e.actor)])))}</section>`,
      after: silent => {
        Scene.mount("z" + code, Scene.zoneState(z, code)); autoPaint();
        const lines = code === "restaurant" ? [["Seuil haut", rule("ac_temp").params.high], ["Seuil bas", rule("ac_temp").params.low]] : [["Alerte", rule("temp_warning").params.max_c]];
        chartXY("#zc1", h.temp || [], "Température (°C)", lines, !silent);
        if (hasLevel) chartXY("#zc2", h.level || [], "Niveau (cm)", [["Alerte", rule("level_alert").params.min_cm]], !silent);
      }};
  },
  async alerts() {
    const [active, past] = await Promise.all([api("/alerts?active=true"), api("/alerts?active=false&limit=100")]);
    const row = a => tr([esc(a.zone), pill(a.severity === "critical" ? "Critique" : "Avertissement", a.severity === "critical" ? "bad" : "warn"), esc(a.message), when(a.opened_at), a.closed_at ? when(a.closed_at) : pill("En cours", "bad"), dur(a.seconds)]);
    const head = ["Zone", "Gravité", "Alerte", "Ouverte", "Clôturée", "Durée"];
    return {html: `<section class="box mb-3"><h2>Alertes actives</h2>${active.length ? table(head, active.map(row)) : `<p class="text-secondary mb-0"><i class="bi bi-check-circle-fill text-success"></i> Aucune alerte active.</p>`}</section>
      <section class="box"><h2>Historique des alertes</h2>${table(head, past.map(row))}</section>`};
  },
  async rooms() {
    const rooms = await api("/rooms");
    const tile = (icon, label, value, cls) => `<div class="tile ${cls}"><i class="bi bi-${icon}"></i><div><small>${label}</small><b>${value}</b></div></div>`;
    return {html: `<div class="grid rooms">${rooms.map(r => {
      const up = r.connection === "online", un = v => v == null;
      const rf = !up || r.rfid_connection !== "online" ? ["Hors ligne", "off"] : r.rfid === "valid" ? ["Valide", "ok"] : r.rfid === "invalid" ? ["Refusé", "no"] : ["En attente", ""];
      return `<article class="box room ${up ? "on" : "off"} ${r.light ? "lit" : ""}">
        <div class="rhead"><div class="num">${esc(r.number)}<small>Étage ${r.floor}</small></div>
          <div class="rtags">${conn(r.connection)}${pill(r.occupied ? "Occupée" : "Libre", r.occupied ? "info" : "")}</div></div>
        <div class="tiles">
          ${tile("person-walking", "Mouvement", un(r.motion) ? "Inconnu" : r.motion ? "Détecté" : "Aucun", r.motion ? "act pulse" : "")}
          ${tile("door-" + (r.door_open ? "open" : "closed"), "Porte", un(r.door_open) ? "Inconnu" : r.door_open ? "Open" : "Closed", r.door_open ? "act" : "")}
          ${tile(r.locked === false ? "unlock" : "lock", "Serrure", un(r.locked) ? "Inconnu" : r.locked ? "Verrouillée" : "Déverrouillée", r.locked === true ? "ok" : r.locked === false ? "no" : "")}
          ${tile("lightbulb" + (r.light ? "-fill" : ""), "Lampe", un(r.light) ? "Inconnu" : r.light ? "Allumée" : "Éteinte", r.light ? "act" : "")}
        </div>
        <div class="rfoot"><span><i class="bi bi-credit-card-2-front"></i> RFID <b class="t-${rf[1]}">${rf[0]}</b></span><span><i class="bi bi-hdd-network"></i> ${esc(r.controller_ip || "IP non renseignée")}</span></div>
        <a class="btn btn-primary btn-sm w-100" href="#/room/${esc(r.number)}">View Details <i class="bi bi-arrow-right"></i></a></article>`;}).join("")}</div>`};
  },
  async room(n) {
    const r = await api("/rooms/" + encodeURIComponent(n));
    const myCards = ctl === "auto" ? (await api("/rfid/cards").catch(() => [])).filter(c => c.room === r.number && c.active) : [];
    const names = {motion: "Motion Sensor", door: "Door Sensor", light: "Smart Light", rfid: "RFID Reader", card: "RFID Card", sbc: "SBC Controller"};
    const value = d => d.type === "motion" ? state(d.state.motion, "Mouvement", "Aucun") : d.type === "door" ? state(d.state.open, "Open", "Closed", "warn") + " " + state(d.state.locked, "Verrouillée", "Déverrouillée", "", "warn")
      : d.type === "light" ? state(d.state.on, "Allumée", "Éteinte", "warn") : d.type === "rfid" ? rfid(d.state.status) : "—";
    const sim = r.mode === "simulation", id = `data-room="${esc(r.number)}"`;
    const sb = (label, type, val) => btn(label, "sim", `${id} data-type="${type}" data-value="${val}"`);
    const autoPanel = ctl !== "auto" ? "" : `<section class="box autop mb-3"><h2><i class="bi bi-robot"></i> Mode automatique : présentez une carte RFID</h2>
      <p class="modehint">Saisissez seulement l'identifiant de la carte. Serrure, porte, détecteur de mouvement et lampe suivent ensuite tout seuls, selon les règles d'automatisation.</p>
      ${sim ? `<div class="input-group"><span class="input-group-text"><i class="bi bi-credit-card-2-front"></i></span><input class="form-control" id="autocard" placeholder="Identifiant de carte (ex. 1001)" value="${esc(filtersState.card || "")}">${btn("<i class=\"bi bi-wifi\"></i> Présenter la carte", "autoroom", `id="autogo" ${id}`, "btn-primary")}${btn("Arrêter", "autostop", 'id="autostop"', "btn-outline-danger d-none")}</div>
      ${myCards.length ? `<div class="cardchips">${myCards.map(c => `<button class="cardchip" data-act="pickcard" data-card="${esc(c.card_id)}"><i class="bi bi-credit-card-2-front"></i> ${esc(c.card_id)}</button>`).join("")}</div>` : ""}${autoStepsBox()}` : noSim}</section>`;
    return {html: `<p><a href="#/rooms">← Toutes les chambres</a></p>
      ${stage("Chambre " + esc(r.number) + " · simulation en direct", Scene.room())}${autoPanel}
      <div class="grid">${r.devices.map(d => `<article class="box"><h2>${names[d.type]}</h2><dl><dt>Nom</dt><dd>${esc(d.name)}</dd><dt>Adresse IP</dt><dd>${esc(d.ip_address || "non renseignée")}</dd>
        <dt>Type</dt><dd>${esc(d.type_label)}</dd><dt>État</dt><dd>${value(d)}</dd><dt>Connexion</dt><dd>${conn(d.connection)}</dd><dt>Mise à jour</dt><dd>${when(d.updated)}</dd></dl>
        ${sim && d.type !== "card" ? btn(d.connection === "online" ? "Simuler une panne" : "Reconnecter", "sim", `${id} data-type="online" data-value="${d.connection !== "online"}" data-device="${d.id}"`, "btn-light") : ""}</article>`).join("")}</div>
      ${ctl === "manual" ? `<div class="grid two manualp"><section class="box"><h2>Commandes manuelles</h2><div class="d-flex flex-wrap gap-2">
        ${[["Allumer la lampe", "light/on"], ["Éteindre la lampe", "light/off"], ["Verrouiller la porte", "door/lock"], ["Déverrouiller la porte", "door/unlock"]].map(([l, p]) => btn(l, "cmd", `${id} data-path="${p}"`, "btn-primary")).join("")}</div>
        <p class="mt-3 mb-1">Occupation : ${btn(r.occupied ? "Libérer la chambre" : "Marquer occupée", "occupy", `${id} data-value="${!r.occupied}"`)}</p>
        ${r.last_card ? `<p class="small mt-2">Dernière carte : <b>${esc(r.last_card.card_id)}</b> ${r.last_card.granted ? pill("acceptée", "good") : pill("refusée", "bad")} ${esc(r.last_card.reason)}, ${when(r.last_card.at)}</p>` : ""}
        ${r.commands.length ? table(["Commande", "Valeur", "Statut"], r.commands.map(c => tr([esc(c.device + " · " + c.key), esc(c.value), pill(c.status, c.status === "confirmed" ? "good" : ["failed","timeout"].includes(c.status) ? "bad" : "warn")]))) : ""}</section>
      ${sim ? `<section class="box"><h2>Banc de simulation</h2><div class="d-flex flex-wrap gap-2">${sb("Mouvement", "motion", true)}${sb("Fin du mouvement", "motion", false)}${sb("Ouvrir la porte", "door", true)}${sb("Fermer la porte", "door", false)}</div>
        <div class="input-group mt-3"><input class="form-control" id="cardid" placeholder="Identifiant de carte (ex. 1001)" value="${esc(filtersState.card || "")}">${btn("Présenter la carte", "card", id, "btn-primary")}</div></section>` : ""}</div>` : ""}`,
      after: () => { Scene.mount("room" + r.number, Scene.roomState(r)); autoPaint(); ["#cardid", "#autocard"].forEach(s => $(s)?.addEventListener("input", e => filtersState.card = e.target.value)); }};
  },
  async rfid() {
    const [cards, events, rooms] = await Promise.all([api("/rfid/cards"), api("/rfid/events" + (filtersState.granted ? "?granted=" + filtersState.granted : "")), api("/rooms")]);
    window.cache = {cards, rooms};
    return {html: `<section class="box mb-3"><div class="d-flex justify-content-between"><h2>Cartes RFID</h2>${admin() ? btn("Ajouter une carte", "cardform", "", "btn-primary") : ""}</div>
      <p class="small text-secondary">En mode Packet Tracer, les accès sont décidés par cette liste.</p>
      ${table(["Card ID", "Room", "Status", "Créée le", "Expire le", ""], cards.map(c => tr([esc(c.card_id), esc(c.room),
        !c.active ? pill("Désactivée", "bad") : !c.authorized ? pill("Unauthorized", "bad") : c.expires_at && new Date(c.expires_at) < new Date() ? pill("Expirée", "warn") : pill("Authorized", "good"),
        when(c.created_at), when(c.expires_at), (admin() ? btn("Modifier", "cardform", `data-id="${c.id}"`) + " " : "") + (c.active ? btn("Désactiver", "cardoff", `data-id="${c.id}"`, "btn-outline-danger") : "")])))}</section>
      <section class="box"><h2>Historique des accès</h2><div class="filters"><select class="form-select" id="fg"><option value="">Tous les accès</option><option value="true">Autorisés</option><option value="false">Refusés</option></select></div>
      ${table(["Date", "Chambre", "Carte", "Décision", "Motif", "Source"], events.map(e => tr([when(e.at), esc(e.room), esc(e.card_id), e.granted ? pill("Autorisé", "good") : pill("Refusé", "bad"), esc(e.reason), esc(e.source)])))}</section>`,
      after: () => { $("#fg").value = filtersState.granted || ""; $("#fg").onchange = e => { filtersState.granted = e.target.value; render(); }; }};
  },
  async devices() {
    const f = filtersState.dev ||= {};
    const query = new URLSearchParams(Object.entries(f).filter(([, v]) => v)).toString();
    const [rows, rooms] = await Promise.all([api("/devices?" + query), api("/rooms")]);
    window.cache = {devices: rows, rooms};
    const sel = (k, label, opts) => `<select class="form-select" data-f="${k}"><option value="">${label}</option>${opts.map(([v, t]) => `<option value="${v}" ${f[k] === String(v) ? "selected" : ""}>${t}</option>`).join("")}</select>`;
    return {html: `<section class="box"><div class="filters">${sel("floor", "Tous les étages", [[1, "Étage 1"], [2, "Étage 2"]])}${sel("room", "Toutes les chambres", rooms.map(r => [r.number, r.number]))}
      ${sel("type", "Tous les types", ["sbc","motion","door","light","rfid","card","temp","ac","smoke","siren","level","warning"].map(t => [t, t]))}${sel("status", "Tous les statuts", [["online", "En ligne"], ["offline", "Hors ligne"]])}
      <input class="form-control" data-f="ip" placeholder="Adresse IP" value="${esc(f.ip)}">${admin() ? btn("Ajouter", "devform", "", "btn-primary") : ""}</div>
      ${table(["Nom", "Type", "Chambre", "Adresse IP", "Connexion", "Mise à jour", ""], rows.map(d => tr([esc(d.name), esc(d.type_label), esc(d.room || d.zone || "—"), esc(d.ip_address || "non renseignée"), conn(d.connection), when(d.updated),
        admin() ? btn("Modifier", "devform", `data-id="${d.id}"`) + " " + btn("Supprimer", "del", `data-url="/devices/${d.id}"`, "btn-outline-danger") : ""])))}</section>`,
      after: () => document.querySelectorAll("[data-f]").forEach(el => el.onchange = () => { f[el.dataset.f] = el.value; render(); })};
  },
  async rules() {
    const [data, rooms] = await Promise.all([api("/automation/rules"), api("/rooms")]);
    window.cache = {rules: data, rooms};
    return {html: `<section class="box"><div class="d-flex justify-content-between"><h2>Règles</h2>${admin() ? btn("Nouvelle règle", "ruleform", "", "btn-primary") : ""}</div>
      <p class="small text-secondary">Priorités : « allumer » l'emporte sur « éteindre » ; « verrouiller » l'emporte sur « déverrouiller » ; seule une carte valide peut déverrouiller.</p>
      ${table(["Règle", "Si", "Alors", "Portée", "Description", "État", ""], data.rules.map(r => tr([esc(r.name), esc(data.conditions[r.condition]), esc(data.actions[r.action]), esc(r.room || "Toutes"), esc(r.description), r.enabled ? pill("Active", "good") : pill("Désactivée"),
        admin() ? btn("Modifier", "ruleform", `data-id="${r.id}"`) + " " + btn("Supprimer", "del", `data-url="/automation/rules/${r.id}"`, "btn-outline-danger") : ""])))}</section>`};
  },
  async history() {
    const f = filtersState.hist ||= {};
    const query = new URLSearchParams(Object.entries(f).filter(([, v]) => v)).toString();
    const data = await api("/events?" + query);
    return {html: `<section class="box"><div class="filters"><input class="form-control" data-h="search" placeholder="Recherche" value="${esc(f.search)}">
      <input class="form-control" data-h="room" placeholder="Chambre" value="${esc(f.room)}">
      <select class="form-select" data-h="kind"><option value="">Tous les types</option>${data.kinds.map(k => `<option ${f.kind === k ? "selected" : ""}>${esc(k)}</option>`).join("")}</select>
      <select class="form-select" data-h="source"><option value="">Toutes les sources</option>${["simulation","real","système"].map(k => `<option ${f.source === k ? "selected" : ""}>${k}</option>`).join("")}</select>
      <a class="btn btn-outline-primary" href="/api/events/export.csv?${query}">Exporter CSV</a><a class="btn btn-outline-primary" href="/api/events/export.pdf?${query}">Exporter PDF</a></div>
      ${table(["Date", "Chambre", "Équipement", "Type", "Ancienne", "Nouvelle", "Résultat", "Auteur", "Source"], data.events.map(e => tr([when(e.at), esc(e.room), esc(e.device), esc(e.kind), esc(e.old), esc(e.new), esc(e.result), esc(e.actor), pill(e.source, e.source === "real" ? "info" : "")])))}</section>`,
      after: () => document.querySelectorAll("[data-h]").forEach(el => el.onchange = () => { f[el.dataset.h] = el.value; render(); })};
  },
  async network() {
    const n = await api("/network/status");
    window.cache = {network: n};
    const node = d => `<div class="node"><b>${esc(d.name)}</b>${esc(d.interfaces.map(i => i.ip_address).filter(Boolean).join(", ") || d.kind)}</div>`;
    const by = name => n.infrastructure.filter(d => d.name === name).map(node).join("");
    const others = n.infrastructure.filter(d => !["R-HOTEL","SW-HOTEL"].includes(d.name)).map(node).join("");
    return {html: `<section class="box topo mb-3"><h2>Topologie logique (schéma, état non vérifié)</h2>${by("R-HOTEL")}<div class="link"></div>${by("SW-HOTEL")}<div class="link"></div><div>${others}</div></section>
      <div class="grid">${n.vlans.map(v => `<div class="box"><h2>VLAN ${v.id} · ${v.name}</h2><dl><dt>Réseau</dt><dd>${v.network}</dd><dt>Passerelle</dt><dd>${v.gateway}</dd></dl></div>`).join("")}</div>
      <section class="box mb-3"><div class="d-flex justify-content-between"><h2>Configuration réseau</h2>${admin() ? btn("Ajouter un équipement réseau", "netform", "", "btn-primary") : ""}</div>
      ${table(["Équipement", "Rôle", "Interface", "VLAN", "Adresse IP", "Statut", ""], n.infrastructure.flatMap(d => (d.interfaces.length ? d.interfaces : [null]).map(i => tr([`<b>${esc(d.name)}</b><br><small>${esc(d.notes)}</small>`, esc(d.kind), esc(i?.name || "—"), esc(i?.vlan ?? "—"), esc(i?.ip_address || "non renseignée"), pill(d.status, "warn"),
        admin() ? (i ? btn("Modifier", "ifform", `data-id="${i.id}"`) + " " : "") + btn("+ Interface", "ifform", `data-dev="${d.id}"`) + " " + btn("Supprimer", "del", `data-url="/network/devices/${d.id}"`, "btn-outline-danger") : ""]))))}</section>
      <section class="box"><h2>Équipements IoT</h2><p class="small">Les adresses se renseignent dans <a href="#/devices">Équipements IoT</a>.</p>${table(["Nom", "Adresse IP", "Connexion"], n.iot.map(d => tr([esc(d.name), esc(d.ip_address || "non renseignée"), conn(d.connection)])))}</section>`};
  },
  async settings() {
    const s = await api("/settings"), users = admin() ? await api("/users") : [];
    window.cache = {settings: s};
    return {html: `<div class="grid two"><section class="box"><h2>Mode et automatisation</h2><dl><dt>Mode</dt><dd>${s.mode === "simulation" ? "Simulation" : "Packet Tracer"}</dd>
      <dt>Reverrouillage à la fermeture</dt><dd>${s.auto_lock_on_close ? "Oui" : "Non"}</dd><dt>Puissance supposée par lampe</dt><dd>${s.lamp_watts} W</dd><dt>Jeton de pont (.env)</dt><dd>${s.bridge_configured ? pill("Configuré", "good") : pill("Absent", "warn")}</dd></dl>
      ${admin() ? btn("Modifier", "setform", "", "btn-primary") : ""}</section>
      <section class="box"><h2>Comptes</h2>${admin() ? table(["Utilisateur", "Rôle", "Actif", ""], users.map(u => tr([esc(u.username), esc(u.role), u.active ? "Oui" : "Non", u.username === me.username ? "" : btn(u.active ? "Désactiver" : "Activer", "usertoggle", `data-id="${u.id}"`)]))) + btn("Ajouter un compte", "userform", "", "btn-primary") : "Réservé à l'administrateur."}</section></div>`};
  },
};

/* ---------- actions ---------- */
const roomOptions = (all) => [...(all ? [["", all]] : []), ...window.cache.rooms.map(r => [r.id, r.number])];
const ACTIONS = {
  zcmd: d => act(() => api(`/zones/${d.zone}/${d.kind}/${d.action}`, "POST")),
  zsim: d => act(() => api(`/simulation/zones/${d.zone}`, "POST", {type: d.type, value: d.value === "true" ? true : d.value === "false" ? false : null, device_id: num(d.device)}), "Événement simulé"),
  zsimnum: d => { const v = $("#" + d.input).value; if (v === "") return toast("Saisissez une valeur", true);
    act(() => api(`/simulation/zones/${d.zone}`, "POST", {type: d.type, value: Number(v)}), "Mesure simulée"); },
  zrule: d => { const r = window.cache.zone.rules.find(x => String(x.id) === d.id);
    const pl = {high: "Seuil haut (°C)", low: "Seuil bas (°C)", min_cm: "Niveau minimum (cm)", max_c: "Température max (°C)"};
    form(r.name, [...(r.critical ? [] : [{name: "enabled", label: "Règle active", type: "checkbox", value: r.enabled}]),
      ...Object.entries(r.params).map(([k, x]) => ({name: k, label: pl[k], type: "number", value: x, required: true}))],
      v => api(`/zones/rules/${r.id}`, "PUT", {enabled: r.critical ? true : v.enabled, params: Object.keys(r.params).length ? Object.fromEntries(Object.keys(r.params).map(k => [k, Number(v[k])])) : null})); },
  cmd: d => act(() => api(`/rooms/${d.room}/${d.path}`, "POST")),
  sim: d => act(() => api(`/simulation/rooms/${d.room}`, "POST", {type: d.type, value: d.value === "true", device_id: num(d.device)}), "Événement simulé"),
  card: async d => { const id = $("#cardid").value.trim(); if (!id) return toast("Saisissez un identifiant", true);
    try { const r = await api(`/simulation/rooms/${d.room}`, "POST", {type: "card", card_id: id}); toast(r.granted ? "Accès autorisé (simulation)" : "Accès refusé : " + r.reason, !r.granted); await render(); Scene.swipe(); } catch (e) { toast(e.message, true); } },
  autoroom: d => { const id = $("#autocard").value.trim(); if (!id) return toast("Saisissez ou choisissez une carte RFID", true); runScenario(roomSteps(d.room, id)); },
  autozone: d => runScenario(zoneSteps(d.zone)),
  autostop: () => { if (AUTO?.busy) { AUTO.abort = true; toast("Scénario arrêté"); } },
  pickcard: d => { $("#autocard").value = d.card; filtersState.card = d.card; },
  occupy: d => act(() => api(`/rooms/${d.room}/occupancy`, "PUT", {occupied: d.value === "true"})),
  del: d => confirm("Confirmer la suppression ?") && act(() => api(d.url, "DELETE"), "Supprimé"),
  cardoff: d => confirm("Désactiver cette carte ?") && act(() => api(`/rfid/cards/${d.id}/disable`, "POST"), "Carte désactivée"),
  cardform: d => { const c = window.cache.cards.find(x => String(x.id) === d.id) || {active: true, authorized: true};
    form("Carte RFID", [{name: "card_id", label: "Identifiant", value: c.card_id, required: true}, {name: "room_id", label: "Chambre", type: "select", options: roomOptions(), value: c.room_id},
      {name: "active", label: "Active", type: "checkbox", value: c.active}, {name: "authorized", label: "Accès autorisé", type: "checkbox", value: c.authorized},
      {name: "expires_at", label: "Expiration (facultative, UTC)", type: "datetime-local", value: c.expires_at?.slice(0, 16)}],
      v => api("/rfid/cards" + (d.id ? "/" + d.id : ""), d.id ? "PUT" : "POST", {...v, room_id: num(v.room_id), expires_at: v.expires_at ? v.expires_at + "Z" : null})); },
  devform: d => { const x = window.cache.devices.find(r => String(r.id) === d.id) || {};
    form("Équipement IoT", [{name: "name", label: "Nom", value: x.name, required: true}, {name: "type", label: "Type", type: "select", options: ["sbc","motion","door","light","rfid","card","temp","ac","smoke","siren","level","warning"].map(t => [t, t]), value: x.type},
      {name: "room_id", label: "Chambre", type: "select", options: roomOptions("Aucune"), value: x.room_id}, {name: "ip_address", label: "Adresse IP (facultative)", value: x.ip_address}],
      v => api("/devices" + (d.id ? "/" + d.id : ""), d.id ? "PUT" : "POST", {...v, room_id: num(v.room_id)})); },
  ruleform: d => { const data = window.cache.rules, x = data.rules.find(r => String(r.id) === d.id) || {enabled: true};
    form("Règle d'automatisation", [{name: "name", label: "Nom", value: x.name, required: true}, {name: "condition", label: "Si", type: "select", options: Object.entries(data.conditions), value: x.condition},
      {name: "action", label: "Alors", type: "select", options: Object.entries(data.actions), value: x.action}, {name: "room_id", label: "Portée", type: "select", options: roomOptions("Toutes les chambres"), value: x.room_id},
      {name: "description", label: "Description", value: x.description}, {name: "enabled", label: "Active", type: "checkbox", value: x.enabled}],
      v => api("/automation/rules" + (d.id ? "/" + d.id : ""), d.id ? "PUT" : "POST", {...v, room_id: num(v.room_id)})); },
  netform: () => form("Équipement réseau", [{name: "name", label: "Nom", required: true}, {name: "kind", label: "Rôle", required: true}, {name: "notes", label: "Notes"}], v => api("/network/devices", "POST", v)),
  ifform: d => { const x = window.cache.network.infrastructure.flatMap(n => n.interfaces).find(i => String(i.id) === d.id) || {};
    form("Interface réseau", [{name: "name", label: "Nom", value: x.name, required: true}, {name: "vlan", label: "VLAN", type: "number", value: x.vlan}, {name: "ip_address", label: "Adresse IP", value: x.ip_address}],
      v => api(d.id ? "/network/interfaces/" + d.id : `/network/devices/${d.dev}/interfaces`, d.id ? "PUT" : "POST", {...v, vlan: num(v.vlan)})); },
  setform: () => { const s = window.cache.settings;
    form("Réglages", [{name: "mode", label: "Mode", type: "select", options: [["simulation", "Simulation"], ["packet_tracer", "Packet Tracer"]], value: s.mode},
      {name: "auto_lock_on_close", label: "Reverrouiller à la fermeture de la porte", type: "checkbox", value: s.auto_lock_on_close}, {name: "lamp_watts", label: "Puissance supposée par lampe (W)", type: "number", value: s.lamp_watts}],
      v => api("/settings", "PUT", {...v, lamp_watts: num(v.lamp_watts)}).then(r => { known = null; return r; })); },
  userform: () => form("Nouveau compte", [{name: "username", label: "Utilisateur", required: true}, {name: "password", label: "Mot de passe temporaire (10+)", type: "password", required: true},
    {name: "role", label: "Rôle", type: "select", options: [["Hotel Manager", "Hotel Manager"], ["Administrator", "Administrator"]]}], v => api("/users", "POST", v)),
  usertoggle: d => act(() => api(`/users/${d.id}/toggle`, "POST")),
};

document.addEventListener("click", e => { const c = e.target.closest("[data-ctl]"); if (c) return setCtl(c.dataset.ctl); const b = e.target.closest("[data-act]"); if (b) ACTIONS[b.dataset.act](b.dataset); if (e.target.closest("#nav a")) $("#side").classList.remove("open"); });
$("#burger").onclick = () => $("#side").classList.toggle("open");
$("#logout").onclick = async () => { await api("/auth/logout", "POST").catch(() => {}); showLogin(); };
window.addEventListener("hashchange", () => me && render());
api("/auth/me").then(u => { me = u; start(); }).catch(showLogin);
