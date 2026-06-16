const express = require('express');
const router = express.Router();
const path = require('path');
const fs = require('fs');
const { spawn } = require('child_process');

// Whisper model to use. Change to 'small' or 'medium' for better accuracy.
// First run will download the model (~145MB for base). Cached after that.
const WHISPER_MODEL = process.env.WHISPER_MODEL || 'base';

// Path to the Python transcription script
const PYTHON_SCRIPT = path.join(__dirname, '..', 'transcribe_local.py');

/**
 * Runs the local Python/Whisper transcription script.
 * Returns parsed JSON result or throws on error.
 */
function runWhisperLocal(audioPath) {
  return new Promise((resolve, reject) => {
    const pythonCmd = process.platform === 'win32' ? 'python' : 'python3';
    const proc = spawn(pythonCmd, [PYTHON_SCRIPT, audioPath, WHISPER_MODEL]);

    let stdout = '';
    let stderr = '';

    proc.stdout.on('data', (chunk) => { stdout += chunk.toString(); });
    proc.stderr.on('data', (chunk) => { stderr += chunk.toString(); });

    proc.on('close', (code) => {
      // Log Python progress/info output (model loading, progress bars, etc.)
      if (stderr) {
        console.log('[Whisper]', stderr.trim().split('\n').pop()); // last line only
      }

      if (code !== 0 && !stdout.trim()) {
        return reject(new Error(`Whisper process failed (exit ${code}): ${stderr.slice(0, 300)}`));
      }

      // Python prints JSON as the last (or only) line on stdout
      const lines = stdout.trim().split('\n').filter(Boolean);
      const jsonLine = lines[lines.length - 1];

      try {
        const result = JSON.parse(jsonLine);
        if (result.error) {
          return reject(new Error(result.error));
        }
        resolve(result);
      } catch {
        reject(new Error(`Could not parse transcription output: ${jsonLine?.slice(0, 200)}`));
      }
    });

    proc.on('error', (err) => {
      if (err.code === 'ENOENT') {
        reject(new Error('Python not found. Make sure Python 3 is installed and on your PATH.'));
      } else {
        reject(err);
      }
    });
  });
}

/**
 * POST /transcribe
 * Body: { filename: "audio-xxx.mp3" }
 * Returns structured transcript JSON
 */
router.post('/', async (req, res, next) => {
  const { filename } = req.body;

  if (!filename) {
    return res.status(400).json({ error: 'filename is required' });
  }

  // Security: prevent path traversal
  const safeName = path.basename(filename);
  const filePath = path.join(__dirname, '..', 'uploads', safeName);

  if (!fs.existsSync(filePath)) {
    return res.status(404).json({ error: 'File not found. Upload it first.' });
  }

  try {
    console.log(`[Transcribe] Starting local Whisper (model: ${WHISPER_MODEL}) for: ${safeName}`);

    const result = await runWhisperLocal(filePath);

    console.log(
      `[Transcribe] Done. Duration: ${result.durationFormatted}, ` +
      `Words: ${result.words}, Segments: ${result.segmentCount}, Language: ${result.language}`
    );

    // Clean up temp file
    try { fs.unlinkSync(filePath); } catch (_) {}

    res.json(result);

  } catch (err) {
    // Clean up on error
    try { if (fs.existsSync(filePath)) fs.unlinkSync(filePath); } catch (_) {}
    next(err);
  }
});

module.exports = router;
