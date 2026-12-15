// Qabul AI yon paneli: kirish -> qabulni yozish (WAV 16 kHz) -> AI yozuv -> shu sahifa maydonlari -> to'ldirish.
// Server faqat yozuv tuzadi va "qaysi qiymat qaysi maydonga"ni aytadi; formani shifokor brauzerida shu kengaytma
// to'ldiradi. Hech qanday tugma bosilmaydi, hech narsa o'zi yuborilmaydi.
const DEFAULT_SERVER = "https://77.216.146.43.sslip.io";
const MAX_SEC = 7 * 60;        // AI'ga ketadigan GAP vaqti (jimliklar kesilgan) — Gemini inline < 20 MB
const MAX_WALL_SEC = 40 * 60;  // umumiy yozish (unutib qoldirilgan bo'lsa)
const $ = (id) => document.getElementById(id);
let server = DEFAULT_SERVER, token = "", noteId = 0, busy = false, rec = null;
let scan = null;      // { tabId, frames: {frameId: [...]}, fields: [{index, key, frameId, local, ...}] }
let plan = [];

// ---------- server ----------
async function api(path, opts = {}) {
  const headers = Object.assign({}, opts.headers || {});
  if (token) headers.Authorization = "Bearer " + token;
  let resp;
  try { resp = await fetch(server + path, Object.assign({}, opts, { headers })); }
  catch (e) { throw new Error("Server bilan aloqa yo'q. Internetni tekshiring."); }
  let data = {};
  try { data = await resp.json(); } catch (e) { data = {}; }
  if (resp.status === 401 && token) { await logout(false); throw new Error("Sessiya tugagan — qayta kiring."); }
  if (!resp.ok) throw new Error(data.error || ("Server xatosi (" + resp.status + ")."));
  return data;
}
const postJson = (path, body) => api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });

function msg(el, text, kind) { el.textContent = text || ""; el.className = "msg " + (kind || "info"); }
function setBusy(b) { busy = b; refresh(); }
function refresh() {
  $("btnLogin").disabled = busy; $("btnDemo").disabled = busy; $("btnPw").disabled = busy;
  $("btnRec").disabled = busy && !rec;
  $("btnScan").disabled = busy || !!rec || !noteId;
  $("notes").disabled = busy || !!rec; $("btnNotes").disabled = busy || !!rec;
  $("noteState").textContent = noteId ? "✓ №" + noteId : "tanlanmagan";
  $("noteState").className = "state" + (noteId ? " ok" : "");
}

// ---------- kirish ----------
async function init() {
  const st = await chrome.storage.local.get(["server", "token"]);
  server = (st.server || DEFAULT_SERVER).replace(/\/+$/, "");
  token = st.token || "";
  $("server").value = server;
  $("privacy").href = server + "/maxfiylik/";
  show("login");
  api("/api/desktop/config").then((c) => { $("btnDemo").hidden = !c.demo; }).catch(() => {});
  if (token) {
    msg($("loginMsg"), "Tekshirilmoqda…");
    try { showWork(await api("/api/desktop/me")); } catch (e) { msg($("loginMsg"), ""); }
  }
}

function show(which) { $("login").hidden = which !== "login"; $("work").hidden = which !== "work"; }

async function login(demo) {
  if (busy) return;
  const s = $("server").value.trim().replace(/\/+$/, "");
  if (/^https?:\/\//.test(s) && s !== server) { server = s; await chrome.storage.local.set({ server }); }
  const body = { client: "extension" };
  if (demo === true) body.demo = true;
  else if (demo === "pw") {
    body.username = $("user").value.trim(); body.password = $("pass").value;
    if (!body.username || !body.password) return msg($("loginMsg"), "Login va parolni kiriting.", "err");
  } else {
    body.key = $("key").value.trim();
    if (!body.key) return msg($("loginMsg"), "Paneldan olingan kalitni kiriting (QK-XXXX-XXXX).", "err");
  }
  setBusy(true); msg($("loginMsg"), "Kirilmoqda…");
  try {
    const r = await postJson("/api/desktop/login", body);
    token = r.token; await chrome.storage.local.set({ token });
    $("pass").value = ""; $("key").value = ""; msg($("loginMsg"), "");
    showWork(r);
  } catch (e) { msg($("loginMsg"), e.message, "err"); }
  finally { setBusy(false); }
}

function showWork(p) {
  $("docName").textContent = p.doctor || "";
  $("docMeta").textContent = [p.specialty, p.clinic].filter(Boolean).join(" · ");
  show("work"); refresh();
  loadNotes(0);
}

// ---------- yozuvlar: dastur, Telegram bot yoki paneldan ----------
let notesAt = 0;
async function loadNotes(select) {
  notesAt = Date.now();
  let r;
  try { r = await api("/api/desktop/notes"); } catch (e) { return; }
  const sel = $("notes"), keep = select || noteId;
  sel.innerHTML = "";
  for (const n of r.notes || []) {
    const o = document.createElement("option");
    o.value = n.id;
    o.textContent = "№" + n.id + " · " + n.when + " · " + n.source + " · " + n.patient + (n.diagnosis ? " — " + n.diagnosis : "");
    sel.appendChild(o);
  }
  if (!sel.options.length) {
    const o = document.createElement("option"); o.value = ""; o.textContent = "Hali yozuv yo'q — qabulni yozing yoki botga ovoz yuboring";
    sel.appendChild(o); return;
  }
  if (keep && [...sel.options].some((o) => +o.value === keep)) sel.value = keep;
  else if (!noteId && !busy) { sel.selectedIndex = 0; openNote(); }
}

async function openNote() {
  const id = +$("notes").value;
  if (!id || busy) return;
  setBusy(true);
  try {
    const r = await api("/api/desktop/notes/" + id);
    showNote(r, false);
    msg($("msg"), "№" + id + " qabul tanlandi. DMED ko'rik sahifasini oching va ③ «DMED sahifasiga yozish»ni bosing.", "ok");
  } catch (e) { msg($("msg"), e.message, "err"); }
  finally { setBusy(false); }
}

async function logout(callServer = true) {
  if (callServer && token) { try { await postJson("/api/desktop/logout"); } catch (e) {} }
  token = ""; noteId = 0; plan = []; scan = null;
  await chrome.storage.local.remove("token");
  $("plan").innerHTML = ""; $("notes").innerHTML = ""; $("summary").textContent = "Qabul tanlanmagan."; $("summary").className = "summary muted";
  show("login"); refresh();
}

// ---------- yozish (WAV 16 kHz, mono) ----------
function encodeWav(samples, rate) {
  const buf = new ArrayBuffer(44 + samples.length * 2), v = new DataView(buf);
  const str = (o, s) => { for (let i = 0; i < s.length; i++) v.setUint8(o + i, s.charCodeAt(i)); };
  str(0, "RIFF"); v.setUint32(4, 36 + samples.length * 2, true); str(8, "WAVE"); str(12, "fmt ");
  v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, rate, true);
  v.setUint32(28, rate * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true); str(36, "data");
  v.setUint32(40, samples.length * 2, true);
  for (let i = 0, o = 44; i < samples.length; i++, o += 2) {
    const s = Math.max(-1, Math.min(1, samples[i])); v.setInt16(o, s < 0 ? s * 0x8000 : s * 0x7fff, true);
  }
  return new Blob([buf], { type: "audio/wav" });
}
function downsample(chunks, from, to) {
  const len = chunks.reduce((n, c) => n + c.length, 0), all = new Float32Array(len);
  let off = 0; chunks.forEach((c) => { all.set(c, off); off += c.length; });
  if (from === to) return all;
  const ratio = from / to, out = new Float32Array(Math.floor(len / ratio));
  for (let i = 0; i < out.length; i++) {
    const a = Math.floor(i * ratio), b = Math.min(len, Math.floor((i + 1) * ratio));
    let sum = 0; for (let j = a; j < b; j++) sum += all[j];
    out[i] = sum / Math.max(1, b - a);
  }
  return out;
}

async function startRec() {
  let stream;
  try { stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true } }); }
  catch (e) {
    if (e && e.name === "NotAllowedError") {
      // Yon panel ruxsat oynasini ko'rsata olmaydi: bir marta alohida sahifada ruxsat beriladi
      chrome.tabs.create({ url: chrome.runtime.getURL("mic.html") });
      return msg($("msg"), "Mikrofonga ruxsat bering (ochilgan sahifada), keyin qayta bosing.", "err");
    }
    return msg($("msg"), "Mikrofon topilmadi yoki band.", "err");
  }
  const ctx = new AudioContext();
  const src = ctx.createMediaStreamSource(stream), proc = ctx.createScriptProcessor(4096, 1, 1), chunks = [];
  const gate = VadGate(ctx.sampleRate);   // jim bo'laklar yig'ilmaydi — AI'ga faqat gap ketadi
  proc.onaudioprocess = (e) => { for (const b of gate.push(new Float32Array(e.inputBuffer.getChannelData(0)))) chunks.push(b); };
  src.connect(proc); proc.connect(ctx.destination);
  const t0 = Date.now();
  rec = { stream, ctx, src, proc, chunks, gate, t0, timer: setInterval(() => {
    const s = Math.floor((Date.now() - t0) / 1000);
    $("btnRec").textContent = "■ Tugatish   " + Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0");
    if (gate.speechSec() >= MAX_SEC || s >= MAX_WALL_SEC) stopRec();
    else if (gate.silentSec() >= VAD_IDLE_SEC) stopRec("idle");
  }, 250) };
  $("btnRec").classList.add("on");
  $("recHint").textContent = "Yozilmoqda… Jim joylar AI'ga yuborilmaydi. 1,5 daqiqa hech kim gapirmasa, o'zi to'xtaydi.";
  msg($("msg"), ""); refresh();
}

function stopRec(why) {
  const st = rec; if (!st) return; rec = null;
  clearInterval(st.timer);
  try { st.src.disconnect(); st.proc.disconnect(); } catch (e) {}
  st.stream.getTracks().forEach((t) => t.stop());
  const rate = st.ctx.sampleRate; st.ctx.close();
  resetRecButton();
  if (Date.now() - st.t0 < 3000) return msg($("msg"), "Juda qisqa yozuv. Qayta yozing.", "err");
  if (!st.gate.heard() || st.gate.speechSec() < 2)
    return msg($("msg"), "Ovoz eshitilmadi — mikrofonni tekshirib qayta yozing.", "err");
  if (why === "idle") msg($("msg"), "1,5 daqiqa jimlik — yozish o'zi to'xtadi, yozuv yuborildi.", "ok");
  sendAudio(encodeWav(downsample(st.chunks, rate, 16000), 16000), "qabul.wav");
}

function resetRecButton() {
  $("btnRec").classList.remove("on");
  $("btnRec").textContent = "● Qabulni yozish";
  $("recHint").textContent = "Bemor bilan gaplashing, tugagach shu tugmani yana bosing.";
  refresh();
}

async function sendAudio(blob, name) {
  setBusy(true);
  $("btnRec").textContent = "AI tahlil qilmoqda…";
  msg($("msg"), "Audio yuborildi. AI suhbatni tahlil qilmoqda (10–60 soniya)…");
  try {
    const fd = new FormData(); fd.append("audio", blob, name);
    const r = await api("/api/desktop/scribe", { method: "POST", body: fd });
    showNote(r, true);
    loadNotes(r.note_id);
  } catch (e) { msg($("msg"), e.message, "err"); }
  finally { setBusy(false); resetRecButton(); }
}

function showNote(r, autoFill) {
  noteId = r.note_id; plan = []; scan = null; $("plan").innerHTML = "";
  const n = r.note || {}, p = n.patient || {}, b = n.note || {};
  const lines = [];
  const who = [p.name, p.birth, p.gender, p.address].map((x) => (x || "").trim()).filter(Boolean).join(", ");
  if (who) lines.push("Bemor: " + who);
  if (b.complaint) lines.push("Shikoyat: " + b.complaint);
  if (b.diagnosis) lines.push("Tashxis: " + b.diagnosis + (n.icd10 ? " (MKB-10: " + n.icd10 + ")" : ""));
  if ((n.medications || []).length) lines.push("Dorilar: " + n.medications.map((m) => m.name).join(", "));
  (r.checks || []).forEach((c) => lines.push("⚠ " + c));
  if (r.audio_saved) lines.push("🔒 Audio o'qitish uchun shifrlangan holda saqlandi.");
  $("summary").textContent = lines.join("\n") || "Yozuv tayyor.";
  $("summary").className = "summary has";
  refresh();
  if (autoFill) setTimeout(() => scanPage(true), 0);   // tasdiqlash ro'yxatisiz: ochiq sahifa darhol to'ldiriladi
}

// ---------- sahifa maydonlari ----------
async function activeTab() {
  const [tab] = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
  return tab;
}

async function scanPage(auto) {
  const tab = await activeTab();
  if (!tab || !/^(https?|file):/.test(tab.url || "")) return msg($("msg"), "Bu sahifani to'ldirib bo'lmaydi. Formali sahifani oching.", "err");
  setBusy(true); msg($("msg"), "Sahifa maydonlari o'qilmoqda…");
  try {
    await chrome.scripting.executeScript({ target: { tabId: tab.id, allFrames: true }, files: ["content.js"] });
    const res = await chrome.scripting.executeScript({ target: { tabId: tab.id, allFrames: true }, func: () => window.__qabul && window.__qabul.scan() });
    const fields = [];
    for (const fr of res) {
      for (const f of ((fr.result && fr.result.fields) || [])) {
        fields.push({ index: fields.length + 1, key: fr.frameId + ":" + f.index, frameId: fr.frameId, local: f.index,
                      label: f.label, kind: f.kind, options: f.options });
      }
    }
    if (!fields.length) throw new Error("Bu sahifada to'ldiriladigan maydon topilmadi. Formani oching (masalan, yangi ko'rik) va qayta bosing.");
    scan = { tabId: tab.id, fields };
    const r = await postJson("/api/desktop/map", { note_id: noteId, fields: fields.map(({ index, key, label, kind, options }) => ({ index, key, label, kind, options })) });
    const byIndex = Object.fromEntries(fields.map((f) => [f.index, f]));
    plan = (r.plan || []).filter((p) => p.source).map((p) => ({ ...p, field: byIndex[p.index] }));
    renderPlan();
    const filled = plan.filter((p) => p.value).length;
    if (!filled) { setBusy(false); return msg($("msg"), "Bu sahifada yozuvga mos maydon topilmadi. DMED'da ko'rik sahifasini oching va qayta bosing.", "err"); }
    if (filled < 3 && (auto || !confirm("Bu sahifa tibbiy formaga o'xshamaydi (faqat " + filled + " ta maydon mos keldi). Baribir yozilsinmi?"))) {
      setBusy(false);   // boshqa sahifaga yozib yubormaymiz
      return msg($("msg"), "Bu sahifada tibbiy forma topilmadi — hech narsa yozilmadi. DMED'da ko'rik sahifasini oching va ③ «DMED sahifasiga yozish»ni bosing.", "err");
    }
    setBusy(false);
    await fillPage();
  } catch (e) { msg($("msg"), e.message.replace(/^Cannot access.*$/, "Bu sahifaga kirish mumkin emas."), "err"); }
  finally { setBusy(false); }
}

function renderPlan() {
  const box = $("plan"); box.innerHTML = "";
  plan.forEach((p, i) => {
    const row = document.createElement("div");
    row.className = "row" + (p.value ? "" : " empty");
    const lbl = document.createElement("div"); lbl.className = "lbl";
    lbl.textContent = p.label || p.source_name;
    if (p.by === "AI") { const s = document.createElement("span"); s.className = "ai"; s.textContent = "AI"; lbl.appendChild(s); }
    const st = document.createElement("span"); st.className = "st"; st.id = "st" + i; lbl.appendChild(st);
    const val = document.createElement("div"); val.className = "val";
    val.textContent = p.value || "— suhbatda yo'q";
    row.append(lbl, val); box.appendChild(row);
  });
  refresh();
}

async function fillPage() {
  if (!scan) return;
  const jobs = plan.map((p, i) => ({ p, i })).filter(({ p }) => p.value && p.value.trim());
  if (!jobs.length) return;
  setBusy(true); msg($("msg"), "To'ldirilmoqda…");
  let ok = 0;
  try {
    for (const { p, i } of jobs) {   // birin-ketin: shifokor ko'z bilan kuzatadi
      const f = p.field;
      const [res] = await chrome.scripting.executeScript({ target: { tabId: scan.tabId, frameIds: [f.frameId] },
        func: (items) => window.__qabul ? window.__qabul.fill(items) : [{ result: "sahifa yangilangan — qayta toping" }],
        args: [[{ index: f.local, value: p.value.trim() }]] });
      const result = (res && res.result && res.result[0] && res.result[0].result) || "xato";
      const st = $("st" + i);
      if (result === "ok") { ok++; st.textContent = "✓"; st.className = "st ok"; }
      else { st.textContent = "✗"; st.title = result; st.className = "st bad"; }
      await new Promise((r) => setTimeout(r, 120));
    }
    msg($("msg"), ok + " / " + jobs.length + " ta maydon to'ldirildi. Formani tekshiring, xato bo'lsa o'sha yerda tuzating va «Saqlash»ni o'zingiz bosing." +
      (ok < jobs.length ? " ✗ belgili maydonlarni qo'lda to'ldiring." : ""), ok === jobs.length ? "ok" : "err");
  } catch (e) { msg($("msg"), "To'ldirib bo'lmadi: " + e.message, "err"); }
  finally { setBusy(false); }
}

// ---------- hodisalar ----------
$("btnLogin").addEventListener("click", () => login(false));
$("btnDemo").addEventListener("click", () => login(true));
$("btnPw").addEventListener("click", () => login("pw"));
$("pass").addEventListener("keydown", (e) => { if (e.key === "Enter") login("pw"); });
$("key").addEventListener("keydown", (e) => { if (e.key === "Enter") login(false); });
$("logout").addEventListener("click", (e) => { e.preventDefault(); logout(true); });
$("btnRec").addEventListener("click", () => { if (rec) stopRec(); else if (!busy) startRec(); });
$("file").addEventListener("change", function () {
  const f = this.files && this.files[0]; this.value = "";
  if (!f || busy) return;
  if (f.size > 15 * 1024 * 1024) return msg($("msg"), "Fayl juda katta (15 MB gacha).", "err");
  sendAudio(f, f.name);
});
$("btnScan").addEventListener("click", () => scanPage(false));
$("notes").addEventListener("change", openNote);
$("btnNotes").addEventListener("click", () => loadNotes(0));
window.addEventListener("focus", () => { if (token && !busy && Date.now() - notesAt > 8000) loadNotes(0); });
init();
