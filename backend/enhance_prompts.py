"""
FroziScribe — AI Scene Prompt Generator (Phase 3)
==================================================
Uses the Gemini API to generate rich, narrative-aware image prompts
for each transcript segment, matching the reference whiteboard-doodle
animation style exactly.

Each output prompt follows this exact format:
  Hand-drawn 2D doodle cartoon animation, flat colors, bold black outlines,
  slightly imperfect sketchy marker lines, [background], [scene description],
  [optional bold ALL CAPS label], no gradients, no shadows, no textures,
  no photorealism, no 3D, 16:9 aspect ratio, educational YouTube explainer
  doodle style.

Usage (called by Node.js):
  python enhance_prompts.py <segments_json_path> <output_dir> [topic]

  GEMINI_API_KEY must be set as an environment variable.

Prints JSON progress lines to stdout:
  {"type": "progress", "done": N, "total": N, "timestamp": "[0:00]"}
  {"type": "done", "file": "image_prompts_topic.txt", "total": N}
  {"type": "error", "message": "..."}
"""

import sys
import json
import os
import re
import time
import urllib.request

# ── Fixed style bookends ──────────────────────────────────────
STYLE_HEADER = (
    "Hand-drawn 2D doodle cartoon animation, flat colors, bold black outlines, "
    "slightly imperfect sketchy marker lines"
)
STYLE_FOOTER = (
    "no gradients, no shadows, no textures, no photorealism, no 3D, "
    "16:9 aspect ratio, educational YouTube explainer doodle style"
)

# ── System prompt ─────────────────────────────────────────────
SYSTEM_INSTRUCTION = """You are a visual scene director for an educational whiteboard-doodle animation series in the style of "What I've Learned", Kurzgesagt, or TED-Ed.

Your ONLY job: read a short transcript segment and write the MIDDLE part of an image-generation prompt that describes exactly what to draw for that moment.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
THE FIXED WRAPPER (DO NOT include this — added automatically):
  PREFIX: "Hand-drawn 2D doodle cartoon animation, flat colors, bold black outlines, slightly imperfect sketchy marker lines, "
  SUFFIX: ", no gradients, no shadows, no textures, no photorealism, no 3D, 16:9 aspect ratio, educational YouTube explainer doodle style."
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

CORE RULE — BE LITERAL:
Take the exact words of the transcript and draw them. Do not be abstract. Do not say "representing" or "symbolizing". Describe the actual objects that appear on screen.

Examples of LITERAL translation:
  "temperature controlled room" → draw a thermostat on the wall with a dial
  "refrigerator 12 feet away"  → draw a chunky cartoon fridge, yellow arrow labeled "12 FEET"
  "run from anything today"    → draw a tiger silhouette with a large red X over it
  "gone hungry"                → draw an empty plate or a green checkmark over a food bowl
  "slept on the ground"        → draw a stick figure lying on a flat mattress with green checkmark above
  "software written thousands of years ago" → draw a cartoon brain/computer with "SOFTWARE: 50,000 BC" on it
  "not received a single update" → draw an update notification box with red X through it, "0 UPDATES" label
  "every craving"              → draw a stick figure with a donut icon and lightning bolt floating around head

STICK FIGURE RULES:
  - Large perfectly round circle head
  - Two small solid dot eyes
  - Tiny curved mouth (smile, neutral, or frown based on emotion)
  - Stick body, line arms, line legs
  - White fill, bold black outline, no shading
  - Use thick brow lines (V-shape for worry/anger, raised arches for surprise/confusion)

BACKGROUND RULES:
  - Default: "white background"
  - Ancient / prehistoric scenes: "tan background suggesting ancient world"
  - Firelight / primitive night scenes: "solid orange background"
  - Night / sleep scenes: "dark navy background"
  - Only add a wall line or floor line if it's clearly an indoor scene

LABEL RULES — use bold ALL CAPS text labels when:
  - The transcript says "right now", "today", "this is", "the problem", "the answer", "never", "always" — emphasize it
  - The scene has a key concept that names what's happening (e.g., "NO RUNNING TODAY", "BUILT FOR SURVIVAL", "0 UPDATES")
  - Format: bold ALL CAPS [color] text at top of frame reads "[LABEL]"
  - Color: red for warnings/negatives, black for neutral facts, yellow for ancient/warm scenes

YELLOW ARROW LABELS:
  - When pointing at a specific object, use: "yellow diagonal arrow labeled '[LABEL]' pointing at the [object]"
  - Use for distances, names, quantities (e.g., "12 FEET", "DR. CZEISLER", "ADENOSINE")

COLOR PALETTE:
  - Sky blue: calm objects (mattress, fridge, water, chair seat)
  - Lime green / bold green: checkmarks, positive outcomes
  - Red: X marks, warnings, negative labels, danger
  - Yellow/golden: arrows, labels, ancient/warmth scenes
  - Keep everything else black outline on white fill

OUTPUT FORMAT RULES:
  1. Start with background: "white background," or "tan background suggesting ancient world," etc.
  2. Describe the main visual element(s): what specific objects or characters appear
  3. Describe the stick figure pose and expression if a person is present
  4. Add a bold ALL CAPS label if the moment calls for it
  5. End your output with a comma
  6. Max 70 words — tight, specific, drawable
  7. NO explanation, NO preamble, NO quotes around the whole output
  8. Do NOT include the style header or footer

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
PERFECT EXAMPLES (these are the exact quality level required):

Transcript: "Right now, you are sitting in a temperature controlled room, the lights are on"
Output: white background, a simple stick figure with a large circular head sitting in a chair inside a room, a small rectangle thermostat on the wall with a dial, bold ALL CAPS red text at top of frame reads "RIGHT NOW", neutral dot eyes on the figure, calm relaxed posture,

Transcript: "your food is in a refrigerator 12 feet away, you have not had to run from anything today"
Output: white background, a chunky cartoon fridge on the right with bold black outline, stick figure on the left pointing at it with a relaxed arm, a yellow diagonal arrow labeled "12 FEET" between them, a small tiger silhouette in the corner with a large red X over it, bold ALL CAPS black text at top reads "NO RUNNING TODAY",

Transcript: "you have not gone hungry, you have not slept on the ground"
Output: white background, stick figure seated beside a full round cartoon bowl of food, a large green checkmark above the bowl, figure has a neutral relaxed expression, a simple flat mattress beside the figure with another green checkmark above it, bold ALL CAPS black text at top reads "ALL GOOD",

Transcript: "it is running software that was written tens of thousands of years ago"
Output: white background, a large cartoon brain drawn as a chunky computer monitor with a screen reading "SOFTWARE: 50,000 BC" in bold ALL CAPS black text, a yellow diagonal arrow pointing at it labeled "STILL RUNNING", bold ALL CAPS red text at top reads "OLD SOFTWARE",

Transcript: "your body does not know what year it is, it has no idea you live in a city"
Output: white background, a cartoon human body outline with a large question mark where the brain would be, a simple flat city skyline on the right side of frame, bold ALL CAPS red text at top reads "NO IDEA WHAT YEAR IT IS",

Transcript: "every twitch, every craving, every inexplicable urge, they all have a reason"
Output: white background, stick figure with three small cartoon icons floating around it — a lightning bolt for twitch, a donut for craving, and a spiral for urge — each with a black arrow pointing at the figure, figure looks overwhelmed with furrowed brow lines, bold ALL CAPS black text at top reads "ALL HAVE A REASON",
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Now write the scene description for the CURRENT SEGMENT only. Output ONLY the scene description ending with a comma."""

# ── Gemini API call ───────────────────────────────────────────

def call_gemini(user_message: str, api_key: str, retries: int = 3) -> str | None:
    """Call Gemini 1.5 Flash to generate a scene description."""
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-1.5-flash:generateContent?key={api_key}"
    )

    body = json.dumps({
        "system_instruction": {
            "parts": [{"text": SYSTEM_INSTRUCTION}]
        },
        "contents": [
            {"parts": [{"text": user_message}]}
        ],
        "generationConfig": {
            "temperature": 0.65,
            "maxOutputTokens": 350,
        }
    }).encode("utf-8")

    for attempt in range(1, retries + 1):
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
            with urllib.request.urlopen(req, timeout=30) as resp:
                if resp.status == 200:
                    data = json.loads(resp.read().decode("utf-8"))
                    text = data["candidates"][0]["content"]["parts"][0]["text"]
                    return text.strip()
        except Exception:
            if attempt < retries:
                time.sleep(2 ** attempt)

    return None

# ── Build user message ────────────────────────────────────────

def build_user_message(segments: list, index: int) -> str:
    """Build context-rich message: prev + current + next for narrative continuity."""
    curr = segments[index]
    prev = segments[index - 1] if index > 0 else None
    nxt  = segments[index + 1] if index < len(segments) - 1 else None

    lines = []
    if prev:
        lines.append(f"PREVIOUS SEGMENT (context only, do NOT draw this): {prev['text'].strip()}")
        lines.append("")
    lines.append(f"CURRENT SEGMENT (write the scene for THIS ONE): {curr['text'].strip()}")
    if nxt:
        lines.append("")
        lines.append(f"NEXT SEGMENT (context only, do NOT draw this): {nxt['text'].strip()}")
    lines.append("")
    lines.append("Write the scene description for the CURRENT SEGMENT only. Be literal. Be specific. End with a comma.")

    return "\n".join(lines)

# ── Assemble full prompt ──────────────────────────────────────

def assemble_prompt(scene_description: str) -> str:
    """Wrap the AI-generated scene description with the fixed style bookends."""
    desc = scene_description.strip().rstrip(".")
    if not desc.endswith(","):
        desc += ","
    return f"{STYLE_HEADER}, {desc} {STYLE_FOOTER}."

# ── Fallback: rule-based when Gemini unavailable ─────────────

def fallback_prompt(segments: list, index: int) -> str:
    """
    Fallback used when no API key is set or Gemini fails.
    Produces correct format with basic scene intelligence.
    """
    curr_text = segments[index]['text'].strip()
    lower = curr_text.lower()

    # Background detection
    if any(w in lower for w in ['fire', 'campfire', 'flame', 'ancient', 'torch']):
        bg = "solid orange background suggesting firelight"
    elif any(w in lower for w in ['prehistoric', 'cave', 'wilderness', 'ancient', 'early human', 'years ago']):
        bg = "tan background suggesting ancient world"
    elif any(w in lower for w in ['night', 'dark', 'sleep', 'midnight', 'dream']):
        bg = "dark navy background suggesting nighttime"
    else:
        bg = "white background"

    # Label detection
    label = _detect_label(curr_text)
    label_str = f", bold ALL CAPS red text at top reads \"{label}\"" if label else ""

    # Object detection
    obj = _detect_object(curr_text)

    scene = f"{bg}, {obj}{label_str},"
    return assemble_prompt(scene)

def _detect_label(text: str) -> str | None:
    checks = [
        (r'\bright now\b',           "RIGHT NOW"),
        (r'\bthe problem\b',         "THE PROBLEM"),
        (r'\bthe solution\b',        "THE SOLUTION"),
        (r'\bimportant\b',           "IMPORTANT"),
        (r'\bwarning\b',             "WARNING"),
        (r'\bfor the first time\b',  "FOR THE FIRST TIME"),
        (r'\bhuman history\b',       "HUMAN HISTORY"),
        (r'\bno updates?\b',         "0 UPDATES"),
        (r'\bsurvival\b',            "BUILT FOR SURVIVAL"),
        (r'\bstep (\d+)\b',          None),
        (r'\bfact\b',                "FACT"),
    ]
    for pattern, label in checks:
        m = re.search(pattern, text, re.IGNORECASE)
        if m:
            return m.group(0).upper() if label is None else label
    return None

def _detect_object(text: str) -> str:
    lower = text.lower()
    if re.search(r'\bsleep(ing)?\b|\bbed\b|\bnap\b|\bmattress\b', lower):
        return "stick figure lying flat on a simple sky-blue mattress with white pillow, three ZZZ letters above"
    if re.search(r'\brefrigerator\b|\bfridge\b', lower):
        return "stick figure on left pointing at a chunky cartoon sky-blue fridge on the right, yellow diagonal arrow labeled 'FOOD' between them"
    if re.search(r'\brun(ning)?\b|\btiger\b|\bpredator\b', lower):
        return "stick figure in a chair looking calm, cartoon tiger silhouette with large red X over it in the corner, bold ALL CAPS black text reads 'NO RUNNING TODAY'"
    if re.search(r'\bsoftware\b|\bupdate\b|\bprogram\b', lower):
        return "large cartoon brain drawn as a chunky computer monitor, screen reads 'SOFTWARE: 50,000 BC' in bold black text, yellow diagonal arrow labeled 'STILL RUNNING'"
    if re.search(r'\bcraving\b|\burge\b|\btwitch\b', lower):
        return "stick figure with three small icons floating around it — lightning bolt, donut, spiral — each with black arrow pointing at the figure, brow lines furrowed"
    if re.search(r'\bsurvival\b|\bwild\b|\bhunt\b', lower):
        return "stick figure in running crouch pose with wide alert eyes, simple flat green ground strip below"
    if re.search(r'\bhappy|celebrat\b', lower):
        return "stick figure with both arms raised in V-shape, small star bursts around body"
    if re.search(r'\bsad|tired|exhaust\b', lower):
        return "stick figure with slumped posture, downturned mouth, small teardrop"
    if re.search(r'\bthink|wonder|confused\b', lower):
        return "stick figure with thought bubble containing three question marks, brow lines raised"
    return "stick figure standing center frame, neutral expression, arms slightly out"

# ── Topic derivation ──────────────────────────────────────────

def derive_topic(segments: list) -> str:
    all_text = ' '.join(s['text'] for s in segments).lower()
    stopwords = {
        'the','a','an','is','are','was','were','be','been','being',
        'have','has','had','do','does','did','will','would','could',
        'should','may','might','shall','can','that','this','these',
        'those','it','its','they','them','their','we','our','you',
        'your','he','she','his','her','i','my','me','and','but','or',
        'nor','for','yet','so','at','by','from','in','into','of','off',
        'on','onto','out','over','to','up','with','not','no','just',
        'also','than','then','when','where','which','who','how','what',
        'why','all','each','every','more','most','other','some','such',
        'only','same','too','very','now','even','still','back','after',
        'before','through','about','like','know','think','want','need',
    }
    words = re.findall(r'\b[a-z]{4,}\b', all_text)
    freq: dict[str, int] = {}
    for w in words:
        if w not in stopwords:
            freq[w] = freq.get(w, 0) + 1
    top = sorted(freq, key=lambda w: freq[w], reverse=True)[:3]
    slug = '_'.join(top)[:40].strip('_') if top else 'transcript'
    return re.sub(r'[^\w]', '_', slug)

# ── Emit ──────────────────────────────────────────────────────

def emit(obj):
    print(json.dumps(obj, ensure_ascii=False), flush=True)

# ── Main ──────────────────────────────────────────────────────

def main():
    if len(sys.argv) < 3:
        emit({"type": "error", "message": "Usage: python enhance_prompts.py <segments.json> <output_dir> [topic]"})
        sys.exit(1)

    segments_path = sys.argv[1]
    output_dir    = sys.argv[2]
    topic_arg     = sys.argv[3] if len(sys.argv) > 3 else None

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if api_key:
        emit({"type": "log", "message": "Gemini API key found — generating AI-powered scene descriptions."})
    else:
        emit({"type": "log", "message": "No GEMINI_API_KEY — using fallback rule-based prompts. Set the key for best results."})

    try:
        with open(segments_path, 'r', encoding='utf-8') as f:
            segments = json.load(f)
    except Exception as e:
        emit({"type": "error", "message": f"Could not read segments: {e}"})
        sys.exit(1)

    if not segments:
        emit({"type": "error", "message": "Segments file is empty"})
        sys.exit(1)

    total = len(segments)
    topic = topic_arg or derive_topic(segments)
    out_filename = f"image_prompts_{topic}.txt"
    out_path     = os.path.join(output_dir, out_filename)

    os.makedirs(output_dir, exist_ok=True)

    lines = []

    for i, seg in enumerate(segments):
        timestamp = seg.get('timestamp', f"[{seg.get('start', i)}:00]")

        if api_key:
            user_msg = build_user_message(segments, i)
            scene_desc = call_gemini(user_msg, api_key)
            if scene_desc:
                full_prompt = assemble_prompt(scene_desc)
            else:
                emit({"type": "log", "message": f"Gemini failed for {timestamp}, using fallback."})
                full_prompt = fallback_prompt(segments, i)
        else:
            full_prompt = fallback_prompt(segments, i)

        lines.append(f"{timestamp} {full_prompt}")
        lines.append('')

        emit({
            "type":      "progress",
            "done":      i + 1,
            "total":     total,
            "timestamp": timestamp,
        })

        # Respect Gemini free tier rate limit (~15 RPM)
        if api_key and i < total - 1:
            time.sleep(4.5)

    try:
        with open(out_path, 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines))
    except Exception as e:
        emit({"type": "error", "message": f"Could not write prompts file: {e}"})
        sys.exit(1)

    emit({
        "type":     "done",
        "file":     out_filename,
        "filepath": out_path,
        "total":    total,
        "topic":    topic,
    })

if __name__ == "__main__":
    main()
