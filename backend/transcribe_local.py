"""
FroziScribe — Local Whisper transcription script
Uses faster-whisper (runs 100% offline, no API key needed)

Usage (called by Node.js):
  python transcribe_local.py <audio_file_path> [model_size]

Model sizes (auto-downloaded on first use, cached after):
  tiny    ~75MB   — fastest, lower accuracy
  base    ~145MB  — good balance  (default)
  small   ~460MB  — better accuracy
  medium  ~1.5GB  — high accuracy
  large-v3 ~3GB   — best accuracy (needs decent RAM)

Prints a JSON object to stdout. Node reads it.
"""

import sys
import json
import math
import re

def clean_text(text):
    """Remove filler words and normalize whitespace."""
    fillers = r'\b(uh+|um+|hmm+|uhh+|umm+|er+|ah+|eh+)\b'
    text = re.sub(fillers, '', text, flags=re.IGNORECASE)
    text = re.sub(r'\s{2,}', ' ', text)
    return text.strip()

def format_timestamp(seconds):
    m = int(seconds // 60)
    s = int(seconds % 60)
    return f"[{m}:{s:02d}]"

def format_duration(seconds):
    m = int(seconds // 60)
    s = int(seconds % 60)
    if m == 0:
        return f"{s}s"
    if s == 0:
        return f"{m}m"
    return f"{m}m {s}s"

def count_words(text):
    return len([w for w in text.strip().split() if w])

def main():
    if len(sys.argv) < 2:
        print(json.dumps({"error": "Usage: python transcribe_local.py <audio_path> [model_size]"}))
        sys.exit(1)

    audio_path = sys.argv[1]
    model_size = sys.argv[2] if len(sys.argv) > 2 else "base"

    try:
        from faster_whisper import WhisperModel
    except ImportError:
        print(json.dumps({"error": "faster-whisper not installed. Run: pip install faster-whisper"}))
        sys.exit(1)

    try:
        # Load model — downloads automatically on first use, then cached
        # device="cpu" works everywhere; use "cuda" if you have an Nvidia GPU
        model = WhisperModel(model_size, device="cpu", compute_type="int8")

        segments_iter, info = model.transcribe(
            audio_path,
            beam_size=5,
            language=None,          # auto-detect language
            vad_filter=True,        # skip silence automatically
            vad_parameters=dict(min_silence_duration_ms=500),
        )

        processed_segments = []
        for seg in segments_iter:
            text = clean_text(seg.text)
            if not text:
                continue
            processed_segments.append({
                "start": math.floor(seg.start),
                "end":   math.floor(seg.end),
                "timestamp": format_timestamp(seg.start),
                "text": text,
            })

        total_duration = math.floor(info.duration or 0)
        full_text = " ".join(s["text"] for s in processed_segments)
        total_words = count_words(full_text)

        result = {
            "duration":          total_duration,
            "durationFormatted": format_duration(total_duration),
            "words":             total_words,
            "segments":          processed_segments,
            "segmentCount":      len(processed_segments),
            "creditsUsed":       total_duration,
            "language":          info.language or "auto",
        }

        print(json.dumps(result, ensure_ascii=False))

    except FileNotFoundError:
        print(json.dumps({"error": f"Audio file not found: {audio_path}"}))
        sys.exit(1)
    except Exception as e:
        print(json.dumps({"error": str(e)}))
        sys.exit(1)

if __name__ == "__main__":
    main()
