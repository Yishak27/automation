"""
FroziScribe — Scene Image Generator
Generates one educational illustration per transcript segment.
Uses Pollinations.ai (free, no API key, no install needed).

Usage (called by Node.js):
  python generate_images.py <segments_json_path> <output_dir>

Prints JSON progress lines to stdout so Node.js can stream them.
Each line is one of:
  {"type": "progress", "done": N, "total": N, "failed": N, "file": "0-00.png"}
  {"type": "done", "total": N, "failed": N, "failedList": [...]}
  {"type": "error", "message": "..."}
"""

import sys
import json
import os
import re
import time
import urllib.request
import urllib.parse

# ── Config ────────────────────────────────────────────────────
IMAGE_WIDTH   = 1920
IMAGE_HEIGHT  = 1080
POLLINATIONS  = "https://image.pollinations.ai/prompt/{prompt}?width={w}&height={h}&nologo=true&model=flux&enhance=false&seed={seed}"
RETRY_LIMIT   = 3
RETRY_DELAY   = 5   # seconds between retries
REQUEST_DELAY = 2.0 # seconds between successful requests (rate limit)

# ── Style anchor ──────────────────────────────────────────────
# Matches the Kurzgesagt / CGP Grey / Exurb1a stick-figure explainer style:
# white background, bold black outline stick figures with round circle heads,
# minimal flat muted colors only on key objects, hand-drawn sketchy line quality.

STYLE_PREFIX = (
    "hand-drawn stick figure illustration, "
    "simple round circle head stick figure character, "
    "bold clean black ink outlines, "
    "pure white background, "
    "minimal flat color accents only on key objects (muted blue, grey, warm yellow), "
    "sketchy hand-drawn line art quality, "
    "CGP Grey YouTube explainer animation style, "
    "Kurzgesagt inspired minimalist scene, "
    "nearly empty composition with 1 or 2 focused objects, "
    "16:9 widescreen frame, "
    "flat color only, "
    "white background,"
    "Use a very simple stickman / childish drawing style, "
    "Thick, uneven black outlines, "
    "Wobbly hand-drawn lines, "
    "Stick figure humans with round heads and line bodies, "
    "Simple dot eyes or circle eyes, "
    "Very basic facial expressions, "
    "Flat colors only, "
    "No realistic shading, "
)

STYLE_SUFFIX = (
    ", no text, no letters, no words, no watermark, "
    "no photorealism, no 3D render, no gradients, "
    "no complex backgrounds, no shading, "
    "flat 2D illustration only, "
    "No cinematic lighting, "
    "No realistic cartoon style, "
    "No Disney style, "
    "No anime style, "
    "No polished illustration style, "
    "No professional vector art, "
    "No highly detailed backgrounds, "
    "No realistic humans, "

)

# ── Prompt builder ────────────────────────────────────────────

def build_prompt(segments, index):
    """
    Build an image generation prompt using current + surrounding context.
    Wraps the scene description in the fixed style anchor.
    """
    current   = segments[index]["text"].strip()
    prev_text = segments[index - 1]["text"].strip() if index > 0 else ""
    next_text = segments[index + 1]["text"].strip() if index < len(segments) - 1 else ""

    # Build a short scene description from context window
    # Use prev + current + next but weight current most heavily
    scene_parts = []
    if prev_text:
        scene_parts.append(prev_text)
    scene_parts.append(current)
    if next_text:
        scene_parts.append(next_text)

    scene = " ".join(scene_parts)

    # Keep the scene description concise — FLUX responds better to short focused prompts
    if len(scene) > 200:
        scene = current  # fall back to just current segment if context is too long

    prompt = STYLE_PREFIX + scene + STYLE_SUFFIX
    return prompt

# ── Timestamp → filename ──────────────────────────────────────

def ts_to_filename(timestamp):
    """
    [0:00] → 0-00.png
    [1:24] → 1-24.png
    [9:55] → 9-55.png
    """
    clean = timestamp.strip("[]")   # "0:00"
    return clean.replace(":", "-") + ".png"

# ── Image download ────────────────────────────────────────────

def download_image(prompt, filepath, seed=42):
    """Download image from Pollinations. Returns True on success."""
    encoded = urllib.parse.quote(prompt, safe="")
    url = POLLINATIONS.format(
        prompt=encoded,
        w=IMAGE_WIDTH,
        h=IMAGE_HEIGHT,
        seed=seed,
    )

    for attempt in range(1, RETRY_LIMIT + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "FroziScribe/1.0"})
            with urllib.request.urlopen(req, timeout=90) as resp:
                if resp.status == 200:
                    data = resp.read()
                    os.makedirs(os.path.dirname(filepath), exist_ok=True)
                    with open(filepath, "wb") as f:
                        f.write(data)
                    return True
                else:
                    raise Exception(f"HTTP {resp.status}")
        except Exception as e:
            if attempt < RETRY_LIMIT:
                time.sleep(RETRY_DELAY)
            else:
                return False
    return False

# ── Placeholder image ─────────────────────────────────────────

def write_placeholder(filepath, label):
    """Write a minimal placeholder PNG when generation fails."""
    try:
        from PIL import Image, ImageDraw
        img  = Image.new("RGB", (IMAGE_WIDTH, IMAGE_HEIGHT), color=(245, 245, 248))
        draw = ImageDraw.Draw(img)
        draw.rectangle([0, 0, IMAGE_WIDTH - 1, IMAGE_HEIGHT - 1], outline=(200, 200, 210), width=4)
        draw.text(
            (IMAGE_WIDTH // 2, IMAGE_HEIGHT // 2),
            f"{label}\nImage unavailable",
            fill=(160, 160, 170),
            anchor="mm",
        )
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        img.save(filepath)
        return True
    except Exception:
        try:
            os.makedirs(os.path.dirname(filepath), exist_ok=True)
            open(filepath, "wb").close()
        except Exception:
            pass
        return False

# ── Main ──────────────────────────────────────────────────────

def emit(obj):
    """Print a JSON line to stdout and flush immediately."""
    print(json.dumps(obj, ensure_ascii=False), flush=True)

def main():
    if len(sys.argv) < 3:
        emit({"type": "error", "message": "Usage: python generate_images.py <segments.json> <output_dir>"})
        sys.exit(1)

    segments_path = sys.argv[1]
    output_dir    = sys.argv[2]
    images_dir    = os.path.join(output_dir, "images")

    # Load segments
    try:
        with open(segments_path, "r", encoding="utf-8") as f:
            segments = json.load(f)
    except Exception as e:
        emit({"type": "error", "message": f"Could not read segments file: {e}"})
        sys.exit(1)

    total      = len(segments)
    done       = 0
    failed     = 0
    failed_list = []

    for i, seg in enumerate(segments):
        timestamp = seg.get("timestamp", f"[{seg.get('start', i)}:00]")
        filename  = ts_to_filename(timestamp)
        filepath  = os.path.join(images_dir, filename)

        # Skip if already exists (resume support)
        if os.path.exists(filepath) and os.path.getsize(filepath) > 0:
            done += 1
            emit({"type": "progress", "done": done, "total": total,
                  "failed": failed, "file": filename, "skipped": True})
            continue

        prompt = build_prompt(segments, i)
        success = download_image(prompt, filepath, seed=1000 + i)

        if success:
            done += 1
        else:
            failed += 1
            failed_list.append(filename)
            write_placeholder(filepath, timestamp)

        emit({
            "type":    "progress",
            "done":    done,
            "total":   total,
            "failed":  failed,
            "file":    filename,
            "success": success,
        })

        # Polite delay between requests
        if i < total - 1:
            time.sleep(REQUEST_DELAY)

    emit({
        "type":       "done",
        "total":      total,
        "done":       done,
        "failed":     failed,
        "failedList": failed_list,
    })

if __name__ == "__main__":
    main()
