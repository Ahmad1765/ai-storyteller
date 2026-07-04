const $ = (id) => document.getElementById(id);
const api = (p, opts) => fetch(p, opts).then(async (r) => {
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
  return r.json();
});

let VOICES = { kokoro: [], chatterbox_turbo: [] };
let PROJECT = null;
let POLL = null;

const SWATCHES = ["#7c5cff","#3ddc84","#ff9f43","#54a0ff","#ff6b9d","#feca57","#5f27cd","#00d2d3","#ee5253","#48dbfb"];

function show(step) {
  for (const s of ["upload", "cast", "render"])
    $(`step-${s}`).classList.toggle("active", s === step);
}

// ---- status ----
async function refreshStatus() {
  try {
    const s = await api("/api/status");
    $("vb-dot").className = "dot " + (s.voicebox ? "up" : "down");
    $("vb-text").textContent = s.voicebox
      ? (s.llm ? "Voicebox ready · AI parsing on" : "Voicebox ready")
      : "Voicebox offline — start the app";
    $("llm-note").textContent = s.llm ? "(available)" : "(not downloaded — will use rules)";
    return s;
  } catch {
    $("vb-dot").className = "dot down";
    $("vb-text").textContent = "server unreachable";
  }
}

async function loadVoices() {
  try { VOICES = await api("/api/voices"); } catch {}
}

function voiceOptions(selected) {
  const opts = VOICES.kokoro.map(v =>
    `<option value='${JSON.stringify({engine:"kokoro",voice:v.voice_id}).replace(/'/g,"&#39;")}'
      ${v.voice_id === selected ? "selected" : ""}>${v.name} · ${v.gender[0]} · ${v.language}</option>`
  ).join("");
  return opts;
}

// ---- upload ----
const drop = $("drop"), fileInput = $("file");
["dragover","dragenter"].forEach(e => drop.addEventListener(e, ev => { ev.preventDefault(); drop.classList.add("hover"); }));
["dragleave","drop"].forEach(e => drop.addEventListener(e, ev => { ev.preventDefault(); drop.classList.remove("hover"); }));
drop.addEventListener("drop", ev => { if (ev.dataTransfer.files[0]) uploadFile(ev.dataTransfer.files[0]); });
fileInput.addEventListener("change", () => { if (fileInput.files[0]) uploadFile(fileInput.files[0]); });

async function uploadFile(file) {
  $("upload-error").hidden = true;
  const inner = drop.querySelector(".drop-inner");
  const original = inner.innerHTML;
  inner.innerHTML = `<div class="drop-icon">◌</div><div>Reading & parsing <strong>${file.name}</strong>…</div>`;
  const fd = new FormData();
  fd.append("file", file);
  fd.append("use_llm", $("use-llm").checked ? "auto" : "false");
  try {
    PROJECT = await api("/api/books", { method: "POST", body: fd });
    renderCast();
    show("cast");
  } catch (e) {
    $("upload-error").textContent = "Upload failed: " + e.message;
    $("upload-error").hidden = false;
  } finally {
    inner.innerHTML = original;
  }
}

// ---- cast ----
function renderCast() {
  $("book-title").textContent = PROJECT.title;
  $("cast-summary").textContent =
    `${PROJECT.characters.length} character${PROJECT.characters.length === 1 ? "" : "s"} · `
    + `${PROJECT.lines.length} lines · ${PROJECT.parse_mode === "llm" ? "AI" : "rule-based"} parsing`;
  $("line-count").textContent = PROJECT.lines.length;

  const grid = $("cast-grid");
  grid.innerHTML = PROJECT.characters.map((name, i) => {
    const sel = PROJECT.cast[name]?.voice;
    return `<div class="cast-card">
      <div class="name"><span class="swatch" style="background:${SWATCHES[i % SWATCHES.length]}"></span>${name}</div>
      <select data-char="${encodeURIComponent(name)}">${voiceOptions(sel)}</select>
    </div>`;
  }).join("") || `<p class="sub">No distinct characters detected — the whole text will be narrated.</p>`;

  $("narrator").innerHTML = voiceOptions("am_adam");
  renderScript();
  loadAmbiences();
}

function renderScript() {
  $("script").innerHTML = PROJECT.lines.map(l =>
    l.speaker
      ? `<p class="ln"><span class="spk">${l.speaker}:</span> ${escapeHtml(l.text)}</p>`
      : `<p class="ln narr">${escapeHtml(l.text)}</p>`
  ).join("");
}

async function loadAmbiences() {
  const sel = $("ambience");
  try {
    const list = await api("/api/ambiences");
    sel.innerHTML = list.map(a =>
      `<option value="${a.key}" ${a.available ? "" : "disabled"}>${a.key}${a.available ? "" : " (missing)"}</option>`
    ).join("");
  } catch { sel.innerHTML = `<option value="none">none</option>`; }
}

function collectCast() {
  const cast = {};
  document.querySelectorAll("#cast-grid select").forEach(s => {
    cast[decodeURIComponent(s.dataset.char)] = JSON.parse(s.value.replace(/&#39;/g, "'"));
  });
  return cast;
}

$("back-1").onclick = () => show("upload");
$("back-2").onclick = () => show("cast");

// ---- generate ----
$("generate").onclick = async () => {
  const cast = collectCast();
  const narrator = JSON.parse($("narrator").value.replace(/&#39;/g, "'"));
  const ambience = $("ambience").value;
  show("render");
  $("player").hidden = true;
  $("render-error").hidden = true;
  $("progress-wrap").hidden = false;
  $("back-2").hidden = true;
  $("render-title").textContent = "Generating your audiobook…";
  $("speed-note").textContent =
    "Each line is synthesized then mixed. On CPU this can take a while for long books — leave it running.";

  try {
    const { job_id } = await api(`/api/books/${PROJECT.id}/generate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ cast, narrator, ambience }),
    });
    pollJob(job_id);
  } catch (e) {
    fail(e.message);
  }
};

function pollJob(jid) {
  clearInterval(POLL);
  POLL = setInterval(async () => {
    let job;
    try { job = await api(`/api/jobs/${jid}`); }
    catch { return; }
    const pct = job.total ? Math.round((job.done / job.total) * 100) : 0;
    $("bar").style.width = pct + "%";
    $("progress-count").textContent = `${job.done} / ${job.total}`;
    $("progress-msg").textContent = job.message || "";
    if (job.status === "done") {
      clearInterval(POLL);
      finish(job);
    } else if (job.status === "error") {
      clearInterval(POLL);
      fail(job.error);
    }
  }, 800);
}

function finish(job) {
  $("progress-wrap").hidden = true;
  $("render-title").textContent = PROJECT.title;
  $("back-2").hidden = false;
  const url = job.audio_url + "?t=" + Date.now();
  $("audio").src = url;
  $("download").href = url;
  $("player").hidden = false;
}

function fail(msg) {
  $("progress-wrap").hidden = true;
  $("back-2").hidden = false;
  $("render-error").textContent = "Generation failed: " + msg;
  $("render-error").hidden = false;
}

function escapeHtml(s) {
  return s.replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}

// init
(async () => { await Promise.all([refreshStatus(), loadVoices()]); setInterval(refreshStatus, 8000); })();
