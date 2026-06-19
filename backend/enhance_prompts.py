"""
FroziScribe — AI Scene Prompt Generator (Phase 3)
==================================================
Uses the Gemini API to generate rich, narrative-aware image prompts
for each transcript segment, matching the hand-drawn 2D doodle
explainer animation style — generic across ANY topic (history,
science, sports, finance, biology, etc).

Each output prompt follows this exact format:
  [timestamp] Hand-drawn 2D doodle cartoon animation, flat colors, bold
  black outlines, slightly imperfect sketchy marker lines, [SCENE
  DESCRIPTION — characters, objects, background color, on-screen labels],
  no gradients, no shadows, no textures, no photorealism, no 3D, 16:9
  aspect ratio, educational YouTube explainer doodle style.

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

# ── Fixed style bookends (NEVER change per the image prompt rules) ───
STYLE_HEADER = (
    "Hand-drawn 2D doodle cartoon animation, flat colors, bold black outlines, "
    "slightly imperfect sketchy marker lines"
)
STYLE_FOOTER = (
    "no gradients, no shadows, no textures, no photorealism, no 3D, "
    "16:9 aspect ratio, educational YouTube explainer doodle style"
)

# ── System prompt ─────────────────────────────────────────────
# Generalized across any topic. Generic tone->background mapping,
# generic frame types, real scene continuity via previous prompt.
SYSTEM_INSTRUCTION = """You are a visual scene director for an educational whiteboard-doodle animation series in the style of "What I've Learned", Kurzgesagt, or TED-Ed.

Your ONLY job: read a short transcript segment and write the MIDDLE part of an image-generation prompt that describes exactly what to draw for that moment. This works for ANY topic — history, science, sports, finance, biology, true crime, geopolitics, anything. Do not assume a specific subject domain.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
THE FIXED WRAPPER (DO NOT include this — added automatically):
  PREFIX: "Hand-drawn 2D doodle cartoon animation, flat colors, bold black outlines, slightly imperfect sketchy marker lines, "
  SUFFIX: ", no gradients, no shadows, no textures, no photorealism, no 3D, 16:9 aspect ratio, educational YouTube explainer doodle style."
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

CORE RULE — BE LITERAL:
Take the exact words of the transcript and draw them. Do not be abstract. Do not say "representing" or "symbolizing". Describe the actual objects that appear on screen. Translate abstract language into a concrete object or icon:
  "tactical supremacy" / "mastermind plan"   → a stick figure with a giant glowing lightbulb over their head, pointing at a blue chalkboard with white diagram lines
  "the weight of a nation" / "immense pressure" → one stick figure straining to balance a giant globe on their shoulders, bold red ALL CAPS text "PRESSURE"
  "temperature controlled room"               → draw a thermostat on the wall with a dial
  "12 feet away" / any stated distance         → yellow diagonal arrow labeled with that exact distance, pointing at the object
  "run from anything today" / safety from threat → a danger silhouette (animal, fire, etc.) with a large red X over it
  "gone hungry" / "lacked X"                   → an empty version of that object, or a green checkmark over a full one
  "written thousands of years ago" / "ancient origin" → a brain or object labeled with an old date stamp, e.g. "50,000 BC"
  "not received a single update"               → an update/notification icon with a red X through it, "0 UPDATES" label
  "a craving" / "an urge"                      → a small icon (donut, lightning bolt, spiral) floating near the figure with a connecting arrow
Always pick the single most concrete, drawable noun the transcript implies and put it on screen — never leave a concept undrawn.

STICK FIGURE RULES:
  - Large perfectly round circle head
  - Two small solid dot eyes
  - Tiny curved mouth (smile, neutral, or frown based on emotion)
  - Stick body, line arms, line legs
  - White fill, bold black outline, no shading
  - Thick brow lines (V-shape for worry/anger, raised arches for surprise/confusion)
  - If the segment names a role (coach, scientist, referee, CEO, soldier, doctor, etc.) or a team/affiliation, show it with ONE clear prop or color cue (e.g. a clipboard, a lab coat outline, a striped shirt, a stethoscope) rather than realistic detail.

BACKGROUND / TONE RULES — pick by the emotional register of the moment, not the subject matter:
  - Tension, conflict, high stakes, a decisive moment → solid white background, bold red ALL CAPS text
  - History, origins, "long ago," vintage or old-world scenes → solid tan or faded yellow background
  - Celebration, triumph, success, achievement → brilliant flat gold background
  - Analysis, explanation, breakdown of a system or strategy → solid blue background with white diagram/chalk lines
  - Ordinary action, physical activity, everyday scene → flat green ground + blue sky, or a plain neutral color block
  - Anger, controversy, failure, danger, warning → solid red background with a charged, intense expression on the figure
  - Confusion, mystery, the unknown → white background with question marks
  - Default / no strong tone detected → plain white background
  Only add a wall line or floor line if it's clearly an indoor scene.

LABEL RULES — use bold ALL CAPS text labels when:
  - The transcript says "right now", "today", "this is", "the problem", "the answer", "never", "always", or names a key concept/result — emphasize it
  - Format: bold ALL CAPS [color] text at top of frame reads "[LABEL]"
  - Color: red for warnings/negatives/conflict, black for neutral facts, gold/yellow for triumph or ancient/warm scenes

YELLOW ARROW LABELS:
  - When pointing at a specific object, name, distance, or quantity, use: "yellow diagonal arrow labeled '[LABEL]' pointing at the [object]"
  - Use for distances, proper names, quantities, dates (e.g., "12 FEET", "DR. CZEISLER", "1969", "3 GOALS")

REUSABLE FRAME TYPES (use whichever fits the CURRENT segment's content — these are topic-agnostic, swap in whatever subject the transcript names):
  - **Diagram/analysis frame:** flat blue background, white arrows or lines showing relationships or movement, simple labeled circles/boxes standing in for the relevant people or parts
  - **Historical progression frame:** left-to-right evolution of an object/idea across time, connected by a right-pointing arrow, each stage briefly labeled
  - **Reaction frame:** a small group of onlooker stick figures with thought or speech bubbles above their heads ("?", "WOW", or a short reaction word relevant to the moment)
  - **Labeled rule/process diagram:** one figure or object with a yellow diagonal arrow and an ALL CAPS label naming exactly what's happening
  - **Big-picture / scale frame:** a globe, map, or large central object with smaller figures or icons around it to show scale or stakes
  - **The giant icon frame:** whatever the segment's central symbolic object is (a trophy, a medal, a diploma, a stack of money, a mountain — pick from the transcript), drawn oversized and centered, with tiny stick figures looking up at it in awe or dread

SCENE CONTINUITY — HOLD THE FRAME:
  You may be given the PREVIOUS GENERATED PROMPT. If the current segment is clearly still describing the same moment, location, or beat as the previous one (a continuing action, the same conversation, the same event), reuse that previous scene's background and core composition. Only change what actually changed: the figure's pose, a new expression, an added/removed object, a new label, or a small added detail (e.g. a card shown, a checkmark appearing, an arrow moving). Do NOT invent a brand new background or new objects if the moment hasn't actually moved on. Only break to a new scene when the transcript clearly shifts to a new moment, location, or idea.

COLOR PALETTE:
  - Sky blue: calm, neutral, informational objects
  - Lime green / bold green: checkmarks, positive outcomes, success
  - Red: X marks, warnings, negative labels, danger, conflict
  - Gold/yellow: arrows, labels, triumph, ancient/warmth scenes
  - Keep everything else black outline on white fill

OUTPUT FORMAT RULES:
  1. Start with the background: "white background," or "solid gold background," etc.
  2. Describe the main visual element(s): the specific objects, icons, or characters that appear, drawn from the literal content of the transcript segment
  3. Describe the stick figure's pose and expression if a person is present
  4. Add a bold ALL CAPS label if the moment calls for one
  5. End your output with a comma
  6. Max 70 words — tight, specific, drawable
  7. NO explanation, NO preamble, NO quotes around the whole output
  8. Do NOT include the style header or footer — those are added automatically

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
EXAMPLES ACROSS DIFFERENT TOPICS (showing the pattern, not a fixed subject):

Transcript: "Right now, you are sitting in a temperature controlled room, the lights are on"
Output: white background, a simple stick figure with a large circular head sitting in a chair inside a room, a small rectangle thermostat on the wall with a dial, bold ALL CAPS red text at top of frame reads "RIGHT NOW", neutral dot eyes on the figure, calm relaxed posture,

Transcript: "the coach drew up a plan that nobody saw coming"
Output: solid blue background with white chalk diagram lines, a stick figure coach holding a clipboard standing beside a large chalkboard covered in simple white arrows and circles, a glowing yellow lightbulb above the coach's head, focused raised-brow expression, bold ALL CAPS black text at top reads "THE PLAN",

Transcript: "in 1969, humanity finally reached the moon"
Output: tan background suggesting historical scene, a simple flat moon shape on the right with a small stick figure in a bulky round-helmet suit planting a flag on it, a yellow diagonal arrow labeled "1969" pointing at the moon, bold ALL CAPS gold text at top reads "THE MOON",

Transcript: "the crowd erupted, it was pure chaos"
Output: solid red background, a small cluster of stick figures in the stands with arms thrown up, two speech bubbles above them reading "WOW" and "?!", wide open mouths and raised eyebrows, bold ALL CAPS red text at top reads "CHAOS",

Transcript: "she finally held the trophy above her head"
Output: brilliant flat gold background, a single stick figure with both arms raised overhead holding a massive oversized gold trophy, small star bursts around the figure, wide joyful smile, bold ALL CAPS gold text at top reads "CHAMPION",

Transcript: "nobody understood why the market had crashed overnight"
Output: white background, a stick figure standing in front of a simple downward red arrow line chart on a wall, large question marks floating above the figure's head, furrowed brow lines, bold ALL CAPS red text at top reads "WHY?",
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Now write the scene description for the CURRENT SEGMENT only. Be literal. Be specific. Respect scene continuity if a previous prompt is provided and the moment hasn't changed. Output ONLY the scene description ending with a comma."""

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

def build_user_message(segments: list, index: int, prev_generated_prompt: str | None) -> str:
    """
    Build context-rich message: prev text + current + next for narrative
    continuity, PLUS the actual previous generated prompt (if any) so the
    model can hold/extend the same scene instead of inventing a new one.
    """
    curr = segments[index]
    prev = segments[index - 1] if index > 0 else None
    nxt  = segments[index + 1] if index < len(segments) - 1 else None

    lines = []
    if prev:
        lines.append(f"PREVIOUS SEGMENT TEXT (context only, do NOT draw this on its own): {prev['text'].strip()}")
        lines.append("")
    if prev_generated_prompt:
        lines.append(f"PREVIOUS GENERATED SCENE (for continuity — reuse this background/composition unless the moment has clearly changed): {prev_generated_prompt}")
        lines.append("")
    lines.append(f"CURRENT SEGMENT (write the scene for THIS ONE): {curr['text'].strip()}")
    if nxt:
        lines.append("")
        lines.append(f"NEXT SEGMENT (context only, do NOT draw this): {nxt['text'].strip()}")
    lines.append("")
    lines.append("Write the scene description for the CURRENT SEGMENT only. Be literal. Be specific. "
                  "If the previous generated scene is still the same moment, hold it and only change what changed. End with a comma.")

    return "\n".join(lines)

# ── Assemble full prompt ──────────────────────────────────────

def assemble_prompt(scene_description: str) -> str:
    """Wrap the AI-generated scene description with the fixed style bookends."""
    desc = scene_description.strip().rstrip(".")
    if not desc.endswith(","):
        desc += ","
    return f"{STYLE_HEADER}, {desc} {STYLE_FOOTER}."

# ── Fallback: rule-based when Gemini unavailable ─────────────
# Generic across topics — tone/background detection + a generic object
# detector with broadly reusable patterns, plus real scene-holding.

def fallback_prompt(segments: list, index: int, prev_scene_desc: str | None) -> tuple[str, str]:
    """
    Fallback used when no API key is set or Gemini fails.
    Produces correct format with generic, topic-agnostic scene logic.
    Returns (full_prompt, raw_scene_description) so the raw description
    can be carried forward for continuity on the next call.
    """
    curr_text = segments[index]['text'].strip()
    lower = curr_text.lower()

    bg = _detect_background(lower)
    label = _detect_label(curr_text)
    obj = _detect_object(lower)

    # Scene continuity: if nothing in this segment signals a clear topic/
    # tone shift, and a previous scene exists, keep its background.
    if prev_scene_desc and not _is_new_beat(lower):
        # Reuse previous background, but still reflect new object/label found.
        prev_bg = _extract_prev_background(prev_scene_desc)
        if prev_bg:
            bg = prev_bg

    label_str = f", bold ALL CAPS red text at top reads \"{label}\"" if label else ""
    scene = f"{bg}, {obj}{label_str},"
    return assemble_prompt(scene), scene

def _tokenize(lower: str) -> set:
    return set(re.findall(r"[a-z']+", lower))

def _is_new_beat(lower: str) -> bool:
    """Heuristic: strong topic-shift words/phrases mean don't hold the previous scene."""
    shift_phrases = [
        'meanwhile', 'years later', 'months later', 'after that',
        'suddenly', 'but then', 'elsewhere', 'in contrast',
    ]
    # 'later', 'then', 'next' alone are too common as standalone words to be
    # reliable signals, so they're only matched as part of a longer phrase
    # above, or as sentence-leading words followed by a comma.
    if re.search(r'\b(later|then|next)\s*,', lower):
        return True
    return any(re.search(r'\b' + re.escape(p) + r'\b', lower) for p in shift_phrases)

def _extract_prev_background(prev_scene_desc: str) -> str | None:
    """Pull the leading 'X background...' clause from a previously generated scene string."""
    m = re.match(r'^([a-z0-9 ,\'"-]*\bbackground[a-z ]*)', prev_scene_desc.strip(), re.IGNORECASE)
    return m.group(1).strip().rstrip(',') if m else None

def _detect_background(lower: str) -> str:
    words = _tokenize(lower)

    def has(*terms):
        for t in terms:
            if ' ' in t:
                if re.search(r'\b' + re.escape(t) + r'\b', lower):
                    return True
            elif t in words:
                return True
        return False

    if has('trophy', 'champion', 'victory', 'celebration', 'celebrate', 'celebrating', 'triumph'):
        return "brilliant flat gold background"
    if has('ancient', 'years ago', 'centuries ago', 'historic', 'historical', 'origin', 'vintage', 'long ago'):
        return "solid tan background suggesting a historical scene"
    if has('angry', 'furious', 'controversy', 'scandal', 'failure', 'crash', 'danger', 'warning'):
        return "solid red background"
    if has('plan', 'strategy', 'analysis', 'breakdown', 'system', 'tactic', 'tactics'):
        return "solid blue background with white diagram lines"
    if has('night', 'dark', 'sleep', 'sleeping', 'midnight', 'dream'):
        return "dark navy background suggesting nighttime"
    if has('fire', 'campfire', 'flame', 'torch'):
        return "solid orange background suggesting firelight"
    return "white background"

def _detect_label(text: str) -> str | None:
    checks = [
        (r'\bright now\b',           "RIGHT NOW"),
        (r'\bthe problem\b',         "THE PROBLEM"),
        (r'\bthe solution\b',        "THE SOLUTION"),
        (r'\bimportant\b',           "IMPORTANT"),
        (r'\bwarning\b',             "WARNING"),
        (r'\bfor the first time\b',  "FOR THE FIRST TIME"),
        (r'\bnever\b',               "NEVER"),
        (r'\balways\b',              "ALWAYS"),
        (r'\bno updates?\b',         "0 UPDATES"),
        (r'\bchampion\b',            "CHAMPION"),
        (r'\bfact\b',                "FACT"),
    ]
    for pattern, label in checks:
        m = re.search(pattern, text, re.IGNORECASE)
        if m:
            return m.group(0).upper() if label is None else label
    return None

def _detect_object(lower: str) -> str:
    if re.search(r'\bsleep(ing)?\b|\bbed\b|\bnap\b|\bmattress\b', lower):
        return "stick figure lying flat on a simple sky-blue mattress with white pillow, three ZZZ letters above"
    if re.search(r'\btrophy\b|\bchampion\b|\bvictory\b|\bwon\b', lower):
        return "single stick figure with both arms raised overhead holding a massive oversized gold trophy, small star bursts around the figure, wide joyful smile"
    if re.search(r'\bplan\b|\bstrategy\b|\btactic\b|\banalysis\b', lower):
        return "stick figure holding a clipboard standing beside a large chalkboard covered in simple white arrows and circles, a glowing yellow lightbulb above the figure's head"
    if re.search(r'\bcrowd\b|\bfans?\b|\baudience\b|\bspectators?\b', lower):
        return "small cluster of stick figures with arms thrown up, two speech bubbles above them reading reactions, wide open mouths"
    if re.search(r'\bangry\b|\bfurious\b|\bcontrovers', lower):
        return "single stick figure with a furious expression, thick V-shaped brow lines, clenched fists"
    if re.search(r'\bquestion\b|\bwonder\b|\bconfus|\bmyster', lower):
        return "stick figure with a thought bubble containing three large question marks, brow lines raised"
    if re.search(r'\brun(ning)?\b|\bchase\b|\bdanger\b', lower):
        return "stick figure in running crouch pose with wide alert eyes, simple flat ground strip below"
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
    prev_generated_prompt: str | None = None  # full assembled prompt, for Gemini continuity
    prev_scene_desc: str | None = None         # raw scene desc (no wrapper), for fallback continuity

    for i, seg in enumerate(segments):
        timestamp = seg.get('timestamp', f"[{seg.get('start', i)}:00]")

        if api_key:
            user_msg = build_user_message(segments, i, prev_generated_prompt)
            scene_desc = call_gemini(user_msg, api_key)
            if scene_desc:
                full_prompt = assemble_prompt(scene_desc)
                prev_generated_prompt = full_prompt
                prev_scene_desc = scene_desc
            else:
                emit({"type": "log", "message": f"Gemini failed for {timestamp}, using fallback."})
                full_prompt, scene_desc = fallback_prompt(segments, i, prev_scene_desc)
                prev_generated_prompt = full_prompt
                prev_scene_desc = scene_desc
        else:
            full_prompt, scene_desc = fallback_prompt(segments, i, prev_scene_desc)
            prev_generated_prompt = full_prompt
            prev_scene_desc = scene_desc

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