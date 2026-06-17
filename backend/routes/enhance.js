const express  = require('express');
const router   = express.Router();
const path     = require('path');
const fs       = require('fs');
const { spawn }  = require('child_process');
const { v4: uuidv4 } = require('uuid');

const PYTHON_SCRIPT = path.join(__dirname, '..', 'enhance_prompts.py');
const OUTPUT_ROOT   = path.join(__dirname, '..', '..', 'output');

// In-memory job store
const jobs = new Map();

// ── POST /enhance-prompts ────────────────────────────────────
// Body: { segments: [...], topic?: "string" }
// Returns: { jobId, total }

router.post('/', (req, res) => {
  const { segments, topic } = req.body;

  if (!Array.isArray(segments) || segments.length === 0) {
    return res.status(400).json({ error: 'segments array is required' });
  }

  const jobId = uuidv4();
  fs.mkdirSync(OUTPUT_ROOT, { recursive: true });

  // Write segments to temp file
  const segmentsFile = path.join(OUTPUT_ROOT, `segments-enhance-${jobId}.json`);
  try {
    fs.writeFileSync(segmentsFile, JSON.stringify(segments), 'utf8');
  } catch (err) {
    return res.status(500).json({ error: `Failed to write segments: ${err.message}` });
  }

  // Init job
  jobs.set(jobId, {
    status:      'running',
    done:        0,
    total:       segments.length,
    promptsFile: null,   // set when Python finishes
    topic:       null,
    events:      [],
    clients:     [],
  });

  const job       = jobs.get(jobId);
  const pythonCmd = process.platform === 'win32' ? 'python' : 'python3';
  const args      = [PYTHON_SCRIPT, segmentsFile, OUTPUT_ROOT];
  if (topic) args.push(topic);

  const proc = spawn(pythonCmd, args);

  proc.stdout.on('data', (chunk) => {
    const lines = chunk.toString().split('\n').filter(Boolean);
    for (const line of lines) {
      try {
        const event = JSON.parse(line);

        if (event.type === 'progress') {
          job.done = event.done;
        } else if (event.type === 'done') {
          job.status      = 'done';
          job.done        = event.total;
          job.promptsFile = event.filepath;
          job.topic       = event.topic;
          try { fs.unlinkSync(segmentsFile); } catch (_) {}
        } else if (event.type === 'error') {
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
      } catch (_) {}
    }
  });

  proc.stderr.on('data', (chunk) => {
    const text = chunk.toString().trim();
    if (text) console.log(`[Enhance][${jobId.slice(0, 8)}]`, text.split('\n').pop());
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

  res.json({ jobId, total: segments.length });
});

// ── GET /enhance-prompts/progress/:jobId  (SSE) ──────────────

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

// ── GET /enhance-prompts/result/:jobId ───────────────────────
// Returns the prompts file content + path when job is done

router.get('/result/:jobId', (req, res) => {
  const job = jobs.get(req.params.jobId);
  if (!job)              return res.status(404).json({ error: 'Job not found' });
  if (job.status !== 'done') return res.status(202).json({ status: job.status });

  try {
    const content = fs.readFileSync(job.promptsFile, 'utf8');
    res.json({
      status:      'done',
      file:        path.basename(job.promptsFile),
      filepath:    job.promptsFile,
      topic:       job.topic,
      total:       job.total,
      content,
    });
  } catch (err) {
    res.status(500).json({ error: err.message });
  }
});

module.exports = router;
