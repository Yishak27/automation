const express = require('express');
const router = express.Router();
const path = require('path');
const fs = require('fs');
const OpenAI = require('openai');

// Lazily create the OpenAI client so the server still starts without a key.
// An error is returned at request time if the key is missing.
function getOpenAI() {
  if (!process.env.OPENAI_API_KEY) {
    const err = new Error(
      'OPENAI_API_KEY is not set. Add it to backend/.env (see .env.example).'
    );
    err.status = 500;
    throw err;
  }
  return new OpenAI({ apiKey: process.env.OPENAI_API_KEY });
}

// Filler words to strip from transcription
const FILLER_WORDS = /\b(uh+|um+|hmm+|uhh+|umm+|er+|ah+|eh+)\b/gi;

/**
 * Clean text — remove filler words, normalize spacing
 */
function cleanText(text) {
  return text
    .replace(FILLER_WORDS, '')
    .replace(/\s{2,}/g, ' ')
    .trim();
}

/**
 * Format seconds as [m:ss]
 */
function formatTimestamp(seconds) {
  const m = Math.floor(seconds / 60);
  const s = Math.floor(seconds % 60);
  return `[${m}:${s.toString().padStart(2, '0')}]`;
}

/**
 * Format duration as "Xm Ys"
 */
function formatDuration(seconds) {
  const m = Math.floor(seconds / 60);
  const s = Math.floor(seconds % 60);
  if (m === 0) return `${s}s`;
  if (s === 0) return `${m}m`;
  return `${m}m ${s}s`;
}

/**
 * Count words in text
 */
function countWords(text) {
  return text
    .trim()
    .split(/\s+/)
    .filter((w) => w.length > 0).length;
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
  console.log('reach here,,');
  

  // Security: prevent path traversal
  const safeName = path.basename(filename);
  const filePath = path.join(__dirname, '..', 'uploads', safeName);

  if (!fs.existsSync(filePath)) {
    return res.status(404).json({ error: 'File not found. Upload it first.' });
  }

  try {
    console.log(`[Transcribe] Starting transcription for: ${safeName}`);

    const openai = getOpenAI(); // throws with friendly message if key missing

    // Call Whisper via OpenAI API
    const transcription = await openai.audio.transcriptions.create({
      file: fs.createReadStream(filePath),
      model: 'whisper-1',
      response_format: 'verbose_json', // includes segments with timestamps
      timestamp_granularities: ['segment'],
    });

    // Process segments
    const rawSegments = transcription.segments || [];
    const processedSegments = rawSegments
      .map((seg) => {
        const text = cleanText(seg.text);
        if (!text) return null; // skip empty after cleaning
        return {
          start: Math.floor(seg.start),
          end: Math.floor(seg.end),
          timestamp: formatTimestamp(seg.start),
          text,
        };
      })
      .filter(Boolean);

    // Compute metadata
    const totalDuration = Math.floor(transcription.duration || 0);
    const fullText = processedSegments.map((s) => s.text).join(' ');
    const totalWords = countWords(fullText);

    const response = {
      duration: totalDuration,
      durationFormatted: formatDuration(totalDuration),
      words: totalWords,
      segments: processedSegments,
      segmentCount: processedSegments.length,
      creditsUsed: totalDuration, // 1 credit = 1 second of audio
      language: transcription.language || 'auto',
    };

    console.log(
      `[Transcribe] Done. Duration: ${response.durationFormatted}, Words: ${totalWords}, Segments: ${processedSegments.length}`
    );

    // Clean up uploaded file after transcription
    try {
      fs.unlinkSync(filePath);
    } catch (cleanErr) {
      console.warn('[Transcribe] Could not delete temp file:', cleanErr.message);
    }

    res.json(response);
  } catch (err) {
    console.log('error,', err);
    
    // Clean up on error too
    try {
      if (fs.existsSync(filePath)) fs.unlinkSync(filePath);
    } catch (_) {}

    // Friendly OpenAI error messages
    if (err?.status === 401) {
      return next({ status: 401, message: 'Invalid OpenAI API key. Check your .env file.' });
    }
    if (err?.status === 429) {
      return next({ status: 429, message: 'OpenAI rate limit exceeded. Please wait and retry.' });
    }

    next(err);
  }
});

module.exports = router;
