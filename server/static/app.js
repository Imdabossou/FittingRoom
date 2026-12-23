"use strict";
// FittingRoom test UI: vanilla JS, no build step.

// ---------- theme: follow the system, remember an override ----------
const THEME_KEY = "wardrobe-theme";
function applyTheme(t) {
  if (t === "light" || t === "dark") document.documentElement.dataset.theme = t;
  else delete document.documentElement.dataset.theme;
}
applyTheme(localStorage.getItem(THEME_KEY));

// ---------- helpers ----------
const $ = (sel, root = document) => root.querySelector(sel);
function h(tag, attrs = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === false || v == null) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "style") el.style.cssText = v; // CSSOM, so the strict CSP allows it
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const k of kids.flat()) if (k != null && k !== false) el.append(k.nodeType ? k : document.createTextNode(k));
  return el;
}
const img = (name) => "/img/" + encodeURIComponent(name);
let toastTimer;
function toast(msg) {
  const t = $("#toast");
  t.textContent = msg; t.classList.add("show");
  clearTimeout(toastTimer); toastTimer = setTimeout(() => t.classList.remove("show"), 3200);
}
async function api(path, opts = {}) {
  const o = { credentials: "same-origin", ...opts };
  if (o.json) { o.body = JSON.stringify(o.json); o.headers = { "Content-Type": "application/json" }; delete o.json; }
  const r = await fetch(path, o);
  if (r.status === 401 && path !== "/api/login") { signIn(); throw new Error("Sign in first."); }
  let data = null;
  try { data = await r.json(); } catch { /* empty */ }
  if (!r.ok) throw new Error((data && (data.detail || data.error)) || `Something went wrong (${r.status}).`);
  return data;
}
function wait(jid, onTick) {
  return new Promise((resolve, reject) => {
    const tick = async () => {
      try {
        const j = await api("/api/jobs/" + jid);
        onTick && onTick(j);
        if (j.state === "done") return resolve(j.result);
        if (j.state === "error") return reject(new Error(j.error || "That didn't work."));
        setTimeout(tick, 1000);
      } catch (e) { reject(e); }
    };
    tick();
  });
}

// ---------- state ----------
const S = {
  tab: "dress", items: [], photos: [], looks: [],
  photo: Number(localStorage.getItem("wardrobe-photo")) || null,
  pick: { upper: 0, lower: 0, dress: 0, outer: 0 },
  shown: null,      // image in the mirror
  look: null,       // the look being shown, if it is a try-on
  why: "", busy: null,
};
const SLOT_NAMES = { upper: "Tops", lower: "Bottoms", dress: "Dresses", outer: "Layers" };
const KINDS = [
  ["top", "Top"], ["jacket", "Jacket or coat"], ["trousers", "Trousers"], ["shorts", "Shorts"],
  ["skirt", "Skirt"], ["dress", "Dress"], ["shoes", "Shoes"], ["other", "Other"],
];
// outlines in a 100 x 100 box, used on the camera and the kind picker
const SHAPES = {
  top: "M34 14 L20 20 L6 40 L18 48 L26 38 L26 88 L74 88 L74 38 L82 48 L94 40 L80 20 L66 14 Q50 26 34 14 Z",
  jacket: "M36 10 L20 16 L10 40 L6 88 L18 88 L22 46 L24 92 L76 92 L78 46 L82 88 L94 88 L90 40 L80 16 L64 10 L50 34 Z",
  trousers: "M28 6 L72 6 L78 94 L58 94 L50 34 L42 94 L22 94 Z",
  shorts: "M24 20 L76 20 L84 76 L56 80 L50 48 L44 80 L16 76 Z",
  skirt: "M32 14 L68 14 L84 86 L16 86 Z",
  dress: "M38 6 L40 20 L32 24 L34 46 L16 94 L84 94 L66 46 L68 24 L60 20 L62 6 Q50 14 38 6 Z",
  shoes: "M14 40 L40 40 L46 54 L50 60 L48 70 L12 70 Z M54 40 L80 40 L86 54 L90 60 L88 70 L52 70 Z",
  other: "M20 20 L80 20 L80 80 L20 80 Z",
  person: "M50 4 a8 9 0 1 0 0.1 0 Z M38 22 L62 22 L74 30 L82 58 L76 60 L68 36 L66 56 L66 96 L54 96 L50 62 L46 96 L34 96 L34 56 L32 36 L24 60 L18 58 L26 30 Z",
};
const shapeSvg = (k) => {
  const s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  s.setAttribute("viewBox", "0 0 100 100"); s.setAttribute("aria-hidden", "true");
  s.innerHTML = `<path d="${SHAPES[k] || SHAPES.other}"/>`;
  return s;
};

// ---------- sign in ----------
function signIn() {
  $("#tabs").hidden = true;
  const input = h("input", { inputmode: "numeric", autocomplete: "current-password", maxlength: "12", "aria-label": "Passcode" });
  const err = h("p", { class: "small", role: "alert" });
  const form = h("form", { class: "signin", onsubmit: async (e) => {
    e.preventDefault();
    const fd = new FormData(); fd.append("passcode", input.value);
    try { await api("/api/login", { method: "POST", body: fd }); start(); }
    catch (ex) { err.textContent = ex.message; input.select(); }
  } },
    h("h1", {}, "FittingRoom"),
    h("p", { class: "muted" }, "Enter the passcode from the server's data folder (passcode.txt)."),
    input, err, h("button", { class: "btn primary wide" }, "Sign in"));
  $("#screen").replaceChildren(form);
  input.focus();
}

// ---------- navigation ----------
function go(tab) {
  S.tab = tab;
  for (const b of document.querySelectorAll("#tabs button")) b.setAttribute("aria-current", b.dataset.tab === tab ? "page" : "false");
  ({ dress: drawDress, closet: drawCloset, looks: drawLooks, me: drawMe })[tab]();
}
document.querySelectorAll("#tabs button").forEach((b) => b.addEventListener("click", () => go(b.dataset.tab)));

async function load() {
  [S.items, S.photos] = await Promise.all([api("/api/items"), api("/api/photos")]);
  if (!S.photos.some((p) => p.id === S.photo)) S.photo = S.photos[0] ? S.photos[0].id : null;
}
async function start() {
  try { await load(); } catch { return; }
  $("#tabs").hidden = false;
  go(S.tab);
}

// ---------- dress: the mirror and the rails ----------
function currentPhoto() { return S.photos.find((p) => p.id === S.photo); }
function picked() { return ["dress", "lower", "upper", "outer"].map((s) => S.pick[s]).filter(Boolean); }

function savePick() { localStorage.setItem("wardrobe-pick", JSON.stringify(S.pick)); }
try { Object.assign(S.pick, JSON.parse(localStorage.getItem("wardrobe-pick") || "{}")); } catch { /* fresh start */ }

function buildMirror() {
  const ph = currentPhoto();
  const mirror = h("figure", { class: "mirror" });
  if (!ph) {
    mirror.append(h("div", { class: "empty" },
      h("h2", {}, "Add a photo of yourself"),
      h("p", { class: "muted" }, "A full-length photo, facing the camera, in fitted clothes. It stays on this server."),
      h("button", { class: "btn primary", onclick: () => addPhoto() }, "Add a photo")));
    return mirror;
  }
  const orig = S.look && S.showOrig;
  mirror.append(h("img", { src: img(orig ? ph.file : (S.shown || ph.file)), alt: S.look && !orig ? "You, wearing the chosen clothes" : "Your photo" }));
  if (S.photos.length > 1) {
    mirror.append(h("div", { class: "photos" }, S.photos.slice(0, 5).map((p) =>
      h("button", { "aria-pressed": String(p.id === S.photo), "aria-label": "Use this photo", onclick: () => {
        S.photo = p.id; localStorage.setItem("wardrobe-photo", p.id); showLatest();
      } }, h("img", { src: img(p.file), alt: "" })))));
  }
  const tools = h("div", { class: "tools" });
  if (S.look) {
    tools.append(
      h("button", { class: "icon-btn", "aria-pressed": String(!!S.showOrig), onclick: () => { S.showOrig = !S.showOrig; refreshMirror(); } }, "Original"),
      h("button", { class: "icon-btn", disabled: !!S.busy, onclick: () => tryOn(1 + Math.floor(Math.random() * 1e6)) }, "Another version"),
      h("button", { class: "icon-btn", "aria-pressed": String(!!S.look.saved), onclick: async () => {
        S.look.saved = S.look.saved ? 0 : 1;
        await api(`/api/looks/${S.look.id}`, { method: "PATCH", json: { saved: !!S.look.saved } });
        toast(S.look.saved ? "Saved to Looks." : "Removed from Looks."); refreshMirror();
      } }, S.look.saved ? "Saved" : "Save look"));
  }
  mirror.append(tools);
  if (S.why && !S.busy) mirror.append(h("p", { class: "why" }, S.why));
  if (S.busy) mirror.append(S.busy.el);
  return mirror;
}

// swap only the mirror and the buttons, so the rails keep their scroll position
function refreshMirror() {
  const old = $(".mirror");
  if (!old) return;
  old.replaceWith(buildMirror());
  const ready = !!currentPhoto() && !S.busy;
  const t = $("#try"); if (t) { t.disabled = !picked().length || !ready; t.textContent = S.look ? "Showing this outfit" : "Try it on"; if (S.look) t.disabled = true; }
  const g = $("#suggest"); if (g) g.disabled = !!S.busy || S.items.filter((i) => i.tryable).length < 2;
}

// show the newest render of the chosen outfit if there is one, otherwise the plain photo
let latestReq = 0;
async function showLatest() {
  savePick();
  const n = ++latestReq;
  const items = picked();
  let look = null;
  if (S.photo && items.length) {
    try { look = (await api(`/api/looks/latest?photo_id=${S.photo}&items=${items.join(",")}`)).look; } catch { /* keep the photo */ }
  }
  if (n !== latestReq) return; // a newer pick won
  S.look = look; S.shown = look ? look.file : null; S.showOrig = false;
  refreshMirror();
}

function drawDress() {
  const ph = currentPhoto();
  const tryable = S.items.filter((i) => i.tryable);
  const rails = h("div", { class: "rails" });
  for (const slot of ["upper", "lower", "dress", "outer"]) {
    const list = tryable.filter((i) => i.slot === slot);
    if (!list.length) continue;
    const choose = (id) => {
      S.pick[slot] = id;
      if (id && slot === "dress") { S.pick.upper = 0; S.pick.lower = 0; }
      if (id && (slot === "upper" || slot === "lower")) S.pick.dress = 0;
      for (const r of rails.querySelectorAll(".hanger")) {
        r.setAttribute("aria-pressed", String(S.pick[r.dataset.slot] === Number(r.dataset.id)));
      }
      S.why = "";
      showLatest();
    };
    rails.append(h("div", { class: "rail" },
      h("span", { class: "rail-name" }, SLOT_NAMES[slot]),
      h("div", { class: "rail-track", role: "group", "aria-label": SLOT_NAMES[slot] },
        h("button", { class: "hanger none", "data-slot": slot, "data-id": "0", "aria-pressed": String(!S.pick[slot]), onclick: () => choose(0) },
          h("span", {}, "None")),
        list.map((i) => h("button", { class: "hanger", "data-slot": slot, "data-id": String(i.id), "aria-pressed": String(S.pick[slot] === i.id),
          "aria-label": i.name, onclick: () => choose(i.id) }, h("img", { src: img(i.file_cut), alt: "", loading: "lazy" }))))));
  }
  if (!tryable.length) {
    rails.append(h("div", { class: "page" }, h("p", { class: "muted" }, "Your rails are empty. Add clothes in Closet."),
      h("button", { class: "btn", onclick: () => go("closet") }, "Go to Closet")));
  }
  const actions = h("div", { class: "actions" },
    h("button", { id: "suggest", class: "btn", onclick: suggestSheet }, "Suggest"),
    h("button", { id: "try", class: "btn primary", onclick: () => tryOn() }, "Try it on"));
  $("#screen").replaceChildren(h("section", { class: "dress" }, buildMirror(), rails, actions));
  refreshMirror();
  if (ph) showLatest();
}

function busyPanel(text) {
  const stage = h("p", { class: "small" }, text);
  const bar = h("i");
  const el = h("div", { class: "working", role: "status" }, stage, h("div", { class: "bar" }, bar));
  return { el, set(j) {
    stage.textContent = j.state === "queued" && j.ahead > 0 ? `Waiting for ${j.ahead} other job${j.ahead > 1 ? "s" : ""}` : (j.stage || text);
    bar.style.width = Math.round((j.progress || 0) * 100) + "%";
  } };
}

async function tryOn(seed) {
  const items = picked();
  S.busy = busyPanel("Starting");
  S.why = "";
  refreshMirror();
  try {
    const r = await api("/api/tryon", { method: "POST", json: { photo_id: S.photo, items, seed: seed ?? null } });
    const look = r.look || await wait(r.job, (j) => S.busy && S.busy.set(j));
    // only show it if the outfit wasn't changed while it rendered
    if (JSON.stringify(items) === JSON.stringify(picked())) { S.look = look; S.shown = look.file; S.showOrig = false; }
  } catch (e) { toast(e.message); }
  S.busy = null;
  if (S.tab === "dress") { refreshMirror(); if (JSON.stringify(items) !== JSON.stringify(picked())) showLatest(); }
}

function sheet(...content) {
  const bg = h("div", { class: "sheet-bg", onclick: (e) => { if (e.target === bg) close(); } });
  const box = h("div", { class: "sheet", role: "dialog", "aria-modal": "true" }, h("div", { class: "grab" }), ...content);
  bg.append(box);
  const close = () => { bg.remove(); document.removeEventListener("keydown", esc); };
  const esc = (e) => { if (e.key === "Escape") close(); };
  document.addEventListener("keydown", esc);
  document.body.append(bg);
  return { box, close };
}

function choiceChips(options, multi) {
  const chosen = new Set();
  const el = h("div", { class: "chips" }, options.map((o) => {
    const b = h("button", { class: "chip", type: "button", "aria-pressed": "false", onclick: () => {
      if (!multi) { chosen.clear(); el.querySelectorAll(".chip").forEach((c) => c.setAttribute("aria-pressed", "false")); }
      if (chosen.has(o)) chosen.delete(o); else chosen.add(o);
      b.setAttribute("aria-pressed", String(chosen.has(o)));
    } }, o);
    return b;
  }));
  return { el, value: () => [...chosen].join(", ") };
}

function suggestSheet() {
  const occ = choiceChips(["Everyday", "Work", "Night out", "Date", "Gym", "Smart event", "Lazy day"]);
  const wea = choiceChips(["Cold", "Mild", "Warm", "Hot", "Rainy"]);
  const out = h("div", { class: "grid" });
  const status = h("p", { class: "small muted" });
  const go_ = h("button", { class: "btn primary wide", onclick: async () => {
    go_.disabled = true; status.textContent = "Thinking about it. The first time takes a few seconds longer.";
    try {
      const r = await api("/api/suggest", { method: "POST", json: { occasion: occ.value(), weather: wea.value() } });
      const res = await wait(r.job, (j) => { if (j.state === "queued" && j.ahead > 0) status.textContent = `Waiting for ${j.ahead} other job${j.ahead > 1 ? "s" : ""}.`; });
      status.textContent = res.length ? "Pick one to put it on the rails." : "No outfit fitted. Try another occasion.";
      out.replaceChildren(...res.map((o) => {
        const its = o.items.map((id) => S.items.find((i) => i.id === id)).filter(Boolean);
        return h("button", { class: "card", onclick: () => {
          S.pick = { upper: 0, lower: 0, dress: 0, outer: 0 };
          its.forEach((i) => { S.pick[i.slot] = i.id; });
          S.why = o.why; s.close(); drawDress();
        } }, h("div", { class: "pic" }, its.map((i) => h("img", { src: img(i.file_cut), alt: i.name, style: `height:${100 / its.length}%` }))),
        h("span", { class: "label" }, its.map((i) => i.name).join(" with ")), h("span", { class: "sub" }, o.why));
      }));
    } catch (e) { status.textContent = e.message; }
    go_.disabled = false;
  } }, "Suggest outfits");
  const s = sheet(h("h2", {}, "What's it for?"), occ.el, h("h2", {}, "Weather"), wea.el, go_, status, out);
}

// ---------- closet ----------
let closetFilter = "all";
function drawCloset() {
  const filters = [["all", "All"], ["upper", "Tops"], ["lower", "Bottoms"], ["dress", "Dresses"], ["outer", "Layers"], ["shoes", "Shoes"], ["accessory", "Other"]];
  const list = S.items.filter((i) => closetFilter === "all" || i.slot === closetFilter);
  const page = h("section", { class: "page" },
    h("header", {}, h("h1", {}, "Closet"), h("span", { class: "muted small" }, `${S.items.length} item${S.items.length === 1 ? "" : "s"}`)),
    h("div", { class: "chips", role: "group", "aria-label": "Show" }, filters.map(([k, n]) =>
      h("button", { class: "chip", "aria-pressed": String(closetFilter === k), onclick: () => { closetFilter = k; drawCloset(); } }, n))),
    list.length ? h("div", { class: "grid" }, list.map((i) => h("button", { class: "card", onclick: () => itemSheet(i) },
      h("div", { class: "pic" }, h("img", { src: img(i.file_cut), alt: "", loading: "lazy" }), i.tagged !== 1 ? h("span", { class: "badge" }, i.tagged ? "Not named" : "Naming…") : null),
      h("span", { class: "label" }, i.name), h("span", { class: "sub" }, (i.colours || []).join(", ")))))
      : h("div", { class: "empty-state" }, h("h2", {}, S.items.length ? "Nothing here yet" : "Your closet is empty"),
        h("p", { class: "muted" }, "Lay an item flat on a plain sheet or floor and take a photo from above. The server cuts it out and names it.")),
    h("button", { class: "btn primary fab", onclick: addItemSheet }, "Add clothes"));
  $("#screen").replaceChildren(page);
}

function itemSheet(i) {
  const name = h("input", { value: i.name, maxlength: "40" });
  const slot = h("select", {}, [["upper", "Top"], ["outer", "Layer (jacket, coat)"], ["lower", "Bottoms"], ["dress", "Dress or jumpsuit"], ["shoes", "Shoes"], ["accessory", "Other"]]
    .map(([v, n]) => h("option", { value: v, selected: v === i.slot }, n)));
  const s = sheet(
    h("div", { class: "preview" }, h("img", { src: img(i.file_cut), alt: "" })),
    h("label", { class: "field" }, h("span", {}, "Name"), name),
    h("label", { class: "field" }, h("span", {}, "Goes on the rail for"), slot),
    h("p", { class: "small muted" }, [i.type, (i.colours || []).join(", "), i.pattern, i.formality, i.warmth && `${i.warmth} warmth`, (i.seasons || []).join(", "), `worn ${i.worn} time${i.worn === 1 ? "" : "s"}`].filter(Boolean).join(". ") + "."),
    h("div", { class: "row" },
      h("button", { class: "btn quiet", onclick: async () => {
        if (!confirm(`Delete ${i.name}? Its photos are deleted too.`)) return;
        await api(`/api/items/${i.id}`, { method: "DELETE" }); s.close(); await load(); toast("Deleted."); drawCloset();
      } }, "Delete"),
      h("button", { class: "btn primary", onclick: async () => {
        await api(`/api/items/${i.id}`, { method: "PATCH", json: { name: name.value.trim() || i.name, slot: slot.value } });
        s.close(); await load(); toast("Saved."); drawCloset();
      } }, "Save")));
}

function addItemSheet() {
  const kinds = h("div", { class: "kinds" }, KINDS.map(([k, n]) =>
    h("button", { class: "kind", onclick: () => { s.close(); captureItem(k, n); } }, shapeSvg(k), n)));
  const s = sheet(h("h2", {}, "What are you adding?"), kinds,
    h("p", { class: "small muted" }, "Lay it flat on a plain sheet or floor that contrasts with it: dark things on a light sheet, light things on a dark one. Smooth it out with the sleeves to the sides, then shoot from straight above."));
}

async function captureItem(kind, label) {
  const shot = await camera({ mode: "item", kind, title: `Fit the ${label.toLowerCase()} inside the outline`,
    hint: "Plain, contrasting background. Straight above. No shadows across it." });
  if (!shot) return;
  const fd = new FormData();
  fd.append("file", shot.blob, "item.jpg");
  if (shot.guide) fd.append("guide", shot.guide.join(","));
  const status = h("p", { class: "small muted" }, "Cutting it out…");
  const pv = h("div", { class: "preview" }, h("img", { src: URL.createObjectURL(shot.blob), alt: "" }));
  const actions = h("div", { class: "row" });
  const s = sheet(h("h2", {}, label), pv, status, actions);
  try {
    const r = await api("/api/items/preview", { method: "POST", body: fd });
    if (!r.cut) {
      status.replaceWith(h("p", { class: "notice" }, r.problem || "Couldn't find the item in that photo."));
      actions.replaceChildren(h("button", { class: "btn primary", onclick: () => { s.close(); captureItem(kind, label); } }, "Take it again"));
      return;
    }
    pv.replaceChildren(h("img", { src: img(r.cut), alt: "The cut-out item" }));
    status.replaceWith(r.ok ? h("p", { class: "small muted" }, "Check the edges. If bits of background came along or bits of the item are missing, take it again.")
      : h("p", { class: "notice" }, r.problem));
    actions.replaceChildren(
      h("button", { class: "btn", onclick: () => { s.close(); captureItem(kind, label); } }, "Take it again"),
      h("button", { class: "btn primary", onclick: async (e) => {
        e.target.disabled = true;
        const f2 = new FormData(); f2.append("kind", kind); f2.append("orig", r.orig); f2.append("cut", r.cut); f2.append("white", r.white);
        const a = await api("/api/items", { method: "POST", body: f2 });
        s.close(); await load(); toast("Added. Naming it…"); if (S.tab === "closet") drawCloset();
        wait(a.job).then(async (t) => { await load(); toast(`Named it: ${t.name}`); if (S.tab === "closet") drawCloset(); })
          .catch((ex) => toast("Couldn't name it: " + ex.message));
      } }, "Add to closet"));
  } catch (e) { status.textContent = e.message; }
}

// ---------- camera with an outline ----------
// Live camera needs HTTPS. Without it, fall back to the phone's own camera app.
function camera({ mode, kind, title, hint }) {
  const live = window.isSecureContext && navigator.mediaDevices && navigator.mediaDevices.getUserMedia;
  const guide = mode === "person" ? [0.14, 0.03, 0.86, 0.97] : [0.08, 0.1, 0.92, 0.9];
  if (!live) return pickFile(mode === "person" ? "user" : "environment", null);
  return new Promise((resolve) => {
    let stream = null, facing = mode === "person" ? "user" : "environment", timer = 0;
    const video = h("video", { playsinline: true, muted: true, autoplay: true });
    const [x0, y0, x1, y1] = guide.map((v) => v * 100);
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("class", "outline");
    svg.innerHTML = `<rect class="dim" x="0" y="0" width="100%" height="${y0}%"/><rect class="dim" x="0" y="${y1}%" width="100%" height="${100 - y1}%"/>`
      + `<rect class="dim" x="0" y="${y0}%" width="${x0}%" height="${y1 - y0}%"/><rect class="dim" x="${x1}%" y="${y0}%" width="${100 - x1}%" height="${y1 - y0}%"/>`
      + `<svg x="${x0}%" y="${y0}%" width="${x1 - x0}%" height="${y1 - y0}%" viewBox="0 0 100 100" preserveAspectRatio="xMidYMid meet"><path class="shape" d="${SHAPES[mode === "person" ? "person" : kind] || SHAPES.other}"/></svg>`;
    const count = h("div", { class: "count", "aria-live": "assertive" });
    const view = h("div", { class: "view" }, video, svg, count);
    const timerBtn = h("button", { onclick: () => { timer = timer ? 0 : 10; timerBtn.textContent = timer ? "Timer 10s" : "Timer off"; } }, "Timer off");
    const flipBtn = h("button", { onclick: () => { facing = facing === "user" ? "environment" : "user"; open(); } }, "Flip");
    const el = h("div", { class: "camera", role: "dialog", "aria-label": title },
      h("div", { class: "top" }, h("h2", {}, title), h("p", { class: "small" }, hint)),
      view,
      h("div", { class: "bottom" },
        h("button", { onclick: () => done(null), style: "justify-self:start" }, "Cancel"),
        h("button", { class: "shutter", "aria-label": "Take photo", onclick: shoot }),
        h("div", { style: "justify-self:end; display:flex; gap:12px" }, mode === "person" ? timerBtn : null, flipBtn,
          h("button", { onclick: async () => { const r = await pickFile(null, null); if (r) done(r); } }, "Gallery"))));
    document.body.append(el);
    async function open() {
      if (stream) stream.getTracks().forEach((t) => t.stop());
      try {
        stream = await navigator.mediaDevices.getUserMedia({ audio: false, video: { facingMode: facing, width: { ideal: 4096 }, height: { ideal: 4096 } } });
        video.srcObject = stream;
        video.style.transform = facing === "user" ? "scaleX(-1)" : "";
      } catch (e) { done(null); toast("The camera didn't open. You can choose a photo instead."); }
    }
    async function shoot() {
      for (let n = timer; n > 0; n--) { count.textContent = n; await new Promise((r) => setTimeout(r, 1000)); }
      count.textContent = "";
      const vw = video.videoWidth, vh = video.videoHeight;
      if (!vw) return;
      const cw = view.clientWidth, ch = view.clientHeight, sc = Math.max(cw / vw, ch / vh);
      const sw = cw / sc, sh = ch / sc, sx = (vw - sw) / 2, sy = (vh - sh) / 2;
      const c = h("canvas"); c.width = Math.round(sw); c.height = Math.round(sh);
      const g = c.getContext("2d");
      if (facing === "user") { g.translate(c.width, 0); g.scale(-1, 1); }
      g.drawImage(video, sx, sy, sw, sh, 0, 0, c.width, c.height);
      c.toBlob((blob) => done({ blob, guide: mode === "person" ? null : guide }), "image/jpeg", 0.92);
    }
    function done(v) { if (stream) stream.getTracks().forEach((t) => t.stop()); el.remove(); resolve(v); }
    open();
  });
}
function pickFile(capture) {
  return new Promise((resolve) => {
    const input = h("input", { type: "file", accept: "image/*", capture: capture || false, style: "display:none" });
    input.addEventListener("change", () => { const f = input.files[0]; input.remove(); resolve(f ? { blob: f, guide: null } : null); });
    input.addEventListener("cancel", () => { input.remove(); resolve(null); });
    document.body.append(input); input.click();
  });
}

// ---------- looks ----------
let looksSaved = 1;
async function drawLooks() {
  const page = h("section", { class: "page" }, h("header", {}, h("h1", {}, "Looks"),
    h("div", { class: "seg", role: "group" }, [[1, "Saved"], [0, "Recent"]].map(([v, n]) =>
      h("button", { "aria-pressed": String(looksSaved === v), onclick: () => { looksSaved = v; drawLooks(); } }, n)))));
  $("#screen").replaceChildren(page);
  const looks = await api("/api/looks?saved=" + looksSaved);
  if (!looks.length) {
    page.append(h("div", { class: "empty-state" }, h("h2", {}, looksSaved ? "No saved looks yet" : "Nothing tried on yet"),
      h("p", { class: "muted" }, "Try something on in Dress, then save the looks you like."), h("button", { class: "btn", onclick: () => go("dress") }, "Go to Dress")));
    return;
  }
  page.append(h("div", { class: "looks" }, looks.map((l) => h("button", { class: "look", onclick: () => viewLook(l) },
    h("img", { src: img(l.file), alt: "A saved look", loading: "lazy" })))));
}
function viewLook(l) {
  const v = h("div", { class: "viewer", role: "dialog", "aria-modal": "true" },
    h("img", { src: img(l.file), alt: "A look" }),
    h("div", { class: "row" },
      h("button", { class: "btn quiet", onclick: async () => { await api(`/api/looks/${l.id}`, { method: "DELETE" }); v.remove(); drawLooks(); } }, "Delete"),
      h("button", { class: "btn", onclick: async () => {
        for (const id of JSON.parse(l.items)) await api(`/api/items/${id}`, { method: "PATCH", json: { worn: true } });
        toast("Noted. Suggestions will favour things you wear less.");
      } }, "I wore this"),
      h("button", { class: "btn primary", onclick: () => v.remove() }, "Close")));
  document.body.append(v);
}

// ---------- me ----------
async function addPhoto() {
  const shot = await camera({ mode: "person", title: "Stand inside the outline",
    hint: "Full length, facing the camera, arms a little away from your sides. Fitted clothes and a plain wall work best. Prop the phone at waist height and use the timer." });
  if (!shot) return;
  const fd = new FormData(); fd.append("file", shot.blob, "me.jpg");
  try {
    const r = await api("/api/photos", { method: "POST", body: fd });
    S.photo = r.id; localStorage.setItem("wardrobe-photo", r.id);
    await load(); go(S.tab);
    toast("Checking the photo…");
    const rep = await wait(r.job);
    await load(); if (S.tab === "me") drawMe();
    toast(rep.tips.length ? rep.tips[0] : "Looks good. Try something on.");
  } catch (e) { toast(e.message); }
}
function drawMe() {
  const theme = localStorage.getItem(THEME_KEY) || "system";
  const page = h("section", { class: "page" },
    h("header", {}, h("h1", {}, "Me")),
    h("h2", {}, "Photos of you"),
    S.photos.length ? h("div", { class: "photo-list" }, S.photos.map((p) => {
      const tips = JSON.parse(p.tips || "[]");
      return h("figure", {}, h("img", { src: img(p.file), alt: "Photo of you" }),
        tips.length ? h("ul", { class: "tips" }, tips.map((t) => h("li", {}, t))) : null,
        h("button", { class: "btn quiet", onclick: async () => {
          if (!confirm("Delete this photo and every look made from it?")) return;
          await api(`/api/photos/${p.id}`, { method: "DELETE" }); await load(); drawMe();
        } }, "Delete"));
    })) : h("p", { class: "muted" }, "None yet. Clothes are tried on over these photos."),
    h("button", { class: "btn primary", onclick: () => addPhoto() }, "Add a photo"),
    h("h2", {}, "Appearance"),
    h("div", { class: "seg", role: "group", "aria-label": "Appearance" }, [["system", "System"], ["light", "Light"], ["dark", "Dark"]].map(([v, n]) =>
      h("button", { "aria-pressed": String(theme === v), onclick: () => {
        if (v === "system") localStorage.removeItem(THEME_KEY); else localStorage.setItem(THEME_KEY, v);
        applyTheme(v); drawMe();
      } }, n))),
    h("h2", {}, "Privacy"),
    h("p", { class: "muted small" }, "Your photos and clothes are stored on this server and processed by models running on it. Nothing is sent anywhere else. Deleting a photo deletes the looks made from it."),
    h("button", { class: "btn quiet", onclick: async () => { await api("/api/logout", { method: "POST" }); signIn(); } }, "Sign out"));
  $("#screen").replaceChildren(page);
}

if ("serviceWorker" in navigator && window.isSecureContext) navigator.serviceWorker.register("/sw.js").catch(() => {});
start();
