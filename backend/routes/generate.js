const express = require('express');
const router  = express.Router();
const path    = require('path');
const fs      = require('fs');
const { spawn }      = require('child_process');
const { v4: uuidv4 } = require('uuid');

const PYTHON_SCRIPT = path.join(__dirname, '..', 'generate_images.py');
const OUTPUT_ROOT   = path.join(__dirname, '..', '..', 'output');

// In-memory job store
const jobs = new Map();

function ensureOutputDirs() {
  const imagesDir = path.join(OUTPUT_ROOT, 'images');
  fs.mkdirSync(imagesDir, { recursive: true });
  return { outputDir: OUTPUT_ROOT, imagesDir };
}

function saveTranscript(segments) {
  ensureOutputDirs();
  const lines    = segments.map((s) => `${s.timestamp} ${s.text}`).join('\n');
  const filePath = path.join(OUTPUT_ROOT, 'transcript.txt');
  fs.writeFileSync(filePath, lines, 'utf8');
  return filePath;
}

// ── POST /generate-images ─────────────────────────────────────
// Body: { promptsFile: "/absolute/path/to/image_prompts_topic.txt", segments?: [...] }

router.post('/', (req, res) => {
  const { promptsFile, segments } = req.body;

  if (!promptsFile) {
    return res.status(400).json({
      error: 'promptsFile path is required. Run Phase 3 (enhance-prompts) first.',
    });
  }

  if (!fs.existsSync(promptsFile)) {
    return res.status(404).json({ error: `Prompts file not found: ${promptsFile}` });
  }

  ensureOutputDirs();

  if (Array.isArray(segments) && segments.length > 0) {
    try { saveTranscript(segments); } catch (_) {}
  }

  // Count entries in prompts file for progress tracking
  let totalEntries = 0;
  try {
    const content = fs.readFileSync(promptsFile, 'utf8');
    totalEntries  = (content.match(/^\[\d+:\d{2}\]/gm) || []).length;
  } catch (_) {}

  const jobId = uuidv4();
  jobs.set(jobId, {
    status:     'running',
    done:       0,
    total:      totalEntries,
    failed:     0,
    failedList: [],
    events:     [],
    clients:    [],
  });

  const job       = jobs.get(jobId);
  const pythonCmd = process.platform === 'win32' ? 'python' : 'python3';

  // Pass API key explicitly — never rely on the child process to load .env itself
  const geminiKey = (process.env.GEMINI_API_KEY || '').trim();
  const args      = [PYTHON_SCRIPT, promptsFile, OUTPUT_ROOT];
  if (geminiKey) args.push(geminiKey);

  console.log(`[Generate][${jobId.slice(0, 8)}] ▶ Starting — key present: ${!!geminiKey}, file: ${path.basename(promptsFile)}, entries: ${totalEntries}`);

  const proc = spawn(pythonCmd, args);

  // ── stdout: JSON event stream from Python ─────────────────
  proc.stdout.on('data', (chunk) => {
    const lines = chunk.toString().split('\n').filter(Boolean);
    for (const line of lines) {
      try {
        const event = JSON.parse(line);

        // Mirror every Python log message directly to the Node terminal
        if (event.type === 'log') {
          console.log(`[Generate][${jobId.slice(0, 8)}] 🐍 ${event.message}`);

        } else if (event.type === 'progress') {
          const icon = event.skipped ? '⏭ SKIP' : event.success ? '✅ OK  ' : '❌ FAIL';
          console.log(`[Generate][${jobId.slice(0, 8)}] ${icon} [${event.done}/${event.total}] ${event.file}`);
          job.done   = event.done;
          job.failed = event.failed;

        } else if (event.type === 'done') {
          console.log(`[Generate][${jobId.slice(0, 8)}] ✔ Finished — ${event.done} succeeded, ${event.failed} failed`);
          if (event.failedList && event.failedList.length > 0) {
            console.error(`[Generate][${jobId.slice(0, 8)}] ✖ Failed: ${event.failedList.join(', ')}`);
          }
          job.done       = event.done;
          job.failed     = event.failed;
          job.failedList = event.failedList || [];
          job.status     = 'done';

        } else if (event.type === 'error') {
          console.error(`[Generate][${jobId.slice(0, 8)}] 🔴 ERROR: ${event.message}`);
          job.status = 'error';
          job.error  = event.message;
        }

        const data = `data: ${JSON.stringify(event)}\n\n`;
        job.events.push(data);
        for (const client of job.clients) {
          try { client.write(data); } catch (_) {}
        }

        if (event.type === 'done' || event.type === 'error') {
          for (const client of job.clients) {
            try { client.end(); } catch (_) {}
          }
          job.clients = [];
        }
      } catch (_) {
        // Non-JSON line from Python — print it raw
        if (line.trim()) {
          console.log(`[Generate][${jobId.slice(0, 8)}] 🐍 ${line.trim()}`);
        }
      }
    }
  });

  // ── stderr: Python tracebacks / warnings ─────────────────
  proc.stderr.on('data', (chunk) => {
    chunk.toString().split('\n').forEach(line => {
      if (line.trim()) {
        console.error(`[Generate][${jobId.slice(0, 8)}] 🔴 STDERR: ${line.trim()}`);
      }
    });
  });

  proc.on('close', (code) => {
    console.log(`[Generate][${jobId.slice(0, 8)}] Process exited with code ${code}`);
    if (job.status === 'running') {
      job.status = code === 0 ? 'done' : 'error';
      job.error  = code !== 0 ? `Python exited with code ${code}` : undefined;
    }
  });

  proc.on('error', (err) => {
    console.error(`[Generate][${jobId.slice(0, 8)}] 🔴 Spawn error: ${err.message}`);
    job.status = 'error';
    job.error  = err.message;
    const data = `data: ${JSON.stringify({ type: 'error', message: err.message })}\n\n`;
    for (const client of job.clients) {
      try { client.write(data); client.end(); } catch (_) {}
    }
    job.clients = [];
  });

  res.json({ jobId, total: totalEntries, outputDir: OUTPUT_ROOT });
});

// ── GET /generate-images/progress/:jobId  (SSE) ──────────────

router.get('/progress/:jobId', (req, res) => {
  const job = jobs.get(req.params.jobId);
  if (!job) return res.status(404).json({ error: 'Job not found' });

  res.setHeader('Content-Type',  'text/event-stream');
  res.setHeader('Cache-Control', 'no-cache');
  res.setHeader('Connection',    'keep-alive');
  res.flushHeaders();

  for (const buffered of job.events) res.write(buffered);

  if (job.status === 'done' || job.status === 'error') {
    res.end();
    return;
  }

  job.clients.push(res);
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

// ── GET /generate-images/output ───────────────────────────────

router.get('/output', (_req, res) => {
  const imagesDir = path.join(OUTPUT_ROOT, 'images');
  try {
    const files = fs.existsSync(imagesDir)
      ? fs.readdirSync(imagesDir).filter((f) => f.endsWith('.png'))
      : [];
    res.json({ files, count: files.length });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

module.exports = router;
