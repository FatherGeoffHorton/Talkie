// Copyright (c) 2026 Geoffrey Horton
// SPDX-License-Identifier: MIT
import { canvas, prepare, renderAt, exportMovie, showIdle } from './movie.js';

const $ = (id) => document.getElementById(id);
const statusEl = $('status'), bar = $('bar');
const setStatus = (msg, err = false) => { statusEl.textContent = msg; statusEl.classList.toggle('error', err); };

const SAMPLE = `[SETUP]
Title = "The Spec"
Setting = room
Style = normal          # or toon, for the cartoon look

[CHARACTER]
Name = Gary
Sex = M
Hair = brown
Hat = cap
OutfitColor = blue
Voice = Daniel

[CHARACTER]
Name = Pam
Sex = F
Skin = tan
Hair = black
OutfitColor = red
Voice = Samantha

[SCRIPT]
[WIDE]
Gary: [wave] Morning, Pam. [CLOSEUP Pam] Did you read the spec I sent?
Pam: [nod] I did. All forty pages.
[OVER Pam]
Gary: [point] And?
[CLOSEUP Pam]
Pam: [think] Page twelve says the button should be blue.
Pam: Page thirteen says the button should not exist.
[TWO SHOT]
Gary: [shrug] Both can be true.
[PAUSE 1]
[CLOSEUP Pam]
Pam: [facepalm] I am going to lunch.
[LOW Gary]
Gary: [armsup] It is ten in the morning!
[WIDE]
Pam: [shake] Lunch.
`;

const scriptEl = $('script');
scriptEl.value = localStorage.getItem('talkies-script') || SAMPLE;
scriptEl.addEventListener('input', () => localStorage.setItem('talkies-script', scriptEl.value));

fetch('/api/voices').then(r => r.json()).then(v => {
  $('voices').textContent = v.map(x => x.name).join(', ');
}).catch(() => { $('voices').textContent = '(could not list)'; });

// ------------------------------------------------------------------ UI actions
let audio = null, raf = 0, builtFor = null, busy = false, movie = null;

async function ensureBuilt() {
  const text = scriptEl.value;
  if (builtFor === text && movie) return;
  setStatus('Making voices…'); bar.style.width = '0';
  const r = await fetch('/api/build', { method: 'POST', body: JSON.stringify({ script: text }) });
  const data = await r.json();
  if (!r.ok) throw new Error(data.error || 'Build failed');
  movie = prepare(data);
  builtFor = text;
}

function stop() {
  cancelAnimationFrame(raf);
  if (audio) { audio.pause(); audio = null; }
}

async function preview() {
  if (busy) return;
  stop();
  try {
    await ensureBuilt();
  } catch (e) { setStatus(e.message, true); return; }
  audio = new Audio(movie.audio);
  const a = audio;
  setStatus(`Playing "${movie.title}" (${movie.duration.toFixed(1)} s)`);
  const tick = () => {
    if (a !== audio) return;
    renderAt(a.currentTime);
    bar.style.width = (100 * a.currentTime / movie.duration) + '%';
    if (!a.ended) raf = requestAnimationFrame(tick); else setStatus('Done. Click Make MP4 to save it.');
  };
  try { await a.play(); } catch (e) { /* autoplay blocked: still animate silently */ }
  tick();
}

async function exportMp4() {
  if (busy) return;
  stop();
  busy = true; ['preview', 'export'].forEach(id => ($(id).disabled = true));
  try {
    await ensureBuilt();
    const old = await (await fetch('/api/exists?title=' + encodeURIComponent(movie.title))).json();
    if (old.exists && !confirm(`${old.name} already exists. Replace it?`)) {
      setStatus('Not saved. To keep both movies, change the Title.');
      return;
    }
    const out = await exportMovie(movie, (n, frames) => {
      if (n % 6 === 0) { setStatus(`Drawing frame ${n + 1} of ${frames}…`); bar.style.width = (100 * n / frames) + '%'; }
    });
    bar.style.width = '100%';
    setStatus('Saved: ' + out.path);
    $('result').innerHTML = `<a href="${out.url}" download>Download ${out.url.split('/').pop()}</a><video src="${out.url}?${Date.now()}" controls></video>`;
  } catch (e) {
    setStatus(e.message, true);
  } finally {
    busy = false; ['preview', 'export'].forEach(id => ($(id).disabled = false));
  }
}

$('preview').onclick = preview;
$('stop').onclick = () => { stop(); setStatus('Stopped.'); };
$('export').onclick = exportMp4;

// show a still of the set while idle
showIdle();
window.talkies = { renderAt, get movie() { return movie; } }; // for debugging
