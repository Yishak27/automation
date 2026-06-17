"""
FroziScribe — Scene Prompt Enhancement Engine (Phase 3)
=======================================================
Middleware between transcript and image generation.

Responsibilities:
  - Read transcript segments (JSON)
  - Analyze narrative context (prev + current + next)
  - Apply visual translation rules
  - Enforce character consistency (same stick figure throughout)
  - Enforce scene continuity (evolve rather than reset every scene)
  - Output: /output/image_prompts_[topic].txt

Does NOT generate images. Only produces prompts.

Usage (called by Node.js):
  python enhance_prompts.py <segments_json_path> <output_dir> [topic]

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

# ── Character reference (reused in every prompt) ──────────────
CHARACTER_REF = (
    "simple stick figure character with a large perfectly circular head, "
    "two small dot eyes, tiny simple mouth, stick body with line arms and legs, "
    "bold black outline, white filled body"
)

# ── Fixed style suffix appended to every prompt ───────────────
STYLE_CORE = (
    "hand-drawn 2D doodle cartoon animation style, "
    "flat colors only, bold thick black outlines, "
    "slightly imperfect sketchy marker line quality, "
    "pure white background, "
    "minimal color palette (muted blue, warm grey, accent red or yellow only), "
    "educational YouTube explainer doodle style, "
    "16:9 aspect ratio, "
    "no gradients, no shadows, no textures, no photorealism, "
    "no 3D rendering, no realistic art style, no anime, no Disney style, "
    "no polished vector art, no complex backgrounds, no text unless specified"
)

# ── Visual translation dictionary ─────────────────────────────
# Maps abstract concepts → concrete visual descriptions
VISUAL_TRANSLATIONS = [
    # Time / scale
    (r'\bmillions? of years?\b',        'large hourglass with label "MILLIONS OF YEARS" in bold ALL CAPS red text'),
    (r'\bthousands? of years?\b',       'timeline arrow spanning left to right labeled "THOUSANDS OF YEARS"'),
    (r'\bhundreds? of years?\b',        'old scroll or calendar labeled "HUNDREDS OF YEARS"'),
    (r'\ball of (human )?history\b',    'long horizontal timeline arrow with primitive human on left and modern human on right'),
    (r'\bevolution\b',                   'left-to-right progression showing simple creature evolving to modern human with arrow'),
    (r'\bfor the first time\b',         'bold ALL CAPS red text "FOR THE FIRST TIME" above the scene'),

    # Mental / cognitive
    (r'\bbrain\b',                       'simple drawn brain icon with bold outline'),
    (r'\bcan\'?t tell the difference\b','confused stick figure with question marks, two identical objects side by side'),
    (r'\bdon\'?t (even )?know\b',       'stick figure with large question mark above head'),
    (r'\bthink(s|ing)?\b',              'thought bubble above stick figure head'),
    (r'\bfeel(s|ing)?\b',               'small emotion lines radiating from stick figure chest area'),
    (r'\bmemory\b',                      'stick figure with thought bubble containing a small filmstrip icon'),
    (r'\bconfused?\b',                   'stick figure with spiral eyes and question marks floating around head'),

    # Emotion
    (r'\bhappy|happiness\b',             'stick figure with wide curved smile and small radiant lines around body'),
    (r'\bsad|sadness\b',                 'stick figure with downturned mouth and small tear drop'),
    (r'\bfear|afraid|scared\b',          'stick figure with wide open circle eyes and small shaking lines'),
    (r'\bangry|anger\b',                 'stick figure with furrowed brow lines and red face tint'),
    (r'\blone(ly|liness)\b',             'single small stick figure in center of wide empty white space'),

    # Danger / warning
    (r'\bdanger(ous)?\b',               'bold red triangle warning symbol with exclamation mark'),
    (r'\bdead|death|die(d|s)?\b',       'simple skull and crossbones icon in bold black outline'),
    (r'\bkill(ed|s|ing)?\b',            'bold red X symbol'),
    (r'\bwar\b',                          'two stick figure groups facing each other with a bold red line dividing them'),
    (r'\bpain\b',                         'stick figure holding injured area with small red star burst'),

    # Society / people
    (r'\beveryone\b',                    'crowd of small identical stick figures arranged in rows'),
    (r'\bno one\b',                       'completely empty white scene with only floor line'),
    (r'\bgovernment\b',                   'simple building with columns and a flag on top'),
    (r'\bsociet(y|ies)\b',               'group of diverse stick figures standing together'),
    (r'\bfamil(y|ies)\b',               'two taller stick figures and one shorter stick figure standing together'),
    (r'\bchildren|kids\b',               'two small stick figures with oversized round heads'),

    # Money / economy
    (r'\bmoney\b',                        'simple paper bill icon with dollar sign'),
    (r'\brich\b',                          'stick figure with top hat and money bags'),
    (r'\bpoor\b',                          'stick figure with torn clothes and empty pockets'),
    (r'\beconom(y|ic)\b',               'simple bar chart with up arrow'),

    # Science / nature
    (r'\bplanet\b',                       'simple circle with ring around it representing a planet'),
    (r'\bearth\b',                         'simple globe circle with rough land mass outlines'),
    (r'\bsun\b',                           'simple circle with radiating lines around it'),
    (r'\btemperature\b',                  'simple thermometer icon'),
    (r'\bwater\b',                         'simple wavy blue lines'),
    (r'\bfire\b',                          'simple orange and red flame shape'),
    (r'\benerg(y|ies)\b',               'lightning bolt symbol in yellow with black outline'),

    # Actions
    (r'\bwalking?|walk(ed|s)?\b',       'stick figure mid-stride with one leg forward'),
    (r'\brunning?\b',                     'stick figure leaning forward with legs spread in running pose'),
    (r'\bsitting?\b',                     'stick figure seated on a simple chair'),
    (r'\bsleeping?\b',                    'stick figure lying horizontal with "zzz" above head'),
    (r'\bworking?\b',                     'stick figure at a simple desk with papers'),
    (r'\btalking?|speaking?\b',         'stick figure with small speech bubble'),
    (r'\blooking?\b',                     'stick figure with hand above eyes as visor'),
]

# ── Helpers ───────────────────────────────────────────────────

def emit(obj):
    print(json.dumps(obj, ensure_ascii=False), flush=True)

def slugify(text):
    """Turn a phrase into a filename-safe slug."""
    text = text.lower().strip()
    text = re.sub(r'[^\w\s-]', '', text)
    text = re.sub(r'[\s_-]+', '_', text)
    return text[:40].strip('_')

def apply_visual_translations(text):
    """
    Scan text for abstract concepts and return a list of visual
    description additions. Does not replace the text itself.
    """
    additions = []
    lower = text.lower()
    for pattern, visual in VISUAL_TRANSLATIONS:
        if re.search(pattern, lower):
            additions.append(visual)
    return additions

def detect_key_labels(text):
    """
    Find words/phrases that should become bold ALL CAPS red text labels.
    Returns list of label strings.
    """
    labels = []
    # Short, punchy phrases (2–3 words) that are thesis statements
    patterns = [
        r'\bright now\b',
        r'\bthe truth\b',
        r'\bthe problem\b',
        r'\bthe answer\b',
        r'\bthe solution\b',
        r'\bwhy\b',
        r'\bhow\b',
        r'\bwhat if\b',
        r'\bthe real\b',
        r'\bnormal\b',
        r'\bnot normal\b',
        r'\bhuman history\b',
        r'\bfact\b',
        r'\bwarning\b',
    ]
    for p in patterns:
        m = re.search(p, text, re.IGNORECASE)
        if m:
            labels.append(m.group(0).upper())
    return labels[:1]  # max 1 label per scene to avoid clutter

def is_same_scene(prev_text, curr_text):
    """
    Heuristic: if the two segments share significant vocabulary,
    treat them as the same continuing scene.
    """
    if not prev_text:
        return False
    prev_words = set(re.findall(r'\b\w{4,}\b', prev_text.lower()))
    curr_words = set(re.findall(r'\b\w{4,}\b', curr_text.lower()))
    if not prev_words or not curr_words:
        return False
    overlap = len(prev_words & curr_words) / min(len(prev_words), len(curr_words))
    return overlap >= 0.35

def infer_environment(text):
    """Infer a simple background environment from text."""
    lower = text.lower()
    if any(w in lower for w in ['room', 'house', 'home', 'inside', 'indoor', 'wall', 'chair', 'desk', 'bed']):
        return "simple indoor room with a single wall line visible on the left, floor line at the bottom"
    if any(w in lower for w in ['office', 'work', 'meeting', 'computer']):
        return "minimal office environment, desk outline visible"
    if any(w in lower for w in ['street', 'city', 'outside', 'outdoor', 'road', 'walk']):
        return "minimal outdoor scene with a simple horizon line"
    if any(w in lower for w in ['school', 'class', 'learn', 'teach', 'student']):
        return "minimal classroom, simple chalkboard outline in background"
    if any(w in lower for w in ['hospital', 'doctor', 'medical', 'health']):
        return "minimal clinical white room"
    return "pure white background with only a simple floor ground line"

def build_scene_prompt(segments, index):
    """
    Core function: turn one transcript segment into a full visual prompt.
    Uses prev + current + next for context.
    """
    curr       = segments[index]
    curr_text  = curr['text'].strip()
    timestamp  = curr.get('timestamp', f"[{curr.get('start', 0)}:00]")
    prev_text  = segments[index - 1]['text'].strip() if index > 0 else ''
    next_text  = segments[index + 1]['text'].strip() if index < len(segments) - 1 else ''
    same_scene = is_same_scene(prev_text, curr_text)

    # ── Visual elements ──────────────────────────────────────
    visuals    = apply_visual_translations(curr_text)
    # Add context from surrounding segments too
    if prev_text:
        visuals += apply_visual_translations(prev_text)
    if next_text:
        visuals += apply_visual_translations(next_text)
    # Deduplicate while preserving order
    seen = set()
    unique_visuals = []
    for v in visuals:
        if v not in seen:
            seen.add(v)
            unique_visuals.append(v)
    visuals = unique_visuals[:3]  # max 3 visual elements per scene

    # ── Labels ───────────────────────────────────────────────
    labels = detect_key_labels(curr_text)

    # ── Environment ──────────────────────────────────────────
    environment = infer_environment(curr_text + ' ' + prev_text)

    # ── Build prompt parts ────────────────────────────────────
    parts = [STYLE_CORE]

    # Character
    parts.append(f"the main character is a {CHARACTER_REF}")

    # Continuity vs new scene
    if same_scene and index > 0:
        parts.append(
            "same scene continuing from the previous frame, "
            "same character position and environment, "
            "only expression or one visual element changes"
        )
    else:
        parts.append(f"{environment}")

    # Scene action / subject — the core of this segment
    parts.append(f"scene depicts: {curr_text}")

    # Visual translations
    if visuals:
        parts.append("visual elements include: " + ", ".join(visuals))

    # Labels / text overlays
    if labels:
        label_str = ", ".join(f'bold ALL CAPS red text reading "{lb}"' for lb in labels)
        parts.append(f"text overlay: {label_str} positioned at the top of the frame")

    # Always end with character ref for consistency
    parts.append(f"character consistency: {CHARACTER_REF} must match all other frames")

    return ", ".join(parts)

# ── Derive topic from transcript ──────────────────────────────

def derive_topic(segments):
    """Extract a short topic slug from the most common content words."""
    all_text = ' '.join(s['text'] for s in segments).lower()
    # Remove stopwords
    stopwords = {
        'the','a','an','is','are','was','were','be','been','being',
        'have','has','had','do','does','did','will','would','could',
        'should','may','might','shall','can','need','dare','ought',
        'that','this','these','those','it','its','they','them','their',
        'we','our','you','your','he','she','his','her','i','my','me',
        'and','but','or','nor','for','yet','so','at','by','from','in',
        'into','of','off','on','onto','out','over','to','up','with',
        'not','no','just','also','than','then','when','where','which',
        'who','whom','how','what','why','all','each','every','more',
        'most','other','some','such','only','same','too','very','now',
        'even','still','back','through','after','before'
    }
    words = re.findall(r'\b[a-z]{4,}\b', all_text)
    freq  = {}
    for w in words:
        if w not in stopwords:
            freq[w] = freq.get(w, 0) + 1
    top = sorted(freq, key=lambda w: freq[w], reverse=True)[:3]
    return slugify('_'.join(top)) if top else 'transcript'

# ── Main ──────────────────────────────────────────────────────

def main():
    if len(sys.argv) < 3:
        emit({"type": "error", "message": "Usage: python enhance_prompts.py <segments.json> <output_dir> [topic]"})
        sys.exit(1)

    segments_path = sys.argv[1]
    output_dir    = sys.argv[2]
    topic_arg     = sys.argv[3] if len(sys.argv) > 3 else None

    # Load segments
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
        prompt    = build_scene_prompt(segments, i)

        lines.append(f"{timestamp} {prompt}")
        lines.append('')  # blank line between entries

        emit({
            "type":      "progress",
            "done":      i + 1,
            "total":     total,
            "timestamp": timestamp,
        })

    # Write file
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
