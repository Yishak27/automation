require('dotenv').config();
const express = require('express');
const cors = require('cors');
const path = require('path');
const fs = require('fs');
const uploadRouter   = require('./routes/upload');
const transcribeRouter = require('./routes/transcribe');
const enhanceRouter  = require('./routes/enhance');
const generateRouter = require('./routes/generate');

const app  = express();
const PORT = process.env.PORT || 3001;

// Middleware
app.use(cors());
app.use(express.json({ limit: '10mb' })); // segments payload can be large

// Ensure uploads directory exists
const uploadsDir = path.join(__dirname, 'uploads');
if (!fs.existsSync(uploadsDir)) {
  fs.mkdirSync(uploadsDir, { recursive: true });
}

// Serve /output as static so the frontend can display generated images
const outputDir = path.join(__dirname, '..', 'output');
if (!fs.existsSync(outputDir)) {
  fs.mkdirSync(outputDir, { recursive: true });
}
app.use('/output', express.static(outputDir));

// Routes
app.use('/upload-audio',    uploadRouter);
app.use('/transcribe',      transcribeRouter);
app.use('/enhance-prompts', enhanceRouter);
app.use('/generate-images', generateRouter);

// Health check
app.get('/health', (req, res) => {
  res.json({ status: 'ok', message: 'FroziScribe backend running' });
});

// Global error handler
app.use((err, _req, res, _next) => {
  console.error('[Error]', err.message);
  res.status(err.status || 500).json({
    error: err.message || 'Internal server error',
  });
});

app.listen(PORT, () => {
  console.log(`FroziScribe backend running on http://localhost:${PORT}`);
});
