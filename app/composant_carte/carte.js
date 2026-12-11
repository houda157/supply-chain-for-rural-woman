"use strict";
// ---------------------------------------------------------------- protocole Streamlit
const envoyer = (type, x = {}) => window.parent.postMessage({ isStreamlitMessage: true, type: "streamlit:" + type, ...x }, "*");
const $ = id => document.getElementById(id);
const h = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const nb = (v, d = 1) => v == null ? null : v.toLocaleString("fr-FR", { maximumFractionDigits: d });
const val = (v, u = "", d = 1) => v == null ? null : nb(v, d) + (u ? " " + u : "");
const pct = v => v == null ? null : nb(v * 100, 0) + " %";
const heure = m => m == null ? "indisponible" : `${Math.floor(m / 60)} h ${String(Math.round(m % 60)).padStart(2, "0")}`;

// ---------------------------------------------------------------- état
let D = null, args0 = {}, S = {
  run: null, sem: null, jour: 0, vue: "tournees", sec: null, fond: "clair",
  ref: false, rel: false, obj: { hub: true, site: true, productrice: true, client: true, ns: true }, sel: null, calques: false, insp: innerWidth > 900,
};
const VUES = { tournees: "Tournées", flux: "Poste et transporteurs", att: "Qui dépend de quel hub", secours: "Plan de secours" };
const OBJ = { hub: "Hubs ouverts", site: "Sites non retenus", productrice: "Productrices", client: "Clients", ns: "Commandes non livrées" };
const TYPES = { hub: "Hub ouvert", site: "Site candidat non retenu", productrice: "Productrice", client: "Client", tour: "Tournée" };
const CANAUX = { POSTE: ["La Poste", "#b0246f", "point"], TRANSP: ["Transporteur", "#6a4ce2", "tiret"], LOUAGE: ["Louage entre hubs", "#8a5a00", "point"], NAVETTE: ["Navette entre hubs", "#2a1533", "plein"] };
const R = () => D.runs.find(r => r.id === S.run), W = () => R().sem[S.sem] || { tours: [], flux: [], ns: [], hubs: {} }, P = id => R().points[id];
const teinte = hub => R().couleurs[hub] || "#8f8496";

// Lien partageable : l'état est dans l'ancre (#…) de la page, que Streamlit ne lit pas.
const enTexte = () => {
  const u = new URLSearchParams({ run: S.run, sem: S.sem, jour: S.jour, vue: S.vue, fond: S.fond, obj: Object.keys(S.obj).filter(k => S.obj[k]).join(".") });
  if (S.rel) u.set("rel", 1);
  if (S.sel) u.set("sel", S.sel.t + ":" + S.sel.id);
  const c = map.getCenter(); u.set("c", [c.lat.toFixed(4), c.lng.toFixed(4), +map.getZoom().toFixed(2)].join(","));
  return u.toString();
};
function deTexte(t) {
  const u = new URLSearchParams(t); if (!u.get("vue")) return null;
  const c = (u.get("c") || "").split(",").map(Number), s = (u.get("sel") || "").split(":");
  return { run: u.get("run"), sem: u.get("sem"), jour: +u.get("jour") || 0, rel: u.get("rel") === "1", vue: VUES[u.get("vue")] ? u.get("vue") : "tournees", fond: FONDS[u.get("fond")] ? u.get("fond") : "clair",
    obj: Object.fromEntries(Object.keys(OBJ).map(k => [k, (u.get("obj") || "").split(".").includes(k)])),
    sel: s.length === 2 ? { t: s[0], id: s[1] } : null, c: c.length === 3 && c.every(isFinite) ? c : null };
}
function memoriser() {
  if (!D) return;
  const t = enTexte();
  try { sessionStorage.setItem("projetro_carte", t); const p = window.parent; p.history.replaceState(p.history.state, "", p.location.pathname + p.location.search + "#" + t); } catch (e) { /* page hôte non accessible */ }
}
const prevenir = () => envoyer("setComponentValue", { value: { run: S.run, semaine: +S.sem }, dataType: "json" });

// ---------------------------------------------------------------- carte
// Moteur MapLibre, comme la carte SmartCapex dont cette page s'inspire : fond vectoriel, relief, barre d'outils.
const FONDS = { clair: ["Plan", "positron"], detail: ["Plan détaillé", "liberty"], satellite: ["Satellite", null], aucun: ["Sans fond", null] };
const VIDE = { type: "FeatureCollection", features: [] };
const reduit = matchMedia("(prefers-reduced-motion: reduce)").matches, duree = reduit ? 0 : 900;
const styleNu = () => ({ version: 8, sources: {}, layers: [{ id: "fond", type: "background", paint: { "background-color": "#e9eee9" } }] });
const styleSatellite = () => ({ version: 8, sources: { sat: { type: "raster", tiles: ["https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"], tileSize: 256, maxzoom: 18, attribution: "Imagerie © Esri" } },
  layers: [{ id: "fond", type: "background", paint: { "background-color": "#2a1d30" } }, { id: "sat", type: "raster", source: "sat", paint: { "raster-saturation": -.25, "raster-brightness-max": .9 } }] });
// Teintes du fond « Plan » : mer, forêts et villes lisibles, mais en retrait derrière les données.
function teinter(st) {
  const c = { background: ["background-color", "#f4f3ee"], water: ["fill-color", "#cbdde4"], park: ["fill-color", "#e3ebdd"], landcover_wood: ["fill-color", "#dbe6d3"], landuse_residential: ["fill-color", "#e9e6de"],
    waterway: ["line-color", "#b9d0da"], highway_major_inner: ["line-color", "#ffffff"], highway_major_casing: ["line-color", "#d8d5cc"], highway_motorway_casing: ["line-color", "#cfcabd"], boundary_3: ["line-color", "#a9b3ac"] };
  for (const l of st.layers) {
    // Noms en français ou en lettres latines seulement : deux écritures par ville chargeaient la carte.
    if (l.type === "symbol" && l["source-layer"] === "place") l.layout = { ...l.layout, "text-field": ["coalesce", ["get", "name:fr"], ["get", "name:latin"], ["get", "name"]] };
    if (c[l.id]) l.paint = { ...l.paint, [c[l.id][0]]: c[l.id][1] };
  }
  return st;
}
let fondOk = true, demandeFond = 0, pret = false, map;
try {
  map = new maplibregl.Map({ container: "map", style: styleNu(), center: [9.2, 36.55], zoom: 7.6, minZoom: 5, maxZoom: 17, maxPitch: 70, attributionControl: false, fadeDuration: reduit ? 0 : 200,
    locale: { "NavigationControl.ZoomIn": "Zoomer", "NavigationControl.ZoomOut": "Dézoomer", "NavigationControl.ResetBearing": "Remettre le nord en haut", "AttributionControl.ToggleAttribution": "Sources de la carte" } });
} catch (e) {
  $("etat").hidden = false; $("etat").textContent = "Ce navigateur n'affiche pas la carte (WebGL désactivé). Les autres pages restent utilisables.";
  throw e;
}
map.addControl(new maplibregl.AttributionControl({ compact: true }), "bottom-right");
map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), "top-left");
// Zoom sous la barre d'outils, même colonne : sa hauteur change sur téléphone
const placerZoom = () => { const o = $("outils"); document.querySelector(".maplibregl-ctrl-top-left").style.top = o.offsetTop + o.offsetHeight + 10 + "px"; };
new ResizeObserver(placerZoom).observe($("outils"));
map.addControl(new maplibregl.ScaleControl({ unit: "metric" }), "bottom-right");
map.on("moveend", memoriser);
map.on("zoom", () => $("map").classList.toggle("zoom-fin", map.getZoom() >= 10.3));
map.on("error", e => { if (e.sourceId === "openmaptiles" || e.sourceId === "sat") etatFond(false); });

function etatFond(ok) { fondOk = ok; const e = $("etat"); e.hidden = ok; e.textContent = "Le fond de carte ne se charge pas, ou lentement. Vos données restent affichées."; }
async function poserFond() {
  const n = ++demandeFond, nom = FONDS[S.fond][1];
  etatFond(true);
  const lent = setTimeout(() => n === demandeFond && etatFond(false), 7000);
  let st = S.fond === "satellite" ? styleSatellite() : styleNu(), ok = true;
  if (nom) try {
    const r = await fetch("https://tiles.openfreemap.org/styles/" + nom); if (!r.ok) throw r.status;
    st = await r.json(); if (nom === "positron") st = teinter(st);
  } catch (e) { ok = false; }
  clearTimeout(lent);
  if (n !== demandeFond) return;
  etatFond(ok);
  // Le relief des tracés se pose sous les noms de lieux ; le style remplacé emporte nos couches, on les remet.
  pret = false;
  map.once("style.load", () => { if (n === demandeFond) { installer(); pret = true; if (D) { dessinerLiens(); relief(); } } });
  map.setStyle(st, { diff: false });
}
const TAILLE = k => ["*", ["get", "w"], ["interpolate", ["linear"], ["zoom"], 6, .75 * k, 9, k, 13, 1.8 * k]];
function installer() {
  for (const id of ["relief", "altitude"]) map.addSource(id, { type: "raster-dem", tiles: ["https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"], encoding: "terrarium", tileSize: 256, maxzoom: 12, attribution: "Relief © Mapzen, SRTM" });
  map.addSource("liens", { type: "geojson", data: VIDE, promoteId: "n" });
  map.addSource("progres", { type: "geojson", data: VIDE });
  const texte = map.getStyle().layers.find(l => l.type === "symbol")?.id;
  if (S.fond !== "aucun") map.addLayer({ id: "ombrage", type: "hillshade", source: "relief", paint: { "hillshade-exaggeration": S.fond === "satellite" ? .15 : .28, "hillshade-shadow-color": "#5a6b5f", "hillshade-highlight-color": "#ffffff", "hillshade-accent-color": "#8a9a8d" } }, texte);
  const rond = { "line-cap": "round", "line-join": "round" }, op = ["coalesce", ["get", "op"], 1];
  map.addLayer({ id: "l-bord", type: "line", source: "liens", layout: rond, filter: ["!=", ["get", "g"], "ref"], paint: { "line-color": "#fff", "line-width": ["+", 3, ["get", "w"]], "line-opacity": ["*", .8, op] } }, texte);
  for (const [g, d] of [["ref", [1, 2]], ["plein", null], ["tiret", [2.4, 1.8]], ["point", [.1, 2]]])
    map.addLayer({ id: "l-" + g, type: "line", source: "liens", layout: g === "tiret" || g === "ref" ? { "line-join": "round" } : rond, filter: ["==", ["get", "g"], g],
      paint: { "line-color": ["get", "c"], "line-width": ["interpolate", ["linear"], ["zoom"], 6, ["*", .8, ["get", "w"]], 9, ["case", ["boolean", ["feature-state", "vise"], false], ["+", 3, ["get", "w"]], ["get", "w"]], 14, ["*", 1.8, ["get", "w"]]], "line-opacity": op, ...(d ? { "line-dasharray": d } : {}) } }, texte);
  if (!map.hasImage("fleche")) {
    const k = document.createElement("canvas"); k.width = k.height = 24; const x = k.getContext("2d");
    x.beginPath(); x.moveTo(7, 4); x.lineTo(17, 12); x.lineTo(7, 20); x.lineWidth = 4; x.lineCap = x.lineJoin = "round"; x.strokeStyle = "#fff"; x.stroke();
    map.addImage("fleche", x.getImageData(0, 0, 24, 24), { pixelRatio: 2 });
  }
  map.addLayer({ id: "l-sens", type: "symbol", source: "liens", minzoom: 8, filter: ["==", ["get", "sens"], 1], layout: { "symbol-placement": "line", "symbol-spacing": 70, "icon-image": "fleche", "icon-size": .62, "icon-allow-overlap": true, "icon-ignore-placement": true }, paint: { "icon-opacity": op } }, texte);
  map.addLayer({ id: "l-progres", type: "line", source: "progres", layout: rond, paint: { "line-color": ["get", "c"], "line-width": 5.5 } }, texte);
  map.addLayer({ id: "l-cible", type: "line", source: "liens", filter: ["!=", ["get", "g"], "ref"], paint: { "line-width": 16, "line-opacity": 0 } });
}
function relief() {
  $("b-3d").setAttribute("aria-pressed", S.rel);
  if (!pret) return;
  map.setTerrain(S.rel ? { source: "altitude", exaggeration: 2 } : null);
}
// Survol et clic des tracés ; les objets (marqueurs) gèrent les leurs.
let vise = null;
const viser = id => { if (vise != null && map.getSource("liens")) map.setFeatureState({ source: "liens", id: vise }, { vise: false }); vise = id; if (id != null) map.setFeatureState({ source: "liens", id }, { vise: true }); };
map.on("mousemove", "l-cible", e => { const f = e.features[0]; map.getCanvas().style.cursor = f.properties.k ? "pointer" : ""; viser(f.id ?? null); if (f.properties.tip) bulle(f.properties.tip, e.originalEvent); });
map.on("mouseleave", "l-cible", () => { map.getCanvas().style.cursor = ""; viser(null); bulle(null); });
map.on("click", e => {
  const f = map.getLayer("l-cible") ? map.queryRenderedFeatures(e.point, { layers: ["l-cible"] }).find(x => x.properties.k) : null;
  choisir(f ? { t: "tour", id: f.properties.k } : null);
});
function bulle(t, e) { const b = $("bulle"); b.hidden = !t; if (t) { b.textContent = t; const l = b.offsetWidth; b.style.left = Math.min(innerWidth - l - 8, e.clientX + 14) + "px"; b.style.top = Math.max(6, e.clientY - 40) + "px"; } }
const metres = (a, b) => new maplibregl.LngLat(a[1], a[0]).distanceTo(new maplibregl.LngLat(b[1], b[0]));
const cacheTrace = {};
function decoder(s) {
  const o = []; let i = 0, c = [0, 0];
  while (i < s.length) { for (const k of [0, 1]) { let r = 0, d = 0, x; do { x = s.charCodeAt(i++) - 63; r |= (x & 31) << d; d += 5; } while (x >= 32); c[k] += r & 1 ? ~(r >> 1) : r >> 1; } o.push([c[0] / 1e5, c[1] / 1e5]); }
  return o;
}
function route(a, b) {
  const k = a + ">" + b;
  const kr = (R().tr || "") + k;
  if (R().routier && D.routes[kr]) return cacheTrace[kr] ||= decoder(D.routes[kr]);
  return P(a) && P(b) ? [P(a).xy, P(b).xy] : [];
}
const trace = t => t.pts.slice(1).flatMap((p, i) => route(t.pts[i], p));
const cleTour = t => [t.j, t.v, t.inst].join("-");
const toursVisibles = () => W().tours.filter(t => !S.jour || t.j === S.jour);
// Une sélection met en avant ce qui la concerne : ses tournées, et les points de ces tournées.
const concerne = t => !S.sel || S.sel.t === "site" || (S.sel.t === "tour" ? S.sel.id === cleTour(t) : t.pts.includes(S.sel.id));

const MAISON = `<path d="M-6.5 1 0 -5.5 6.5 1M-4.5 0V6H4.5V0" fill="none" stroke="#fff" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round"/>`;
function icone(t, c, o = {}) {
  const n = o.taille || 10, m = n / 2, tr = o.q4 ? `stroke="#2a1533" stroke-width="2.5"` : `stroke="#fff" stroke-width="1.6"`;
  let f;
  if (t === "hub") {
    const r = m - 3, per = 2 * Math.PI * r, u = o.usage == null ? null : Math.min(1, o.usage);
    f = `<circle cx="${m}" cy="${m}" r="${m}" fill="#fff"/><circle cx="${m}" cy="${m}" r="${r - 3.2}" fill="${c}"/>` +
      (u == null ? `<circle cx="${m}" cy="${m}" r="${r}" fill="none" stroke="#cbc1d0" stroke-width="3" stroke-dasharray="2 3"/>` :
        `<circle cx="${m}" cy="${m}" r="${r}" fill="none" stroke="#e4dce7" stroke-width="3.6"/><circle cx="${m}" cy="${m}" r="${r}" fill="none" stroke="${u > .995 ? "#b42318" : c}" stroke-width="3.6" stroke-dasharray="${u * per} ${per}" transform="rotate(-90 ${m} ${m})"/>`) +
      `<g transform="translate(${m} ${m}) scale(${n / 44})">${MAISON}</g>`;
  } else if (t === "site") f = `<circle cx="${m}" cy="${m}" r="${m - 1}" fill="#fff" stroke="#6b5f72" stroke-width="1.8" stroke-dasharray="3 2.2"/><g transform="translate(${m} ${m}) scale(${n / 34})" style="filter:invert(.6)">${MAISON}</g>`;
  else if (t === "productrice") f = `<circle cx="${m}" cy="${m}" r="${m - 1}" fill="${o.vide ? "#fff" : c}" ${o.vide ? `stroke="${c}" stroke-width="2.5"` : tr}/>`;
  else f = `<rect x="1" y="1" width="${n - 2}" height="${n - 2}" rx="1.5" fill="${c}" ${tr}/>`;
  const x = o.ns ? `<g transform="translate(${n} 0)"><circle r="6.5" fill="#b42318" stroke="#fff" stroke-width="1.5"/><path d="M-2.4,-2.4l4.8,4.8m0,-4.8l-4.8,4.8" stroke="#fff" stroke-width="1.9" stroke-linecap="round"/></g>` : "";
  return `<svg width="${n}" height="${n}" viewBox="0 0 ${n} ${n}" aria-hidden="true">${f}${x}</svg>`;
}
function tailleProd(id) { const v = (W().vendus || {})[id] || 0; return v ? 9 + Math.sqrt(v) * 1.1 : 11; }

function objets() {
  const ns = new Set(S.vue === "secours" ? (R().secours[S.sec] || []).filter(([, hub]) => !hub).map(([id]) => id) : S.obj.ns ? W().ns.map(r => r.point_id) : []);
  return Object.entries(R().points).filter(([id, p]) => S.obj[p.t] || ns.has(id)).map(([id, p]) => ({ id, p, ns: ns.has(id) }));
}
let marqueurs = [];
function dessinerObjets() {
  marqueurs.forEach(m => m.remove()); marqueurs = [];
  const proches = !S.sel || S.sel.t === "site" ? null : new Set([S.sel.id, ...W().tours.filter(concerne).flatMap(t => t.pts), ...(S.sel.t === "hub" ? Object.entries(R().points).filter(([, p]) => p.hub === S.sel.id).map(([k]) => k) : [])]);
  if (proches && P(S.sel.id)?.hub) proches.add(P(S.sel.id).hub);
  const rang = { hub: 4, site: 1, productrice: 2, client: 2 };
  for (const { id, p, ns } of objets()) {
    const hub = p.t === "hub", c = hub ? teinte(id) : teinte(p.hub), sel = S.sel && S.sel.id === id;
    const n = hub ? 40 : p.t === "site" ? 22 : p.t === "productrice" ? tailleProd(id) : p.sous === "particulier" ? 12 : 15;
    const vendu = W().vendus ? W().vendus[id] || 0 : null;
    const el = document.createElement("div");
    el.className = `obj ${hub ? "hub" : "petit"} ${sel ? "sel" : ""} ${proches && !proches.has(id) ? "faible" : ""}`;
    el.style.cssText = `width:${n}px;height:${n}px;z-index:${sel ? 7 : ns && !hub ? 3 : rang[p.t]}`;
    el.innerHTML = icone(p.t, c, { taille: n, q4: p.q4, vide: p.t === "productrice" && vendu === 0, ns, usage: hub ? (W().hubs[id] || {}).traitement : null }) + `<span class="nom">${h(p.nom)}</span>`;
    const m = new maplibregl.Marker({ element: el }).setLngLat([p.xy[1], p.xy[0]]).addTo(map);
    el.tabIndex = 0; el.setAttribute("role", "button"); el.setAttribute("aria-label", `${TYPES[p.t]} ${p.nom}${ns ? ", commande non livrée" : ""}`);
    el.onclick = e => { e.stopPropagation(); pointer(map.project([p.xy[1], p.xy[0]])); };
    el.onkeydown = e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); choisir({ t: p.t, id }); } };
    el.onmouseenter = e => bulle(`${p.nom} · ${TYPES[p.t].toLowerCase()}` + (hub && W().hubs[id]?.traitement != null ? ` · traitement utilisé à ${pct(W().hubs[id].traitement)}` : p.t === "productrice" && vendu ? ` · ${val(vendu, "kg")} vendus` : "") + (ns ? " · commande non livrée" : ""), e);
    el.onmouseleave = () => bulle(null);
    marqueurs.push(m);
  }
}
// Objets superposés : on propose la liste plutôt que d'en ouvrir un au hasard.
let choix = null;
function pointer(pt) {
  const pres = objets().map(o => { const q = map.project([o.p.xy[1], o.p.xy[0]]); return { ...o, d: Math.hypot(q.x - pt.x, q.y - pt.y) }; }).filter(o => o.d < 14).sort((a, b) => a.d - b.d);
  if (pres.length <= 1) return pres[0] && choisir({ t: pres[0].p.t, id: pres[0].id });
  const div = document.createElement("div"); div.innerHTML = `<b>${pres.length} objets ici</b>`;
  choix?.remove(); choix = new maplibregl.Popup({ maxWidth: "270px", closeButton: false }).setLngLat(map.unproject(pt));
  for (const o of pres) { const b = document.createElement("button"); b.className = "lien"; b.textContent = `${o.p.nom} (${TYPES[o.p.t].toLowerCase()})`; b.onclick = () => { choix.remove(); choisir({ t: o.p.t, id: o.id }); }; div.append(b); }
  bulle(null); choix.setDOMContent(div).addTo(map);
}
function dessinerLiens() {
  if (!pret || !map.getSource("liens")) return;
  const F = [], ajout = (co, p) => { if (co.length > 1) F.push({ type: "Feature", properties: { n: F.length + 1, w: 3, g: "plein", ...p }, geometry: { type: "LineString", coordinates: co.map(([a, b]) => [b, a]) } }); };
  const ref = D.runs.find(x => x.id === D.reference);
  if (S.ref && ref && ref.id !== S.run && !R().region && ref.sem[S.sem] && S.vue === "tournees") {
    const moi = S.run; S.run = ref.id; // tracés lus dans le run de référence
    for (const t of toursVisibles()) ajout(trace(t), { c: "#453a4b", w: 2, g: "ref", op: .75 });
    S.run = moi;
  }
  if (S.vue === "tournees") for (const t of toursVisibles()) {
    const moi = concerne(t), jouer = jeu ? .3 : 1;
    ajout(trace(t), { c: teinte(t.hub), w: S.sel && moi && S.sel.t !== "hub" ? 5 : 3.2, op: moi ? jouer : .14, g: t.inst === "collecte" ? "tiret" : "plein", sens: moi && !jeu && t.inst !== "collecte" ? 1 : 0, k: cleTour(t), tip: `${t.inst === "collecte" ? "Collecte" : "Livraison"} · camion ${t.v} · jour ${t.j} · ${t.n} arrêts` });
  }
  if (S.vue === "flux") for (const f of W().flux) {
    const [n, c, g] = CANAUX[f.type] || [f.type, "#6b5f72", "plein"];
    ajout(route(f.o, f.d), { c, g, w: Math.min(8, 2 + Math.sqrt(f.kg) / 3), sens: g === "plein" ? 1 : 0, tip: `${n} · ${val(f.kg, "kg")}${f.cout != null ? " · " + val(f.cout, "DT") : ""} · vers ${P(f.d).nom}` });
  }
  if (S.vue === "att") for (const [id, p] of Object.entries(R().points)) if (p.hub && S.obj[p.t] && P(p.hub)) ajout([p.xy, P(p.hub).xy], { c: teinte(p.hub), w: 2, g: p.t === "client" ? "tiret" : "plein", op: !S.sel || S.sel.id === id || S.sel.id === p.hub ? .9 : .15 });
  if (S.vue === "secours") for (const [id, hub] of R().secours[S.sec] || []) {
    const p = P(id); if (!p || !hub || !P(hub)) continue;
    ajout([p.xy, P(hub).xy], { c: hub !== p.hub ? "#2a1533" : teinte(hub), w: hub !== p.hub ? 3 : 1.6, tip: `${p.nom} → ${P(hub).nom}${hub !== p.hub ? " (change de hub)" : ""}` });
  }
  vise = null; map.getSource("liens").setData({ type: "FeatureCollection", features: F });
}

// ---------------------------------------------------------------- panneaux
const dl = L_ => "<dl>" + L_.map(([k, v]) => `<dt>${h(k)}</dt><dd class="${v == null ? "nd" : ""}">${v == null ? "indisponible" : h(v)}</dd>`).join("") + "</dl>";
const src = t => `<p class="src">Source : ${h(t)}</p>`;
function legende() {
  const l = (svg, t) => `<div class="leg"><span>${svg}</span><span>${h(t)}</span></div>`;
  const tr = (c, d, w = 3) => `<svg width="28" height="10"><path d="M0,5H28" stroke="${c}" stroke-width="${w}" ${d ? `stroke-dasharray="${d}"` : ""}/></svg>`;
  let o = l(icone("hub", "#8f8496", { taille: 26, usage: .7 }), "Hub, anneau : capacité utilisée");
  if (S.vue === "tournees") o += l(tr("#655770"), "Livraison aux clients") + l(tr("#655770", "7 5"), "Collecte chez les productrices") + (S.ref && S.run !== D.reference && !R().region ? l(tr("#453a4b", "2 4", 2), "Tournées de la semaine normale") : "");
  if (S.vue === "flux") { const u = [...new Set(W().flux.map(f => f.type))]; o += u.length ? u.map(k => l(tr((CANAUX[k] || [])[1] || "#6b5f72", { point: "1 5", tiret: "7 5" }[(CANAUX[k] || [])[2]]), (CANAUX[k] || [k])[0])).join("") + `<p class="src">Épaisseur : kg envoyés</p>` : `<p class="src">Aucun envoi externe cette semaine.</p>`; }
  if (S.vue === "att") o += l(tr("#655770", null, 2), "Productrice") + l(tr("#655770", "3 5", 2), "Client");
  if (S.vue === "secours") o += l(tr("#2a1533"), "Change de hub") + l(tr("#8f8496", null, 2), "Garde son hub");
  if (S.obj.productrice) o += l(icone("productrice", "#8f8496", { taille: 14 }), "Productrice (taille : kg vendus)") + l(icone("productrice", "#8f8496", { taille: 14, vide: true }), "Aucune vente") + l(icone("productrice", "#8f8496", { taille: 14, q4: true }), "4x4 obligatoire");
  if (S.obj.client) o += l(icone("client", "#8f8496", { taille: 13 }), "Client");
  if (S.obj.ns || S.vue === "secours") o += l(`<svg width="14" height="14"><circle cx="7" cy="7" r="6.5" fill="#b42318"/><path d="M4.6,4.6l4.8,4.8m0,-4.8l-4.8,4.8" stroke="#fff" stroke-width="1.9"/></svg>`, S.vue === "secours" ? "Non desservi en secours" : "Commande non livrée");
  return o;
}
function dessinerVues() {
  const sec = Object.keys(R().secours);
  $("vues").innerHTML = Object.entries(VUES).map(([k, n]) => `<button data-v="${k}" aria-pressed="${S.vue === k}" ${k === "secours" && !sec.length ? "disabled title='Pas de scénario de secours dans ce run'" : ""}>${n}</button>`).join("");
  $("vues").querySelectorAll("button").forEach(b => b.onclick = () => { arreter(); S.vue = b.dataset.v; if (S.sel?.t === "tour" && S.vue !== "tournees") S.sel = null; rendre(); $("vues").querySelector(`[data-v=${S.vue}]`).focus(); });
  const peut = S.run !== D.reference && !R().region && S.vue === "tournees" && D.runs.some(r => r.id === D.reference);
  $("b-ref").disabled = !peut; $("b-ref").setAttribute("aria-pressed", S.ref && peut);
  $("b-3d").setAttribute("aria-pressed", S.rel);
  $("legende").lastElementChild.innerHTML = legende() + `<p class="src">${S.vue === "tournees" || S.vue === "flux" ? (R().routier ? "Tracés : " + h(D.source_routes) + "." : "Tracés à vol d'oiseau : pas de données routières.") : S.vue === "secours" ? `Scénario M1 : ${h(S.sec)}. Analyse seulement.` : ""}</p>`;
}
function dessinerChiffres() {
  const b = W().bilan, ref = D.runs.find(x => x.id === D.reference), br = ref && ref.id !== S.run ? ref.sem[S.sem]?.bilan : null;
  const ec = (v, r, f, plus) => { if (v == null || r == null) return ""; const d = v - r; return Math.abs(d) < .005 ? "" : `<em class="${(d > 0) === plus ? "mieux" : "pire"}" title="écart avec la semaine normale">${d > 0 ? "+" : "−"}${f(Math.abs(d))}</em>`; };
  const ch = (n, v, e = "") => `<div class="ch"><span>${n}</span><b>${v ?? "indisponible"}</b>${e}</div>`;
  $("chiffres").innerHTML = ch("Commandes livrées", pct(b?.service), ec(b?.service, br?.service, x => nb(x * 100, 0) + " pts", true)) + ch("Non livré", val(b && b.commande - b.livre, "kg", 0)) + ch("Coût par kg livré", val(b?.cout_kg, "DT", 2), ec(b?.cout_kg, br?.cout_kg, x => nb(x, 2) + " DT", false));
}
function dessinerCalques() {
  const e = $("calques"); e.hidden = !S.calques; $("b-calques").setAttribute("aria-expanded", S.calques);
  if (!S.calques) return;
  const cpt = { hub: 0, site: 0, productrice: 0, client: 0, ns: new Set(W().ns.map(n => n.point_id)).size }; Object.values(R().points).forEach(p => cpt[p.t]++);
  const y = e.scrollTop;
  e.innerHTML = `<h3>Afficher</h3>` + Object.entries(OBJ).map(([k, n]) => `<label class="opt"><input type="checkbox" data-o="${k}" ${S.obj[k] ? "checked" : ""}><span>${n}</span><small>${cpt[k]}</small></label>`).join("") +
    `<h3>Fond de carte</h3>` + Object.entries(FONDS).map(([k, f]) => `<label class="opt"><input type="radio" name="fond" value="${k}" ${S.fond === k ? "checked" : ""}><span>${f[0]}</span></label>`).join("") +
    `<p class="src">Données de démonstration, pas des statistiques officielles.</p><h3></h3><button id="b-raz">Réinitialiser les calques</button>`;
  e.scrollTop = y;
  e.querySelectorAll("[data-o]").forEach(i => i.onchange = () => { S.obj[i.dataset.o] = i.checked; rendre(); $("calques").querySelector(`[data-o=${i.dataset.o}]`).focus(); });
  e.querySelectorAll("[name=fond]").forEach(i => i.onchange = () => { S.fond = i.value; poserFond(); rendre(); $("calques").querySelector(`[value=${S.fond}]`).focus(); });
  $("b-raz").onclick = () => { S.obj = Object.fromEntries(Object.keys(OBJ).map(k => [k, true])); S.fond = "clair"; S.ref = false; poserFond(); rendre(); };
}
const nonLivre = id => W().ns.filter(r => r.point_id === id).map(r => `<div class="ecart"><b>${val(r.kg, "kg") ?? "Quantité indisponible"} non livrés</b><br>${h({ offre: "pas assez d'offre chez les productrices", capacite: "capacité insuffisante", delai: "délai trop court", aucun_chemin: "aucun transport possible", collecte_impossible: "collecte impossible" }[r.raisons] || r.raisons)} (${h(r.modules)})</div>`).join("");
function toursDe(test) {
  const l = W().tours.filter(test); if (!l.length) return `<p class="src">Aucune tournée cette semaine.</p>`;
  return l.map(t => `<button class="lien" data-tour="${h(cleTour(t))}">Jour ${t.j} · ${t.inst} · camion ${h(t.v)} · ${t.n} arrêts</button>`).join("");
}
function contenu() {
  const r = R(), w = W();
  if (!S.sel) {
    const b = w.bilan, ref = D.runs.find(x => x.id === D.reference), br = ref && ref.id !== r.id && ref.sem[S.sem] ? ref.sem[S.sem].bilan : null;
    return `<div class="type"><span>Scénario ${h(r.num)}</span></div><h2>${h(r.titre)}</h2><p>${h(r.resume)}</p><p class="src">Ce qui change : ${h(r.changement)}</p>${r.alerte ? `<p class="ecart">${h(r.alerte)}</p>` : ""}<h3>Semaine ${h(S.sem)}</h3>` +
      dl([["Commandes livrées", pct(b?.service)], ...(br ? [["En semaine normale", pct(br.service)]] : []), ["Commandé", val(b?.commande, "kg", 0)], ["Livré", val(b?.livre, "kg", 0)], ["Refusé faute d'offre (M2)", val(b?.m2, "kg", 0)], ["Bloqué au transport (M4)", val(b?.m4, "kg", 0)], ["Coût réel par kg livré", val(b?.cout_kg, "DT", 2)], ["Tournées", String(w.tours.length)]]) +
      `<p class="src">Cliquez sur un hub, une productrice, un client ou une tournée.</p>` + src("commandes, non_servis, cout_reel_points (calcul d'affichage)");
  }
  const { t, id } = S.sel, p = P(id), tete = n => `<div class="type"><span>${TYPES[t]}${p ? " · " + h(id) : ""}</span>${p ? `<button id="x-id" title="Copier l'identifiant">Copier</button>` : ""}<button id="x" aria-label="Fermer la sélection">✕</button></div><h2>${h(n)}</h2>`;
  if (t === "tour") {
    const x = w.tours.find(k => cleTour(k) === id);
    if (!x) return tete("Tournée absente") + `<p>Cette tournée n'existe pas dans la semaine ${h(S.sem)} de ce scénario.</p>`;
    return tete(`${x.inst === "collecte" ? "Collecte" : "Livraison"}, camion ${x.v}`) + dl([["Jour", `${x.j}`], ["Hub", P(x.hub)?.nom], ["Véhicule", x.type || null], ["Départ", heure(x.h[0])], ["Retour", heure(x.h.at(-1))], ["Charge maximale", val(x.max, "kg")]]) +
      `<h3>Arrêts</h3><ol class="arrets" style="--c:${teinte(x.hub)}">${x.pts.map((q, i) => `<li><span>${h(P(q)?.nom || q)}</span><small>${heure(x.h[i])}</small></li>`).join("")}</ol>` + src("M5, tournees.csv");
  }
  if (!p) return tete(id) + "<p>Cet objet n'existe pas dans ce scénario.</p>";
  if (p.t !== t && !(t === "hub" || t === "site")) return tete(p.nom);
  if (p.t === "hub") {
    const k = r.hubs[id], s = w.hubs[id] || {}, nbp = Object.values(r.points).filter(q => q.hub === id && q.t === "productrice").length;
    S.sel.t = "hub";
    return tete(p.nom) + dl([["Construction", (k.option_construction || "").replace("_", " ") || null], ["Productrices rattachées", String(nbp)], ["Traitement utilisé", pct(s.traitement)], ["Flotte utilisée", pct(s.flotte)], ["Capacité de traitement", val(k.capacite_traitement_kg_semaine, "kg/sem.", 0)], ["Capacité de stockage", val(k.capacite_stockage_kg, "kg", 0)], ["Stock en fin de semaine", val(s.stock, "kg")], ["Coût de collecte estimé", val(k.cout_collecte, "DT/kg", 2)]]) +
      (s.ombre || []).filter(o => Math.abs(o.valeur_dt_kg) > 1e-6).map(o => `<div class="ecart"><b>${o.contrainte === "flotte_hub" ? "Flotte saturée" : "Traitement saturé"}</b><br>Un kg de capacité en plus ferait gagner ${val(o.valeur_dt_kg, "DT", 2)}.</div>`).join("") +
      `<h3>Tournées de la semaine</h3>${toursDe(x => x.hub === id)}` + src("M1, M3, M4, M5 (hubs, stock_hubs, kpi_M4, prix_ombre, tournees)");
  }
  if (p.t === "site") return (S.sel.t = "site", tete(p.nom)) + `<p>M1 n'a pas ouvert ce site dans ce scénario.</p>` + (r.sites[id] || []).map(o => `<h3>${h(o.option_construction.replace("_", " "))}</h3>` + dl([["Investissement", val(o.capex_dt, "DT", 0)], ["Frais fixes", val(o.opex_fixe_dt_an, "DT/an", 0)], ["Stockage", val(o.capacite_stockage_kg, "kg", 0)], ["Traitement", val(o.capacite_traitement_kg_semaine, "kg/sem.", 0)]])).join("") + src("sites_hubs.csv");
  if (p.t === "productrice") return tete(p.nom) + nonLivre(id) + dl([["Hub", P(p.hub)?.nom], ["Vendu cette semaine", w.vendus ? val(w.vendus[id] || 0, "kg") : null], ["Déposé au hub", w.deposes ? val(w.deposes[id] || 0, "kg") : null], ["Zone de cueillette", p.cueillette || null], ["Accès", p.q4 ? "4x4 seulement" : "camionnette"]]) + `<h3>Passages du camion</h3>${toursDe(x => x.inst === "collecte" && x.pts.includes(id))}` + src("M1, M2, M3, M5");
  const c = w.commandes ? w.commandes[id] || [0, 0] : null;
  return tete(p.nom) + nonLivre(id) + dl([["Type", { labo: "Laboratoire", marche: "Marché", particulier: "Particulier" }[p.sous] || null], ["Hub", P(p.hub)?.nom], ["Commandes", c && String(c[0])], ["Commandé", c && val(c[1], "kg")], ["Livré ou expédié", w.livres ? val(w.livres[id] || 0, "kg") : null]]) +
    w.flux.filter(f => f.d === id).map(f => `<p>${h((CANAUX[f.type] || [f.type])[0])} : ${val(f.kg, "kg")}${f.cout != null ? ", " + val(f.cout, "DT") : ""}</p>`).join("") + `<h3>Livraisons par camion</h3>${toursDe(x => x.inst === "livraison" && x.pts.includes(id))}` + src("commandes, M4, M5");
}
function dessinerInsp() {
  const e = $("insp"); e.hidden = !S.insp; $("scene").classList.toggle("avec-insp", S.insp); $("b-insp").setAttribute("aria-expanded", S.insp); if (!S.insp) return;
  e.innerHTML = contenu(); e.scrollTop = 0;
  const xi = $("x-id"); if (xi) xi.onclick = async () => { xi.textContent = await copier(S.sel.id) ? "Copié" : "Échec"; };
  const x = $("x"); if (x) x.onclick = () => choisir(null);
  e.querySelectorAll("[data-tour]").forEach(b => b.onclick = () => { S.jour = +b.dataset.tour.split("-")[0]; S.vue = "tournees"; choisir({ t: "tour", id: b.dataset.tour }); });
}
function dessinerTemps() {
  const r = R();
  $("semaines").innerHTML = Object.keys(r.sem).map(t => `<button aria-pressed="${t === S.sem}" data-s="${t}">Semaine ${t}</button>`).join("");
  $("semaines").querySelectorAll("button").forEach(b => b.onclick = () => { arreter(); S.sem = b.dataset.s; garderSel(); rendre(); prevenir(); });
  const de = j => W().tours.filter(t => !j || t.j === j), n = j => de(j).length, max = Math.max(1, ...Array.from({ length: r.jours || 0 }, (_, i) => n(i + 1)));
  const carte = (j, nom) => `<button class="${n(j) ? "" : "vide"}" aria-pressed="${S.jour === j}" data-j="${j}">${nom}<small>${n(j) ? n(j) + (n(j) > 1 ? " tournées" : " tournée") : "repos"}</small>${j ? `<i><b style="width:${100 * n(j) / max}%"></b></i>` : ""}</button>`;
  $("jours").innerHTML = carte(0, "Toute la semaine") + Array.from({ length: r.jours || 0 }, (_, i) => carte(i + 1, "Jour " + (i + 1))).join("");
  $("jours").querySelectorAll("button").forEach(b => b.onclick = () => { arreter(); S.jour = +b.dataset.j; if (S.sel?.t === "tour") S.sel = null; rendre(); $("jours").querySelector(`[data-j="${S.jour}"]`).focus(); });
}
function choisir(s) { S.sel = s; if (s) S.insp = true; rendre(); }
function garderSel() { if (S.sel?.t === "tour" || (S.sel && !P(S.sel.id))) S.sel = null; else if (S.sel) S.sel.t = P(S.sel.id).t; }
function rendre() {
  if (!R()) return;
  if (!R().sem[S.sem]) S.sem = Object.keys(R().sem)[0] ?? null;
  const sec = Object.keys(R().secours); if (!sec.includes(S.sec)) S.sec = sec[0] || null; if (!S.sec && S.vue === "secours") S.vue = "tournees";
  if (S.jour > (R().jours || 0)) S.jour = 0;
  dessinerLiens(); dessinerObjets(); dessinerCalques(); dessinerVues(); dessinerChiffres(); dessinerInsp(); dessinerTemps();
  $("run").value = S.run; memoriser();
}
const marges = () => { const l = innerWidth > 900; return { top: 64, bottom: l && $("legende").open ? $("legende").offsetHeight + 34 : 40, left: l ? 100 : 60, right: l && S.insp ? 350 : 30 }; };
function cadrer(anime = true) {
  const b = new maplibregl.LngLatBounds(); Object.values(R().points).forEach(p => b.extend([p.xy[1], p.xy[0]]));
  if (!b.isEmpty()) map.fitBounds(b, { padding: marges(), pitch: S.rel ? 58 : 0, bearing: S.rel ? -18 : 0, duration: anime ? duree : 0 });
}
// ---------------------------------------------------------------- lecture animée de la semaine
// Les camions roulent sur l'horaire réel de M5 : la position vient des heures d'arrivée à chaque arrêt.
let jeu = null, camions = [];
const CAMION = `<svg viewBox="0 0 24 24"><path d="M2 6h12v10H2zM15 9h4l3 4v3h-7z"/><circle cx="7" cy="17.5" r="2.5"/><circle cx="18" cy="17.5" r="2.5"/></svg>`;
function vider() { camions.forEach(c => c.m.remove()); camions = []; map.getSource("progres")?.setData(VIDE); $("horloge").hidden = true; }
function arreter() { if (!jeu) return; clearTimeout(jeu.t); cancelAnimationFrame(jeu.f); jeu = null; vider(); $("b-jouer").textContent = "▶ Jouer la semaine"; dessinerLiens(); }
function preparer(t) {
  const etapes = [];
  for (let i = 1; i < t.pts.length; i++) {
    const co = route(t.pts[i - 1], t.pts[i]), cum = [0]; if (co.length < 2 || t.h[i] == null || t.h[i - 1] == null) return null;
    for (let k = 1; k < co.length; k++) cum.push(cum[k - 1] + metres(co[k - 1], co[k]));
    etapes.push({ co, cum, de: t.h[i - 1], a: t.h[i] });
  }
  if (!etapes.length) return null;
  const el = document.createElement("div"); el.className = "camion"; el.style.background = teinte(t.hub); el.style.zIndex = 8; el.innerHTML = CAMION;
  return { etapes, c: teinte(t.hub), m: new maplibregl.Marker({ element: el }).setLngLat([etapes[0].co[0][1], etapes[0].co[0][0]]).addTo(map) };
}
function placer(c, min) {
  const vu = [];
  for (const e of c.etapes) {
    if (min >= e.a) { vu.push(...e.co); continue; }
    if (min <= e.de) break;
    const d = (min - e.de) / (e.a - e.de) * e.cum.at(-1); let i = e.cum.findIndex(x => x >= d); i = Math.max(1, i);
    const f = (d - e.cum[i - 1]) / ((e.cum[i] - e.cum[i - 1]) || 1), A = e.co[i - 1], B = e.co[i];
    vu.push(...e.co.slice(0, i), [A[0] + f * (B[0] - A[0]), A[1] + f * (B[1] - A[1])]); break;
  }
  const co = vu.map(([a, b]) => [b, a]); if (co.length) c.m.setLngLat(co.at(-1));
  return co.length > 1 ? { type: "Feature", properties: { c: c.c }, geometry: { type: "LineString", coordinates: co } } : null;
}
function jouerJour(j) {
  vider(); S.jour = j; S.sel = null; rendre();
  const ts = toursVisibles(), hs = ts.flatMap(t => t.h).filter(x => x != null), suite = () => { if (jeu) j < R().jours ? jouerJour(j + 1) : (arreter(), S.jour = 0, rendre()); };
  if (!hs.length) { jeu.t = setTimeout(suite, 500); return; }
  if (reduit) { jeu.t = setTimeout(suite, 2500); return; }
  camions = ts.map(preparer).filter(Boolean);
  const de = Math.min(...hs), a = Math.max(...hs), temps = 5200, t0 = performance.now(); $("horloge").hidden = false;
  const pas = now => {
    if (!jeu) return; const k = Math.min(1, (now - t0) / temps), min = de + k * (a - de);
    $("horloge").textContent = `Jour ${j} · ${heure(Math.floor(min / 5) * 5)}`;
    map.getSource("progres")?.setData({ type: "FeatureCollection", features: camions.map(c => placer(c, min)).filter(Boolean) });
    if (k < 1) jeu.f = requestAnimationFrame(pas); else jeu.t = setTimeout(suite, 500);
  };
  jeu.f = requestAnimationFrame(pas);
}
$("b-jouer").onclick = () => { if (jeu) return arreter(); jeu = {}; S.vue = "tournees"; $("b-jouer").textContent = "■ Arrêter"; jouerJour(1); };

async function copier(t) {
  try { await navigator.clipboard.writeText(t); return true; } catch (e) { /* presse-papiers refusé dans l'iframe : méthode ancienne */ }
  const z = document.createElement("textarea"); z.value = t; document.body.append(z); z.select();
  const ok = document.execCommand("copy"); z.remove(); return ok;
}
// ---------------------------------------------------------------- commandes
$("b-calques").onclick = () => { S.calques = !S.calques; dessinerCalques(); };
$("b-insp").onclick = () => { S.insp = !S.insp; dessinerInsp(); };
$("b-cadre").onclick = () => cadrer();
$("b-3d").onclick = () => { S.rel = !S.rel; relief(); map.easeTo({ pitch: S.rel ? 58 : 0, bearing: S.rel ? -18 : 0, duration: duree }); memoriser(); };
$("b-ref").onclick = () => { S.ref = !S.ref; rendre(); };
$("b-lien").onclick = async () => { memoriser(); const ok = await copier(window.parent.location.href); const s = $("b-lien").lastElementChild; s.textContent = ok ? "Copié" : "Échec"; setTimeout(() => s.textContent = "Lien", 1800); };
$("run").onchange = e => { arreter(); const avant = !!R()?.region; S.run = e.target.value; garderSel(); rendre(); if (avant !== !!R().region) cadrer(); prevenir(); };
document.addEventListener("keydown", e => { if (e.key === "Escape") { if (!$("res").hidden) fermerRes(); else if (S.calques) { S.calques = false; dessinerCalques(); $("b-calques").focus(); } else if (S.sel) choisir(null); }
  if (e.key === "/" && !/INPUT|SELECT/.test(document.activeElement.tagName)) { e.preventDefault(); $("q").focus(); } });
let resultats = [], actif = 0;
const plat = s => s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
function fermerRes() { $("res").hidden = true; $("q").setAttribute("aria-expanded", "false"); }
function chercher() {
  const q = plat($("q").value.trim()); if (!q) return fermerRes();
  resultats = Object.entries(R().points).map(([id, p]) => ({ id, p, s: plat(id) === q ? 0 : plat(p.nom).startsWith(q) ? 1 : plat(id + " " + p.nom + " " + TYPES[p.t]).includes(q) ? 2 : 9 })).filter(x => x.s < 9).sort((a, b) => a.s - b.s).slice(0, 8);
  actif = Math.min(actif, Math.max(0, resultats.length - 1));
  $("res").hidden = false; $("q").setAttribute("aria-expanded", "true");
  $("res").innerHTML = resultats.length ? resultats.map((x, i) => `<li role="option" aria-selected="${i === actif}" data-i="${i}"><span>${h(x.p.nom)}</span><small>${TYPES[x.p.t]}</small></li>`).join("") : `<li class="vide">Aucun résultat dans ce scénario</li>`;
  $("res").querySelectorAll("[data-i]").forEach(li => li.onmousedown = e => { e.preventDefault(); aller(resultats[+li.dataset.i]); });
}
function aller(x) { if (!x) return; fermerRes(); $("q").value = ""; S.obj[x.p.t] = true; choisir({ t: x.p.t, id: x.id }); map.flyTo({ center: [x.p.xy[1], x.p.xy[0]], zoom: Math.max(map.getZoom(), 11.5), padding: { right: innerWidth > 900 ? 320 : 0 }, duration: duree }); }
let delai; $("q").oninput = () => { clearTimeout(delai); delai = setTimeout(() => { actif = 0; chercher(); }, 120); };
$("q").onblur = () => setTimeout(fermerRes, 100);
$("q").onkeydown = e => { if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); actif = (actif + (e.key === "ArrowDown" ? 1 : -1) + resultats.length) % (resultats.length || 1); chercher(); } else if (e.key === "Enter") { clearTimeout(delai); chercher(); aller(resultats[actif]); } };

// ---------------------------------------------------------------- cycle de vie
function hauteur() {
  let H = 760;
  try { const f = window.frameElement, y = f.getBoundingClientRect().top; H = Math.max(600, window.parent.innerHeight - 24); } catch (e) { /* hauteur par défaut */ }
  envoyer("setFrameHeight", { height: H }); setTimeout(() => map.resize(), 60);
}
function recevoir(a) {
  const premier = !D, avant = D; D = a.donnees;
  if (premier || D.runs.length !== avant.runs.length) $("run").innerHTML = D.runs.map(r => `<option value="${h(r.id)}">${h(r.num)} · ${h(r.titre)}</option>`).join("");
  if (premier) {
    S.insp = innerWidth > 900;
    let lien = null, memo = null;
    try { lien = deTexte(window.parent.location.hash.slice(1)); } catch (e) { /* rien */ }
    try { memo = deTexte(sessionStorage.getItem("projetro_carte") || ""); } catch (e) { /* rien */ }
    const e = lien || memo; if (e) { const { c, ...x } = e; Object.assign(S, x); }
    if (!lien || !D.runs.some(r => r.id === S.run)) { S.run = a.run; S.sem = a.semaine == null ? null : String(a.semaine); }
    args0 = { run: a.run, semaine: a.semaine };
    hauteur(); garderSel(); poserFond(); rendre();
    setTimeout(() => { map.resize(); if (e && e.c) map.jumpTo({ center: [e.c[1], e.c[0]], zoom: e.c[2], pitch: S.rel ? 58 : 0, bearing: S.rel ? -18 : 0 }); else cadrer(false); }, 120);
    if (lien && (S.run !== a.run || +S.sem !== a.semaine)) prevenir();
    return;
  }
  const region = !!R()?.region;
  if (a.run !== args0.run) S.run = a.run;
  if (a.semaine !== args0.semaine && a.semaine != null) S.sem = String(a.semaine);
  const bouge = a.run !== args0.run || a.semaine !== args0.semaine || JSON.stringify(D) !== JSON.stringify(avant);
  args0 = { run: a.run, semaine: a.semaine };
  if (bouge) { garderSel(); rendre(); if (region !== !!R()?.region) cadrer(); }
}
window.addEventListener("message", e => { if (e.data && e.data.type === "streamlit:render") recevoir(e.data.args); });
try { window.parent.addEventListener("resize", hauteur); } catch (e) { /* rien */ }
envoyer("componentReady", { apiVersion: 1 });
