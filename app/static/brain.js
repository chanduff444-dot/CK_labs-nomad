/* Brain UI – zero dependencies, fully offline, mobile-optimized. Usage: Brain.mount({canvas:"#cv", info:"#info", stats:{...}}) */
(function (g) {
"use strict";
let CFG = {
  nodes: [
    {"id":"hardware","name":"Hardware","c":"#38bdf8","p":[-1,0.5,0.15],"d":"Detects RAM, CPU cores and GPU, then picks a model tier"},
    {"id":"loader","name":"Model loader","c":"#22d3ee","p":[-0.7,0.65,-0.1],"d":"Loads the GGUF model into memory"},
    {"id":"router","name":"Task router","c":"#5b92ff","p":[-1,-0.1,0.2],"d":"Receives the request and chooses the path"},
    {"id":"memory","name":"Memory","c":"#a3e635","p":[-0.45,-0.45,-0.2],"d":"Conversation history sent to the model"},
    {"id":"embedder","name":"Embedder","c":"#2dd4bf","p":[-0.5,0.3,0.3],"d":"Turns text into vectors"},
    {"id":"index","name":"Vector index","c":"#34d399","p":[-0.15,0.65,-0.3],"d":"Local index of your documents"},
    {"id":"retriever","name":"Retriever","c":"#4ade80","p":[-0.05,0.45,0.35],"d":"Finds the best matching passages"},
    {"id":"vault","name":"Survival vault","c":"#f87171","p":[0.1,-0.6,0.3],"d":"Offline emergency and first-aid knowledge"},
    {"id":"translator","name":"Translator","c":"#f472b6","p":[0.6,0.55,0.2],"d":"Translation prompt for the chosen language"},
    {"id":"llm","name":"Local LLM","c":"#a78bfa","p":[0.2,0,0],"d":"The model generating the answer","big":1},
    {"id":"output","name":"Output","c":"#facc15","p":[1,0.1,0.2],"d":"Streams the answer to the screen"}
  ],
  paths: {
    "chat": ["router","memory","llm","output"],
    "translate": ["router","translator","llm","output"],
    "summarize": ["router","llm","output"],
    "rag": ["router","embedder","index","retriever","llm","output"],
    "survival": ["router","vault","llm","output"]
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

let O = {}, cv, cx, info, st = {}, nodes = [], H = {}, adj = [], edges = [], pulses = [], cache = {}, pathKeys = new Set();
let W = 0, HH = 0, cenX = 0, cenY = 0, scale = 1, yaw = 0, yawOff = 0, drag = null, moved = 0, lite = false, last = 0, ambient = 0;
let es = null, timers = [], reduce = false, GL = 1;
const S = { mode: null, busy: false, prev: null, stage: "Idle", model: "–", tokens: 0, tps: 0, t0: 0, sel: null, last: {}, rec: [], src: "idle" };

/* ---------- graph ---------- */
function build() {
  let seed = 7; const rnd = () => { seed |= 0; seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
  nodes = []; H = {}; pulses = []; cache = {};
  CFG.nodes.forEach(h => { H[h.id] = nodes.length; nodes.push({x:h.p[0],y:h.p[1],z:h.p[2],hub:h,act:0,pin:0,r:h.big?9:6,hits:0,err:0}); });
  const total = CFG.nodes.length + (lite ? 65 : 220);
  while (nodes.length < total) {
    const x = (rnd()*2-1)*1.3, y = (rnd()*2-1)*.95, z = (rnd()*2-1)*1.05;
    if ((x/1.3)**2 + (y/.95)**2 + (z/1.05)**2 > 1 || Math.abs(x) < .04 || (y > .35 && Math.abs(x) < .12)) continue;
    nodes.push({x,y,z,act:0,pin:0,r:1.8+rnd()*1.4,hits:0});
  }
  const D = (a, b) => Math.hypot(a.x-b.x, a.y-b.y, a.z-b.z);
  adj = nodes.map(() => new Set());
  nodes.forEach((a, i) => nodes.map((b, j) => [j, D(a, b)]).filter(o => o[0] !== i).sort((p, q) => p[1]-q[1])
    .slice(0, a.hub ? 5 : 3).forEach(([j]) => { adj[i].add(j); adj[j].add(i); }));
  edges = []; adj.forEach((s, i) => s.forEach(j => { if (i < j) edges.push([i, j]); }));
  setMode(S.mode);
}
function route(a, b) {
  if (a === undefined || b === undefined) return [];
  const k = a + "-" + b; if (cache[k]) return cache[k];
  const prev = {[a]: -1}, q = [a];
  while (q.length) { const u = q.shift(); if (u === b) break; (adj[u] || []).forEach(v => { if (!(v in prev)) { prev[v] = u; q.push(v); } }); }
  if (!(b in prev)) return cache[k] = [a, b];
  const p = []; for (let c = b; c !== -1; c = prev[c]) p.unshift(c); return cache[k] = p;
}
function setMode(m) {
  S.mode = m; pathKeys = new Set();
  const p = CFG.paths[m]; if (!p) return;
  for (let i = 0; i < p.length - 1; i++) {
    const u = H[p[i]], v = H[p[i+1]];
    if (u !== undefined && v !== undefined) {
      const r = route(u, v);
      for (let j = 0; j < r.length - 1; j++) pathKeys.add(Math.min(r[j], r[j+1]) + "-" + Math.max(r[j], r[j+1]));
    }
  }
}
function pulse(path, color, faint) {
  if (!path || path.length < 2) return;
  if (pulses.length < 120) pulses.push({path, i:0, t:0, sp: faint ? 1.1 : 2.6 + Math.random(), color, faint});
}
function burst(a, b, n) {
  if (a === undefined || b === undefined || !nodes[b] || !nodes[b].hub) return;
  const p = route(a, b), c = nodes[b].hub.c;
  if (!p || p.length < 2) return;
  for (let i = 0; i < n; i++) timers.push(setTimeout(() => pulse(p, c), i * 110));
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
  if (e.data && e.data.model && (e.node === "llm" || e.node === "loader")) S.model = e.data.model;
  stats(); if (S.sel === e.node) renderInfo();
}
function arrive(i) {
  if (S.prev !== null && S.prev !== i) burst(S.prev, i, 3);
  S.prev = i;
}
function newTask(e) {
  S.prev = null; S.tokens = 0; S.tps = 0; S.t0 = performance.now(); S.busy = true;
  const keep = {hardware: S.last.hardware, loader: S.last.loader}; S.last = {}; Object.keys(keep).forEach(k => { if (keep[k]) S.last[k] = keep[k]; });
  nodes.forEach(n => { n.pin = 0; n.err = 0; });
  setMode((e.data && e.data.mode) || "chat"); busyDot(true);
}
function endTask(err) {
  S.busy = false; nodes.forEach(n => n.pin = 0); busyDot(false);
  const sec = (performance.now() - S.t0) / 1000; if (!S.tps && S.tokens) S.tps = S.tokens / Math.max(sec, .1);
  if (!err) S.stage = "Done"; stats();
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
  put("stage", S.stage); put("model", S.model); put("tokens", S.tokens); put("speed", S.tps ? S.tps.toFixed(1) + " tok/s" : "–");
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
          if (e.data && e.data.model) S.model = e.data.model;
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
  const E = []; let T = 0; const add = (dt, node, status, data) => { T += dt; E.push({task_id: "demo", ts: T / 1000, node, status, data: data || {}}); };
  add(0, "hardware", "done", {ram_gb: 8, cores: 8, tier: "Standard", model: "qwen2.5-1.5b-instruct-q4_k_m"});
  add(60, "router", "start", {mode}); add(150, "router", "done");
  if (mode === "chat") { add(60, "loader", "done", {model: "qwen2.5-1.5b-instruct-q4_k_m", ms: 640}); add(60, "memory", "done", {turns: 3}); }
  if (mode === "translate") add(80, "translator", "done", {language: "Tamil"});
  if (mode === "summarize") add(80, "memory", "done", {turns: 0});
  if (mode === "survival") add(80, "vault", "done", {matches: ["Bleeding control", "Recovery position", "Water purification"]});
  if (mode === "rag") {
    add(80, "embedder", "start", {model: "all-MiniLM-L6-v2"}); add(160, "embedder", "done", {ms: 38});
    add(60, "index", "done", {chunks: 412, files: 3});
    add(80, "retriever", "done", {hits: [{file: "report.pdf", page: 4, score: .82, text: "Sample passage that best matches the question."}, {file: "notes.txt", page: 1, score: .71, text: "A second matching passage from another file."}]});
  }
  add(100, "llm", "start", {model: "qwen2.5-1.5b-instruct-q4_k_m"});
  for (let i = 0; i < 40; i++) add(55, "llm", "token");
  add(60, "llm", "done", {tokens: 40, tps: 18.2}); add(120, "output", "done");
  return E;
}

/* ---------- inspector ---------- */
function select(id) { S.sel = id; renderInfo(); }
function renderInfo() {
  if (!info) return; info.replaceChildren();
  if (!S.sel) { info.append(el("p", "Click or tap a node to see what it did.", "muted")); return; }
  const c = CFG.nodes.find(x => x.id === S.sel);
  if (!c) { info.append(el("p", "Node not found.", "muted")); return; }
  const L = S.last[S.sel];
  info.append(el("h4", c.name), el("p", c.d, "muted"));
  if (!L) { info.append(el("p", "No activity yet.", "muted")); return; }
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
  scale = Math.min(W * (isMobile ? 0.42 : 0.36), HH * (isMobile ? 0.44 : 0.42));
}
function proj(n) {
  const cy = Math.cos(yaw), sy = Math.sin(yaw), x = n.x*cy + n.z*sy, z = -n.x*sy + n.z*cy, y = n.y*.97 - z*.24, z2 = n.y*.24 + z*.97, k = 1/(1 - z2*.2);
  n.sx = cenX + x*scale*k; n.sy = cenY + y*scale*k; n.k = k; n.d = z2;
}
function frame(t) {
  requestAnimationFrame(frame);
  if (document.hidden || (lite && t - last < 33)) return;
  const dt = Math.min((t - last) / 1000, .05); last = t;
  yaw = yawOff + (reduce ? 0 : Math.sin(t * .00018) * .42);
  nodes.forEach(proj);
  const surv = S.mode === "survival", base = surv ? "#ff6b6b" : "#6f8dff", em = S.mode && S.busy;
  cx.clearRect(0, 0, W, HH); cx.globalCompositeOperation = "lighter"; cx.lineWidth = 1;
  for (const [a, b] of edges) {
    const A = nodes[a], B = nodes[b];
    if (!A || !B) continue;
    const m = Math.max(A.act, B.act), onp = pathKeys.has(a + "-" + b);
    cx.strokeStyle = m > .05 ? hex(surv ? "#ff8a8a" : "#7aa2ff", .1 + m * .5) : onp && em ? hex(base, .22) : hex(base, .08);
    cx.beginPath(); cx.moveTo(A.sx, A.sy); cx.lineTo(B.sx, B.sy); cx.stroke();
  }
  for (let i = pulses.length - 1; i >= 0; i--) {
    const p = pulses[i]; p.t += p.sp * dt;
    while (p.t >= 1 && p.i < p.path.length - 1) {
      p.t -= 1; p.i++;
      const n = nodes[p.path[p.i]];
      if (n) { n.act = Math.max(n.act, p.faint ? .35 : .9); n.hits++; }
    }
    if (p.i >= p.path.length - 1) { pulses.splice(i, 1); continue; }
    const A = nodes[p.path[p.i]], B = nodes[p.path[p.i+1]];
    if (!A || !B) { pulses.splice(i, 1); continue; }
    const x = A.sx + (B.sx-A.sx)*p.t, y = A.sy + (B.sy-A.sy)*p.t, r = (p.faint ? 7 : 12) * GL;
    const gr = cx.createRadialGradient(x, y, 0, x, y, r); gr.addColorStop(0, hex(p.color, p.faint ? .7 : 1)); gr.addColorStop(1, hex(p.color, 0));
    cx.fillStyle = gr; cx.beginPath(); cx.arc(x, y, r, 0, 7); cx.fill();
  }
  for (const n of nodes) {
    n.act = Math.max(n.pin, n.act * Math.pow(.18, dt));
    const c = n.hub ? (n.err ? "#f87171" : n.hub.c) : base, r = n.r * n.k * (1 + n.act * .9), a = (n.hub ? .75 : .35 + n.d * .12) + n.act * .5;
    if ((n.act > .04 && !lite) || n.hub) { const gr = r * (n.hub ? 4 : 3.2) * GL, g2 = cx.createRadialGradient(n.sx, n.sy, 0, n.sx, n.sy, gr); g2.addColorStop(0, hex(c, (.12 + n.act * .55) * GL)); g2.addColorStop(1, hex(c, 0)); cx.fillStyle = g2; cx.beginPath(); cx.arc(n.sx, n.sy, gr, 0, 7); cx.fill(); }
    cx.fillStyle = hex(c, Math.min(a, 1)); cx.beginPath(); cx.arc(n.sx, n.sy, r, 0, 7); cx.fill();
    if (n.hub) { cx.strokeStyle = hex(c, .35 + n.act * .65); cx.lineWidth = n.hub.id === S.sel ? 2.5 : 1.5; cx.beginPath(); cx.arc(n.sx, n.sy, r + 4 + n.act * 3, 0, 7); cx.stroke(); }
  }
  cx.globalCompositeOperation = "source-over"; cx.font = "600 12px " + getComputedStyle(document.body).fontFamily; cx.textAlign = "center";
  const pset = new Set(CFG.paths[S.mode] || []);
  for (const n of nodes) if (n.hub) { const dim = em && !pset.has(n.hub.id) && n.act < .1; cx.fillStyle = `rgba(232,236,248,${dim ? .3 : .6 + n.act * .4})`; cx.fillText(n.hub.name, n.sx, n.sy + n.r * n.k + 22); }
  if (!S.busy && !reduce && (ambient -= dt) < 0) { ambient = (lite ? 1.4 : .6) + Math.random() * .7; if (edges.length) { const e = edges[Math.random() * edges.length | 0]; if (e) pulse([e[0], e[1]], base, true); } }
  if (S.busy) { const e = $(st.time); if (e) e.textContent = ((performance.now() - S.t0) / 1000).toFixed(1) + " s"; }
}
function bind() {
  const isTouch = ('ontouchstart' in window);
  const touchRadius = isTouch ? 22 : 14;

  cv.addEventListener("pointerdown", e => { drag = e.clientX; moved = 0; cv.setPointerCapture(e.pointerId); });
  cv.addEventListener("pointermove", e => {
    if (drag !== null) { yawOff += (e.clientX - drag) * .006; moved += Math.abs(e.clientX - drag); drag = e.clientX; }
    const r = cv.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top;
    cv.style.cursor = nodes.some(n => n.hub && Math.hypot(n.sx - mx, n.sy - my) < n.r * n.k + touchRadius) ? "pointer" : "grab";
  });
  cv.addEventListener("pointerup", e => {
    drag = null; if (moved > 6) return;
    const r = cv.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top;
    const h = nodes.find(n => n.hub && Math.hypot(n.sx - mx, n.sy - my) < n.r * n.k + touchRadius); select(h ? h.hub.id : null);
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
