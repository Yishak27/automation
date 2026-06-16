/* ============================================================
   FroziScribe — Frontend Application Logic
   Phase 1: Upload + Transcribe
   Phase 2: Save transcript + Generate scene images
   ============================================================ */

const API_BASE = 'http://localhost:3001';

// ── DOM refs ──────────────────────────────────────────────────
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

// Phase 2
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

// Right panel
const tabBar            = document.getElementById('tabBar');
const tabTranscript     = document.getElementById('tabTranscript');
const tabImages         = document.getElementById('tabImages');
const imageBadge        = document.getElementById('imageBadge');
const viewTranscript    = document.getElementById('viewTranscript');
const viewImages        = document.getElementById('viewImages');
const imageGrid         = document.getElementById('imageGrid');

const transcriptActions = document.getElementById('transcriptActions');
const metaBar           = document.getElementById('metaBar');
const metaDuration      = document.getElementById('metaDuration');
const metaWords         = document.getElementById('metaWords');
const metaSegments      = document.getElementById('metaSegments');
const metaCredits       = document.getElementById('metaCredits');
const emptyState        = document.getElementById('emptyState');
const loadingState      = document.getElementById('loadingState');
const loadingMsg        = document.getElementById('loadingMsg');
const transcriptOutput  = document.getElementById('transcriptOutput');
const copyBtn           = document.getElementById('copyBtn');
const downloadBtn       = document.getElementById('downloadBtn');
const toast             = document.getElementById('toast');

// ── App State ─────────────────────────────────────────────────
let selectedFile     = null;
let uploadedFilename = null;
let transcriptData   = null;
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
  statusMsg.className = `status-msg ${type}`;
  statusMsg.hidden = false;
}

function clearStatus() {
  statusMsg.hidden = true;
  statusMsg.textContent = '';
}

function setLoading(isLoading, msg = 'Transcribing your audio…') {
  transcribeBtnText.textContent = isLoading ? 'Processing…' : 'Transcribe';
  btnSpinner.hidden = !isLoading;
  transcribeBtn.disabled = isLoading;
  loadingMsg.textContent = msg;
  if (isLoading) {
    emptyState.hidden = true;
    transcriptOutput.hidden = true;
    transcriptActions.hidden = true;
    metaBar.hidden = true;
    loadingState.hidden = false;
  }
}

// ── Tabs ──────────────────────────────────────────────────────

function showTab(tab) {
  if (tab === 'transcript') {
    tabTranscript.classList.add('active');
    tabImages.classList.remove('active');
    viewTranscript.hidden = false;
    viewImages.hidden = true;
  } else {
    tabImages.classList.add('active');
    tabTranscript.classList.remove('active');
    viewImages.hidden = false;
    viewTranscript.hidden = true;
  }
}

tabTranscript.addEventListener('click', () => showTab('transcript'));
tabImages.addEventListener('click',     () => showTab('images'));

// ── File Selection ─────────────────────────────────────────────

function handleFileSelect(file) {
  if (!file) return;

  const ext = file.name.split('.').pop().toLowerCase();
  const allowedExt = ['mp3', 'wav', 'm4a', 'ogg', 'flac', 'webm'];

  if (!allowedExt.includes(ext)) {
    setStatus(`Unsupported format: .${ext}. Please use MP3, WAV, M4A, OGG, or FLAC.`, 'error');
    return;
  }

  selectedFile     = file;
  uploadedFilename = null;
  transcriptData   = null;
  clearStatus();

  fileName.textContent = file.name;
  fileMeta.textContent = formatFileSize(file.size);
  fileInfo.hidden      = false;
  progressWrap.hidden  = true;
  progressBar.style.width = '0%';
  transcribeBtn.disabled  = false;

  // Try to read duration client-side
  const url   = URL.createObjectURL(file);
  const audio = new Audio();
  audio.preload = 'metadata';
  audio.onloadedmetadata = () => {
    const dur = audio.duration;
    if (dur && isFinite(dur)) {
      fileMeta.textContent = `${formatFileSize(file.size)} · ${formatDuration(dur)}`;
    }
    URL.revokeObjectURL(url);
  };
  audio.onerror = () => URL.revokeObjectURL(url);
  audio.src = url;
}

// Drag & Drop
dropzone.addEventListener('dragover',  (e) => { e.preventDefault(); dropzone.classList.add('drag-over'); });
dropzone.addEventListener('dragleave', ()  => dropzone.classList.remove('drag-over'));
dropzone.addEventListener('drop', (e) => {
  e.preventDefault();
  dropzone.classList.remove('drag-over');
  const file = e.dataTransfer.files[0];
  if (file) handleFileSelect(file);
});

dropzone.addEventListener('click',   () => fileInput.click());
dropzone.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') fileInput.click(); });

fileInput.addEventListener('change', () => {
  if (fileInput.files[0]) handleFileSelect(fileInput.files[0]);
  fileInput.value = '';
});

removeFileBtn.addEventListener('click', () => {
  selectedFile = null;
  uploadedFilename = null;
  fileInfo.hidden = true;
  transcribeBtn.disabled = true;
  clearStatus();
});

// ── Upload ─────────────────────────────────────────────────────

async function uploadFile(file) {
  return new Promise((resolve, reject) => {
    const formData = new FormData();
    formData.append('audio', file);

    const xhr = new XMLHttpRequest();
    xhr.open('POST', `${API_BASE}/upload-audio`);

    xhr.upload.addEventListener('progress', (e) => {
      if (e.lengthComputable) {
        const pct = Math.round((e.loaded / e.total) * 100);
        progressBar.style.width = `${pct}%`;
        progressLabel.textContent = `Uploading… ${pct}%`;
      }
    });

    xhr.addEventListener('load', () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        try { resolve(JSON.parse(xhr.responseText)); }
        catch { reject(new Error('Invalid response from server')); }
      } else {
        let msg = `Upload failed (${xhr.status})`;
        try { const b = JSON.parse(xhr.responseText); if (b.error) msg = b.error; } catch {}
        reject(new Error(msg));
      }
    });

    xhr.addEventListener('error', () => reject(new Error('Network error during upload')));
    xhr.addEventListener('abort', () => reject(new Error('Upload was cancelled')));

    progressWrap.hidden = false;
    progressBar.style.width = '0%';
    progressLabel.textContent = 'Uploading…';
    xhr.send(formData);
  });
}

// ── Transcribe ─────────────────────────────────────────────────

async function transcribe(filename) {
  const res  = await fetch(`${API_BASE}/transcribe`, {
    method:  'POST',
    headers: { 'Content-Type': 'application/json' },
    body:    JSON.stringify({ filename }),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `Transcription failed (${res.status})`);
  return data;
}

// ── Render Transcript ─────────────────────────────────────────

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
    ts.textContent = seg.timestamp || `[${formatTimestampFromSeconds(seg.start)}]`;

    const txt = document.createElement('span');
    txt.className   = 'segment-text';
    txt.textContent = seg.text;

    div.appendChild(ts);
    div.appendChild(txt);
    transcriptOutput.appendChild(div);
  });

  loadingState.hidden      = true;
  emptyState.hidden        = true;
  metaBar.hidden           = false;
  transcriptActions.hidden = false;
  transcriptOutput.hidden  = false;
}

function formatTimestampFromSeconds(seconds) {
  const m = Math.floor(seconds / 60);
  const s = Math.floor(seconds % 60);
  return `${m}:${s.toString().padStart(2, '0')}`;
}

// ── Main: Transcribe button ────────────────────────────────────

transcribeBtn.addEventListener('click', async () => {
  if (!selectedFile) return;
  clearStatus();

  try {
    setLoading(true, 'Uploading your audio…');
    loadingState.hidden     = false;
    emptyState.hidden       = true;
    transcriptOutput.hidden = true;
    generateBtn.hidden      = true;
    genProgressPanel.hidden = true;
    tabBar.hidden           = true;

    const uploadResult = await uploadFile(selectedFile);
    uploadedFilename = uploadResult.file.filename;
    progressBar.style.width  = '100%';
    progressLabel.textContent = 'Upload complete ✓';

    setLoading(true, 'Transcribing locally… this may take a moment');
    const result = await transcribe(uploadedFilename);

    renderTranscript(result);
    setStatus('Transcription complete! You can now generate scene images.', 'success');

    // Show generate button
    generateBtn.hidden = false;

  } catch (err) {
    loadingState.hidden = true;
    emptyState.hidden   = false;
    setStatus(err.message || 'Something went wrong. Please try again.', 'error');
    showToast(`Error: ${err.message}`);
    console.error('[FroziScribe]', err);
  } finally {
    transcribeBtnText.textContent = 'Transcribe';
    btnSpinner.hidden  = true;
    transcribeBtn.disabled = false;
    progressWrap.hidden = true;
  }
});

// ── Phase 2: Generate Images ───────────────────────────────────

generateBtn.addEventListener('click', async () => {
  if (!transcriptData?.segments?.length) return;

  generateBtnText.textContent = 'Generating…';
  generateSpinner.hidden      = false;
  generateBtn.disabled        = true;
  clearStatus();

  // Show progress panel
  const total = transcriptData.segments.length;
  genCount.textContent     = `0 / ${total}`;
  genDone.textContent      = '0';
  genFailed.textContent    = '0';
  genRemaining.textContent = String(total);
  genProgressBar.style.width = '0%';
  genCurrentFile.textContent = '';
  genProgressPanel.hidden  = false;

  // Reset image grid
  imageCount = 0;
  imageGrid.innerHTML = '';
  imageBadge.textContent = '0';

  // Pre-populate image grid with placeholder cards (one per segment)
  transcriptData.segments.forEach((seg) => {
    const filename = tsToFilename(seg.timestamp || `[${formatTimestampFromSeconds(seg.start)}]`);
    addImageCard(seg, filename, null); // null src = spinner
  });

  // Show tabs now
  tabBar.hidden = false;

  try {
    // Start the job
    const startRes = await fetch(`${API_BASE}/generate-images`, {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body:    JSON.stringify({ segments: transcriptData.segments }),
    });
    const startData = await startRes.json();
    if (!startRes.ok) throw new Error(startData.error || 'Failed to start image generation');

    const { jobId } = startData;

    // Connect to SSE progress stream
    await listenToProgress(jobId, total);

  } catch (err) {
    setStatus(`Image generation error: ${err.message}`, 'error');
    showToast(`Error: ${err.message}`);
    console.error('[Generate]', err);
  } finally {
    generateBtnText.textContent = '🖼 Generate Images';
    generateSpinner.hidden      = true;
    generateBtn.disabled        = false;
  }
});

function tsToFilename(timestamp) {
  // [0:00] → 0-00.png
  return timestamp.replace('[', '').replace(']', '').replace(':', '-') + '.png';
}

// ── SSE progress listener ─────────────────────────────────────

function listenToProgress(jobId, total) {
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

          // Update image card with real image
          if (event.file) {
            updateImageCard(event.file, event.success);
          }
        }

        if (event.type === 'done') {
          genCount.textContent       = `${total} / ${total}`;
          genProgressBar.style.width = '100%';
          genRemaining.textContent   = '0';
          genCurrentFile.textContent = 'All done ✓';

          const msg = event.failed > 0
            ? `Done! ${event.done} images generated, ${event.failed} failed.`
            : `All ${event.done} images generated successfully!`;

          setStatus(msg, event.failed > 0 ? 'info' : 'success');
          showToast(msg);

          // Switch to images tab
          showTab('images');
          es.close();
          resolve();
        }

        if (event.type === 'error') {
          setStatus(`Generation error: ${event.message}`, 'error');
          es.close();
          resolve();
        }

      } catch (_) { /* ignore parse errors */ }
    };

    es.onerror = () => {
      es.close();
      resolve();
    };
  });
}

// ── Image Grid helpers ────────────────────────────────────────

// Map of filename → card element for quick updates
const cardMap = new Map();

function addImageCard(seg, filename, imgSrc) {
  const timestamp = seg.timestamp || `[${formatTimestampFromSeconds(seg.start)}]`;

  const card = document.createElement('div');
  card.className   = 'image-card generating';
  card.dataset.file = filename;

  // Image area
  const imgWrap = document.createElement('div');
  imgWrap.className = 'image-card-img-wrap';

  if (imgSrc) {
    const img     = document.createElement('img');
    img.src        = imgSrc;
    img.alt        = timestamp;
    img.loading    = 'lazy';
    imgWrap.appendChild(img);
    card.classList.remove('generating');
  } else {
    const spinner = document.createElement('div');
    spinner.className = 'img-spinner';
    imgWrap.appendChild(spinner);
  }

  const label = document.createElement('div');
  label.className   = 'image-card-label';
  label.textContent = timestamp;

  const text = document.createElement('div');
  text.className   = 'image-card-text';
  text.textContent = seg.text;

  card.appendChild(imgWrap);
  card.appendChild(label);
  card.appendChild(text);

  // Click to open full image in new tab
  card.addEventListener('click', () => {
    const imgEl = card.querySelector('img');
    if (imgEl) window.open(imgEl.src, '_blank');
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
    const imgUrl = `${API_BASE}/output/images/${filename}?t=${Date.now()}`;
    const img    = document.createElement('img');
    img.src      = imgUrl;
    img.alt      = filename;
    img.loading  = 'lazy';
    img.style.width  = '100%';
    img.style.aspectRatio = '16/9';
    img.style.objectFit   = 'cover';
    imgWrap.innerHTML = '';
    imgWrap.appendChild(img);
  } else {
    imgWrap.innerHTML = `<div style="aspect-ratio:16/9;display:flex;align-items:center;justify-content:center;background:var(--surface-2);color:var(--text-muted);font-size:12px;">Failed</div>`;
  }

  imageCount++;
  imageBadge.textContent = String(imageCount);
}

// ── Shared: build plain transcript text ───────────────────────

function buildTranscriptText() {
  return transcriptData.segments
    .map((s) => `${s.timestamp || `[${formatTimestampFromSeconds(s.start)}]`} ${s.text}`)
    .join('\n');
}

// ── Copy All ──────────────────────────────────────────────────

copyBtn.addEventListener('click', async () => {
  if (!transcriptData?.segments?.length) return;
  const text = buildTranscriptText();
  try {
    await navigator.clipboard.writeText(text);
    showToast('Transcript copied to clipboard ✓');
  } catch {
    const ta = document.createElement('textarea');
    ta.value = text; ta.style.position = 'fixed'; ta.style.opacity = '0';
    document.body.appendChild(ta); ta.select(); document.execCommand('copy');
    document.body.removeChild(ta);
    showToast('Transcript copied ✓');
  }
});

// ── Download .txt ─────────────────────────────────────────────

downloadBtn.addEventListener('click', () => {
  if (!transcriptData?.segments?.length) return;
  const content = buildTranscriptText();
  const blob    = new Blob([content], { type: 'text/plain;charset=utf-8' });
  const url     = URL.createObjectURL(blob);
  const a       = document.createElement('a');
  a.href        = url;
  a.download    = 'transcript.txt';
  a.click();
  URL.revokeObjectURL(url);
  showToast('Transcript downloaded ✓');
});
