"""
FroziScribe — Scene Image Generator (Phase 2)
=============================================
Generates images using Gemini image generation only.
Prompts are self-contained (produced by enhance_prompts.py) — passed as-is.

Usage (called by Node.js):
  python generate_images.py <prompts_txt_path> <output_dir> [gemini_api_key]

  The Gemini API key can also be set via the GEMINI_API_KEY environment variable.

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
import base64
import urllib.request

# ── Config ────────────────────────────────────────────────────
IMAGE_WIDTH   = 1920
IMAGE_HEIGHT  = 1080
RETRY_LIMIT   = 3
RETRY_DELAY   = 5
REQUEST_DELAY = 2.0

GEMINI_IMAGE_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    "gemini-2.0-flash-preview-image-generation:generateContent?key={api_key}"
)

# ── Parse prompts file ────────────────────────────────────────

def parse_prompts_file(filepath: str) -> list[dict]:
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()
    entries = []
    pattern = re.compile(r'(\[\d+:\d{2}\])\s+(.*?)(?=\n\[\d+:\d{2}\]|\Z)', re.DOTALL)
    for m in pattern.finditer(content):
        timestamp = m.group(1).strip()
        prompt    = m.group(2).strip().replace('\n', ' ')
        filename  = ts_to_filename(timestamp)
        if prompt:
            entries.append({"timestamp": timestamp, "filename": filename, "prompt": prompt})
    return entries

def ts_to_filename(timestamp: str) -> str:
    return timestamp.strip("[]").replace(":", "-") + ".png"

# ── Gemini image generation ───────────────────────────────────

def generate_image(prompt: str, filepath: str, api_key: str) -> bool:
    """
    Generate one image via Gemini image generation API.
    The prompt is passed as-is — no extra wrapping applied.
    Returns True on success, False after all retries exhausted.
    """
    url = GEMINI_IMAGE_URL.format(api_key=api_key)

    body = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseModalities": ["IMAGE", "TEXT"]}
    }).encode("utf-8")

    for attempt in range(1, RETRY_LIMIT + 1):
        try:
            req = urllib.request.Request(
                url,
                data=body,
                headers={
                    "Content-Type": "application/json",
                    "User-Agent": "FroziScribe/3.0"
                },
                method="POST"
            )
            with urllib.request.urlopen(req, timeout=120) as resp:
                if resp.status == 200:
                    data = json.loads(resp.read().decode("utf-8"))
                    parts = data["candidates"][0]["content"]["parts"]
                    for part in parts:
                        if "inlineData" in part:
                            img_bytes = base64.b64decode(part["inlineData"]["data"])
                            os.makedirs(os.path.dirname(filepath) or ".", exist_ok=True)
                            with open(filepath, "wb") as f:
                                f.write(img_bytes)
                            return True
                    # Response returned but contained no image part
                    emit({"type": "log", "message": f"No image in Gemini response for {os.path.basename(filepath)}"})
                    return False
                raise Exception(f"HTTP {resp.status}")

        except Exception as e:
            emit({"type": "log", "message": f"Attempt {attempt}/{RETRY_LIMIT} failed for {os.path.basename(filepath)}: {e}"})
            if attempt < RETRY_LIMIT:
                time.sleep(RETRY_DELAY * attempt)

    return False

# ── Placeholder for failed images ────────────────────────────

def write_placeholder(filepath: str, label: str) -> None:
    try:
        from PIL import Image, ImageDraw
        img  = Image.new("RGB", (IMAGE_WIDTH, IMAGE_HEIGHT), color=(255, 255, 255))
        draw = ImageDraw.Draw(img)
        draw.rectangle([10, 10, IMAGE_WIDTH - 10, IMAGE_HEIGHT - 10], outline=(200, 200, 200), width=3)
        draw.text(
            (IMAGE_WIDTH // 2, IMAGE_HEIGHT // 2),
            f"{label}\nImage generation failed",
            fill=(160, 160, 160),
            anchor="mm"
        )
        os.makedirs(os.path.dirname(filepath) or ".", exist_ok=True)
        img.save(filepath)
    except Exception:
        try:
            os.makedirs(os.path.dirname(filepath) or ".", exist_ok=True)
            open(filepath, "wb").close()
        except Exception:
            pass

# ── Emit ──────────────────────────────────────────────────────

def emit(obj):
    print(json.dumps(obj, ensure_ascii=False), flush=True)

# ── Main ──────────────────────────────────────────────────────

def main():
    if len(sys.argv) < 3:
        emit({"type": "error", "message": "Usage: python generate_images.py <prompts.txt> <output_dir> [gemini_api_key]"})
        sys.exit(1)

    prompts_path = sys.argv[1]
    output_dir   = sys.argv[2]
    images_dir   = os.path.join(output_dir, "images")

    # API key: CLI arg takes priority, then env var
    api_key = sys.argv[3].strip() if len(sys.argv) >= 4 else ""
    if not api_key:
        api_key = os.environ.get("GEMINI_API_KEY", "").strip()

    if not api_key:
        emit({"type": "error", "message": "No Gemini API key found. Set GEMINI_API_KEY in your .env file."})
        sys.exit(1)

    emit({"type": "log", "message": "Gemini image generation ready."})

    try:
        entries = parse_prompts_file(prompts_path)
    except Exception as e:
        emit({"type": "error", "message": f"Could not parse prompts file: {e}"})
        sys.exit(1)

    if not entries:
        emit({"type": "error", "message": "No prompts found in file. Run enhance-prompts first."})
        sys.exit(1)

    total       = len(entries)
    done        = 0
    failed      = 0
    failed_list = []

    for i, entry in enumerate(entries):
        timestamp = entry["timestamp"]
        filename  = entry["filename"]
        prompt    = entry["prompt"]
        filepath  = os.path.join(images_dir, filename)

        # Resume: skip already-generated images
        if os.path.exists(filepath) and os.path.getsize(filepath) > 1024:
            done += 1
            emit({"type": "progress", "done": done, "total": total,
                  "failed": failed, "file": filename, "skipped": True})
            continue

        success = generate_image(prompt, filepath, api_key)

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
