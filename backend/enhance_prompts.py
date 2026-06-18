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

# ── Fixed style bookends — every prompt starts and ends with these ──
STYLE_HEADER = (
    "Hand-drawn 2D doodle cartoon animation, flat colors, bold black outlines, "
    "slightly imperfect sketchy marker lines"
)
STYLE_FOOTER = (
    "no gradients, no shadows, no textures, no photorealism, no 3D, "
    "16:9 aspect ratio, educational YouTube explainer doodle style"
)

# ── System prompt for Gemini ──────────────────────────────────
# This is the core of the whole system. It teaches Gemini to write
# prompts that match the reference whiteboard-doodle style exactly.
SYSTEM_INSTRUCTION = """You are a visual prompt writer for an educational whiteboard-doodle animation series (like Kurzgesagt, TED-Ed, or "What I've Learned" on YouTube).

Your job: given a short transcript segment (a few seconds of narration), write ONLY the middle scene-description part of an image generation prompt.

THE FIXED WRAPPER (do NOT include this in your output — it is added automatically):
  PREFIX: "Hand-drawn 2D doodle cartoon animation, flat colors, bold black outlines, slightly imperfect sketchy marker lines, "
  SUFFIX: ", no gradients, no shadows, no textures, no photorealism, no 3D, 16:9 aspect ratio, educational YouTube explainer doodle style."

YOUR OUTPUT MUST:
1. Start with the background color/setting (e.g. "white background," or "solid orange background suggesting firelight," or "tan background suggesting ancient world,")
2. Describe 1–3 specific drawable objects or characters, each with flat color, bold outline, and simple shape
3. Include a stick figure only when the narration describes a human action or reaction. The stick figure always has: large perfectly round circle head, two small dot eyes, tiny curved mouth, line body, line arms and legs, white fill, bold black outline
4. Include a bold ALL CAPS text label when the moment calls for emphasis — format: bold ALL CAPS [COLOR] text at top reads "[LABEL]"
5. Use yellow diagonal arrows with ALL CAPS labels when pointing at specific objects (e.g. "yellow diagonal arrow labeled 'ADENOSINE' pointing at the molecule")
6. Use color deliberately: green checkmark = good, red X = bad/denied, yellow = highlight/label, red = warning/emphasis, sky blue = calm/cool objects
7. Keep it tight: 1 sentence of scene description, concise, drawable

YOUR OUTPUT MUST NOT:
- Include the style header or footer (added automatically)
- Be longer than 60 words
- Use vague words like "showing", "representing", "depicting" — describe the actual drawn object
- Include gradients, shadows, textures, or realistic details
- Include any text other than what should appear as bold labels in the image

EXAMPLES OF GOOD OUTPUT (just the middle part):
- "white background, a large cartoon lightbulb centered in frame with bold ALL CAPS black label "ELECTRICITY" and a yellow diagonal arrow, stick figure beside it pointing at the bulb with a frustrated expression, bold ALL CAPS red text at top reads "NEVER DESIGNED FOR THIS","
- "solid orange background suggesting firelight and ancient night, a large cartoon campfire centered in frame with simple orange and yellow flame shapes, stick figure seated beside it with calm relaxed expression, bold ALL CAPS yellow text at top reads "DESIGNED FOR FIRELIGHT","
- "white background, split stick figure — left half with drooping tired eyes labeled "EXHAUSTED", right half with wide alert eyes labeled "WIDE AWAKE", a jagged line dividing the two halves, bold ALL CAPS red text at top reads "MIDNIGHT CONTRADICTION","
- "white background, stick figure lying flat on a simple sky-blue mattress, white pillow, three ZZZ letters above, bold ALL CAPS green text at top reads "SLEEP IS IMPORTANT","
- "white background, stick figure standing, one arm extended pointing at a large sky-blue cartoon fridge, bold yellow diagonal arrow labeled "12 FEET" between them,"

FORMAT: Output ONLY the scene description ending with a comma. No explanation, no preamble, no quotes around the whole thing."""

# ── Gemini API call ───────────────────────────────────────────

def call_gemini(prompt_text: str, api_key: str, retries: int = 3) -> str | None:
    """
    Call Gemini 1.5 Flash to generate a scene description.
    Returns the text response or None on failure.
    """
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-1.5-flash:generateContent?key={api_key}"
    )

    body = json.dumps({
        "system_instruction": {
            "parts": [{"text": SYSTEM_INSTRUCTION}]
        },
        "contents": [
            {"parts": [{"text": prompt_text}]}
        ],
        "generationConfig": {
            "temperature": 0.7,
            "maxOutputTokens": 300,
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
        except Exception as e:
            if attempt < retries:
                time.sleep(2 ** attempt)  # exponential backoff

    return None

# ── Build the user message for Gemini ────────────────────────

def build_user_message(segments: list, index: int) -> str:
    """
    Build a context-rich message for Gemini: prev + current + next segment.
    This gives the model enough context to understand the narrative flow.
    """
    curr = segments[index]
    prev = segments[index - 1] if index > 0 else None
    nxt  = segments[index + 1] if index < len(segments) - 1 else None

    lines = []

    if prev:
        lines.append(f"PREVIOUS (for context only): {prev['text'].strip()}")

    lines.append(f"CURRENT SEGMENT (write the scene for THIS): {curr['text'].strip()}")

    if nxt:
        lines.append(f"NEXT (for context only): {nxt['text'].strip()}")

    lines.append("")
    lines.append("Write the scene description for the CURRENT SEGMENT only.")

    return "\n".join(lines)

# ── Assemble the full prompt ──────────────────────────────────

def assemble_prompt(scene_description: str) -> str:
    """
    Wrap the AI-generated scene description with the fixed style bookends.
    """
    # Clean up the scene description
    desc = scene_description.strip()
    # Ensure it ends with a comma before the footer
    if not desc.endswith(","):
        desc = desc.rstrip(".") + ","

    return f"{STYLE_HEADER}, {desc} {STYLE_FOOTER}."

# ── Fallback: rule-based prompt when Gemini is unavailable ───

def fallback_prompt(segments: list, index: int) -> str:
    """
    Simple fallback used when no API key is set or Gemini fails.
    Still produces the correct format, just with less scene intelligence.
    """
    curr_text = segments[index]['text'].strip()

    # Detect background
    lower = curr_text.lower()
    if any(w in lower for w in ['fire', 'campfire', 'ancient', 'flame', 'torch']):
        bg = "solid orange background suggesting firelight and ancient night"
    elif any(w in lower for w in ['old', 'history', 'prehistoric', 'cave', 'past', 'early human']):
        bg = "tan background suggesting ancient world"
    elif any(w in lower for w in ['night', 'dark', 'sleep', 'bed', 'dream']):
        bg = "dark navy background suggesting nighttime"
    else:
        bg = "white background"

    # Detect label
    label = _detect_label(curr_text)
    label_str = ""
    if label:
        label_str = f", bold ALL CAPS red text at top reads \"{label}\""

    # Detect primary object / action
    obj = _detect_object(curr_text)

    scene = f"{bg}, {obj}{label_str},"
    return assemble_prompt(scene)

def _detect_label(text: str) -> str | None:
    LABELS = [
        (r'\bright now\b',           "RIGHT NOW"),
        (r'\bthe problem\b',         "THE PROBLEM"),
        (r'\bthe solution\b',        "THE SOLUTION"),
        (r'\bimportant\b',           "IMPORTANT"),
        (r'\bwarning\b',             "WARNING"),
        (r'\bremember\b',            "REMEMBER"),
        (r'\bfor the first time\b',  "FOR THE FIRST TIME"),
        (r'\bhuman history\b',       "HUMAN HISTORY"),
        (r'\bstep (\d+)\b',          None),   # dynamic
        (r'\bfact\b',                "FACT"),
        (r'\bstop\b',                "STOP"),
    ]
    for pattern, label in LABELS:
        m = re.search(pattern, text, re.IGNORECASE)
        if m:
            if label is None:
                return m.group(0).upper()
            return label
    return None

def _detect_object(text: str) -> str:
    lower = text.lower()
    if re.search(r'\bsleep(ing)?\b|\bbed\b|\bnap\b', lower):
        return "stick figure lying flat on a simple sky-blue mattress with white pillow, three ZZZ letters above"
    if re.search(r'\brun(ning)?\b', lower):
        return "stick figure in full running stride, leaning forward, motion lines behind"
    if re.search(r'\bsit(ting)?\b|\bchair\b', lower):
        return "stick figure seated on a simple wooden chair with armrests, legs dangling"
    if re.search(r'\bbrain\b', lower):
        return "simple cartoon brain icon: two rounded lobes with squiggly dividing line, bold black outline"
    if re.search(r'\bphone\b|\bscreen\b|\bdevice\b', lower):
        return "simple flat rectangle smartphone with bright cobalt blue glowing screen"
    if re.search(r'\beat(ing)?\b|\bfood\b|\bmeal\b', lower):
        return "stick figure holding a fork, simple white plate with round food items"
    if re.search(r'\bhappy|celebrat\b', lower):
        return "stick figure with both arms raised in V-shape, small star bursts around body"
    if re.search(r'\bsad|tired|exhaust\b', lower):
        return "stick figure with slumped posture, downturned mouth, small teardrop"
    # Generic fallback
    return "stick figure standing center frame with neutral expression, arms slightly out"

# ── Derive topic from transcript ──────────────────────────────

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
    slug = re.sub(r'[^\w]', '_', slug)
    return slug

# ── Emit helper ───────────────────────────────────────────────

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

    # API key from env
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if api_key:
        emit({"type": "log", "message": "Gemini API key found — generating AI-powered scene descriptions."})
    else:
        emit({"type": "log", "message": "No GEMINI_API_KEY set — using fallback rule-based prompts. Set the key for best results."})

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
                # Gemini failed for this segment — fall back gracefully
                emit({"type": "log", "message": f"Gemini failed for {timestamp}, using fallback."})
                full_prompt = fallback_prompt(segments, i)
        else:
            full_prompt = fallback_prompt(segments, i)

        lines.append(f"{timestamp} {full_prompt}")
        lines.append('')  # blank line between entries

        emit({
            "type":      "progress",
            "done":      i + 1,
            "total":     total,
            "timestamp": timestamp,
        })

        # Rate limiting: Gemini free tier allows ~15 RPM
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
