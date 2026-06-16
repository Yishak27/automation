# FroziScribe — Audio Transcription Web App

A clean MVP clone of froziscribe.ai. Upload an audio file → get a timestamped transcript powered by OpenAI Whisper.

---

## Features

- **Upload**: MP3, WAV, M4A, OGG, FLAC (up to 100MB)
- **Transcription**: OpenAI Whisper (auto language detection, filler word removal)
- **Timestamped output**: every segment shows `[m:ss]` timestamps
- **Metadata**: duration, word count, segment count, credits used
- **Actions**: Copy all, Download .txt
- **UI**: Dark minimal SaaS theme, fully responsive

---

## Project Structure

```
froziscribe/
├── backend/
│   ├── routes/
│   │   ├── upload.js       # POST /upload-audio
│   │   └── transcribe.js   # POST /transcribe
│   ├── uploads/            # temp audio files (auto-cleaned)
│   ├── server.js
│   ├── .env.example
│   └── package.json
├── frontend/
│   ├── index.html
│   ├── style.css
│   └── app.js
└── README.md
```

---

## Setup

### 1. Get an OpenAI API Key

Sign up at [platform.openai.com](https://platform.openai.com/api-keys) and create an API key.

> Whisper pricing: ~$0.006/minute — a 10-minute file costs ~$0.06.

### 2. Configure the backend

```bash
cd backend
copy .env.example .env
```

Open `.env` and paste your API key:

```
OPENAI_API_KEY=sk-...your-key...
```

### 3. Install dependencies

```bash
cd backend
npm install
```

### 4. Start the backend

```bash
npm start
# or for development with auto-reload:
npm run dev
```

Backend runs on **http://localhost:3001**

### 5. Open the frontend

Just open `frontend/index.html` in your browser — no build step needed.

Or serve it with any static server:

```bash
# Python
cd frontend
python -m http.server 8080

# Node (npx)
cd frontend
npx serve .
```

---

## API Endpoints

### `POST /upload-audio`

Accepts `multipart/form-data` with field `audio`.

**Response:**
```json
{
  "success": true,
  "file": {
    "filename": "audio-1234567890.mp3",
    "originalName": "my-recording.mp3",
    "size": 2048000,
    "mimetype": "audio/mpeg",
    "duration": 123.4
  }
}
```

### `POST /transcribe`

**Body:**
```json
{ "filename": "audio-1234567890.mp3" }
```

**Response:**
```json
{
  "duration": 595,
  "durationFormatted": "9m 55s",
  "words": 1445,
  "segments": [
    { "start": 0, "end": 2, "timestamp": "[0:00]", "text": "Right now, somewhere in the world..." },
    { "start": 2, "end": 8, "timestamp": "[0:02]", "text": "two countries that hate each other..." }
  ],
  "segmentCount": 166,
  "creditsUsed": 595,
  "language": "english"
}
```

---

## Notes

- Uploaded files are automatically deleted from the server after transcription.
- No user accounts, no database, no authentication — pure MVP.
