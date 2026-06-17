"""
FroziScribe — Scene Image Generator (Phase 2)
=============================================
Tries Gemini (Nano Banana / gemini-2.5-flash-image) first.
Falls back to Pollinations (turbo model) if Gemini fails or no API key set.

Usage (called by Node.js):
  python generate_images.py <prompts_txt_path> <output_dir> [gemini_api_key]

  The Gemini API key can also be set via the GEMINI_API_KEY environment variable.
  Get a free key at: https://aistudio.google.com/apikey  (500 free images/day)

Prints JSON progress lines to stdout:
  {"type": "progress", "done": N, "total": N, "failed": N, "file": "0-00.png", "success": true, "provider": "gemini"}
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
RETRY_LIMIT   = 3
RETRY_DELAY   = 5
REQUEST_DELAY = 2.0

# Pollinations fallback (turbo follows flat 2D style better than flux)
POLLINATIONS = (
    "https://image.pollinations.ai/prompt/{prompt}"
    "?width={w}&height={h}&nologo=true&model=turbo&enhance=false&seed={seed}"
)

# ── Style wrapper (applied to every scene prompt) ─────────────
# Style tokens come FIRST so the model weights them highest.
STYLE_PREFIX = (
    "hand-drawn 2D doodle cartoon, "
    "flat colors only, bold thick black outlines, "
    "sketchy marker line quality, pure white background, "
    "muted color palette (navy blue warm grey accent yellow), "
    "educational YouTube explainer doodle style, "
    "simple stick figure with large perfectly circular head "
    "two small dot eyes tiny simple mouth stick body line arms and legs "
    "bold black outline white filled body, "
    "16:9 aspect ratio, "
)
STYLE_SUFFIX = (
    " -- "
    "NO gradients, NO shadows, NO textures, NO photorealism, "
    "NO 3D rendering, NO realistic art, NO anime, NO Disney style, "
    "NO polished vector art, NO robot, NO oval head, "
    "NO complex backgrounds, NO text"
)

def wrap_prompt(scene_prompt):
    return STYLE_PREFIX + scene_prompt.strip() + STYLE_SUFFIX

# ── Parse prompts file ────────────────────────────────────────

def parse_prompts_file(filepath):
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

def ts_to_filename(timestamp):
    return timestamp.strip("[]").replace(":", "-") + ".png"

# ── Gemini image generation ───────────────────────────────────

def download_image_gemini(prompt, filepath, api_key):
    """
    Generate image via Gemini (Nano Banana) REST API.
    Returns True on success, False on any failure.
    Model: gemini-2.5-flash-image  (free tier: 500 img/day)
    Docs:  https://ai.google.dev/gemini-api/docs/image-generation
    """
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-2.5-flash-preview-05-20:generateContent?key={api_key}"
    )

    full_prompt = wrap_prompt(prompt)

    body = json.dumps({
        "contents": [{"parts": [{"text": full_prompt}]}],
        "generationConfig": {"responseModalities": ["IMAGE", "TEXT"]}
    }).encode("utf-8")

    for attempt in range(1, RETRY_LIMIT + 1):
        try:
            req = urllib.request.Request(
                url,
                data=body,
                headers={
                    "Content-Type": "application/json",
                    "User-Agent": "FroziScribe/2.0"
                },
                method="POST"
            )
            with urllib.request.urlopen(req, timeout=120) as resp:
                if resp.status == 200:
                    data = json.loads(resp.read().decode("utf-8"))
                    # Extract image bytes from response
                    parts = data["candidates"][0]["content"]["parts"]
                    for part in parts:
                        if "inlineData" in part:
                            import base64
                            img_bytes = base64.b64decode(part["inlineData"]["data"])
                            os.makedirs(os.path.dirname(filepath) or ".", exist_ok=True)
                            with open(filepath, "wb") as f:
                                f.write(img_bytes)
                            return True
                    # Response came back but no image part found
                    return False
                raise Exception(f"HTTP {resp.status}")
        except Exception as e:
            if attempt < RETRY_LIMIT:
                time.sleep(RETRY_DELAY)

    return False

# ── Pollinations fallback ─────────────────────────────────────

def download_image_pollinations(prompt, filepath, seed=42):
    """Download image from Pollinations (turbo model). Returns True on success."""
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
                    os.makedirs(os.path.dirname(filepath) or ".", exist_ok=True)
                    with open(filepath, "wb") as f:
                        f.write(data)
                    return True
                raise Exception(f"HTTP {resp.status}")
        except Exception:
            if attempt < RETRY_LIMIT:
                time.sleep(RETRY_DELAY)
    return False

# ── Unified download (Gemini first, Pollinations fallback) ────

def download_image(prompt, filepath, seed, gemini_key):
    """
    Try Gemini first. If it fails (no key, quota, error), fall back to Pollinations.
    Returns (success: bool, provider: str)
    """
    if gemini_key:
        ok = download_image_gemini(prompt, filepath, gemini_key)
        if ok:
            return True, "gemini"
        # Gemini failed — fall through to Pollinations
        emit({"type": "log", "message": f"Gemini failed for {os.path.basename(filepath)}, falling back to Pollinations"})

    ok = download_image_pollinations(prompt, filepath, seed)
    return ok, "pollinations"

# ── Placeholder ───────────────────────────────────────────────

def write_placeholder(filepath, label):
    try:
        from PIL import Image, ImageDraw
        img  = Image.new("RGB", (IMAGE_WIDTH, IMAGE_HEIGHT), color=(245, 245, 248))
        draw = ImageDraw.Draw(img)
        draw.rectangle([0, 0, IMAGE_WIDTH-1, IMAGE_HEIGHT-1], outline=(200,200,210), width=4)
        draw.text((IMAGE_WIDTH//2, IMAGE_HEIGHT//2), f"{label}\nImage unavailable",
                  fill=(160,160,170), anchor="mm")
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

    # Gemini API key: CLI arg takes priority, then env var
    gemini_key = sys.argv[3].strip() if len(sys.argv) >= 4 else ""
    if not gemini_key:
        gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()

    if gemini_key:
        emit({"type": "log", "message": "Gemini (Nano Banana) API key found — will try Gemini first."})
    else:
        emit({"type": "log", "message": "No Gemini API key — using Pollinations only. Set GEMINI_API_KEY for better quality."})

    try:
        entries = parse_prompts_file(prompts_path)
    except Exception as e:
        emit({"type": "error", "message": f"Could not parse prompts file: {e}"})
        sys.exit(1)

    if not entries:
        emit({"type": "error", "message": "No prompts found in file. Run Phase 3 (enhance-prompts) first."})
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

        # Resume support — skip already-generated images
        if os.path.exists(filepath) and os.path.getsize(filepath) > 1024:
            done += 1
            emit({"type": "progress", "done": done, "total": total,
                  "failed": failed, "file": filename, "skipped": True})
            continue

        success, provider = download_image(prompt, filepath, seed=1000+i, gemini_key=gemini_key)

        if success:
            done += 1
        else:
            failed += 1
            failed_list.append(filename)
            write_placeholder(filepath, timestamp)

        emit({
            "type":     "progress",
            "done":     done,
            "total":    total,
            "failed":   failed,
            "file":     filename,
            "success":  success,
            "provider": provider,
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