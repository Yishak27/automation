"""
FroziScribe — Scene Image Generator (Phase 2)
=============================================
Generates images using Gemini image generation only.
Prompts are self-contained (produced by enhance_prompts.py) — passed as-is.

Logging strategy:
  - JSON {"type":"log",...} lines  → stdout  → picked up by Node and printed to terminal
  - Raw text                       → stderr  → also printed by Node as STDERR lines
  Both channels are visible in your Node terminal.

Usage (called by Node.js):
  python generate_images.py <prompts_txt_path> <output_dir> [gemini_api_key]

  The Gemini API key can also be set via the GEMINI_API_KEY environment variable.
"""

import sys
import json
import os
import re
import time
import base64
import urllib.request
import urllib.error

# ── Config ────────────────────────────────────────────────────
IMAGE_WIDTH   = 1920
IMAGE_HEIGHT  = 1080
RETRY_LIMIT   = 3
RETRY_DELAY   = 5       # seconds between retries (multiplied by attempt number)
REQUEST_DELAY = 2.0     # seconds between successful requests

# gemini-2.5-flash-image ("Nano Banana") is the model with a confirmed
# free API tier. The older gemini-2.0-flash-preview-image-generation
# model has been retired by Google and returns 404 if called.
GEMINI_MODEL = "gemini-2.5-flash-image"
GEMINI_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    f"{GEMINI_MODEL}:generateContent"
)
# NOTE: the API key is NOT part of this URL. It must be sent as the
# "x-goog-api-key" request header on every call — see generate_image()
# below. Do not try to .format() the key into this string; there is no
# {api_key} placeholder here anymore, and a request sent without the
# header will get a 403 PERMISSION_DENIED ("unregistered callers").

# ── Logging ───────────────────────────────────────────────────

def log(message: str):
    """Emit a log line to stdout as JSON (Node picks this up and prints it)."""
    emit({"type": "log", "message": message})

def err(message: str):
    """Write a plain error line to stderr (also visible in Node terminal)."""
    print(f"[generate_images] {message}", file=sys.stderr, flush=True)

def emit(obj):
    """Print a JSON event line to stdout."""
    print(json.dumps(obj, ensure_ascii=False), flush=True)

# ── Parse prompts file ────────────────────────────────────────

def parse_prompts_file(filepath: str) -> list[dict]:
    log(f"Parsing prompts file: {filepath}")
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
    log(f"Found {len(entries)} prompts to generate")
    return entries

def ts_to_filename(timestamp: str) -> str:
    return timestamp.strip("[]").replace(":", "-") + ".png"

# ── Gemini image generation ───────────────────────────────────

def generate_image(prompt: str, filepath: str, api_key: str) -> bool:
    """
    Generate one image via Gemini image generation API.
    Logs every step — request sent, response status, error body if any.
    Returns True on success, False after all retries exhausted.
    """
    url = GEMINI_URL  # the API key is sent as a header, not part of the URL

    body = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseModalities": ["IMAGE", "TEXT"]}
    }).encode("utf-8")

    filename = os.path.basename(filepath)

    for attempt in range(1, RETRY_LIMIT + 1):
        log(f"[{filename}] Attempt {attempt}/{RETRY_LIMIT} — sending request to Gemini ({GEMINI_MODEL})")
        try:
            req = urllib.request.Request(
                url,
                data=body,
                headers={
                    "Content-Type":   "application/json",
                    "x-goog-api-key": api_key,
                    "User-Agent":     "FroziScribe/3.0"
                },
                method="POST"
            )

            with urllib.request.urlopen(req, timeout=120) as resp:
                status = resp.status
                log(f"[{filename}] Gemini responded HTTP {status}")

                if status == 200:
                    raw  = resp.read()
                    data = json.loads(raw.decode("utf-8"))

                    # Walk the response to find an inlineData image part
                    candidates = data.get("candidates", [])
                    if not candidates:
                        err(f"[{filename}] No candidates in Gemini response: {raw[:500]}")
                        return False

                    parts = candidates[0].get("content", {}).get("parts", [])
                    log(f"[{filename}] Response has {len(parts)} part(s)")

                    for part in parts:
                        inline = part.get("inlineData") or part.get("inline_data")
                        if inline:
                            mime = inline.get("mimeType") or inline.get("mime_type") or "unknown"
                            log(f"[{filename}] Image part found — mimeType: {mime}")
                            img_bytes = base64.b64decode(inline["data"])
                            log(f"[{filename}] Image size: {len(img_bytes)} bytes")
                            os.makedirs(os.path.dirname(filepath) or ".", exist_ok=True)
                            with open(filepath, "wb") as f:
                                f.write(img_bytes)
                            log(f"[{filename}] ✅ Saved to {filepath}")
                            return True

                    # Parts existed but no image among them — log what we got
                    part_types = [list(p.keys()) for p in parts]
                    err(f"[{filename}] No inlineData image in response. Part keys: {part_types}")
                    err(f"[{filename}] Full response (truncated): {raw[:800].decode('utf-8', errors='replace')}")
                    return False

        except urllib.error.HTTPError as e:
            error_body = ""
            try:
                error_body = e.read().decode("utf-8", errors="replace")
            except Exception:
                pass
            err(f"[{filename}] HTTP {e.code} error on attempt {attempt}: {e.reason}")
            err(f"[{filename}] Error body: {error_body[:600]}")
            log(f"[{filename}] HTTP {e.code} — {e.reason}: {error_body[:200]}")

        except urllib.error.URLError as e:
            err(f"[{filename}] URL error on attempt {attempt}: {e.reason}")
            log(f"[{filename}] Network error: {e.reason}")

        except Exception as e:
            err(f"[{filename}] Unexpected error on attempt {attempt}: {type(e).__name__}: {e}")
            log(f"[{filename}] Error: {type(e).__name__}: {e}")

        if attempt < RETRY_LIMIT:
            delay = RETRY_DELAY * attempt
            log(f"[{filename}] Retrying in {delay}s...")
            time.sleep(delay)

    err(f"[{filename}] All {RETRY_LIMIT} attempts exhausted — marking as failed")
    return False

# ── Placeholder for failed images ────────────────────────────

def write_placeholder(filepath: str, label: str) -> None:
    log(f"Writing placeholder for {os.path.basename(filepath)}")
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
    except Exception as e:
        err(f"Placeholder write failed for {os.path.basename(filepath)}: {e}")
        try:
            os.makedirs(os.path.dirname(filepath) or ".", exist_ok=True)
            open(filepath, "wb").close()
        except Exception:
            pass

# ── Main ──────────────────────────────────────────────────────

def main():
    if len(sys.argv) < 3:
        emit({"type": "error", "message": "Usage: python generate_images.py <prompts.txt> <output_dir> [gemini_api_key]"})
        sys.exit(1)

    prompts_path = sys.argv[1]
    output_dir   = sys.argv[2]
    images_dir   = os.path.join(output_dir, "images")

    # API key: CLI arg (passed by Node) takes priority, then env var
    api_key = sys.argv[3].strip() if len(sys.argv) >= 4 else ""
    if not api_key:
        api_key = os.environ.get("GEMINI_API_KEY", "").strip()

    if not api_key:
        emit({"type": "error", "message": "No Gemini API key found. Set GEMINI_API_KEY in your .env file."})
        sys.exit(1)

    # Log a masked version of the key so you can confirm it was received
    masked = api_key[:6] + "..." + api_key[-4:] if len(api_key) > 10 else "***"
    log(f"API key loaded (masked): {masked}")
    log(f"Model: {GEMINI_MODEL}")
    log(f"Output dir: {images_dir}")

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
            log(f"[{filename}] Already exists ({os.path.getsize(filepath)} bytes) — skipping")
            done += 1
            emit({"type": "progress", "done": done, "total": total,
                  "failed": failed, "file": filename, "skipped": True, "success": True})
            continue

        log(f"[{filename}] Generating image {i+1}/{total}...")
        log(f"[{filename}] Prompt (first 120 chars): {prompt[:120]}")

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

    log(f"Generation complete — {done} succeeded, {failed} failed")

    emit({
        "type":       "done",
        "total":      total,
        "done":       done,
        "failed":     failed,
        "failedList": failed_list,
    })

if __name__ == "__main__":
    main()