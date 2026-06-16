const express = require('express');
const router = express.Router();
const path = require('path');
const fs = require('fs');
const { spawn } = require('child_process');
const { v4: uuidv4 } = require('uuid');

const PYTHON_SCRIPT = path.join(__dirname, '..', 'generate_images.py');

// Output root — project root /output
const OUTPUT_ROOT = path.join(__dirname, '..', '..', 'output');

// In-memory job store  { jobId: { status, progress, total, done, failed, failedList } }
const jobs = new Map();

// ── Helper: ensure output dirs ─────────────────────────────────

function ensureOutputDirs() {
  const imagesDir = path.join(OUTPUT_ROOT, 'images');
  fs.mkdirSync(imagesDir, { recursive: true });
  return { outputDir: OUTPUT_ROOT, imagesDir };
}

// ── Helper: save transcript.txt ────────────────────────────────

function saveTranscript(segments) {
  const { outputDir } = ensureOutputDirs();
  const lines = segments.map((s) => `${s.timestamp} ${s.text}`).join('\n');
  const filePath = path.join(outputDir, 'transcript.txt');
  fs.writeFileSync(filePath, lines, 'utf8');
  return filePath;
}

// ── POST /generate-images ─────────────────────────────────────
// Body: { segments: [...] }
// Returns: { jobId }

router.post('/', (req, res) => {
  const { segments } = req.body;

  if (!Array.isArray(segments) || segments.length === 0) {
    return res.status(400).json({ error: 'segments array is required' });
  }

  const jobId = uuidv4();
  const { outputDir } = ensureOutputDirs();

  // Save transcript
  try {
    saveTranscript(segments);
  } catch (err) {
    return res.status(500).json({ error: `Failed to save transcript: ${err.message}` });
  }

  // Write segments to a temp JSON file for the Python script
  const segmentsFile = path.join(outputDir, `segments-${jobId}.json`);
  try {
    fs.writeFileSync(segmentsFile, JSON.stringify(segments), 'utf8');
  } catch (err) {
    return res.status(500).json({ error: `Failed to write segments: ${err.message}` });
  }

  // Init job state
  jobs.set(jobId, {
    status: 'running',
    done: 0,
    total: segments.length,
    failed: 0,
    failedList: [],
    events: [],     // buffered SSE events for late subscribers
    clients: [],    // active SSE response objects
  });

  // Start Python process
  const pythonCmd = process.platform === 'win32' ? 'python' : 'python3';
  const proc = spawn(pythonCmd, [PYTHON_SCRIPT, segmentsFile, outputDir]);
  const job = jobs.get(jobId);

  proc.stdout.on('data', (chunk) => {
    const lines = chunk.toString().split('\n').filter(Boolean);
    for (const line of lines) {
      try {
        const event = JSON.parse(line);

        if (event.type === 'progress') {
          job.done   = event.done;
          job.failed = event.failed;
        } else if (event.type === 'done') {
          job.done       = event.done;
          job.failed     = event.failed;
          job.failedList = event.failedList || [];
          job.status     = 'done';
          // Clean up temp segments file
          try { fs.unlinkSync(segmentsFile); } catch (_) {}
        } else if (event.type === 'error') {
          job.status = 'error';
          job.error  = event.message;
        }

        // Push to all connected SSE clients
        const data = `data: ${JSON.stringify(event)}\n\n`;
        job.events.push(data);
        for (const client of job.clients) {
          try { client.write(data); } catch (_) {}
        }

        // Close SSE streams when finished
        if (event.type === 'done' || event.type === 'error') {
          for (const client of job.clients) {
            try { client.end(); } catch (_) {}
          }
          job.clients = [];
        }
      } catch (_) {
        // Non-JSON line (Python warnings etc.) — ignore
      }
    }
  });

  proc.stderr.on('data', (chunk) => {
    // Log Python stderr (model loading etc.) but don't treat as fatal
    const text = chunk.toString().trim();
    if (text) console.log(`[Generate][${jobId.slice(0, 8)}]`, text.split('\n').pop());
  });

  proc.on('error', (err) => {
    job.status = 'error';
    job.error  = err.message;
    const data = `data: ${JSON.stringify({ type: 'error', message: err.message })}\n\n`;
    for (const client of job.clients) {
      try { client.write(data); client.end(); } catch (_) {}
    }
    job.clients = [];
  });

  res.json({ jobId, total: segments.length, outputDir: OUTPUT_ROOT });
});

// ── GET /generate-images/progress/:jobId  (SSE) ───────────────

router.get('/progress/:jobId', (req, res) => {
  const { jobId } = req.params;
  const job = jobs.get(jobId);

  if (!job) {
    return res.status(404).json({ error: 'Job not found' });
  }

  // SSE headers
  res.setHeader('Content-Type', 'text/event-stream');
  res.setHeader('Cache-Control', 'no-cache');
  res.setHeader('Connection', 'keep-alive');
  res.flushHeaders();

  // Send all buffered events so far (catch-up for late connect)
  for (const buffered of job.events) {
    res.write(buffered);
  }

  // If job already done/error, close immediately
  if (job.status === 'done' || job.status === 'error') {
    res.end();
    return;
  }

  // Register as live client
  job.clients.push(res);

  // Clean up on disconnect
  req.on('close', () => {
    job.clients = job.clients.filter((c) => c !== res);
  });
});

// ── GET /generate-images/status/:jobId ───────────────────────

router.get('/status/:jobId', (req, res) => {
  const job = jobs.get(req.params.jobId);
  if (!job) return res.status(404).json({ error: 'Job not found' });
  res.json({
    status:     job.status,
    done:       job.done,
    total:      job.total,
    failed:     job.failed,
    failedList: job.failedList,
    remaining:  job.total - job.done - job.failed,
  });
});

// ── GET /generate-images/output — list generated images ───────

router.get('/output', (req, res) => {
  const imagesDir = path.join(OUTPUT_ROOT, 'images');
  try {
    const files = fs.existsSync(imagesDir)
      ? fs.readdirSync(imagesDir).filter((f) => f.endsWith('.png'))
      : [];
    res.json({ files, count: files.length, dir: imagesDir });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

module.exports = router;
