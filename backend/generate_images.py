"""
FroziScribe — Scene Image Generator (Phase 2)
=============================================
Reads enhanced prompts from image_prompts_[topic].txt (produced by Phase 3
enhance_prompts.py) and generates one image per timestamped entry.

Usage (called by Node.js):
  python generate_images.py <prompts_txt_path> <output_dir>

Prints JSON progress lines to stdout:
  {"type": "progress", "done": N, "total": N, "failed": N, "file": "0-00.png", "success": true}
  {"type": "done",     "total": N, "done": N, "failed": N, "failedList": [...]}
  {"type": "error",    "message": "..."}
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

# turbo model is faster and follows style prompts more faithfully than flux.
# enhance=false prevents Pollinations from "improving" prompts in ways that
# strip out the flat/doodle style constraints.
POLLINATIONS  = (
    "https://image.pollinations.ai/prompt/{prompt}"
    "?width={w}&height={h}&nologo=true&model=turbo&enhance=false&seed={seed}"
)
RETRY_LIMIT   = 3
RETRY_DELAY   = 5    # seconds between retries
REQUEST_DELAY = 2.0  # seconds between successful requests

# ── Style wrapper ─────────────────────────────────────────────
# Positive style tokens come FIRST so the model weights them highest.
# Negative tokens come at the end after the scene description.
# This structure consistently produces flat 2D doodle results.

STYLE_PREFIX = (
    "hand-drawn 2D doodle cartoon, "
    "flat colors only, bold thick black outlines, "
    "sketchy marker line quality, pure white background, "
    "muted color palette (navy blue, warm grey, accent yellow), "
    "educational YouTube explainer style, "
    "simple stick figure character with large perfectly circular head "
    "two small dot eyes tiny simple mouth stick body line arms and legs "
    "bold black outline white filled body, "
    "16:9 aspect ratio, "
)

STYLE_SUFFIX = (
    " -- "
    "NO gradients, NO shadows, NO textures, NO photorealism, "
    "NO 3D rendering, NO realistic art, NO anime, NO Disney style, "
    "NO polished vector art, NO robot character, NO oval head, "
    "NO complex backgrounds, NO text"
)

def wrap_prompt(scene_prompt: str) -> str:
    """Wrap a scene description with strong style prefix and negative suffix."""
    return STYLE_PREFIX + scene_prompt.strip() + STYLE_SUFFIX

# ── Parse prompts file ────────────────────────────────────────

def parse_prompts_file(filepath):
    """
    Parse /output/image_prompts_*.txt into a list of:
      { "timestamp": "[0:00]", "filename": "0-00.png", "prompt": "..." }
    Format: each entry starts with [m:ss] on a new line.
    Blank lines are separators.
    """
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    entries = []
    pattern = re.compile(r'(\[\d+:\d{2}\])\s+(.*?)(?=\n\[\d+:\d{2}\]|\Z)', re.DOTALL)
    for m in pattern.finditer(content):
        timestamp = m.group(1).strip()
        prompt    = m.group(2).strip().replace('\n', ' ')
        filename  = ts_to_filename(timestamp)
        if prompt:
            entries.append({
                "timestamp": timestamp,
                "filename":  filename,
                "prompt":    prompt,
            })
    return entries

# ── Timestamp → filename ──────────────────────────────────────

def ts_to_filename(timestamp):
    """[0:00] → 0-00.png  |  [1:24] → 1-24.png"""
    clean = timestamp.strip("[]")
    return clean.replace(":", "-") + ".png"

# ── Image download ────────────────────────────────────────────

def download_image(prompt, filepath, seed=42):
    """Download one image from Pollinations.ai. Returns True on success."""
    # Wrap the scene prompt with style constraints before encoding
    full_prompt = wrap_prompt(prompt)
    encoded = urllib.parse.quote(full_prompt, safe="")
    url = POLLINATIONS.format(
        prompt=encoded,
        w=IMAGE_WIDTH,
        h=IMAGE_HEIGHT,
        seed=seed,
    )

    for attempt in range(1, RETRY_LIMIT + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "FroziScribe/2.0"})
            with urllib.request.urlopen(req, timeout=90) as resp:
                if resp.status == 200:
                    data = resp.read()
                    os.makedirs(os.path.dirname(filepath), exist_ok=True)
                    with open(filepath, "wb") as f:
                        f.write(data)
                    return True
                raise Exception(f"HTTP {resp.status}")
        except Exception:
            if attempt < RETRY_LIMIT:
                time.sleep(RETRY_DELAY)

    return False

# ── Placeholder image ─────────────────────────────────────────

def write_placeholder(filepath, label):
    """Write a minimal placeholder when generation fails."""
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
    except Exception:
        try:
            os.makedirs(os.path.dirname(filepath), exist_ok=True)
            open(filepath, "wb").close()
        except Exception:
            pass

# ── Emit ──────────────────────────────────────────────────────

def emit(obj):
    print(json.dumps(obj, ensure_ascii=False), flush=True)

# ── Main ──────────────────────────────────────────────────────

def main():
    if len(sys.argv) < 3:
        emit({"type": "error", "message": "Usage: python generate_images.py <prompts.txt> <output_dir>"})
        sys.exit(1)

    prompts_path = sys.argv[1]
    output_dir   = sys.argv[2]
    images_dir   = os.path.join(output_dir, "images")

    # Parse the enhanced prompts file
    try:
        entries = parse_prompts_file(prompts_path)
    except Exception as e:
        emit({"type": "error", "message": f"Could not parse prompts file: {e}"})
        sys.exit(1)

    if not entries:
        emit({"type": "error", "message": "No prompts found in file. Run Phase 3 (enhance-prompts) first."})
        sys.exit(1)

    total      = len(entries)
    done       = 0
    failed     = 0
    failed_list = []

    for i, entry in enumerate(entries):
        timestamp = entry["timestamp"]
        filename  = entry["filename"]
        prompt    = entry["prompt"]
        filepath  = os.path.join(images_dir, filename)

        # Resume support — skip already-generated images
        if os.path.exists(filepath) and os.path.getsize(filepath) > 1024:
            done += 1
            emit({"type": "progress", "done": done, "total": total,
                  "failed": failed, "file": filename, "skipped": True})
            continue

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