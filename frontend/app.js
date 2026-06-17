/* ============================================================
   FroziScribe — Frontend
   Phase 1 : Upload + Transcribe
   Phase 2 : Generate Images
   Phase 3 : Enhance Prompts (middleware between 1 and 2)

   Pipeline: Transcribe → Enhance Prompts → Generate Images
   ============================================================ */

const API_BASE = 'http://localhost:3001';

// ── DOM refs ──────────────────────────────────────────────────

// Upload / Phase 1
const dropzone          = document.getElementById('dropzone');
const fileInput         = document.getElementById('fileInput');
const fileInfo          = document.getElementById('fileInfo');
const fileName          = document.getElementById('fileName');
const fileMeta          = document.getElementById('fileMeta');
const removeFileBtn     = document.getElementById('removeFile');
const progressWrap      = document.getElementById('progressWrap');
const progressBar       = document.getElementById('progressBar');
const progressLabel     = document.getElementById('progressLabel');
const transcribeBtn     = document.getElementById('transcribeBtn');
const transcribeBtnText = document.getElementById('transcribeBtnText');
const btnSpinner        = document.getElementById('btnSpinner');
const statusMsg         = document.getElementById('statusMsg');

// Phase 3 – Enhance
const enhanceBtn          = document.getElementById('enhanceBtn');
const enhanceBtnText      = document.getElementById('enhanceBtnText');
const enhanceSpinner      = document.getElementById('enhanceSpinner');
const enhanceProgressPanel= document.getElementById('enhanceProgressPanel');
const enhanceCount        = document.getElementById('enhanceCount');
const enhanceProgressBar  = document.getElementById('enhanceProgressBar');
const enhanceCurrentTs    = document.getElementById('enhanceCurrentTs');

// Phase 2 – Generate
const generateBtn       = document.getElementById('generateBtn');
const generateBtnText   = document.getElementById('generateBtnText');
const generateSpinner   = document.getElementById('generateSpinner');
const genProgressPanel  = document.getElementById('genProgressPanel');
const genCount          = document.getElementById('genCount');
const genProgressBar    = document.getElementById('genProgressBar');
const genDone           = document.getElementById('genDone');
const genFailed         = document.getElementById('genFailed');
const genRemaining      = document.getElementById('genRemaining');
const genCurrentFile    = document.getElementById('genCurrentFile');

// Pipeline stepper
const pipeStep1 = document.getElementById('pipeStep1');
const pipeStep2 = document.getElementById('pipeStep2');
const pipeStep3 = document.getElementById('pipeStep3');

// Right panel
const tabBar          = document.getElementById('tabBar');
const tabTranscript   = document.getElementById('tabTranscript');
const tabPrompts      = document.getElementById('tabPrompts');
const tabImages       = document.getElementById('tabImages');
const promptBadge     = document.getElementById('promptBadge');
const imageBadge      = document.getElementById('imageBadge');
const viewTranscript  = document.getElementById('viewTranscript');
const viewPrompts     = document.getElementById('viewPrompts');
const viewImages      = document.getElementById('viewImages');
const imageGrid       = document.getElementById('imageGrid');
const transcriptActions = document.getElementById('transcriptActions');
const metaBar         = document.getElementById('metaBar');
const metaDuration    = document.getElementById('metaDuration');
const metaWords       = document.getElementById('metaWords');
const metaSegments    = document.getElementById('metaSegments');
const metaCredits     = document.getElementById('metaCredits');
const emptyState      = document.getElementById('emptyState');
const loadingState    = document.getElementById('loadingState');
const loadingMsg      = document.getElementById('loadingMsg');
const transcriptOutput= document.getElementById('transcriptOutput');
const copyBtn         = document.getElementById('copyBtn');
const downloadBtn     = document.getElementById('downloadBtn');
const promptsMeta     = document.getElementById('promptsMeta');
const promptsEmpty    = document.getElementById('promptsEmpty');
const promptsOutput   = document.getElementById('promptsOutput');
const toast           = document.getElementById('toast');

// ── App State ─────────────────────────────────────────────────
let selectedFile     = null;
let uploadedFilename = null;
let transcriptData   = null;
let promptsFilePath  = null;   // absolute path returned by enhance-prompts
let toastTimer       = null;
let imageCount       = 0;

// ── Utility ───────────────────────────────────────────────────

function formatFileSize(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function formatDuration(seconds) {
  if (!seconds) return '';
  const m = Math.floor(seconds / 60);
  const s = Math.floor(seconds % 60);
  if (m === 0) return `${s}s`;
  if (s === 0) return `${m}m`;
  return `${m}m ${s}s`;
}

function showToast(msg, duration = 2800) {
  clearTimeout(toastTimer);
  toast.textContent = msg;
  toast.classList.add('show');
  toastTimer = setTimeout(() => toast.classList.remove('show'), duration);
}

function setStatus(msg, type = 'info') {
  statusMsg.textContent = msg;
  statusMsg.className   = `status-msg ${type}`;
  statusMsg.hidden      = false;
}

function clearStatus() {
  statusMsg.hidden    = true;
  statusMsg.textContent = '';
}

function setPipelineStep(step) {
  // step: 1 | 2 | 3
  [pipeStep1, pipeStep2, pipeStep3].forEach((el, i) => {
    el.classList.remove('active', 'done');
    if (i + 1 < step)  el.classList.add('done');
    if (i + 1 === step) el.classList.add('active');
  });
}

function setLoading(isLoading, msg = 'Working…') {
  transcribeBtnText.textContent = isLoading ? 'Processing…' : '1 · Transcribe';
  btnSpinner.hidden    = !isLoading;
  transcribeBtn.disabled = isLoading;
  loadingMsg.textContent = msg;
  if (isLoading) {
    emptyState.hidden        = true;
    transcriptOutput.hidden  = true;
    transcriptActions.hidden = true;
    metaBar.hidden           = true;
    loadingState.hidden      = false;
  }
}

// ── Tabs ──────────────────────────────────────────────────────

function showTab(tab) {
  const tabs = ['transcript', 'prompts', 'images'];
  const views = { transcript: viewTranscript, prompts: viewPrompts, images: viewImages };
  const btns  = { transcript: tabTranscript, prompts: tabPrompts, images: tabImages };
  tabs.forEach((t) => {
    views[t].hidden = t !== tab;
    btns[t].classList.toggle('active', t === tab);
  });
}

tabTranscript.addEventListener('click', () => showTab('transcript'));
tabPrompts.addEventListener('click',    () => showTab('prompts'));
tabImages.addEventListener('click',     () => showTab('images'));

// ── File Selection ─────────────────────────────────────────────

function handleFileSelect(file) {
  if (!file) return;
  const ext = file.name.split('.').pop().toLowerCase();
  if (!['mp3', 'wav', 'm4a', 'ogg', 'flac', 'webm'].includes(ext)) {
    setStatus(`Unsupported format: .${ext}`, 'error');
    return;
  }

  selectedFile     = file;
  uploadedFilename = null;
  transcriptData   = null;
  promptsFilePath  = null;
  clearStatus();

  fileName.textContent    = file.name;
  fileMeta.textContent    = formatFileSize(file.size);
  fileInfo.hidden         = false;
  progressWrap.hidden     = true;
  progressBar.style.width = '0%';
  transcribeBtn.disabled  = false;

  const url   = URL.createObjectURL(file);
  const audio = new Audio();
  audio.preload = 'metadata';
  audio.onloadedmetadata = () => {
    const dur = audio.duration;
    if (dur && isFinite(dur)) fileMeta.textContent = `${formatFileSize(file.size)} · ${formatDuration(dur)}`;
    URL.revokeObjectURL(url);
  };
  audio.onerror = () => URL.revokeObjectURL(url);
  audio.src = url;
}

dropzone.addEventListener('dragover',  (e) => { e.preventDefault(); dropzone.classList.add('drag-over'); });
dropzone.addEventListener('dragleave', ()  => dropzone.classList.remove('drag-over'));
dropzone.addEventListener('drop', (e) => {
  e.preventDefault(); dropzone.classList.remove('drag-over');
  if (e.dataTransfer.files[0]) handleFileSelect(e.dataTransfer.files[0]);
});
dropzone.addEventListener('click',   () => fileInput.click());
dropzone.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') fileInput.click(); });
fileInput.addEventListener('change', () => { if (fileInput.files[0]) handleFileSelect(fileInput.files[0]); fileInput.value = ''; });
removeFileBtn.addEventListener('click', () => {
  selectedFile = null; uploadedFilename = null;
  fileInfo.hidden = true; transcribeBtn.disabled = true; clearStatus();
});

// ── Upload ────────────────────────────────────────────────────

async function uploadFile(file) {
  return new Promise((resolve, reject) => {
    const formData = new FormData();
    formData.append('audio', file);
    const xhr = new XMLHttpRequest();
    xhr.open('POST', `${API_BASE}/upload-audio`);
    xhr.upload.addEventListener('progress', (e) => {
      if (e.lengthComputable) {
        const pct = Math.round((e.loaded / e.total) * 100);
        progressBar.style.width   = `${pct}%`;
        progressLabel.textContent = `Uploading… ${pct}%`;
      }
    });
    xhr.addEventListener('load', () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        try { resolve(JSON.parse(xhr.responseText)); } catch { reject(new Error('Invalid response')); }
      } else {
        let msg = `Upload failed (${xhr.status})`;
        try { const b = JSON.parse(xhr.responseText); if (b.error) msg = b.error; } catch {}
        reject(new Error(msg));
      }
    });
    xhr.addEventListener('error', () => reject(new Error('Network error')));
    xhr.addEventListener('abort', () => reject(new Error('Upload cancelled')));
    progressWrap.hidden = false;
    progressBar.style.width = '0%';
    progressLabel.textContent = 'Uploading…';
    xhr.send(formData);
  });
}

// ── Transcribe ────────────────────────────────────────────────

async function transcribe(filename) {
  const res  = await fetch(`${API_BASE}/transcribe`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ filename }),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `Transcription failed (${res.status})`);
  return data;
}

function renderTranscript(data) {
  transcriptData = data;
  metaDuration.textContent = data.durationFormatted || formatDuration(data.duration) || '—';
  metaWords.textContent    = (data.words || 0).toLocaleString();
  metaSegments.textContent = (data.segmentCount || data.segments.length).toLocaleString();
  metaCredits.textContent  = `${data.creditsUsed || data.duration || 0}s`;

  transcriptOutput.innerHTML = '';
  (data.segments || []).forEach((seg) => {
    const div = document.createElement('div');
    div.className = 'segment';
    const ts  = document.createElement('span');
    ts.className   = 'segment-ts';
    ts.textContent = seg.timestamp || `[${fmtSec(seg.start)}]`;
    const txt = document.createElement('span');
    txt.className   = 'segment-text';
    txt.textContent = seg.text;
    div.appendChild(ts); div.appendChild(txt);
    transcriptOutput.appendChild(div);
  });

  loadingState.hidden      = true;
  emptyState.hidden        = true;
  metaBar.hidden           = false;
  transcriptActions.hidden = false;
  transcriptOutput.hidden  = false;
}

function fmtSec(seconds) {
  const m = Math.floor(seconds / 60), s = Math.floor(seconds % 60);
  return `${m}:${s.toString().padStart(2, '0')}`;
}

// ── Step 1: Transcribe button ─────────────────────────────────

transcribeBtn.addEventListener('click', async () => {
  if (!selectedFile) return;
  clearStatus();
  setPipelineStep(1);

  try {
    setLoading(true, 'Uploading your audio…');
    loadingState.hidden = false; emptyState.hidden = true;
    transcriptOutput.hidden = true; enhanceBtn.hidden = true;
    generateBtn.hidden = true; tabBar.hidden = true;

    const uploadResult = await uploadFile(selectedFile);
    uploadedFilename = uploadResult.file.filename;
    progressBar.style.width   = '100%';
    progressLabel.textContent = 'Upload complete ✓';

    setLoading(true, 'Transcribing locally… this may take a moment');
    const result = await transcribe(uploadedFilename);

    renderTranscript(result);
    tabBar.hidden = false;
    setStatus('Transcription complete! Click "Enhance Prompts" to continue.', 'success');
    enhanceBtn.hidden = false;
    setPipelineStep(2);

  } catch (err) {
    loadingState.hidden = true; emptyState.hidden = false;
    setStatus(err.message || 'Something went wrong.', 'error');
    showToast(`Error: ${err.message}`);
  } finally {
    transcribeBtnText.textContent = '1 · Transcribe';
    btnSpinner.hidden = true; transcribeBtn.disabled = false; progressWrap.hidden = true;
  }
});

// ── Step 2: Enhance Prompts ───────────────────────────────────

enhanceBtn.addEventListener('click', async () => {
  if (!transcriptData?.segments?.length) return;

  enhanceBtnText.textContent = 'Enhancing…';
  enhanceSpinner.hidden      = false;
  enhanceBtn.disabled        = true;
  clearStatus();

  const total = transcriptData.segments.length;
  enhanceCount.textContent       = `0 / ${total}`;
  enhanceProgressBar.style.width = '0%';
  enhanceCurrentTs.textContent   = '';
  enhanceProgressPanel.hidden    = false;

  // Reset prompts view
  promptsOutput.innerHTML = '';
  promptsOutput.hidden    = true;
  promptsEmpty.hidden     = false;
  promptBadge.hidden      = true;

  try {
    const startRes = await fetch(`${API_BASE}/enhance-prompts`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ segments: transcriptData.segments }),
    });
    const startData = await startRes.json();
    if (!startRes.ok) throw new Error(startData.error || 'Failed to start enhancement');

    await listenToEnhanceProgress(startData.jobId, total);

    // Fetch the result and render the prompts tab
    const resultRes  = await fetch(`${API_BASE}/enhance-prompts/result/${startData.jobId}`);
    const resultData = await resultRes.json();

    if (resultData.status === 'done') {
      promptsFilePath = resultData.filepath;
      renderPromptsTab(resultData);
      setStatus('Prompts enhanced! Click "Generate Images" to continue.', 'success');
      generateBtn.hidden = false;
      setPipelineStep(3);
      showTab('prompts');
    }

  } catch (err) {
    setStatus(`Enhancement error: ${err.message}`, 'error');
    showToast(`Error: ${err.message}`);
  } finally {
    enhanceBtnText.textContent = '2 · Enhance Prompts';
    enhanceSpinner.hidden      = true;
    enhanceBtn.disabled        = false;
  }
});

function listenToEnhanceProgress(jobId, total) {
  return new Promise((resolve) => {
    const es = new EventSource(`${API_BASE}/enhance-prompts/progress/${jobId}`);
    es.onmessage = (e) => {
      try {
        const event = JSON.parse(e.data);
        if (event.type === 'progress') {
          const pct = total > 0 ? Math.round((event.done / total) * 100) : 0;
          enhanceCount.textContent       = `${event.done} / ${total}`;
          enhanceProgressBar.style.width = `${pct}%`;
          enhanceCurrentTs.textContent   = `→ ${event.timestamp}`;
        }
        if (event.type === 'done' || event.type === 'error') {
          es.close(); resolve();
        }
      } catch (_) {}
    };
    es.onerror = () => { es.close(); resolve(); };
  });
}

function renderPromptsTab(data) {
  // data.content = full file text
  const lines   = data.content.split('\n');
  const entries = [];
  let current   = null;

  for (const line of lines) {
    const tsMatch = line.match(/^(\[\d+:\d{2}\])\s+(.*)/);
    if (tsMatch) {
      if (current) entries.push(current);
      current = { timestamp: tsMatch[1], prompt: tsMatch[2] };
    } else if (current && line.trim()) {
      current.prompt += ' ' + line.trim();
    }
  }
  if (current) entries.push(current);

  promptsOutput.innerHTML = '';
  entries.forEach((entry) => {
    const card = document.createElement('div');
    card.className = 'prompt-card';

    const ts  = document.createElement('div');
    ts.className   = 'prompt-ts';
    ts.textContent = entry.timestamp;

    const txt = document.createElement('div');
    txt.className   = 'prompt-text';
    txt.textContent = entry.prompt;

    card.appendChild(ts);
    card.appendChild(txt);
    promptsOutput.appendChild(card);
  });

  promptsEmpty.hidden  = true;
  promptsOutput.hidden = false;
  promptBadge.hidden   = false;
  promptBadge.textContent = '✓';

  promptsMeta.innerHTML = `<code>${data.file}</code> · ${data.total} prompts`;
}

// ── Step 3: Generate Images ───────────────────────────────────

generateBtn.addEventListener('click', async () => {
  if (!promptsFilePath) return;

  generateBtnText.textContent = 'Generating…';
  generateSpinner.hidden      = false;
  generateBtn.disabled        = true;
  clearStatus();

  // Reset image grid
  imageCount = 0;
  imageGrid.innerHTML    = '';
  imageBadge.textContent = '0';

  // Pre-populate grid from transcript segments (one card per segment)
  if (transcriptData?.segments) {
    transcriptData.segments.forEach((seg) => {
      const filename = tsToFilename(seg.timestamp || `[${fmtSec(seg.start)}]`);
      addImageCard(seg, filename);
    });
  }

  const total = transcriptData?.segments?.length || 0;
  genCount.textContent       = `0 / ${total}`;
  genDone.textContent        = '0';
  genFailed.textContent      = '0';
  genRemaining.textContent   = String(total);
  genProgressBar.style.width = '0%';
  genCurrentFile.textContent = '';
  genProgressPanel.hidden    = false;

  try {
    const startRes = await fetch(`${API_BASE}/generate-images`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        promptsFile: promptsFilePath,
        segments:    transcriptData?.segments || [],
      }),
    });
    const startData = await startRes.json();
    if (!startRes.ok) throw new Error(startData.error || 'Failed to start generation');

    await listenToGenerateProgress(startData.jobId, startData.total || total);

  } catch (err) {
    setStatus(`Image generation error: ${err.message}`, 'error');
    showToast(`Error: ${err.message}`);
  } finally {
    generateBtnText.textContent = '3 · Generate Images';
    generateSpinner.hidden      = true;
    generateBtn.disabled        = false;
  }
});

function tsToFilename(timestamp) {
  return timestamp.replace('[', '').replace(']', '').replace(':', '-') + '.png';
}

function listenToGenerateProgress(jobId, total) {
  return new Promise((resolve) => {
    const es = new EventSource(`${API_BASE}/generate-images/progress/${jobId}`);
    es.onmessage = (e) => {
      try {
        const event = JSON.parse(e.data);
        if (event.type === 'progress') {
          const processed = event.done + event.failed;
          const pct       = total > 0 ? Math.round((processed / total) * 100) : 0;
          genCount.textContent       = `${processed} / ${total}`;
          genProgressBar.style.width = `${pct}%`;
          genDone.textContent        = String(event.done);
          genFailed.textContent      = String(event.failed);
          genRemaining.textContent   = String(total - processed);
          genCurrentFile.textContent = event.skipped ? `↩ skipped: ${event.file}` : `→ ${event.file}`;
          if (event.file) updateImageCard(event.file, event.success);
        }
        if (event.type === 'done') {
          genCount.textContent       = `${total} / ${total}`;
          genProgressBar.style.width = '100%';
          genRemaining.textContent   = '0';
          genCurrentFile.textContent = 'All done ✓';
          const msg = event.failed > 0
            ? `Done! ${event.done} images generated, ${event.failed} failed.`
            : `All ${event.done} images generated!`;
          setStatus(msg, event.failed > 0 ? 'info' : 'success');
          showToast(msg);
          showTab('images');
          es.close(); resolve();
        }
        if (event.type === 'error') {
          setStatus(`Generation error: ${event.message}`, 'error');
          es.close(); resolve();
        }
      } catch (_) {}
    };
    es.onerror = () => { es.close(); resolve(); };
  });
}

// ── Image Grid ────────────────────────────────────────────────

const cardMap = new Map();

function addImageCard(seg, filename) {
  const timestamp = seg.timestamp || `[${fmtSec(seg.start)}]`;
  const card = document.createElement('div');
  card.className    = 'image-card generating';
  card.dataset.file = filename;

  const imgWrap = document.createElement('div');
  imgWrap.className = 'image-card-img-wrap';
  const spinner = document.createElement('div');
  spinner.className = 'img-spinner';
  imgWrap.appendChild(spinner);

  const label = document.createElement('div');
  label.className   = 'image-card-label';
  label.textContent = timestamp;

  const text = document.createElement('div');
  text.className   = 'image-card-text';
  text.textContent = seg.text;

  card.appendChild(imgWrap); card.appendChild(label); card.appendChild(text);
  card.addEventListener('click', () => {
    const img = card.querySelector('img');
    if (img) window.open(img.src, '_blank');
  });

  imageGrid.appendChild(card);
  cardMap.set(filename, card);
}

function updateImageCard(filename, success) {
  const card = cardMap.get(filename);
  if (!card) return;
  card.classList.remove('generating');
  const imgWrap = card.querySelector('.image-card-img-wrap');
  if (!imgWrap) return;

  if (success) {
    const img = document.createElement('img');
    img.src           = `${API_BASE}/output/images/${filename}?t=${Date.now()}`;
    img.alt           = filename;
    img.loading       = 'lazy';
    img.style.cssText = 'width:100%;aspect-ratio:16/9;object-fit:cover;display:block;';
    imgWrap.innerHTML = '';
    imgWrap.appendChild(img);
  } else {
    imgWrap.innerHTML = `<div style="aspect-ratio:16/9;display:flex;align-items:center;justify-content:center;background:var(--surface-2);color:var(--text-muted);font-size:12px;">Failed</div>`;
  }
  imageCount++;
  imageBadge.textContent = String(imageCount);
}

// ── Copy / Download transcript ────────────────────────────────

function buildTranscriptText() {
  return transcriptData.segments
    .map((s) => `${s.timestamp || `[${fmtSec(s.start)}]`} ${s.text}`)
    .join('\n');
}

copyBtn.addEventListener('click', async () => {
  if (!transcriptData?.segments?.length) return;
  const text = buildTranscriptText();
  try {
    await navigator.clipboard.writeText(text);
    showToast('Transcript copied ✓');
  } catch {
    const ta = document.createElement('textarea');
    ta.value = text; ta.style.cssText = 'position:fixed;opacity:0;';
    document.body.appendChild(ta); ta.select(); document.execCommand('copy');
    document.body.removeChild(ta); showToast('Transcript copied ✓');
  }
});

downloadBtn.addEventListener('click', () => {
  if (!transcriptData?.segments?.length) return;
  const blob = new Blob([buildTranscriptText()], { type: 'text/plain;charset=utf-8' });
  const url  = URL.createObjectURL(blob);
  const a    = document.createElement('a');
  a.href = url; a.download = 'transcript.txt'; a.click();
  URL.revokeObjectURL(url);
  showToast('Transcript downloaded ✓');
});
