/* Brain UI – Upgraded 3D Dual-Hemisphere Neural Pipeline Visualizer (100% offline, zero deps) */
(function (g) {
"use strict";
let CFG = {
  nodes: [
    {"id":"hardware","name":"Hardware","c":"#38bdf8","p":[-0.95,0.48,0.18],"d":"Detects CPU cores, RAM, disk & GPU VRAM to select the best offline model tier"},
    {"id":"loader","name":"Model loader","c":"#22d3ee","p":[-0.62,0.68,-0.12],"d":"Loads your local Ollama / GGUF model into VRAM/RAM"},
    {"id":"router","name":"Task router","c":"#5b92ff","p":[-0.98,-0.08,0.22],"d":"Classifies intent (Chat, Coding, Translate, RAG, Survival, Map) and routes local context"},
    {"id":"memory","name":"Memory","c":"#a3e635","p":[-0.48,-0.48,-0.18],"d":"Injects conversation history, long-term facts & project notes from data/memory/"},
    {"id":"embedder","name":"Embedder","c":"#2dd4bf","p":[-0.46,0.32,0.34],"d":"Encodes queries & documents locally with all-MiniLM-L6-v2"},
    {"id":"index","name":"Vector index","c":"#34d399","p":[-0.12,0.68,-0.28],"d":"Hybrid BM25 + cosine vector store of your uploaded documents"},
    {"id":"retriever","name":"Retriever","c":"#4ade80","p":[-0.02,0.42,0.38],"d":"Ranks and returns top cited passages from your local library"},
    {"id":"vault","name":"Survival vault","c":"#f87171","p":[0.08,-0.62,0.28],"d":"Offline disaster handbook & survival_database.json protocols"},
    {"id":"map_intel","name":"Map Intel","c":"#fb923c","p":[0.54,-0.46,-0.18],"d":"SQLite offline POIs, GPS tracks, hazard zones, waypoints & field notes"},
    {"id":"translator","name":"Translator","c":"#f472b6","p":[0.58,0.56,0.20],"d":"7-language offline translation + native spoken audio (EN/TA/HI/TE/ML/JA/ZH)"},
    {"id":"llm","name":"Local LLM","c":"#a78bfa","p":[0.20,0.02,0.02],"d":"Local Ollama inference engine generating grounded answers","big":1},
    {"id":"output","name":"Output","c":"#facc15","p":[0.98,0.08,0.18],"d":"Streams formatted Markdown, citations & voice TTS to the UI"}
  ],
  paths: {
    "chat": ["router","memory","llm","output"],
    "translate": ["router","translator","llm","output"],
    "summarize": ["router","llm","output"],
    "rag": ["router","embedder","index","retriever","llm","output"],
    "survival": ["router","vault","map_intel","llm","output"],
    "map": ["router","map_intel","llm","output"]
  }
};
const $ = s => (typeof s === "string" ? document.querySelector(s) : s) || null;
const hex = (c, a) => {
  if (!c || c[0] !== "#") return `rgba(150,150,150,${a})`;
  let v = parseInt(c.slice(1), 16);
  if (c.length === 4) {
    const r = parseInt(c[1]+c[1], 16), gr = parseInt(c[2]+c[2], 16), b = parseInt(c[3]+c[3], 16);
    return `rgba(${r},${gr},${b},${a})`;
  }
  return `rgba(${v>>16},${v>>8&255},${v&255},${a})`;
};
const el = (tag, text, cls) => { const e = document.createElement(tag); e.textContent = text; if (cls) e.className = cls; return e; };

function getActiveModelName() {
  if (S.model && S.model !== "–" && S.model !== "default") return S.model;
  const domModel = ($("#currentModelName")?.textContent || $("#rpModel")?.textContent || "").trim();
  if (domModel && domModel !== "–") return domModel;
  return "gemma3:latest";
}

let O = {}, cv, cx, info, st = {}, nodes = [], H = {}, adj = [], edges = [], pulses = [], cache = {}, pathKeys = new Set();
let W = 0, HH = 0, cenX = 0, cenY = 0, scale = 1, yaw = 0, yawOff = 0, drag = null, moved = 0, lite = false, last = 0, ambient = 0, hoverId = null;
let es = null, timers = [], reduce = false, GL = 1, animT = 0;
const S = { mode: null, busy: false, prev: null, stage: "Idle", model: "–", tokens: 0, tps: 0, t0: 0, sel: null, last: {}, rec: [], src: "idle" };

/* ---------- dual-hemisphere 3D brain graph ---------- */
function build() {
  let seed = 11;
  const rnd = () => {
    seed |= 0; seed = seed + 0x6D2B79F5 | 0;
    let t = Math.imul(seed ^ seed >>> 15, 1 | seed);
    t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
    return ((t ^ t >>> 14) >>> 0) / 4294967296;
  };
  nodes = []; H = {}; pulses = []; cache = {};
  CFG.nodes.forEach(h => {
    H[h.id] = nodes.length;
    nodes.push({x:h.p[0], y:h.p[1], z:h.p[2], hub:h, act:0, pin:0, r:h.big ? 10 : 6.5, hits:0, err:0});
  });

  // Generate subtle cortical neuron points shaped like left & right brain hemispheres
  const total = CFG.nodes.length + (lite ? 70 : 210);
  while (nodes.length < total) {
    const hemi = rnd() < 0.5 ? -1 : 1;
    const u = (rnd() * 2 - 1), v = (rnd() * 2 - 1), w = (rnd() * 2 - 1);
    if (u*u + v*v + w*w > 1) continue;
    // Slight frontal/occipital elongation + hemisphere separation
    const x = hemi * (0.14 + Math.abs(u) * 1.12);
    const y = v * 0.88 - 0.06 * Math.cos(x * 1.4);
    const z = w * 0.96;
    if ((x / 1.32)**2 + (y / 0.92)**2 + (z / 1.02)**2 > 1.02) continue;
    nodes.push({x, y, z, act:0, pin:0, r:1.5 + rnd() * 1.3, hits:0});
  }

  const D = (a, b) => Math.hypot(a.x - b.x, a.y - b.y, a.z - b.z);
  adj = nodes.map(() => new Set());
  nodes.forEach((a, i) => nodes.map((b, j) => [j, D(a, b)]).filter(o => o[0] !== i).sort((p, q) => p[1] - q[1])
    .slice(0, a.hub ? 5 : 3).forEach(([j]) => { adj[i].add(j); adj[j].add(i); }));
  edges = [];
  adj.forEach((s, i) => s.forEach(j => { if (i < j) edges.push([i, j]); }));
  setMode(S.mode);
}

function route(a, b) {
  if (a === undefined || b === undefined) return [];
  const k = a + "-" + b; if (cache[k]) return cache[k];
  const prev = {[a]: -1}, q = [a];
  while (q.length) {
    const u = q.shift();
    if (u === b) break;
    (adj[u] || []).forEach(v => { if (!(v in prev)) { prev[v] = u; q.push(v); } });
  }
  if (!(b in prev)) return cache[k] = [a, b];
  const p = [];
  for (let c = b; c !== -1; c = prev[c]) p.unshift(c);
  return cache[k] = p;
}

function setMode(m) {
  S.mode = m; pathKeys = new Set();
  const p = CFG.paths[m]; if (!p) return;
  for (let i = 0; i < p.length - 1; i++) {
    const u = H[p[i]], v = H[p[i + 1]];
    if (u !== undefined && v !== undefined) {
      const r = route(u, v);
      for (let j = 0; j < r.length - 1; j++) pathKeys.add(Math.min(r[j], r[j + 1]) + "-" + Math.max(r[j], r[j + 1]));
    }
  }
}

function pulse(path, color, faint) {
  if (!path || path.length < 2) return;
  if (pulses.length < 130) pulses.push({path, i:0, t:0, sp: faint ? 1.15 : 2.7 + Math.random() * 0.8, color, faint});
}

function burst(a, b, n) {
  if (a === undefined || b === undefined || !nodes[b] || !nodes[b].hub) return;
  const p = route(a, b), c = nodes[b].hub.c;
  if (!p || p.length < 2) return;
  for (let i = 0; i < n; i++) timers.push(setTimeout(() => pulse(p, c), i * 105));
}

/* ---------- events ---------- */
function ev(e) {
  if (!e || !e.node) return;
  S.rec.push(e);
  if (O.onEvent) { try { O.onEvent(e); } catch (_) {} }
  if (e.node === "router" && e.status === "start") newTask(e);
  const i = H[e.node]; if (i === undefined || !nodes[i]) return;
  const n = nodes[i], L = S.last[e.node] = S.last[e.node] || {data: {}};
  L.status = e.status; Object.assign(L.data, e.data || {});
  if (e.status === "start") { n.pin = 1; n.act = 1; n.err = 0; arrive(i); S.stage = n.hub ? n.hub.name : e.node; }
  else if (e.status === "done") {
    n.pin = 0; n.act = 1; n.hits++; arrive(i);
    if (e.node === "llm") { if (e.data && e.data.tokens) S.tokens = e.data.tokens; if (e.data && e.data.tps) S.tps = e.data.tps; }
    if (e.node === "output") endTask();
  } else if (e.status === "error") {
    n.pin = 0; n.err = 1; S.stage = "Error: " + (n.hub ? n.hub.name : e.node); endTask(true);
  } else if (e.status === "token") {
    token();
  }
  if (e.data && e.data.model && e.data.model !== "default" && (e.node === "llm" || e.node === "loader")) S.model = e.data.model;
  stats(); if (S.sel === e.node) renderInfo();
}

function arrive(i) {
  if (S.prev !== null && S.prev !== i) burst(S.prev, i, 3);
  S.prev = i;
}

function newTask(e) {
  S.prev = null; S.tokens = 0; S.tps = 0; S.t0 = performance.now(); S.busy = true;
  const keep = {hardware: S.last.hardware, loader: S.last.loader}; S.last = {};
  Object.keys(keep).forEach(k => { if (keep[k]) S.last[k] = keep[k]; });
  nodes.forEach(n => { n.pin = 0; n.err = 0; });
  setMode((e.data && e.data.mode) || "chat"); busyDot(true);
}

function endTask(err) {
  S.busy = false; nodes.forEach(n => n.pin = 0); busyDot(false);
  const sec = (performance.now() - S.t0) / 1000;
  if (!S.tps && S.tokens) S.tps = S.tokens / Math.max(sec, .1);
  if (!err) S.stage = "Done";
  stats();
  if (S.src === "replay") status("idle");
  timers.push(setTimeout(() => { if (!S.busy) { S.stage = "Idle"; S.prev = null; stats(); } }, 2500));
}

function token() {
  if (!S.busy) { S.busy = true; S.t0 = S.t0 || performance.now(); busyDot(true); }
  S.tokens++; S.tps = S.tokens / Math.max((performance.now() - S.t0) / 1000, .1);
  const r = H.llm;
  if (r !== undefined && nodes[r]) {
    nodes[r].pin = 1; nodes[r].act = 1;
    const adjR = adj[r] ? [...adj[r]] : [];
    const a = adjR.length ? adjR[Math.random() * adjR.length | 0] : undefined;
    const adjA = (a !== undefined && adj[a]) ? [...adj[a]] : [];
    const b = adjA.length ? adjA[Math.random() * adjA.length | 0] : undefined;
    const p = [r];
    if (a !== undefined) p.push(a);
    if (b !== undefined) p.push(b);
    if (p.length > 1) pulse(p, nodes[r].hub.c);
    if (S.tokens % 3 === 0 && H.output !== undefined && nodes[H.output]) pulse(route(r, H.output), nodes[H.output].hub.c);
  }
  stats();
}

function busyDot(b) { const d = $(O.dot); if (d) d.classList.toggle("busy", !!b); }
function stats() {
  const s = st; if (!s) return;
  const put = (k, v) => { const e = $(s[k]); if (e) e.textContent = v; };
  put("stage", S.stage);
  put("model", getActiveModelName());
  put("tokens", S.tokens);
  put("speed", S.tps ? S.tps.toFixed(1) + " tok/s" : "–");
}
function status(x) { S.src = x; if (O.onStatus) O.onStatus(x); }

/* ---------- live + replay ---------- */
function connectLive() {
  if (!g.EventSource || !O.eventsUrl) return;
  fetch(O.eventsUrl + "/history").then(r => r.json()).then(h => {
    if (Array.isArray(h)) {
      h.forEach(e => {
        if (e.node === "hardware" || e.node === "loader") {
          const L = S.last[e.node] = S.last[e.node] || {data: {}};
          L.status = e.status; Object.assign(L.data, e.data || {});
          if (e.data && e.data.model && e.data.model !== "default") S.model = e.data.model;
        }
      });
      stats();
    }
  }).catch(() => {});
  es = new EventSource(O.eventsUrl);
  es.onopen = () => status("live");
  es.onmessage = m => { try { ev(JSON.parse(m.data)); } catch (_) {} };
  es.onerror = () => status("offline");
}

function replay(events, speed) {
  if (!Array.isArray(events) || events.length === 0) return;
  timers.forEach(clearTimeout); timers = []; speed = speed || 1; status("replay");
  const base = events[0].ts;
  events.forEach(e => timers.push(setTimeout(() => ev(e), Math.max(0, (e.ts - base) * 1000 / speed))));
}

function sample(mode) {
  const activeModel = getActiveModelName();
  const hwData = (S.last.hardware && S.last.hardware.data) ? S.last.hardware.data : {tier: "GPU Accelerated", model: activeModel};
  const E = []; let T = 0;
  const add = (dt, node, status, data) => { T += dt; E.push({task_id: "demo", ts: T / 1000, node, status, data: data || {}}); };
  add(0, "hardware", "done", Object.assign({model: activeModel}, hwData));
  add(60, "router", "start", {mode}); add(140, "router", "done");
  if (mode === "chat") { add(60, "loader", "done", {model: activeModel}); add(60, "memory", "done", {turns: 3}); }
  if (mode === "translate") add(80, "translator", "done", {language: "Tamil / Hindi / Telugu / Malayalam / Japanese / Mandarin"});
  if (mode === "summarize") add(80, "memory", "done", {turns: 0});
  if (mode === "survival") {
    add(80, "vault", "done", {matches: ["Bleeding control", "Water purification", "Radio frequencies"]});
    add(80, "map_intel", "done", {offline_pois: 150, hazards: 0});
  }
  if (mode === "map") add(80, "map_intel", "done", {offline_pois: 150, store: "SQLite map_store.db"});
  if (mode === "rag") {
    add(80, "embedder", "start", {model: "all-MiniLM-L6-v2"}); add(150, "embedder", "done", {ms: 34});
    add(60, "index", "done", {engine: "Hybrid BM25 + Cosine"});
    add(80, "retriever", "done", {hits: [{file: "emergency_survival_guide.md", page: 1, score: .84, text: "Matched offline passage from your local library."}]});
  }
  add(90, "llm", "start", {model: activeModel});
  for (let i = 0; i < 36; i++) add(50, "llm", "token");
  add(60, "llm", "done", {tokens: 36, tps: 20.4, model: activeModel}); add(110, "output", "done");
  return E;
}

/* ---------- inspector ---------- */
function select(id) { S.sel = id; renderInfo(); }
function renderInfo() {
  if (!info) return; info.replaceChildren();
  if (!S.sel) { info.append(el("p", "Click or tap any glowing node to inspect its live telemetry.", "muted")); return; }
  const c = CFG.nodes.find(x => x.id === S.sel);
  if (!c) { info.append(el("p", "Node not found.", "muted")); return; }
  const L = S.last[S.sel];
  const hdr = el("h4", "● " + c.name);
  hdr.style.color = c.c;
  info.append(hdr, el("p", c.d, "muted"));
  if (!L) { info.append(el("p", "Ready · Waiting for next pipeline execution.", "muted")); return; }
  info.append(el("span", L.status, "badge " + L.status));
  for (const [k, v] of Object.entries(L.data || {})) {
    if (Array.isArray(v)) {
      info.append(el("p", k + ":", "muted"));
      v.forEach(x => info.append(el("div", typeof x === "object" ? `${x.file || ""}${x.page ? " · page " + x.page : ""}${x.score != null ? " · score " + (+x.score).toFixed(2) : ""}\n${x.text || ""}` : String(x), "hit")));
    } else {
      const r = el("div", "", "kv");
      r.append(el("span", k), el("b", String(v)));
      info.append(r);
    }
  }
}

/* ---------- drawing ---------- */
function resize() {
  if (!cv) return;
  const isMobile = window.innerWidth <= 768 || ('ontouchstart' in window);
  const d = Math.min(devicePixelRatio || 1, lite ? 1 : (isMobile ? 1.5 : 2));
  W = cv.clientWidth || window.innerWidth || 800;
  HH = cv.clientHeight || window.innerHeight || 600;
  cv.width = Math.round(W * d);
  cv.height = Math.round(HH * d);
  cx.setTransform(d, 0, 0, d, 0, 0);
  cenX = W / 2;
  cenY = HH * 0.5;
  scale = Math.min(W * (isMobile ? 0.40 : 0.35), HH * (isMobile ? 0.42 : 0.40));
}

function proj(n) {
  const cy = Math.cos(yaw), sy = Math.sin(yaw);
  const x = n.x * cy + n.z * sy;
  const z = -n.x * sy + n.z * cy;
  const y = n.y * .97 - z * .24;
  const z2 = n.y * .24 + z * .97;
  const k = 1 / (1 - z2 * .2);
  n.sx = cenX + x * scale * k;
  n.sy = cenY + y * scale * k;
  n.k = k;
  n.d = z2;
}

function drawBrainBackdrop(surv) {
  // Subtle translucent dual-hemisphere cortical aura
  const auraCol = surv ? "#ef4444" : "#d97757";
  const aura2 = surv ? "#f87171" : "#60a5fa";
  const gL = cx.createRadialGradient(cenX - scale * 0.42, cenY, 10, cenX - scale * 0.42, cenY, scale * 1.05);
  gL.addColorStop(0, hex(aura2, 0.08));
  gL.addColorStop(1, hex(aura2, 0));
  cx.fillStyle = gL;
  cx.beginPath(); cx.arc(cenX - scale * 0.42, cenY, scale * 1.05, 0, Math.PI * 2); cx.fill();

  const gR = cx.createRadialGradient(cenX + scale * 0.42, cenY, 10, cenX + scale * 0.42, cenY, scale * 1.05);
  gR.addColorStop(0, hex(auraCol, 0.08));
  gR.addColorStop(1, hex(auraCol, 0));
  cx.fillStyle = gR;
  cx.beginPath(); cx.arc(cenX + scale * 0.42, cenY, scale * 1.05, 0, Math.PI * 2); cx.fill();

  // Delicate outer orbital brain contour rings
  cx.strokeStyle = hex(surv ? "#f87171" : "#94a3b8", 0.07);
  cx.lineWidth = 1;
  cx.beginPath();
  cx.ellipse(cenX, cenY, scale * 1.24, scale * 0.88, 0, 0, Math.PI * 2);
  cx.stroke();
}

function drawPillLabel(text, x, y, color, alpha, active) {
  cx.font = (active ? "700 11.5px " : "600 11px ") + getComputedStyle(document.body).fontFamily;
  const tw = cx.measureText(text).width;
  const pw = tw + 14, ph = 20, px = x - pw / 2, py = y - 13, rad = 10;
  cx.fillStyle = `rgba(18, 17, 16, ${0.72 * alpha})`;
  cx.strokeStyle = active ? hex(color, 0.75) : `rgba(255, 255, 255, ${0.12 * alpha})`;
  cx.lineWidth = active ? 1.3 : 1;
  cx.beginPath();
  cx.moveTo(px + rad, py);
  cx.arcTo(px + pw, py, px + pw, py + ph, rad);
  cx.arcTo(px + pw, py + ph, px, py + ph, rad);
  cx.arcTo(px, py + ph, px, py, rad);
  cx.arcTo(px, py, px + pw, py, rad);
  cx.closePath();
  cx.fill();
  cx.stroke();
  cx.fillStyle = `rgba(240, 238, 233, ${Math.min(1, alpha + 0.15)})`;
  cx.textAlign = "center";
  cx.fillText(text, x, y + 1);
}

function frame(t) {
  requestAnimationFrame(frame);
  if (document.hidden || (lite && t - last < 33)) return;
  const dt = Math.min((t - last) / 1000, .05); last = t; animT += dt;
  yaw = yawOff + (reduce ? 0 : Math.sin(t * .00018) * .42);
  nodes.forEach(proj);
  const surv = S.mode === "survival", base = surv ? "#ff6b6b" : "#6f8dff", em = S.mode && S.busy;
  cx.clearRect(0, 0, W, HH);
  drawBrainBackdrop(surv);

  cx.globalCompositeOperation = "lighter";
  for (const [a, b] of edges) {
    const A = nodes[a], B = nodes[b];
    if (!A || !B) continue;
    const m = Math.max(A.act, B.act), onp = pathKeys.has(a + "-" + b);
    cx.lineWidth = onp && em ? 1.8 : (m > 0.1 ? 1.4 : 0.85);
    cx.strokeStyle = m > .05 ? hex(surv ? "#ff8a8a" : "#8fb3ff", .12 + m * .55) : onp && em ? hex(base, .26) : hex(base, .07);
    cx.beginPath();
    // Gentle curved synapse
    const mx = (A.sx + B.sx) / 2, my = (A.sy + B.sy) / 2 - (onp ? 8 : 3);
    cx.moveTo(A.sx, A.sy);
    cx.quadraticCurveTo(mx, my, B.sx, B.sy);
    cx.stroke();
  }

  // Luminous comet pulses along edges
  for (let i = pulses.length - 1; i >= 0; i--) {
    const p = pulses[i]; p.t += p.sp * dt;
    while (p.t >= 1 && p.i < p.path.length - 1) {
      p.t -= 1; p.i++;
      const n = nodes[p.path[p.i]];
      if (n) { n.act = Math.max(n.act, p.faint ? .35 : .92); n.hits++; }
    }
    if (p.i >= p.path.length - 1) { pulses.splice(i, 1); continue; }
    const A = nodes[p.path[p.i]], B = nodes[p.path[p.i + 1]];
    if (!A || !B) { pulses.splice(i, 1); continue; }
    const x = A.sx + (B.sx - A.sx) * p.t, y = A.sy + (B.sy - A.sy) * p.t;
    const tx = A.sx + (B.sx - A.sx) * Math.max(0, p.t - 0.18), ty = A.sy + (B.sy - A.sy) * Math.max(0, p.t - 0.18);
    if (!p.faint) {
      cx.strokeStyle = hex(p.color, 0.55);
      cx.lineWidth = 2.4;
      cx.beginPath(); cx.moveTo(tx, ty); cx.lineTo(x, y); cx.stroke();
    }
    const r = (p.faint ? 6 : 13) * GL;
    const gr = cx.createRadialGradient(x, y, 0, x, y, r);
    gr.addColorStop(0, hex("#ffffff", p.faint ? .55 : .95));
    gr.addColorStop(0.35, hex(p.color, p.faint ? .55 : .9));
    gr.addColorStop(1, hex(p.color, 0));
    cx.fillStyle = gr; cx.beginPath(); cx.arc(x, y, r, 0, Math.PI * 2); cx.fill();
  }

  // Draw cortical background neurons first, then real hub nodes on top
  for (const n of nodes) {
    n.act = Math.max(n.pin, n.act * Math.pow(.18, dt));
    const isSel = n.hub && n.hub.id === S.sel;
    const isHov = n.hub && n.hub.id === hoverId;
    const c = n.hub ? (n.err ? "#f87171" : n.hub.c) : base;
    const r = n.r * n.k * (1 + n.act * .75 + (isHov ? 0.15 : 0));
    const a = (n.hub ? .85 : .30 + n.d * .12) + n.act * .45;

    if ((n.act > .04 && !lite) || n.hub) {
      const gr = r * (n.hub ? 4.4 : 2.8) * GL;
      const g2 = cx.createRadialGradient(n.sx, n.sy, 0, n.sx, n.sy, gr);
      g2.addColorStop(0, hex(c, (.16 + n.act * .58) * GL));
      g2.addColorStop(1, hex(c, 0));
      cx.fillStyle = g2; cx.beginPath(); cx.arc(n.sx, n.sy, gr, 0, Math.PI * 2); cx.fill();
    }
    cx.fillStyle = hex(c, Math.min(a, 1));
    cx.beginPath(); cx.arc(n.sx, n.sy, r, 0, Math.PI * 2); cx.fill();

    if (n.hub) {
      // Bright inner core
      cx.fillStyle = hex("#ffffff", 0.55 + n.act * 0.45);
      cx.beginPath(); cx.arc(n.sx, n.sy, r * 0.42, 0, Math.PI * 2); cx.fill();
      // Precision halo ring
      const pulseRing = (isSel || n.act > 0.3) ? Math.sin(animT * 5) * 2.2 : 0;
      cx.strokeStyle = hex(c, isSel ? 0.95 : (isHov ? 0.85 : .40 + n.act * .55));
      cx.lineWidth = isSel ? 2.4 : (isHov ? 2.0 : 1.4);
      cx.beginPath(); cx.arc(n.sx, n.sy, r + 4.5 + n.act * 3 + pulseRing, 0, Math.PI * 2); cx.stroke();
    }
  }

  // Frosted glass pill labels for real pipeline nodes
  cx.globalCompositeOperation = "source-over";
  const pset = new Set(CFG.paths[S.mode] || []);
  for (const n of nodes) {
    if (!n.hub) continue;
    const dim = em && !pset.has(n.hub.id) && n.act < .1;
    const active = n.hub.id === S.sel || n.hub.id === hoverId || n.act > 0.25;
    drawPillLabel(n.hub.name, n.sx, n.sy + n.r * n.k + 22, n.hub.c, dim ? 0.45 : 0.95, active);
  }

  if (!S.busy && !reduce && (ambient -= dt) < 0) {
    ambient = (lite ? 1.4 : .55) + Math.random() * .65;
    if (edges.length) {
      const e = edges[Math.random() * edges.length | 0];
      if (e) pulse([e[0], e[1]], base, true);
    }
  }
  if (S.busy) { const e = $(st.time); if (e) e.textContent = ((performance.now() - S.t0) / 1000).toFixed(1) + " s"; }
}

function bind() {
  const isTouch = ('ontouchstart' in window);
  const touchRadius = isTouch ? 24 : 16;

  cv.addEventListener("pointerdown", e => { drag = e.clientX; moved = 0; cv.setPointerCapture(e.pointerId); });
  cv.addEventListener("pointermove", e => {
    if (drag !== null) { yawOff += (e.clientX - drag) * .006; moved += Math.abs(e.clientX - drag); drag = e.clientX; }
    const r = cv.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top;
    const hit = nodes.find(n => n.hub && Math.hypot(n.sx - mx, n.sy - my) < n.r * n.k + touchRadius);
    hoverId = hit ? hit.hub.id : null;
    cv.style.cursor = hit ? "pointer" : "grab";
  });
  cv.addEventListener("pointerup", e => {
    drag = null; if (moved > 6) return;
    const r = cv.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top;
    const h = nodes.find(n => n.hub && Math.hypot(n.sx - mx, n.sy - my) < n.r * n.k + touchRadius);
    select(h ? h.hub.id : null);
  });
  addEventListener("resize", resize);
}

/* ---------- public API ---------- */
async function mount(o) {
  O = Object.assign({eventsUrl: "/api/events"}, o);
  cv = $(O.canvas);
  if (!cv) return g.Brain;
  cx = cv.getContext("2d");
  info = $(O.info);
  st = O.stats || {};
  reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  GL = O.glow != null ? O.glow : 1;

  if (O.config) {
    CFG = O.config;
  } else if (O.nodes) {
    CFG = { nodes: O.nodes, paths: O.paths || CFG.paths };
  } else if (O.nodesUrl) {
    try {
      const resp = await fetch(O.nodesUrl);
      if (resp.ok) CFG = await resp.json();
    } catch (_) {}
  }

  lite = O.lite != null ? O.lite : (/[?&]lite=1/.test(location.search) || (navigator.deviceMemory && navigator.deviceMemory <= 4) || (navigator.hardwareConcurrency && navigator.hardwareConcurrency <= 4));
  build(); resize(); bind(); renderInfo(); stats(); requestAnimationFrame(frame); connectLive();
  return g.Brain;
}

g.Brain = {
  mount, token, setMode, select, replay, sample,
  paths: () => CFG.paths,
  nodes: () => CFG.nodes,
  lastOf: id => S.last[id],
  recording: () => S.rec.slice(),
  isLite: () => lite,
  setLite(b) { lite = !!b; build(); resize(); },
  end() { endTask(); },
  getConfig: () => CFG
};
})(window);
