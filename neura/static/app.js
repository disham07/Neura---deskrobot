/* Neura — live interface. Plain JavaScript, no libraries. */
"use strict";

const THEMES = {
  sunny: {bg: "#ffde1e", eye: "#1c2040", pink: "#3c97d3", sadBlush: "#78aaff", angryBlush: "#3cc8ff", tear: "#3c96ff", alert: "#e11414", zzz: "#2858c8"},
  white: {bg: "#ffffff", eye: "#1c2040", pink: "#3c97d3", sadBlush: "#aac8ff", angryBlush: "#3c97d3", tear: "#5aaaff", alert: "#e11414", zzz: "#5a78c8"},
  sky:   {bg: "#b9e4ff", eye: "#14285a", pink: "#3c97d3", sadBlush: "#78a0ff", angryBlush: "#3c97d3", tear: "#3c8cff", alert: "#e11414", zzz: "#ffffff"},
  night: {bg: "#000000", eye: "#00d7ff", pink: "#3c97d3", sadBlush: "#5078ff", angryBlush: "#3c97d3", tear: "#5aaaff", alert: "#ff1e1e", zzz: "#78a0ff"},
};
const ACCENT = {happy: "#ffb703", neutral: "#4cc9f0", surprised: "#ffd166", sad: "#4a7bff", angry: "#ef476f", alert: "#e63946", sleep: "#7b6cf6", unknown: "#8899bb"};

/* ------------------------------------------------------------------ the face (same design as the real robot screen) */
function renderFace(mood, themeName, speaking) {
  const t = THEMES[themeName] || THEMES.night;
  const eye = mood === "alert" ? t.alert : t.eye;
  const L = 90, R = 230, Y = 98;
  let s = `<rect width="320" height="240" fill="${t.bg}"/>`;
  if (mood !== "alert") {
    const blush = mood === "sad" ? t.sadBlush : mood === "angry" ? t.angryBlush : t.pink;
    s += `<rect x="52" y="176" width="36" height="14" rx="7" fill="${blush}"/><rect x="232" y="176" width="36" height="14" rx="7" fill="${blush}"/>`;
  }
  const eyeShape = (cx, left) => {
    const o = left ? -1 : 1;
    if (mood === "sleep") return `<path d="M${cx - 30} ${Y - 6} Q${cx} ${Y + 32} ${cx + 30} ${Y - 6}" stroke="${eye}" stroke-width="13" fill="none" stroke-linecap="round"/>`;
    if (mood === "happy") return `<path d="M${cx - 30} ${Y + 14} Q${cx} ${Y - 28} ${cx + 30} ${Y + 14}" stroke="${eye}" stroke-width="14" fill="none" stroke-linecap="round"/>`;
    const big = mood === "surprised" || mood === "alert";
    const w = big ? 86 : 76, h = big ? 106 : 96;
    const bx = big ? -16 : -14, by = big ? -25 : -22, sx = big ? 15 : 13, sy = big ? 25 : 22;
    let g = `<g class="${mood === "neutral" || big ? "blink" : ""}"><rect x="${cx - w / 2}" y="${Y - h / 2}" width="${w}" height="${h}" rx="${w / 2}" fill="${eye}"/>` +
            `<circle cx="${cx + bx}" cy="${Y + by}" r="${big ? 12 : 10}" fill="#fff"/><circle cx="${cx + sx}" cy="${Y + sy}" r="${big ? 6 : 5}" fill="#fff"/></g>`;
    if (mood === "sad") {
      g += `<line x1="${cx + o * 30}" y1="${Y - 50}" x2="${cx - o * 26}" y2="${Y - 62}" stroke="${eye}" stroke-width="7" stroke-linecap="round"/>`;
      g += `<path d="M${cx + o * 22} ${Y + 44} l-6 11 a7 7 0 1 0 12 0 z" fill="${t.tear}"/>`;
    }
    if (mood === "angry") g += `<line x1="${cx + o * 30}" y1="${Y - 62}" x2="${cx - o * 26}" y2="${Y - 50}" stroke="${eye}" stroke-width="7" stroke-linecap="round"/>`;
    return g;
  };
  s += eyeShape(L, true) + eyeShape(R, false);
  const m = t.eye === "#00d7ff" ? t.eye : "#1c2040";
  const talk = speaking ? ' class="talk"' : "";
  switch (mood) {
    case "happy": s += `<g${talk}><path d="M138 174 A22 22 0 0 0 182 174 Z" fill="${m}"/><circle cx="160" cy="188" r="6" fill="${t.pink}"/></g>`; break;
    case "sad": s += `<path d="M146 196 Q160 178 174 196" stroke="${m}" stroke-width="6" fill="none" stroke-linecap="round"/>`; break;
    case "angry": s += `<rect x="146" y="182" width="28" height="6" rx="3" fill="${m}"/>`; break;
    case "surprised": s += `<g${talk}><circle cx="160" cy="184" r="11" fill="none" stroke="${m}" stroke-width="5"/></g>`; break;
    case "alert": s += `<rect x="142" y="182" width="36" height="7" rx="3" fill="${t.alert}"/>`; break;
    case "sleep":
      s += `<circle cx="160" cy="184" r="5" fill="none" stroke="${m}" stroke-width="3"/>` +
           `<g class="zzz" fill="${t.zzz}" font-family="system-ui,sans-serif" font-weight="800"><text x="240" y="206" font-size="16">z</text><text x="270" y="204" font-size="24">z</text><text x="294" y="200" font-size="34">Z</text></g>`; break;
    default: s += `<g${talk}><path d="M146 172 Q160 190 174 172" stroke="${m}" stroke-width="6" fill="none" stroke-linecap="round"/></g>`;
  }
  return s;
}

const MOOD_WORDS = {happy: "happy", neutral: "calm", surprised: "surprised", sad: "sad", angry: "grumpy", alert: "alert", sleep: "asleep", unknown: "unknown"};
function fmtTime(t) { return new Date(t * 1000).toLocaleTimeString([], {hour: "2-digit", minute: "2-digit"}); }
function esc(s) { return String(s).replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c])); }
function uptimeText(sec) { const m = Math.floor(sec / 60); return m < 60 ? `${m}m` : `${Math.floor(m / 60)}h ${m % 60}m`; }
function fmtDur(sec) { sec = Math.round(sec); if (sec < 60) return sec + "s"; const m = Math.floor(sec / 60); return m < 60 ? `${m}m ${sec % 60}s` : `${Math.floor(m / 60)}h ${m % 60}m`; }
function normText(s) { return String(s).toLowerCase().replace(/[\s.!?,।'"“”]+/g, " ").trim(); }

if (typeof module !== "undefined") module.exports = {renderFace, esc, uptimeText, THEMES};

/* ------------------------------------------------------------------ everything below needs a browser */
if (typeof document !== "undefined") {
  const $ = s => document.querySelector(s);
  const LANG_CODE = {en: "en-IN", hi: "hi-IN", kn: "kn-IN"};
  const SUGGEST = {
    en: ["Who made you?", "Remember that my presentation is tomorrow", "What do you remember about my presentation?", "What do you see?", "Remind me to rehearse in 2 minutes", "What is my schedule?", "Go to sleep", "Wake up"],
    hi: ["तुम्हें किसने बनाया?", "समय क्या है?", "सो जाओ", "उठो", "क्या दिख रहा है?", "मौसम कैसा है?"],
    kn: ["ನಿನ್ನ ಕ್ಯಾಪ್ಟನ್ ಯಾರು?", "ಸಮಯ ಎಷ್ಟು?", "ಮಲಗು", "ಎದ್ದೇಳು", "ಏನು ಕಾಣುತ್ತಿದೆ?", "ಹವಾಮಾನ ಹೇಗಿದೆ?"],
  };
  let lastId = 0, state = null, tgCount = 0, chatBusy = false, lang = "en", failures = 0, polling = false;
  let lastFaceKey = "", lastSceneId = null, camOn = null, lastTasksJson = "", lastFactsJson = "";
  let ttsActive = false, lastReplyNorm = "", lastReplyAt = 0, listening = false, rec = null, relistenTimer = null;
  const seen = new Set();
  const powerSamples = [];

  function toast(msg) {
    const t = $("#toast"); t.textContent = msg; t.hidden = false;
    clearTimeout(toast.h); toast.h = setTimeout(() => { t.hidden = true; }, 2800);
  }
  async function api(path, body) {
    const opt = body === undefined ? {} : {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)};
    const r = await fetch(path, opt);
    if (r.status === 401) { location.reload(); throw new Error("login"); }
    return r.json();
  }
  async function act(path, body, okMsg) {
    try { const r = await api(path, body); if (okMsg) toast(okMsg); poll(); return r; } catch (e) { toast("Request failed — is the Neura server running?"); }
  }
  const uuid = () => (window.crypto && crypto.randomUUID) ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(16).slice(2)}`;

  /* ---------------------------------------------------------------- speech output (single path => no duplicate speech) */
  let voices = [];
  function loadVoices() { try { voices = window.speechSynthesis ? speechSynthesis.getVoices() : []; } catch (e) { voices = []; } updateTtsNote(); }
  if (window.speechSynthesis) { loadVoices(); speechSynthesis.onvoiceschanged = loadVoices; }
  function pickVoice(l) {
    const code = LANG_CODE[l].toLowerCase();
    const norm = v => (v.lang || "").toLowerCase().replace("_", "-");
    return voices.find(v => norm(v) === code) || voices.find(v => norm(v).startsWith(l));
  }
  function updateTtsNote() {
    const n = $("#tts-note"); if (!n) return;
    const mode = $("#tts-mode").value;
    if (mode === "browser" && window.speechSynthesis && voices.length && !pickVoice(lang)) {
      n.hidden = false; n.textContent = `no ${({en: "English", hi: "Hindi", kn: "Kannada"})[lang]} voice installed — text only`;
    } else n.hidden = true;
  }
  function stopSpeaking() { try { window.speechSynthesis && speechSynthesis.cancel(); } catch (e) {} if (ttsActive) { ttsActive = false; api("/api/mouth", {on: false}).catch(() => {}); } }
  function speak(text, l) {
    if (!$("#speak-out").checked || !text) return;
    if ($("#tts-mode").value === "server") return;                      // the server already spoke it
    const v = pickVoice(l);
    if (!window.speechSynthesis || !v) return;
    stopSpeaking();
    const u = new SpeechSynthesisUtterance(text); u.voice = v; u.lang = v.lang; u.rate = 1;
    u.onstart = () => { ttsActive = true; api("/api/mouth", {on: true, text}).catch(() => {}); };
    const done = () => { ttsActive = false; api("/api/mouth", {on: false}).catch(() => {}); scheduleRelisten(); };
    u.onend = done; u.onerror = done;
    speechSynthesis.speak(u);
  }

  /* ---------------------------------------------------------------- chat + feed */
  function addBubble(box, cls, html, time) {
    const hint = box.querySelector(".hint"); if (hint) hint.remove();
    const d = document.createElement("div"); d.className = "bubble " + cls;
    d.innerHTML = html + (time ? `<small>${time}</small>` : "");
    box.appendChild(d); box.scrollTop = box.scrollHeight;
  }
  function showAlert(item) {
    const lead = item.stage === "lead";
    const box = document.createElement("div"); box.className = "alertbox" + (lead ? " lead" : "");
    box.innerHTML = `<b>${esc(item.text)}</b><div class="row">` +
      (lead ? "" : `<button class="btn sm" data-a="snooze" type="button">Snooze 10 min</button>`) +
      `<button class="btn sm" data-a="done" type="button">${lead ? "Dismiss" : "Mark done"}</button></div>`;
    box.querySelector('[data-a="done"]').onclick = async () => { if (!lead && item.task_id) await api("/api/tasks/done", {id: item.task_id}); box.remove(); loadTasks(true); };
    const sn = box.querySelector('[data-a="snooze"]');
    if (sn) sn.onclick = async () => { await api("/api/tasks/snooze", {id: item.task_id, minutes: 10}); box.remove(); loadTasks(true); };
    $("#alertbar").appendChild(box);
    setTimeout(() => box.remove(), lead ? 20000 : 60000);
    beep(lead ? 1 : 3);
    speak(item.text.replace(/^⏰\s*/, ""), "en");
  }
  function beep(n) {
    try {
      const ctx = new (window.AudioContext || window.webkitAudioContext)();
      for (let i = 0; i < n; i++) {
        const o = ctx.createOscillator(), g = ctx.createGain(); o.connect(g); g.connect(ctx.destination);
        o.frequency.value = 880; g.gain.value = 0.06; o.start(ctx.currentTime + i * 0.35); o.stop(ctx.currentTime + i * 0.35 + 0.2);
      }
    } catch (e) { /* audio blocked until first user gesture */ }
  }
  function addFeed(item) {
    if (seen.has(item.id)) return; seen.add(item.id);
    const log = $("#chatlog");
    if (item.kind === "you") {
      const via = item.source && item.source !== "web" && item.source !== "voice" ? ` · via ${esc(item.source)}` : "";
      addBubble(log, "you", esc(item.text), fmtTime(item.t) + via + (item.lang ? " · " + item.lang : ""));
    } else if (item.kind === "neura") {
      addBubble(log, "neura", esc(item.text), fmtTime(item.t));
    } else {
      const f = $("#feed"), d = document.createElement("div");
      d.className = "fi " + item.kind;
      d.innerHTML = `<time>${fmtTime(item.t)}</time><div>${esc(item.text)}${item.image ? `<img src="${item.image}" alt="scene frame">` : ""}</div>`;
      f.prepend(d); while (f.children.length > 120) f.lastChild.remove();
      if (item.kind === "reminder" && Date.now() / 1000 - item.t < 90) showAlert(item);
    }
  }

  /* ---------------------------------------------------------------- rendering of live state */
  function setPill(id, cls, title) { const p = $(id); p.className = "pill " + cls; if (title) p.title = title; }
  function setCam(on, why) {
    $("#camover").innerHTML = why === "sleep" ? "Camera stream suspended<br>(low-power sleep)" : "Eye Board not connected<br>(enter its IP under Network nodes)";
    if (camOn === on) return; camOn = on;
    $("#camwrap").classList.toggle("off", !on);
    $("#cam").src = on ? "/api/stream.mjpg?" + Date.now() : "";
  }
  function render(s) {
    state = s;
    const n = s.neura, d = s.devices, e = s.energy, mt = s.metrics;
    document.body.dataset.sleep = n.sleeping ? "1" : "0";
    $("#ver").textContent = s.version; $("#ver2").textContent = "v" + s.version; $("#uptime").textContent = uptimeText(s.uptime_s);
    const mood = n.sleeping ? "sleep" : (n.mood || "unknown");
    const key = [mood, n.theme, n.speaking || ttsActive].join("|");
    if (key !== lastFaceKey) { $("#face").innerHTML = renderFace(mood, n.theme, n.speaking || ttsActive); lastFaceKey = key; }
    document.documentElement.style.setProperty("--accent-live", ACCENT[mood] || ACCENT.unknown);
    $("#mood-tag").textContent = MOOD_WORDS[mood] || mood;
    $("#mode-val").textContent = n.sleeping ? "LOW-POWER SLEEP" : "ACTIVE";
    $("#mood-sub").textContent = n.speaking ? "speaking…" : (n.sleeping ? "say “wake up”" : "listening for input");
    document.querySelectorAll("#mood-chips button").forEach(b => b.classList.toggle("on", b.dataset.mood === mood));
    $("#btn-sleep").textContent = n.sleeping ? "☀ Wake up" : "😴 Sleep";
    const g = $("#btn-guard"); g.textContent = n.guard ? "🛡 Guard: ON" : "🛡 Guard: off"; g.classList.toggle("on", n.guard);
    setCam(!n.sleeping && d.eye.online, n.sleeping ? "sleep" : "offline");

    setPill("#pill-face", d.face.online ? "ok" : "bad", d.face.ip || "not found");
    setPill("#pill-eye", d.eye.online ? "ok" : "bad", d.eye.ip || "not found");
    setPill("#pill-tg", s.telegram.enabled ? (s.telegram.inbound ? "ok" : "warn") : "bad", s.telegram.enabled ? (s.telegram.inbound ? "inbound + outbound live" : "outbound configured") : "not set up");
    setPill("#pill-brain", n.offline ? "warn" : "ok", n.offline ? "no verified LLM connection yet" : "LLM connected");
    setPill("#pill-power", n.sleeping ? "warn" : "ok", n.sleeping ? "sleep" : "active");
    $("#d-laptop").textContent = d.laptop_ip;
    $("#d-face-ip").textContent = d.face.ip || "searching…"; $("#d-eye-ip").textContent = d.eye.ip || "searching…";
    const f = d.face;
    $("#d-face-info").textContent = !f.online ? "offline" : ["online", f.rssi != null ? `${f.rssi} dBm` : null].filter(Boolean).join(" · ");
    $("#d-eye-info").textContent = !d.eye.online ? "offline" : "online";
    $("#phone-link").textContent = `http://${d.laptop_ip}:${location.port || 80}`;
    $("#b-guard").textContent = n.guard ? "guard ON" : "guard off"; $("#b-guard").classList.toggle("on", n.guard);
    $("#b-ms").textContent = s.devices.eye.online ? "eye online" : "eye offline";
    $("#tg-bot").textContent = s.telegram.enabled ? (s.telegram.inbound ? "inbound live" : "outbound only") : "not configured";
    $("#chat-lat").textContent = mt.chat_ms != null ? `last reply ${mt.chat_ms} ms` : "latency –";

    // scene
    const sc = s.scene;
    $("#btn-patrol").textContent = sc.watch ? `⏱ Patrol: every ${sc.interval_min} min` : "⏱ Patrol: off";
    $("#btn-patrol").classList.toggle("on", sc.watch);
    $("#btn-scene").disabled = sc.busy; $("#btn-scene").textContent = sc.busy ? "Analysing…" : "🔎 Describe scene → Telegram";
    $("#scene-meta").textContent = `${sc.count} report${sc.count === 1 ? "" : "s"} · ${sc.vision_ready ? "vision model ready" : "needs GROQ_API_KEY"}`;
    if (sc.last && sc.last.id !== lastSceneId) {
      lastSceneId = sc.last.id;
      $("#scene-last").innerHTML = `<img src="/api/scene_img?id=${sc.last.id}" alt="analysed frame" onerror="this.style.display='none'"><div><p>${esc(sc.last.text)}</p><small>${fmtTime(sc.last.t)} · ${sc.last.ms} ms · ${sc.last.sent ? "sent to Telegram ✓" : "not sent to Telegram"} · via ${esc(sc.last.source)}</small></div>`;
    }

    // energy
    $("#e-saved").innerHTML = `${e.saved_pct}<small>%</small>`;
    $("#e-duty").innerHTML = `${e.duty_pct}<small>%</small>`;
    $("#e-wh").innerHTML = `${e.used_wh.toFixed(3)}<small> Wh</small>`; $("#e-base").textContent = e.baseline_wh.toFixed(3);
    $("#e-cyc").textContent = `${e.sleep_cycles} / ${e.wake_cycles}`; $("#e-gated").textContent = e.suppressed_calls;
    $("#p-act").textContent = e.active_w; $("#p-slp").textContent = e.sleep_w;
    $("#m-energy").textContent = `estimated saving: ${e.saved_pct}% · sleep ${fmtDur(e.sleep_s)}`;
    $("#m-voice").textContent = `duplicates blocked: ${mt.dupes_blocked}`;
    $("#m-scene").textContent = `scene reports: ${sc.count}`;
    $("#m-mem").textContent = `memory: ${s.memory.facts} facts · ${s.memory.messages} messages`;
    $("#m-sched").textContent = `open tasks: ${s.scheduler.open}`;
    $("#x-chat").textContent = mt.chat_ms != null ? `${mt.chat_ms} ms` : "–";
    $("#x-cam").textContent = s.devices.eye.online ? "eye board online" : "eye board offline";
    $("#x-scene").textContent = mt.scene_ms != null ? `${(mt.scene_ms / 1000).toFixed(1)} s` : "–";
    $("#x-chats").textContent = `${mt.chats} / ${mt.dupes_blocked}`;
    $("#x-mem").textContent = `${s.memory.messages} / ${s.memory.facts}`;
    $("#x-energy").textContent = `${e.saved_pct}% (model)`;
    $("#mem-stats").textContent = `${s.memory.facts} facts · ${s.memory.messages} messages`;
    powerSamples.push({t: Date.now(), sleeping: n.sleeping}); if (powerSamples.length > 900) powerSamples.shift();
    drawTimeline(e); drawProjection(e);
  }

  /* ---------------------------------------------------------------- charts (inline SVG) */
  function drawTimeline(e) {
    const W = 600, H = 150, pl = 40, pr = 8, pt = 10, pb = 22;
    if (powerSamples.length < 2) { $("#chart-timeline").innerHTML = '<div class="empty">collecting samples…</div>'; return; }
    const t0 = powerSamples[0].t, t1 = powerSamples[powerSamples.length - 1].t, span = Math.max(1, t1 - t0);
    const pmax = Math.max(e.active_w, e.sleep_w) * 1.15, y = p => pt + (H - pt - pb) * (1 - p / pmax), x = t => pl + (W - pl - pr) * ((t - t0) / span);
    let rects = "";
    for (let i = 0; i < powerSamples.length - 1; i++) {
      const a = powerSamples[i], b = powerSamples[i + 1], p = a.sleeping ? e.sleep_w : e.active_w;
      rects += `<rect x="${x(a.t).toFixed(1)}" y="${y(p).toFixed(1)}" width="${Math.max(0.8, x(b.t) - x(a.t)).toFixed(1)}" height="${(H - pb - y(p)).toFixed(1)}" fill="${a.sleeping ? "#00806d" : "#0a58ca"}" opacity=".85"/>`;
    }
    $("#chart-timeline").innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="power timeline">
      <line x1="${pl}" y1="${H - pb}" x2="${W - pr}" y2="${H - pb}" stroke="#cbd5e1"/><line x1="${pl}" y1="${pt}" x2="${pl}" y2="${H - pb}" stroke="#cbd5e1"/>
      <text x="${pl - 6}" y="${y(e.active_w) + 3}" text-anchor="end">${e.active_w}W</text><text x="${pl - 6}" y="${y(e.sleep_w) + 3}" text-anchor="end">${e.sleep_w}W</text>
      ${rects}<text x="${pl}" y="${H - 6}">${fmtDur(0)}</text><text x="${W - pr}" y="${H - 6}" text-anchor="end">${fmtDur(span / 1000)} elapsed</text></svg>`;
  }
  function drawProjection(e) {
    const f = +$("#idle-range").value / 100, hours = 8;
    const base = hours * e.active_w, duty = hours * ((1 - f) * e.active_w + f * e.sleep_w), saved = base - duty, pct = base > 0 ? 100 * saved / base : 0;
    const W = 600, H = 96, pl = 112, max = base * 1.05, w = v => (W - pl - 70) * v / max;
    $("#chart-proj").innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="projected energy">
      <text x="${pl - 8}" y="30" text-anchor="end">always-on</text><rect x="${pl}" y="16" width="${w(base).toFixed(1)}" height="22" rx="4" fill="#0a58ca"/><text x="${pl + w(base) + 6}" y="31">${base.toFixed(1)} Wh</text>
      <text x="${pl - 8}" y="70" text-anchor="end">duty-cycled</text><rect x="${pl}" y="56" width="${w(duty).toFixed(1)}" height="22" rx="4" fill="#00806d"/><text x="${pl + w(duty) + 6}" y="71">${duty.toFixed(1)} Wh</text></svg>`;
    $("#idle-out").textContent = Math.round(f * 100) + "%";
    $("#proj-text").innerHTML = `With <b>${Math.round(f * 100)}%</b> of an 8-hour day spent asleep, the model projects <b>${pct.toFixed(1)}%</b> lower energy (${saved.toFixed(2)} Wh saved).`;
  }
  $("#idle-range").oninput = () => state && drawProjection(state.energy);

  /* ---------------------------------------------------------------- polling */
  async function poll() {
    if (polling) return; polling = true;
    try {
      const s = await api(`/api/state?after=${lastId}`);
      failures = 0; $("#offline-banner").classList.remove("show");
      s.feed.forEach(addFeed); lastId = Math.max(lastId, s.last_id); render(s);
    } catch (e) { if (++failures >= 3) $("#offline-banner").classList.add("show"); }
    finally { polling = false; }
  }
  (function loop() { poll().finally(() => setTimeout(loop, state && state.neura.sleeping ? 3000 : 1200)); })();

  async function pollTelegram() {
    try {
      const t = await api("/api/telegram");
      if (t.messages.length === tgCount) return;
      const box = $("#tglog"); box.innerHTML = "";
      t.messages.forEach(m => addBubble(box, m.dir === "in" ? "in" : "out", esc(m.text), `${fmtTime(m.t)}${m.who && m.dir === "in" ? " · " + esc(m.who) : ""}`));
      tgCount = t.messages.length;
    } catch (e) { /* ignore */ }
  }
  setInterval(pollTelegram, 3500); pollTelegram();

  /* ---------------------------------------------------------------- controls */
  document.querySelectorAll("#mood-chips button").forEach(b => b.onclick = () => act("/api/mood", {mood: b.dataset.mood}, `Face: ${b.dataset.mood}`));
  document.querySelectorAll(".dot").forEach(b => b.onclick = () => act("/api/theme", {name: b.dataset.theme}, `Face profile: ${b.dataset.theme}`));
  $("#btn-sleep").onclick = () => state && state.neura.sleeping ? act("/api/wake", {}, "Awake — full-power mode") : act("/api/sleep", {}, "Low-power sleep");
  $("#btn-photo").onclick = async () => { const r = await act("/api/photo", {}, "Photo requested…"); if (r && !r.ok) toast(r.message); };
  $("#btn-guard").onclick = () => act("/api/guard", {on: !(state && state.neura.guard)}, "Guard toggled");
  $("#btn-scan").onclick = () => act("/api/discover", {}, "Scanning the Wi-Fi for boards…");
  $("#btn-edit").onclick = () => { const f = $("#edit-form"); f.hidden = !f.hidden; if (state) { $("#in-face").value = state.devices.face.ip || ""; $("#in-eye").value = state.devices.eye.ip || ""; } };
  $("#edit-form").onsubmit = ev => { ev.preventDefault(); act("/api/devices", {face_ip: $("#in-face").value, eye_ip: $("#in-eye").value}, "Saved"); };
  $("#btn-cam-reload").onclick = () => { camOn = null; if (state) setCam(!state.neura.sleeping && state.devices.eye.online, "offline"); };
  $("#btn-logout").onclick = async ev => { ev.preventDefault(); await api("/api/logout", {}); location.reload(); };
  $("#btn-demo").onclick = () => { if (confirm("Run the guided demo? Neura will cycle through moods, tell a joke, sleep for a few seconds and wake up.")) { document.getElementById("console").scrollIntoView(); act("/api/demo", {}, "Demo running…"); } };
  $("#btn-diag").onclick = async () => {
    const box = $("#diag-box"); box.hidden = false; box.textContent = "Running diagnostics…";
    try {
      const r = await api("/api/diagnostics", {});
      box.innerHTML = `<b>${r.all_ok ? "All subsystems nominal" : "Attention required"}</b>` + r.items.map(i => `<div class="${i.ok ? "ok" : "bad"}">${i.ok ? "✓" : "✗"} ${esc(i.name)}: ${esc(i.detail)}</div>`).join("");
    } catch (e) { box.textContent = "Diagnostics failed."; }
  };
  $("#btn-scene").onclick = async () => {
    toast("Analysing scene…"); $("#btn-scene").disabled = true;
    try {
      const r = await api("/api/scene", {lang, report: true});
      toast(r.ok ? (r.sent ? "Scene report sent to Telegram" : "Scene analysed (Telegram not configured)") : r.text.slice(0, 110));
    } catch (e) { toast("Scene request failed"); }
    poll();
  };
  $("#btn-patrol").onclick = () => act("/api/scene/watch", {on: !(state && state.scene.watch), interval_min: 10}, "Patrol updated");

  /* ---------------------------------------------------------------- language selector + suggestions */
  function setLang(l) {
    lang = l;
    document.querySelectorAll("#lang-seg button").forEach(b => b.classList.toggle("on", b.dataset.lang === l));
    $("#suggest").innerHTML = SUGGEST[l].map(x => `<button type="button">${esc(x)}</button>`).join("");
    $("#suggest").querySelectorAll("button").forEach(b => b.onclick = () => sendChat(b.textContent, "web"));
    $("#m-lang").textContent = "active language: " + l.toUpperCase();
    $("#chat-input").placeholder = {en: "Type a message…", hi: "संदेश लिखिए…", kn: "ಸಂದೇಶ ಬರೆಯಿರಿ…"}[l];
    updateTtsNote();
    if (rec && listening) { try { rec.abort(); } catch (e) {} }
  }
  document.querySelectorAll("#lang-seg button").forEach(b => b.onclick = () => setLang(b.dataset.lang));
  $("#tts-mode").onchange = updateTtsNote;
  setLang("en");

  /* ---------------------------------------------------------------- sending a chat message (single-flight + de-duplicated) */
  async function sendChat(text, source) {
    text = text.trim();
    if (!text || chatBusy) return;
    chatBusy = true; $("#send-btn").disabled = true; $("#voice-btn").disabled = !SR;
    stopSpeaking();
    try {
      const serverSpeaks = $("#tts-mode").value === "server" && $("#speak-out").checked;
      const r = await api("/api/chat", {text, speak: serverSpeaks, request_id: uuid(), source: source || "web", lang});
      if (r && r.reply && !r.duplicate) {
        lastReplyNorm = normText(r.reply); lastReplyAt = Date.now();
        speak(r.reply, r.lang || lang);
        if (!window.speechSynthesis || $("#tts-mode").value === "server" || !$("#speak-out").checked) scheduleRelisten();
      } else scheduleRelisten();
      loadTasks(true); loadMemory();
    } catch (e) { toast("Neura did not answer"); scheduleRelisten(); }
    finally { chatBusy = false; $("#send-btn").disabled = false; $("#voice-btn").disabled = !SR; poll(); }
  }
  $("#chat-form").onsubmit = ev => { ev.preventDefault(); const i = $("#chat-input"), v = i.value; if (!v.trim() || chatBusy) return; i.value = ""; sendChat(v, "web"); };
  $("#tg-form").onsubmit = async ev => {
    ev.preventDefault(); const i = $("#tg-input"), v = i.value.trim(); if (!v) return; i.value = "";
    const r = await api("/api/telegram/send", {text: v}); toast(r.ok ? "Sent to Telegram" : "Telegram: " + r.message); pollTelegram();
  };

  /* ---------------------------------------------------------------- speech input: final-result only, echo guard, optional hands-free */
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  function setMic(mode, label) {
    const m = $("#mic-state"); m.className = "mic-state" + (mode === "live" ? " live" : mode === "think" ? " think" : "");
    m.textContent = label || ({live: "● listening", think: "processing", idle: "mic idle", off: "mic unavailable"})[mode];
  }
  function isSpeaking() { return ttsActive || (state && state.neura.speaking); }
  function clearPartial() { const p = document.querySelector(".bubble.partial"); if (p) p.remove(); }
  function showPartial(text) {
    let p = document.querySelector(".bubble.partial");
    if (!p) { const box = $("#chatlog"); const h = box.querySelector(".hint"); if (h) h.remove(); p = document.createElement("div"); p.className = "bubble you partial"; box.appendChild(p); }
    p.textContent = text; $("#chatlog").scrollTop = $("#chatlog").scrollHeight;
  }
  function handleSpoken(text) {
    const n = normText(text);
    // echo guard: ignore what the microphone picked up from Neura's own voice
    if (n.length > 3 && Date.now() - lastReplyAt < 12000 && lastReplyNorm.includes(n)) { setMic("idle"); scheduleRelisten(); return; }
    $("#chat-input").value = ""; setMic("think"); sendChat(text, "voice");
  }
  function startListening() {
    if (!SR || listening || chatBusy || isSpeaking() || document.hidden) return;
    rec = new SR(); rec.lang = LANG_CODE[lang]; rec.interimResults = true; rec.continuous = false; rec.maxAlternatives = 1;
    let submitted = false;
    rec.onstart = () => { listening = true; setMic("live"); $("#voice-btn").textContent = "⏹ Stop"; };
    rec.onresult = ev => {
      let interim = "", final = "";
      for (let i = ev.resultIndex; i < ev.results.length; i++) { const r = ev.results[i]; if (r.isFinal) final += r[0].transcript; else interim += r[0].transcript; }
      if (final && !submitted) { submitted = true; clearPartial(); try { rec.stop(); } catch (e) {} handleSpoken(final.trim()); }
      else if (interim) showPartial(interim);
    };
    rec.onerror = e => {
      listening = false;
      if (e.error === "not-allowed" || e.error === "service-not-allowed") { $("#hands-free").checked = false; setMic("off", "mic permission denied"); toast("Allow microphone access in the browser"); }
      else if (e.error === "language-not-supported") { toast("This browser has no speech recognition for the selected language"); $("#hands-free").checked = false; }
    };
    rec.onend = () => { listening = false; clearPartial(); $("#voice-btn").textContent = "🎙 Speak"; if (!chatBusy && !submitted) setMic("idle"); scheduleRelisten(); };
    try { rec.start(); } catch (e) { listening = false; }
  }
  function scheduleRelisten() {
    if (!$("#hands-free").checked) return;
    clearTimeout(relistenTimer);
    relistenTimer = setTimeout(function again() {
      if (!$("#hands-free").checked) return;
      if (chatBusy || isSpeaking() || listening) { relistenTimer = setTimeout(again, 600); return; }
      startListening();
    }, 900);                                  // short pause so the mic does not catch the tail of Neura's own voice
  }
  if (!SR) { $("#voice-btn").disabled = true; $("#voice-btn").title = "Speech recognition is not supported in this browser (use Chrome or Edge)"; setMic("off", "voice input: use Chrome/Edge"); $("#hands-free").disabled = true; }
  $("#voice-btn").onclick = () => { if (listening) { try { rec.stop(); } catch (e) {} return; } stopSpeaking(); startListening(); };
  $("#hands-free").onchange = () => { if ($("#hands-free").checked) { stopSpeaking(); startListening(); } else { clearTimeout(relistenTimer); if (listening) try { rec.stop(); } catch (e) {} } };
  document.addEventListener("visibilitychange", () => { if (document.hidden && listening) try { rec.abort(); } catch (e) {} });

  /* ---------------------------------------------------------------- scheduler UI */
  function localInput(d) { const p = n => String(n).padStart(2, "0"); return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`; }
  $("#t-due").value = localInput(new Date(Date.now() + 15 * 60000));
  function humanDue(d, now) {
    const t = d.toLocaleTimeString([], {hour: "numeric", minute: "2-digit"});
    if (d.toDateString() === now.toDateString()) return "today " + t;
    const tm = new Date(now.getTime() + 86400000); if (d.toDateString() === tm.toDateString()) return "tomorrow " + t;
    return d.toLocaleDateString([], {weekday: "short", day: "numeric", month: "short"}) + " " + t;
  }
  async function loadTasks(force) {
    try {
      const r = await api("/api/tasks"); const js = JSON.stringify(r.tasks);
      if (!force && js === lastTasksJson) return; lastTasksJson = js;
      const now = new Date(), box = $("#tasklist"), open = r.tasks.filter(t => !t.done);
      $("#sched-meta").textContent = `${open.length} open · ${r.tasks.length - open.length} done`;
      if (!r.tasks.length) { box.innerHTML = '<div class="empty">No tasks yet. Add one on the left, or say “remind me to … in 10 minutes”.</div>'; return; }
      box.innerHTML = r.tasks.map(t => {
        const due = new Date(t.due), over = !t.done && due < now;
        return `<div class="task ${t.priority} ${over ? "overdue" : ""} ${t.done ? "done" : ""}" data-id="${t.id}">
          <div class="grow"><div class="tt">${esc(t.title)}</div><div class="td">${over ? "OVERDUE · " : ""}${humanDue(due, now)} · ${t.priority}${t.repeat !== "none" ? " · repeats " + t.repeat : ""}${t.lead_min ? " · heads-up " + t.lead_min + "m" : ""}</div></div>
          <div class="acts"><button class="btn sm" data-a="done" type="button">${t.done ? "Undo" : "✓ Done"}</button>${t.done ? "" : '<button class="btn sm" data-a="snooze" type="button">+10m</button>'}<button class="btn sm danger" data-a="del" type="button">✕</button></div></div>`;
      }).join("");
      box.querySelectorAll(".task").forEach(el => {
        const id = Number(el.dataset.id);
        el.querySelector('[data-a="done"]').onclick = async () => { await api("/api/tasks/done", {id}); loadTasks(true); poll(); };
        const sn = el.querySelector('[data-a="snooze"]'); if (sn) sn.onclick = async () => { await api("/api/tasks/snooze", {id, minutes: 10}); loadTasks(true); };
        el.querySelector('[data-a="del"]').onclick = async () => { await api("/api/tasks/delete", {id}); loadTasks(true); poll(); };
      });
    } catch (e) { /* offline */ }
  }
  $("#task-form").onsubmit = async ev => {
    ev.preventDefault();
    const due = new Date($("#t-due").value); if (isNaN(due)) { toast("Choose a valid date and time"); return; }
    const r = await api("/api/tasks", {title: $("#t-title").value, due: localInput(due) + ":00", priority: $("#t-prio").value, repeat: $("#t-rep").value, lead_min: Number($("#t-lead").value || 0)});
    if (r.ok) { toast("Task scheduled"); $("#t-title").value = ""; loadTasks(true); poll(); } else toast(r.error || "Could not add task");
  };
  $("#nl-btn").onclick = async () => {
    const v = $("#nl-input").value.trim(); if (!v) return;
    const text = /^(remind|set|schedule|add|wake)/i.test(v) ? v : "remind me to " + v;
    $("#nl-input").value = ""; const r = await api("/api/chat", {text, request_id: uuid(), source: "web", lang: "en"}); toast(r.reply || "Done"); loadTasks(true); poll();
  };
  $("#nl-input").addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); $("#nl-btn").click(); } });
  loadTasks(true); setInterval(() => loadTasks(false), 4000);

  /* ---------------------------------------------------------------- memory UI */
  function memRow(h, cls) { return `<div class="fact ${cls || ""}"><div class="grow">${esc(h.text)}<small>${esc(h.kind || "fact")} · ${esc((h.time || h.created || "").replace("T", " "))}</small></div></div>`; }
  async function loadMemory() {
    try {
      const r = await api("/api/memory"); const js = JSON.stringify(r.facts);
      if (js === lastFactsJson) return; lastFactsJson = js;
      const box = $("#mem-facts");
      box.innerHTML = r.facts.length ? r.facts.map(f => `<div class="fact"><div class="grow">${esc(f.text)}<small>${esc(f.source)} · ${esc(f.created.replace("T", " "))}</small></div><button class="btn sm danger" data-id="${f.id}" type="button">forget</button></div>`).join("")
        : '<div class="empty">No stored facts. Say “remember that …”.</div>';
      box.querySelectorAll("button").forEach(b => b.onclick = async () => { await api("/api/memory/forget", {id: Number(b.dataset.id)}); lastFactsJson = ""; loadMemory(); });
    } catch (e) { /* offline */ }
  }
  async function searchMemory() {
    const q = $("#mem-q").value.trim(); const box = $("#mem-results"); if (!q) { box.innerHTML = ""; return; }
    const r = await api("/api/memory?q=" + encodeURIComponent(q));
    box.innerHTML = r.results.length ? r.results.map(h => memRow(h, "hit")).join("") : '<div class="empty">Nothing relevant remembered.</div>';
  }
  $("#mem-search").onclick = searchMemory; $("#mem-q").addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); searchMemory(); } });
  $("#mem-add-btn").onclick = async () => { const v = $("#mem-add").value.trim(); if (!v) return; await api("/api/memory/add", {text: v}); $("#mem-add").value = ""; toast("Stored"); lastFactsJson = ""; loadMemory(); poll(); };
  $("#mem-clear").onclick = async () => { if (confirm("Erase all stored facts and the conversation log?")) { await api("/api/memory/clear", {}); lastFactsJson = ""; loadMemory(); toast("Memory cleared"); poll(); } };
  loadMemory(); setInterval(loadMemory, 6000);

  /* ---------------------------------------------------------------- live self-test */
  $("#btn-selftest").onclick = async () => {
    const btn = $("#btn-selftest"), tbl = $("#selftest-table"); btn.disabled = true; btn.textContent = "Running…";
    tbl.innerHTML = "<tr><th>Test</th><th>Expected</th><th>Result</th></tr>";
    const nonce = Math.random().toString(36).slice(2, 6);
    const chat = (text, l) => api("/api/chat", {text, request_id: uuid(), source: "selftest", lang: l || "en"});
    const tests = [
      ["M1 · duplicate utterance suppressed", "2nd identical utterance flagged", async () => { await chat("what is the time"); const r = await chat("what is the time"); return r.duplicate ? [true, "duplicate blocked"] : [false, "answered twice"]; }],
      ["M2 · sleep gates AI, wake restores", "asleep reply, then awake", async () => {
        await api("/api/sleep", {}); const r = await chat("tell me a joke " + nonce); const s1 = (await api("/api/state?after=999999")).neura.sleeping;
        await chat("wake up"); const s2 = (await api("/api/state?after=999999")).neura.sleeping;
        return [s1 && r.mood === "sleep" && !s2, `asleep=${s1}, gated reply=${r.mood === "sleep"}, awake after wake=${!s2}`]; }],
      ["M4 · fact stored and recalled", "search returns the stored fact", async () => {
        await api("/api/memory/add", {text: `selftest marker zebra${nonce}`}); const r = await api(`/api/memory?q=zebra${nonce}`);
        const hit = r.results.some(h => h.text.includes(`zebra${nonce}`)); const f = r.facts.find(x => x.text.includes(`zebra${nonce}`)); if (f) await api("/api/memory/forget", {id: f.id});
        lastFactsJson = ""; loadMemory(); return [hit, hit ? "recalled" : "not found"]; }],
      ["M5 · Hindi reply in Devanagari", "reply contains Devanagari script", async () => { const r = await chat("समय क्या है " + nonce, "hi"); return [/[ऀ-ॿ]/.test(r.reply) && r.lang === "hi", r.lang + ": " + r.reply.slice(0, 40)]; }],
      ["M5 · Kannada reply in Kannada script", "reply contains Kannada script", async () => { const r = await chat("ಸಮಯ ಎಷ್ಟು " + nonce, "kn"); return [/[ಀ-೿]/.test(r.reply) && r.lang === "kn", r.lang + ": " + r.reply.slice(0, 40)]; }],
      ["M6 · task scheduled, listed, removed", "task appears in schedule", async () => {
        const due = new Date(Date.now() + 3600000); const a = await api("/api/tasks", {title: "SELFTEST " + nonce, due: localInput(due) + ":00", priority: "low", repeat: "none", lead_min: 0});
        const l = await api("/api/tasks"); const ok = a.ok && l.tasks.some(t => t.id === a.task.id); if (a.ok) await api("/api/tasks/delete", {id: a.task.id}); lastTasksJson = ""; loadTasks(true); return [ok, ok ? "scheduled and removed" : "failed"]; }],
      ["M6 · natural-language parsing", "“in 30 minutes” creates a task", async () => {
        const r = await chat("remind me to selftest " + nonce + " in 30 minutes"); const l = await api("/api/tasks"); const t = l.tasks.find(x => x.title.includes("selftest " + nonce));
        if (t) await api("/api/tasks/delete", {id: t.id}); lastTasksJson = ""; loadTasks(true); return [!!t, r.reply.slice(0, 50)]; }],
      ["M3 · vision model + Telegram", "configured (credentials present)", async () => { const s = (await api("/api/state?after=999999")); return s.scene.vision_ready && s.telegram.enabled ? [true, "vision key + Telegram configured"] : ["skip", `vision:${s.scene.vision_ready ? "ok" : "no key"} telegram:${s.telegram.enabled ? "ok" : "off"}`]; }],
      ["Hardware · Face / Eye boards", "both reachable on Wi-Fi", async () => { const s = (await api("/api/state?after=999999")); return s.devices.face.online && s.devices.eye.online ? [true, "both online"] : ["skip", `face:${s.devices.face.online ? "on" : "off"} eye:${s.devices.eye.online ? "on" : "off"}`]; }],
    ];
    for (const [name, exp, fn] of tests) {
      let res; try { res = await fn(); } catch (e) { res = [false, String(e).slice(0, 60)]; }
      const [ok, detail] = res, cls = ok === "skip" ? "res-skip" : ok ? "res-pass" : "res-fail";
      tbl.insertAdjacentHTML("beforeend", `<tr><td>${esc(name)}</td><td>${esc(exp)}</td><td><span class="${cls}">${ok === "skip" ? "SKIP" : ok ? "PASS" : "FAIL"}</span><br><small class="mono">${esc(detail)}</small></td></tr>`);
    }
    btn.disabled = false; btn.textContent = "▶ Run self-test"; poll();
  };

  /* initial */
  $("#cam").addEventListener("error", () => { /* stream restarts on next wake or reload */ });
}
