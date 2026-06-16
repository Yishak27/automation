/* ============================================================
   FroziScribe — Frontend Application Logic
   ============================================================ */

const API_BASE = 'http://localhost:3001';

// ── DOM refs ──────────────────────────────────────────────────
const dropzone       = document.getElementById('dropzone');
const fileInput      = document.getElementById('fileInput');
const fileInfo       = document.getElementById('fileInfo');
const fileName       = document.getElementById('fileName');
const fileMeta       = document.getElementById('fileMeta');
const removeFileBtn  = document.getElementById('removeFile');
const progressWrap   = document.getElementById('progressWrap');
const progressBar    = document.getElementById('progressBar');
const progressLabel  = document.getElementById('progressLabel');
const transcribeBtn  = document.getElementById('transcribeBtn');
const transcribeBtnText = document.getElementById('transcribeBtnText');
const btnSpinner     = document.getElementById('btnSpinner');
const statusMsg      = document.getElementById('statusMsg');

const transcriptActions = document.getElementById('transcriptActions');
const metaBar        = document.getElementById('metaBar');
const metaDuration   = document.getElementById('metaDuration');
const metaWords      = document.getElementById('metaWords');
const metaSegments   = document.getElementById('metaSegments');
const metaCredits    = document.getElementById('metaCredits');
const emptyState     = document.getElementById('emptyState');
const loadingState   = document.getElementById('loadingState');
const loadingMsg     = document.getElementById('loadingMsg');
const transcriptOutput = document.getElementById('transcriptOutput');
const copyBtn        = document.getElementById('copyBtn');
const downloadBtn    = document.getElementById('downloadBtn');
const toast          = document.getElementById('toast');

// ── App State ─────────────────────────────────────────────────
let selectedFile = null;
let uploadedFilename = null;   // server filename after upload
let transcriptData = null;     // last transcription result
let toastTimer = null;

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

// ── File Selection ─────────────────────────────────────────────

function handleFileSelect(file) {
  if (!file) return;

  // Validate type
  const allowed = ['audio/mpeg', 'audio/mp3', 'audio/wav', 'audio/x-wav', 'audio/mp4',
                   'audio/x-m4a', 'audio/m4a', 'audio/ogg', 'audio/flac', 'audio/webm'];
  const ext = file.name.split('.').pop().toLowerCase();
  const allowedExt = ['mp3', 'wav', 'm4a', 'ogg', 'flac', 'webm'];

  if (!allowedExt.includes(ext)) {
    setStatus(`Unsupported format: .${ext}. Please use MP3, WAV, M4A, OGG, or FLAC.`, 'error');
    return;
  }

  selectedFile = file;
  uploadedFilename = null;
  transcriptData = null;
  clearStatus();

  // Show file info
  fileName.textContent = file.name;
  fileMeta.textContent = formatFileSize(file.size);
  fileInfo.hidden = false;
  progressWrap.hidden = true;
  progressBar.style.width = '0%';
  transcribeBtn.disabled = false;

  // Try to get duration via Audio element
  const url = URL.createObjectURL(file);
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
dropzone.addEventListener('dragover', (e) => {
  e.preventDefault();
  dropzone.classList.add('drag-over');
});

dropzone.addEventListener('dragleave', () => {
  dropzone.classList.remove('drag-over');
});

dropzone.addEventListener('drop', (e) => {
  e.preventDefault();
  dropzone.classList.remove('drag-over');
  const file = e.dataTransfer.files[0];
  if (file) handleFileSelect(file);
});

// Click to browse
dropzone.addEventListener('click', () => fileInput.click());
dropzone.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' || e.key === ' ') fileInput.click();
});

fileInput.addEventListener('change', () => {
  if (fileInput.files[0]) handleFileSelect(fileInput.files[0]);
  fileInput.value = ''; // reset so same file can re-trigger
});

// Remove file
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
        try {
          resolve(JSON.parse(xhr.responseText));
        } catch {
          reject(new Error('Invalid response from server'));
        }
      } else {
        let msg = `Upload failed (${xhr.status})`;
        try {
          const body = JSON.parse(xhr.responseText);
          if (body.error) msg = body.error;
        } catch {}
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
  const res = await fetch(`${API_BASE}/transcribe`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ filename }),
  });

  const data = await res.json();

  if (!res.ok) {
    throw new Error(data.error || `Transcription failed (${res.status})`);
  }

  return data;
}

// ── Render Transcript ─────────────────────────────────────────

function renderTranscript(data) {
  transcriptData = data;

  // Metadata
  metaDuration.textContent = data.durationFormatted || formatDuration(data.duration) || '—';
  metaWords.textContent = (data.words || 0).toLocaleString();
  metaSegments.textContent = (data.segmentCount || data.segments.length).toLocaleString();
  metaCredits.textContent = `${data.creditsUsed || data.duration || 0}s`;

  // Build segments
  transcriptOutput.innerHTML = '';
  (data.segments || []).forEach((seg) => {
    const div = document.createElement('div');
    div.className = 'segment';

    const ts = document.createElement('span');
    ts.className = 'segment-ts';
    ts.textContent = seg.timestamp || `[${formatTimestampFromSeconds(seg.start)}]`;

    const txt = document.createElement('span');
    txt.className = 'segment-text';
    txt.textContent = seg.text;

    div.appendChild(ts);
    div.appendChild(txt);
    transcriptOutput.appendChild(div);
  });

  // Show panels
  loadingState.hidden = true;
  emptyState.hidden = true;
  metaBar.hidden = false;
  transcriptActions.hidden = false;
  transcriptOutput.hidden = false;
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
    // Step 1: Upload
    setLoading(true, 'Uploading your audio…');
    loadingState.hidden = false;
    emptyState.hidden = true;
    transcriptOutput.hidden = true;

    const uploadResult = await uploadFile(selectedFile);
    uploadedFilename = uploadResult.file.filename;

    progressBar.style.width = '100%';
    progressLabel.textContent = 'Upload complete ✓';

    // Step 2: Transcribe
    setLoading(true, 'Transcribing locally… this may take a moment');

    const result = await transcribe(uploadedFilename);

    // Step 3: Render
    renderTranscript(result);
    setStatus('Transcription complete!', 'success');

  } catch (err) {
    loadingState.hidden = true;
    emptyState.hidden = false;
    setStatus(err.message || 'Something went wrong. Please try again.', 'error');
    showToast(`Error: ${err.message}`);
    console.error('[FroziScribe]', err);
  } finally {
    transcribeBtnText.textContent = 'Transcribe';
    btnSpinner.hidden = true;
    transcribeBtn.disabled = false;
    progressWrap.hidden = true;
  }
});

// ── Copy All ──────────────────────────────────────────────────

copyBtn.addEventListener('click', async () => {
  if (!transcriptData?.segments?.length) return;

  const lines = transcriptData.segments.map(
    (s) => `${s.timestamp || `[${formatTimestampFromSeconds(s.start)}]`} ${s.text}`
  );
  const fullText = lines.join('\n');

  try {
    await navigator.clipboard.writeText(fullText);
    showToast('Transcript copied to clipboard ✓');
  } catch {
    // Fallback
    const ta = document.createElement('textarea');
    ta.value = fullText;
    ta.style.position = 'fixed';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.select();
    document.execCommand('copy');
    document.body.removeChild(ta);
    showToast('Transcript copied ✓');
  }
});

// ── Download .txt ─────────────────────────────────────────────

downloadBtn.addEventListener('click', () => {
  if (!transcriptData?.segments?.length) return;

  const meta = [
    `FroziScribe Transcript`,
    `──────────────────────`,
    `Duration : ${transcriptData.durationFormatted || formatDuration(transcriptData.duration)}`,
    `Words    : ${(transcriptData.words || 0).toLocaleString()}`,
    `Segments : ${transcriptData.segmentCount || transcriptData.segments.length}`,
    `Credits  : ${transcriptData.creditsUsed || transcriptData.duration}s`,
    `──────────────────────`,
    '',
  ].join('\n');

  const lines = transcriptData.segments.map(
    (s) => `${s.timestamp || `[${formatTimestampFromSeconds(s.start)}]`} ${s.text}`
  );

  const content = meta + lines.join('\n');
  const blob = new Blob([content], { type: 'text/plain;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = 'transcript.txt';
  a.click();
  URL.revokeObjectURL(url);
  showToast('Transcript downloaded ✓');
});
