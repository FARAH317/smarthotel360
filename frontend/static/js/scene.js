"use strict";
/* Scènes IoT animées (SVG) : chambre, restaurant, piscine. L'état vient toujours de l'API. */
const Scene = (() => {
  const LAST = {};
  const person = (x, y) => `<g class="person" transform="translate(${x},${y})"><g class="bob"><circle cy="-56" r="11" fill="#c9d6f0"/><rect x="-12" y="-42" width="24" height="46" rx="10" fill="#9fb4dc"/></g>
    <rect class="leg1" x="-10" y="4" width="8" height="42" rx="4" fill="#7f95c2"/><rect class="leg2" x="2" y="4" width="8" height="42" rx="4" fill="#7f95c2"/></g>`;
  const offx = (x, y) => `<path class="offx" d="M${x - 11} ${y - 11}l22 22m0-22l-22 22"/>`;
  const label = (x, tag, key, init = "—") => `<text class="tag" x="${x}" y="316" text-anchor="middle">${tag}</text><text class="mono" x="${x}" y="334" text-anchor="middle" font-size="12" data-t="${key}">${init}</text>`;
  const defs = `<defs>
    <linearGradient id="gwall" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#122041"/><stop offset="1" stop-color="#0c1530"/></linearGradient>
    <linearGradient id="gfloor" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#101a30"/><stop offset="1" stop-color="#080d1a"/></linearGradient>
    <linearGradient id="gdoor" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#6a4630"/><stop offset="1" stop-color="#4a2f20"/></linearGradient>
    <linearGradient id="gcone" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffc24d" stop-opacity=".55"/><stop offset="1" stop-color="#ffc24d" stop-opacity="0"/></linearGradient>
    <linearGradient id="glight" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffe9a8" stop-opacity=".62"/><stop offset="1" stop-color="#ffd36b" stop-opacity=".04"/></linearGradient>
    <radialGradient id="gamb" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#ffd98a" stop-opacity=".5"/><stop offset="1" stop-color="#ffd98a" stop-opacity="0"/></radialGradient>
    <linearGradient id="gcool" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#8fe8ff" stop-opacity=".32"/><stop offset="1" stop-color="#8fe8ff" stop-opacity="0"/></linearGradient>
    <linearGradient id="gwater" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#37c8f0"/><stop offset="1" stop-color="#0b4e8a"/></linearGradient>
    <linearGradient id="gpool" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#bff6ff" stop-opacity=".55"/><stop offset="1" stop-color="#7cf0d2" stop-opacity=".12"/></linearGradient>
    <linearGradient id="grays" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#ff5d6c" stop-opacity=".9"/><stop offset="1" stop-color="#ff5d6c" stop-opacity="0"/></linearGradient>
    <clipPath id="basin"><rect x="66" y="156" width="508" height="160" rx="4"/></clipPath>
  </defs>`;
  const shell = (body, key) => `<div class="scene" data-scene="${key}"><svg viewBox="0 0 760 360" role="img" aria-label="Simulation visuelle des équipements">${defs}${body}</svg></div>`;
  const room = () => shell(`
    <rect width="760" height="290" fill="url(#gwall)"/><rect y="290" width="760" height="70" fill="url(#gfloor)"/><rect y="288" width="760" height="4" fill="#1b2a47"/>
    <rect x="296" y="96" width="62" height="44" rx="3" fill="#16254a" stroke="#26395e"/><path d="M304 132l16-20 12 12 10-8 8 16z" fill="#2a4a7a"/>
    <ellipse cx="390" cy="318" rx="190" ry="14" fill="#0d1a34" opacity=".8"/>
    <g class="furn"><rect x="606" y="206" width="140" height="22" rx="5" fill="#1f2f56"/><rect x="606" y="226" width="140" height="42" rx="4" fill="#2b3f6e"/><rect x="598" y="166" width="12" height="104" rx="3" fill="#3a2a44"/><rect x="610" y="196" width="46" height="14" rx="6" fill="#d7e2fa" opacity=".85"/><rect x="598" y="266" width="10" height="24" fill="#3a2a44"/><rect x="738" y="266" width="10" height="24" fill="#3a2a44"/></g>
    <g class="doorgrp"><rect x="34" y="52" width="142" height="238" rx="4" fill="#1a2744" stroke="#2a3d63"/><rect class="hall" x="40" y="58" width="130" height="232"/>
      <g class="leaf"><rect x="40" y="58" width="130" height="232" fill="url(#gdoor)"/><rect x="54" y="74" width="102" height="86" rx="3" fill="none" stroke="#00000055" stroke-width="3"/><rect x="54" y="176" width="102" height="96" rx="3" fill="none" stroke="#00000055" stroke-width="3"/><circle cx="154" cy="190" r="6" fill="#d9c48a"/></g>${offx(105, 170)}</g>
    <rect class="dim" width="760" height="360" pointer-events="none"/>
    <polygon class="glow" points="360,92 400,92 520,290 240,290" fill="url(#glight)"/><circle class="glow" cx="380" cy="96" r="210" fill="url(#gamb)"/>
    <g class="lampgrp"><line x1="380" y1="0" x2="380" y2="58" stroke="#2a3d63" stroke-width="2"/><path d="M356 80L404 80L392 56L368 56Z" fill="#2a3858"/><circle class="bulb" cx="380" cy="88" r="10"/>${offx(380, 70)}</g>
    <g class="motgrp"><polygon class="cone" points="520,28 420,290 620,290"/><rect x="504" y="0" width="32" height="14" rx="3" fill="#26395e"/><path class="pir" d="M506 14A14 14 0 0 0 534 14Z"/>${person(520, 244)}${offx(520, 40)}</g>
    <g class="rfgrp"><rect x="188" y="128" width="50" height="84" rx="9" fill="#0b1426" stroke="#2f4672" stroke-width="1.5"/><circle class="led" cx="213" cy="144" r="5"/>
      <path d="M205 176a12 12 0 0 1 16 0M200 170a20 20 0 0 1 26 0M210 182a4 4 0 0 1 6 0" fill="none" stroke="#38d6ff" stroke-width="2" stroke-linecap="round"/>
      <circle class="wave" cx="213" cy="176" r="22"/><circle class="wave" style="animation-delay:.2s" cx="213" cy="176" r="22"/><circle class="wave" style="animation-delay:.4s" cx="213" cy="176" r="22"/>
      <g class="card"><rect x="196" y="160" width="66" height="42" rx="6" fill="#6f5cff" stroke="#c0b6ff"/><rect x="196" y="170" width="66" height="8" fill="#2b2166"/><text x="206" y="194" font-size="12" class="mono" data-t="card">····</text></g>${offx(213, 176)}
      <g transform="translate(196,96)"><path class="shackle" d="M5 12V7a6 6 0 0 1 12 0v5" fill="none" stroke-width="3" stroke-linecap="round"/><rect class="lockbody" x="0" y="12" width="22" height="17" rx="4"/></g></g>
    ${label(105, "PORTE", "door", "—")}${label(213, "LECTEUR RFID", "rfid")}${label(380, "LAMPE", "lamp")}${label(520, "DÉTECTEUR", "motion")}`, "room");
  const thermo = (x, lbl) => `<g class="tmpgrp"><text class="tag" x="${x}" y="40" text-anchor="middle">${lbl}</text><rect x="${x - 7}" y="52" width="14" height="150" rx="7" fill="#0a1222" stroke="#2f4672"/><rect class="merc" data-v="merc" x="${x - 4}" y="150" width="8" height="52" rx="3"/><circle class="merc" cx="${x}" cy="214" r="14"/>
    ${[0, 1, 2, 3, 4].map(i => `<line x1="${x + 11}" x2="${x + 17}" y1="${60 + i * 35}" y2="${60 + i * 35}" stroke="#3a4f7a"/>`).join("")}<text class="mono" x="${x}" y="252" text-anchor="middle" font-size="17" data-t="temp">—</text>${offx(x, 120)}</g>`;
  const smokeDet = x => `<g class="smkgrp"><ellipse cx="${x}" cy="10" rx="24" ry="8" fill="#2a3858"/><circle class="sdled" cx="${x}" cy="17" r="3.2"/>
    ${[0, 14, -12, 6].map((d, i) => `<circle class="smk" style="animation-delay:${i * 0.8}s" cx="${x + d}" cy="${46 + i * 3}" r="${9 + i}"/>`).join("")}${offx(x, 40)}</g>`;
  const sirenG = x => `<g class="sirgrp"><polygon class="sweep" points="${x},52 ${x + 90},28 ${x + 90},76" fill="url(#grays)"/><circle class="swave" cx="${x}" cy="52" r="26"/><circle class="swave" style="animation-delay:.3s" cx="${x}" cy="52" r="26"/>
    <rect x="${x - 17}" y="62" width="34" height="9" rx="3" fill="#26395e"/><path class="beacon" d="M${x - 15} 62a15 15 0 0 1 30 0z"/>${offx(x, 54)}</g>`;
  const restaurant = () => shell(`
    <rect width="760" height="290" fill="url(#gwall)"/><rect y="290" width="760" height="70" fill="url(#gfloor)"/><rect y="288" width="760" height="4" fill="#1b2a47"/>
    <rect class="acglow" x="30" y="96" width="190" height="194" fill="url(#gcool)"/>
    ${[300, 470].map(x => `<g><ellipse cx="${x}" cy="252" rx="62" ry="14" fill="#3a2a44"/><rect x="${x - 4}" y="256" width="8" height="40" fill="#2a1f33"/><ellipse cx="${x}" cy="296" rx="26" ry="5" fill="#2a1f33"/>
      <rect x="${x - 98}" y="236" width="26" height="46" rx="5" fill="#26395e"/><rect x="${x + 72}" y="236" width="26" height="46" rx="5" fill="#26395e"/><ellipse cx="${x - 20}" cy="249" rx="13" ry="3.5" fill="#d7e2fa"/><ellipse cx="${x + 22}" cy="249" rx="13" ry="3.5" fill="#d7e2fa"/></g>`).join("")}
    <g class="acgrp"><rect x="40" y="38" width="170" height="52" rx="12" fill="#1a2744" stroke="#2f4672"/><rect x="52" y="68" width="100" height="6" rx="3" fill="#0b1426"/><circle class="acled" cx="60" cy="52" r="3.6"/>
      <circle cx="176" cy="64" r="22" fill="#0b1426" stroke="#2f4672"/><g class="fan"><ellipse cx="176" cy="52" rx="5" ry="12" fill="#8fe8ff"/><ellipse cx="176" cy="76" rx="5" ry="12" fill="#8fe8ff"/><ellipse cx="164" cy="64" rx="12" ry="5" fill="#8fe8ff"/><ellipse cx="188" cy="64" rx="12" ry="5" fill="#8fe8ff"/></g><circle cx="176" cy="64" r="4" fill="#26395e"/>
      <path class="cold" d="M60 94Q48 150 74 210"/><path class="cold" d="M100 94Q92 160 116 226"/><path class="cold" d="M140 94Q136 150 158 200"/>${offx(125, 64)}</g>
    <rect class="dim" width="760" height="360" pointer-events="none"/>
    ${[300, 470].map(x => `<polygon class="glow" points="${x - 14},96 ${x + 14},96 ${x + 80},290 ${x - 80},290" fill="url(#glight)"/><circle class="glow" cx="${x}" cy="100" r="150" fill="url(#gamb)"/>`).join("")}
    <g class="lampgrp">${[300, 470].map(x => `<line x1="${x}" y1="0" x2="${x}" y2="70" stroke="#2a3d63" stroke-width="2"/><path d="M${x - 22} 92L${x + 22} 92L${x + 12} 70L${x - 12} 70Z" fill="#2a3858"/><circle class="bulb" cx="${x}" cy="98" r="9"/>`).join("")}${offx(385, 80)}</g>
    <g class="motgrp"><polygon class="cone" points="385,28 290,290 480,290"/><rect x="369" y="0" width="32" height="14" rx="3" fill="#26395e"/><path class="pir" d="M371 14A14 14 0 0 0 399 14Z"/>${person(385, 246)}${offx(385, 40)}</g>
    ${smokeDet(620)}${sirenG(560)}${thermo(710, "TEMPÉRATURE")}
    <rect class="redwash" width="760" height="360" pointer-events="none"/>
    ${label(125, "CLIMATISATION", "ac")}${label(385, "ÉCLAIRAGE", "lamp")}${label(560, "SIRÈNE", "siren")}${label(640, "FUMÉE", "smoke")}`, "restaurant");
  const pool = () => shell(`
    <rect width="760" height="360" fill="url(#gwall)"/>${Array.from({length: 19}, (_, i) => `<line x1="${i * 42}" x2="${i * 42}" y1="0" y2="360" stroke="#16254a" stroke-width="1"/>`).join("")}${Array.from({length: 9}, (_, i) => `<line y1="${i * 42}" y2="${i * 42}" x1="0" x2="760" stroke="#16254a" stroke-width="1"/>`).join("")}
    <rect x="56" y="146" width="528" height="180" rx="8" fill="#0a1830" stroke="#2f4672" stroke-width="3"/>
    <g clip-path="url(#basin)"><g class="wgrp" data-v="water"><rect x="60" y="156" width="520" height="220" fill="url(#gwater)"/>
      <g class="wvwrap"><path class="wavepath" d="M-80 156q20-10 40 0t40 0t40 0t40 0t40 0t40 0t40 0t40 0t40 0t40 0t40 0t40 0t40 0t40 0v14h-560z" fill="#7be4ff" opacity=".8"/><path class="wavepath2" d="M-80 160q20 8 40 0t40 0t40 0t40 0t40 0t40 0t40 0t40 0t40 0t40 0t40 0t40 0t40 0t40 0v14h-560z" fill="#bff6ff"/></g></g>
      <rect class="glow" x="66" y="156" width="508" height="160" fill="url(#gpool)"/>
      <g class="swimmer"><ellipse cx="130" cy="236" rx="22" ry="8" fill="#e0c9b0" opacity=".9"/><circle cx="156" cy="232" r="9" fill="#f0d9c0"/><path d="M118 232l-18-10m18 14l-20 4" stroke="#f0d9c0" stroke-width="5" stroke-linecap="round"/></g></g>
    <rect class="dim" width="760" height="360" pointer-events="none"/>
    <g class="lvlgrp"><text class="tag" x="640" y="140" text-anchor="middle">NIVEAU</text><rect x="628" y="156" width="24" height="160" rx="4" fill="#0a1222" stroke="#2f4672"/>
      ${[0, 1, 2, 3, 4, 5, 6].map(i => `<line x1="652" x2="${i % 2 ? 658 : 662}" y1="${316 - i * 26.66}" y2="${316 - i * 26.66}" stroke="#3a4f7a"/>`).join("")}
      <line data-v="minline" x1="624" x2="656" y1="270" y2="270" stroke="#ff5d6c" stroke-width="2" stroke-dasharray="4 3"/><path class="lvlmark" data-v="mark" d="M618 0l10 6l-10 6z" fill="#38d6ff"/><text class="mono" x="640" y="338" text-anchor="middle" font-size="13" data-t="level">—</text>${offx(640, 236)}</g>
    <g class="lampgrp">${[90, 330].map(x => `<polygon class="glow" points="${x - 10},84 ${x + 10},84 ${x + 70},150 ${x - 70},150" fill="url(#glight)"/><line x1="${x}" y1="64" x2="${x}" y2="146" stroke="#2a3d63" stroke-width="4"/><path d="M${x - 18} 64h36" stroke="#2a3d63" stroke-width="4"/><circle class="bulb" cx="${x}" cy="76" r="9"/>`).join("")}${offx(210, 100)}</g>
    <g class="wrngrp"><rect x="458" y="66" width="34" height="10" rx="3" fill="#26395e"/><path class="warnb" d="M461 66a14 14 0 0 1 28 0z"/><text class="tag" x="475" y="96" text-anchor="middle">VOYANT</text>${offx(475, 62)}</g>
    <g class="motgrp"><polygon class="cone" points="520,28 440,146 600,146"/><rect x="504" y="0" width="32" height="14" rx="3" fill="#26395e"/><path class="pir" d="M506 14A14 14 0 0 0 534 14Z"/>${offx(520, 40)}</g>
    ${smokeDet(400)}${sirenG(560).replace(/(<g class="sirgrp">)/, "$1")}${thermo(710, "EAU")}
    <rect class="redwash" width="760" height="360" pointer-events="none"/>
    ${label(210, "ÉCLAIRAGE", "lamp")}${label(475, "VOYANT", "warn")}${label(560, "SIRÈNE", "siren")}${label(400, "FUMÉE", "smoke")}`, "pool");

  /* ---- états ---- */
  const dev = (o, t) => (o.devices || []).find(d => d.type === t);
  const on = (o, t) => dev(o, t)?.connection === "online";
  const offs = (o, types) => types.filter(t => !on(o, t) && dev(o, t)).map(t => "off-" + t);
  const roomState = r => {
    const door = dev(r, "door")?.state || {}, rf = dev(r, "rfid")?.state?.status;
    const cls = [];
    if (on(r, "light") && dev(r, "light").state.on) cls.push("lit");
    if (on(r, "door") && door.open) cls.push("open");
    if (on(r, "door") && door.locked === false) cls.push("unlocked");
    if (on(r, "motion") && dev(r, "motion").state.motion) cls.push("motion");
    if (on(r, "rfid") && rf === "valid") cls.push("rf-valid"); else if (on(r, "rfid") && rf === "invalid") cls.push("rf-invalid");
    cls.push(...offs(r, ["light", "door", "motion", "rfid"]));
    const yn = (v, a, b) => v === true ? a : v === false ? b : "—";
    return {cls, t: {
      door: on(r, "door") ? `${yn(door.open, "OUVERTE", "FERMÉE")} · ${yn(door.locked, "VERROUILLÉE", "DÉVERROUILLÉE")}` : "HORS LIGNE",
      rfid: on(r, "rfid") ? (rf === "valid" ? "VALIDE" : rf === "invalid" ? "REFUSÉ" : "EN ATTENTE") : "HORS LIGNE",
      lamp: on(r, "light") ? yn(dev(r, "light").state.on, "ALLUMÉE", "ÉTEINTE") : "HORS LIGNE",
      motion: on(r, "motion") ? yn(dev(r, "motion").state.motion, "MOUVEMENT", "AUCUN") : "HORS LIGNE",
      card: r.last_card?.card_id || "····"}, v: {}};
  };
  const zoneState = (z, code) => {
    const v = z.values || {}, cls = [], t = {}, vv = {};
    const st = (ty, k) => dev(z, ty)?.state?.[k];
    if (on(z, "light") && st("light", "on")) cls.push("lit");
    if (on(z, "ac") && st("ac", "on")) cls.push("ac-on");
    if (on(z, "siren") && st("siren", "on")) cls.push("siren-on");
    if (on(z, "warning") && st("warning", "on")) cls.push("warn-on");
    if (on(z, "motion") && st("motion", "motion")) cls.push("motion");
    if (on(z, "smoke") && st("smoke", "smoke")) cls.push("smoke");
    cls.push(...offs(z, ["light", "ac", "siren", "warning", "motion", "smoke", "temp", "level"]));
    const rule = c => z.rules.find(r => r.code === c);
    const hi = code === "restaurant" ? rule("ac_temp")?.params.high : rule("temp_warning")?.params.max_c;
    const temp = on(z, "temp") ? v.temp : null;
    if (temp != null && hi != null && temp > hi) cls.push("hot");
    const onoff = (ty, a, b) => on(z, ty) ? (st(ty, "on") ? a : b) : "HORS LIGNE";
    t.temp = temp != null ? temp.toFixed(1) + "°" : "—";
    t.lamp = onoff("light", "ALLUMÉ", "ÉTEINT"); t.ac = onoff("ac", "ACTIVE", "ARRÊT"); t.siren = onoff("siren", "ACTIVE", "SILENCE"); t.warn = onoff("warning", "ALLUMÉ", "ÉTEINT");
    t.smoke = on(z, "smoke") ? (st("smoke", "smoke") ? "FUMÉE !" : "RAS") : "HORS LIGNE";
    const tt = temp == null ? 0 : Math.max(0, Math.min(1, (temp - 10) / 30));
    vv.merc = {y: 202 - 150 * tt, h: 150 * tt};
    if (code === "pool") {
      const lv = on(z, "level") && v.level != null ? v.level : null, c = Math.max(0, Math.min(120, lv ?? 0));
      t.level = lv != null ? lv + " cm" : "—";
      vv.water = Math.min(160, (120 - c) * 1.3333); vv.mark = 316 - c * 1.3333 - 6;
      const min = rule("level_alert")?.params.min_cm; if (min != null) vv.minline = 316 - Math.min(120, min) * 1.3333;
    }
    return {cls, t, v: vv};
  };

  const apply = (root, st) => {
    root.className = "scene " + st.cls.join(" ") + (root.classList.contains("swipe") ? " swipe" : "");
    root.querySelectorAll("[data-t]").forEach(n => { if (st.t[n.dataset.t] != null) n.textContent = st.t[n.dataset.t]; });
    const v = st.v || {};
    root.querySelectorAll("[data-v]").forEach(n => {
      const k = n.dataset.v, x = v[k]; if (x == null) return;
      if (k === "merc") { n.style.y = x.y + "px"; n.style.height = x.h + "px"; if (n.tagName === "circle") return; }
      else if (k === "water") n.style.transform = `translateY(${x}px)`;
      else if (k === "mark") n.style.transform = `translateY(${x}px)`;
      else if (k === "minline") { n.setAttribute("y1", x); n.setAttribute("y2", x); }
    });
  };
  /* Rend la scène avec l'ancien état puis passe au nouveau : les transitions CSS jouent à chaque rafraîchissement. */
  const mount = (key, st) => {
    const el = document.querySelector(".scene"); if (!el) return;
    apply(el, LAST[key] || st);
    requestAnimationFrame(() => requestAnimationFrame(() => { const e = document.querySelector(".scene"); if (e) apply(e, st); }));
    LAST[key] = st;
  };
  const swipe = () => { const el = document.querySelector(".scene"); if (!el) return; el.classList.remove("swipe"); void el.getBoundingClientRect(); el.classList.add("swipe"); setTimeout(() => el.classList.remove("swipe"), 2500); };
  return {room, restaurant, pool, roomState, zoneState, mount, swipe};
})();
