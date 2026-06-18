"""
FroziScribe — Scene Image Generator (Phase 2)
=============================================
Takes the prompts file produced by enhance_prompts.py and generates images.

Each prompt already contains its full style description (produced by the
AI prompt writer), so this script passes them to the image API as-is.
No style wrapping is applied here — the prompts are self-contained.

Tries Gemini image generation first, falls back to Pollinations if unavailable.

Usage (called by Node.js):
  python generate_images.py <prompts_txt_path> <output_dir> [gemini_api_key]

  The Gemini API key can also be set via the GEMINI_API_KEY environment variable.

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

# Pollinations fallback (turbo model, direct prompt — no extra wrapping)
POLLINATIONS = (
    "https://image.pollinations.ai/prompt/{prompt}"
    "?width={w}&height={h}&nologo=true&model=turbo&enhance=false&seed={seed}"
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

def download_image_gemini(prompt: str, filepath: str, api_key: str) -> bool:
    """
    Generate image via Gemini image generation API.
    The prompt is self-contained — passed directly with no modification.
    Returns True on success, False on any failure.
    """
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-2.0-flash-preview-image-generation:generateContent?key={api_key}"
    )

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
                            import base64
                            img_bytes = base64.b64decode(part["inlineData"]["data"])
                            os.makedirs(os.path.dirname(filepath) or ".", exist_ok=True)
                            with open(filepath, "wb") as f:
                                f.write(img_bytes)
                            return True
                    return False
                raise Exception(f"HTTP {resp.status}")
        except Exception:
            if attempt < RETRY_LIMIT:
                time.sleep(RETRY_DELAY)

    return False

# ── Pollinations fallback ─────────────────────────────────────

def download_image_pollinations(prompt: str, filepath: str, seed: int = 42) -> bool:
    """
    Download image from Pollinations.
    The prompt is self-contained — passed directly with no modification.
    Returns True on success.
    """
    encoded = urllib.parse.quote(prompt, safe="")
    url = POLLINATIONS.format(
        prompt=encoded,
        w=IMAGE_WIDTH,
        h=IMAGE_HEIGHT,
        seed=seed,
    )
    for attempt in range(1, RETRY_LIMIT + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "FroziScribe/3.0"})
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

# ── Unified download ──────────────────────────────────────────

def download_image(prompt: str, filepath: str, seed: int, gemini_key: str) -> tuple[bool, str]:
    if gemini_key:
        ok = download_image_gemini(prompt, filepath, gemini_key)
        if ok:
            return True, "gemini"
        emit({"type": "log", "message": f"Gemini failed for {os.path.basename(filepath)}, falling back to Pollinations"})

    ok = download_image_pollinations(prompt, filepath, seed)
    return ok, "pollinations"

# ── Placeholder ───────────────────────────────────────────────

def write_placeholder(filepath: str, label: str) -> None:
    try:
        from PIL import Image, ImageDraw
        img  = Image.new("RGB", (IMAGE_WIDTH, IMAGE_HEIGHT), color=(255, 255, 255))
        draw = ImageDraw.Draw(img)
        draw.rectangle([10, 10, IMAGE_WIDTH-10, IMAGE_HEIGHT-10], outline=(200, 200, 200), width=3)
        draw.text(
            (IMAGE_WIDTH // 2, IMAGE_HEIGHT // 2),
            f"{label}\nImage unavailable",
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

    gemini_key = sys.argv[3].strip() if len(sys.argv) >= 4 else ""
    if not gemini_key:
        gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()

    if gemini_key:
        emit({"type": "log", "message": "Gemini API key found — will try Gemini image generation first."})
    else:
        emit({"type": "log", "message": "No Gemini API key — using Pollinations only."})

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

        success, provider = download_image(prompt, filepath, seed=1000 + i, gemini_key=gemini_key)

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
