const express = require('express');
const router = express.Router();
const multer = require('multer');
const path = require('path');
const fs = require('fs');
const { parseFile } = require('music-metadata');

// Storage config — keep original extension, generate unique filename
const storage = multer.diskStorage({
  destination: (req, file, cb) => {
    cb(null, path.join(__dirname, '..', 'uploads'));
  },
  filename: (req, file, cb) => {
    const unique = `${Date.now()}-${Math.round(Math.random() * 1e9)}`;
    const ext = path.extname(file.originalname).toLowerCase();
    cb(null, `audio-${unique}${ext}`);
  },
});

// File filter — only allow audio formats
const fileFilter = (req, file, cb) => {
  const allowed = ['.mp3', '.wav', '.m4a', '.ogg', '.flac', '.webm'];
  const ext = path.extname(file.originalname).toLowerCase();
  if (allowed.includes(ext)) {
    cb(null, true);
  } else {
    cb(new Error(`Unsupported file type: ${ext}. Allowed: mp3, wav, m4a, ogg, flac`));
  }
};

const upload = multer({
  storage,
  fileFilter,
  limits: { fileSize: 100 * 1024 * 1024 }, // 100MB max
});

/**
 * POST /upload-audio
 * Accepts a single audio file, returns file metadata + stored filename
 */
router.post('/', upload.single('audio'), async (req, res, next) => {
  try {
    if (!req.file) {
      return res.status(400).json({ error: 'No audio file provided' });
    }

    const filePath = req.file.path;
    let duration = null;

    // Try to read duration from metadata
    try {
      const metadata = await parseFile(filePath);
      duration = metadata.format.duration || null; // seconds (float)
    } catch (metaErr) {
      console.warn('[Upload] Could not read audio metadata:', metaErr.message);
    }

    res.json({
      success: true,
      file: {
        filename: req.file.filename,
        originalName: req.file.originalname,
        size: req.file.size,
        mimetype: req.file.mimetype,
        duration, // null if undetectable
      },
    });
  } catch (err) {
    next(err);
  }
});

module.exports = router;
