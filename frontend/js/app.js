const $ = (id) => document.getElementById(id);
const el = {
  lang: $("lang"), start: $("start"), pause: $("pause"), stop: $("stop"),
  status: $("status"), title: $("title"), text: $("text"), partial: $("partial"),
  save: $("save"), fresh: $("new"), search: $("search"), list: $("list"),
};

let ws = null, ctx = null, stream = null;
let state = "idle";            // idle | recording | paused
let stopping = false;
let detectedLang = null;
let currentId = null;

function setStatus(msg) { el.status.textContent = msg; }

function setButtons() {
  el.start.disabled = state !== "idle";
  el.pause.disabled = state === "idle";
  el.stop.disabled = state === "idle";
  el.pause.textContent = state === "paused" ? "Resume" : "Pause";
}

function cleanup() {
  if (stream) stream.getTracks().forEach((t) => t.stop());
  if (ctx) ctx.close();
  if (ws && ws.readyState <= 1) ws.close();
  stream = ctx = ws = null;
  state = "idle";
  stopping = false;
  el.partial.textContent = "";
  setButtons();
}

function onMessage(event) {
  const msg = JSON.parse(event.data);
  if (msg.type === "partial") {
    el.partial.textContent = msg.text;
  } else if (msg.type === "final") {
    el.text.value = (el.text.value + " " + msg.text).trim();
    el.partial.textContent = "";
    detectedLang = msg.language;
  } else if (msg.type === "error") {
    setStatus(msg.message);
  } else if (msg.type === "flushed" && stopping) {
    cleanup();
    setStatus("Stopped. Edit the text if needed, then save.");
  }
}

async function start() {
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
    });
  } catch (err) {
    setStatus("Could not access the microphone. Check the browser permission and try again.");
    return;
  }

  const proto = location.protocol === "https:" ? "wss://" : "ws://";
  ws = new WebSocket(proto + location.host + "/ws/transcribe");
  ws.onopen = () => ws.send(JSON.stringify({ type: "config", language: el.lang.value }));
  ws.onmessage = onMessage;
  ws.onerror = () => setStatus("Connection error. Is the server running?");
  ws.onclose = () => { if (state !== "idle") { cleanup(); setStatus("Connection closed."); } };

  ctx = new AudioContext();
  await ctx.audioWorklet.addModule("js/worklet.js");
  const source = ctx.createMediaStreamSource(stream);
  const node = new AudioWorkletNode(ctx, "pcm-processor");
  const mute = ctx.createGain();
  mute.gain.value = 0;
  source.connect(node);
  node.connect(mute).connect(ctx.destination);
  node.port.onmessage = (e) => {
    if (state === "recording" && ws && ws.readyState === 1) ws.send(e.data);
  };

  state = "recording";
  setButtons();
  setStatus("Listening. The first result can take a few seconds while the model loads.");
}

function togglePause() {
  if (state === "recording") {
    state = "paused";
    ws.send(JSON.stringify({ type: "flush" }));
    setStatus("Paused.");
  } else if (state === "paused") {
    state = "recording";
    setStatus("Listening.");
  }
  setButtons();
}

function stop() {
  if (!ws || ws.readyState !== 1) return cleanup();
  stopping = true;
  state = "paused";
  setButtons();
  setStatus("Finishing...");
  ws.send(JSON.stringify({ type: "flush" }));
  setTimeout(() => { if (stopping) cleanup(); }, 20000);
}

async function api(path, options) {
  const res = await fetch(path, options);
  if (!res.ok) throw new Error((await res.text()) || res.statusText);
  return res.status === 204 ? null : res.json();
}

async function save() {
  const body = {
    title: el.title.value.trim() || "Untitled " + new Date().toLocaleString(),
    text: el.text.value,
    language: detectedLang || (el.lang.value !== "auto" ? el.lang.value : null),
  };
  try {
    const saved = currentId
      ? await api("/api/transcripts/" + currentId, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
      : await api("/api/transcripts", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    currentId = saved.id;
    el.title.value = saved.title;
    setStatus("Saved.");
    loadList();
  } catch (err) {
    setStatus("Could not save: " + err.message);
  }
}

function clearEditor() {
  currentId = null;
  detectedLang = null;
  el.title.value = "";
  el.text.value = "";
  el.partial.textContent = "";
}

async function openItem(id) {
  const t = await api("/api/transcripts/" + id);
  currentId = t.id;
  detectedLang = t.language;
  el.title.value = t.title;
  el.text.value = t.text;
  setStatus("Opened \"" + t.title + "\". Saving will update it.");
  window.scrollTo(0, 0);
}

async function removeItem(id) {
  if (!confirm("Delete this transcript?")) return;
  await api("/api/transcripts/" + id, { method: "DELETE" });
  if (currentId === id) clearEditor();
  loadList();
}

function button(label, onClick) {
  const b = document.createElement("button");
  b.textContent = label;
  b.onclick = onClick;
  return b;
}

async function loadList() {
  const q = el.search.value.trim();
  let items;
  try {
    items = await api("/api/transcripts" + (q ? "?q=" + encodeURIComponent(q) : ""));
  } catch (err) {
    el.list.textContent = "Could not load transcripts.";
    return;
  }
  el.list.replaceChildren();
  if (!items.length) {
    el.list.textContent = q ? "Nothing matches that search." : "Nothing saved yet.";
    return;
  }
  for (const t of items) {
    const row = document.createElement("div");
    row.className = "row";
    const head = document.createElement("strong");
    head.textContent = t.title;
    const meta = document.createElement("small");
    meta.textContent = " " + new Date(t.created_at).toLocaleString() + (t.language ? " (" + t.language + ")" : "");
    const snippet = document.createElement("p");
    snippet.textContent = t.text.length > 140 ? t.text.slice(0, 140) + "..." : t.text;
    row.append(head, meta, snippet,
      button("Open", () => openItem(t.id)),
      button("Download", () => { window.location = "/api/transcripts/" + t.id + "/export"; }),
      button("Delete", () => removeItem(t.id)));
    el.list.append(row);
  }
}

let searchTimer;
el.search.oninput = () => { clearTimeout(searchTimer); searchTimer = setTimeout(loadList, 250); };
el.start.onclick = start;
el.pause.onclick = togglePause;
el.stop.onclick = stop;
el.save.onclick = save;
el.fresh.onclick = () => { clearEditor(); setStatus("Ready."); };
setButtons();
loadList();
