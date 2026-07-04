"""Chapter parser: raw book prose -> .story.txt script for storyteller.py.

Usage:
    python parse_chapter.py chapters/chapter1.txt              # auto: LLM if available, else heuristic
    python parse_chapter.py chapters/chapter1.txt --heuristic  # force regex mode
    python parse_chapter.py chapters/chapter1.txt --out stories/chapter1.story.txt

Splits prose into narration and quoted dialogue, attributes each quote to a
speaker, and writes the Speaker:-per-line script format. Unknown speakers are
added to voices.json with an unused preset voice so the story renders
immediately.
"""
import argparse
import json
import re
import sys
import urllib.request
from pathlib import Path

BASE = "http://127.0.0.1:17493"
ROOT = Path(__file__).parent

SPEECH_VERBS = (
    # spoken attribution
    "said|asked|whispered|replied|shouted|muttered|answered|cried|called|"
    "murmured|snapped|growled|added|continued|began|warned|insisted|breathed|"
    "hissed|yelled|screamed|stammered|sighed|laughed|agreed|admitted|observed|"
    "remarked|exclaimed|repeated|announced|declared|demanded|inquired|responded|"
    # interior monologue: "…," thought Alice — attribute to the thinker, not the narrator
    "thought|wondered|mused|realised|realized|remembered|decided|pondered|"
    "reflected|reasoned|recalled|imagined|considered"
)
# Voices handed to newly discovered characters, in order (gender-mixed).
# High-graded Kokoro voices only — low-graded ones (bf_alice, bm_daniel, grade D)
# have pronunciation artifacts (spurious plurals: "wine" -> "wines").
FALLBACK_VOICES = [
    "af_bella", "am_michael", "af_heart", "am_fenrir", "af_nicole", "am_puck",
    "bf_emma", "am_eric", "af_aoede", "am_onyx", "af_kore", "am_liam",
]


def api(path, method="GET", body=None, timeout=300):
    req = urllib.request.Request(BASE + path, method=method)
    data = None
    if body is not None:
        req.add_header("Content-Type", "application/json")
        data = json.dumps(body).encode()
    with urllib.request.urlopen(req, data=data, timeout=timeout) as r:
        raw = r.read().decode()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return raw


def llm_available():
    try:
        models = api("/models/status")["models"]
        return any(m["model_name"].startswith("qwen3-") and m["downloaded"]
                   for m in models)
    except Exception:
        return False


# --------------------------- heuristic mode ---------------------------------

def split_quotes(paragraph):
    """Yield ('dialogue'|'narration', text) chunks preserving order."""
    pattern = re.compile(r'[“"]([^”"]+)[”"]')
    pos = 0
    for m in pattern.finditer(paragraph):
        before = paragraph[pos:m.start()].strip()
        if before:
            yield "narration", before
        yield "dialogue", m.group(1).strip()
        pos = m.end()
    tail = paragraph[pos:].strip()
    if tail:
        yield "narration", tail


def find_speaker(context_before, context_after):
    """Look for 'said Name' / 'Name said' near a quote."""
    name = r"([A-Z][a-z]+(?:\s[A-Z][a-z]+)?)"
    for text in (context_after, context_before):
        if not text:
            continue
        m = (re.search(rf"(?:{SPEECH_VERBS})\s+{name}", text)
             or re.search(rf"{name}\s+(?:{SPEECH_VERBS})", text))
        if m:
            return m.group(1)
    return None


def parse_heuristic(text):
    """Return list of (speaker_or_None, kind, text). Speaker None = narration."""
    events = []
    speakers_seen = []
    last_speaker = None
    for para in re.split(r"\n\s*\n", text):
        para = " ".join(para.split())
        if not para:
            continue
        chunks = list(split_quotes(para))
        for i, (kind, chunk) in enumerate(chunks):
            if kind == "narration":
                events.append((None, chunk))
                continue
            before = chunks[i - 1][1] if i > 0 and chunks[i - 1][0] == "narration" else ""
            after = chunks[i + 1][1] if i + 1 < len(chunks) and chunks[i + 1][0] == "narration" else ""
            speaker = find_speaker(before, after)
            if speaker is None:
                # unattributed quote: alternate between the last two speakers
                if len(speakers_seen) >= 2 and last_speaker:
                    others = [s for s in speakers_seen if s != last_speaker]
                    speaker = others[-1]
                else:
                    speaker = last_speaker or "Unknown"
            if speaker not in speakers_seen:
                speakers_seen.append(speaker)
            last_speaker = speaker
            events.append((speaker, chunk))
    return events


# ----------------------------- LLM mode -------------------------------------

LLM_SYSTEM = (
    "You label dialogue in fiction. Given a passage, output ONLY lines in this "
    "exact format, one per input sentence group, preserving original order and "
    "text:\n"
    "NARRATOR| <narration text>\n"
    "<CharacterName>| <spoken text without quote marks>\n"
    "Attribute every quoted span to the character who speaks it, inferring "
    "from context (said X, alternation, address terms). Use consistent "
    "character names. No commentary, no extra lines. /no_think"
)


def parse_llm(text, model_size="1.7B"):
    events = []
    paras = [" ".join(p.split()) for p in re.split(r"\n\s*\n", text) if p.strip()]
    known = []
    for n, para in enumerate(paras, 1):
        prompt = (f"Known characters so far: {', '.join(known) or 'none'}\n\n"
                  f"Passage:\n{para}")
        print(f"  LLM pass {n}/{len(paras)}...", file=sys.stderr)
        resp = api("/llm/generate", "POST", {
            "prompt": prompt, "system": LLM_SYSTEM,
            "model_size": model_size, "max_tokens": 2048, "temperature": 0.1,
        })
        out = resp.get("text", resp) if isinstance(resp, dict) else resp
        out = re.sub(r"<think>.*?</think>", "", out, flags=re.S)
        for line in out.splitlines():
            if "|" not in line:
                continue
            speaker, _, content = line.partition("|")
            speaker, content = speaker.strip(), content.strip()
            if not content:
                continue
            if speaker.upper() == "NARRATOR":
                events.append((None, content))
            else:
                if speaker not in known:
                    known.append(speaker)
                events.append((speaker, content))
    return events


# ----------------------------- output ---------------------------------------

def update_cast(speakers):
    """Ensure every speaker exists in voices.json; assign unused preset voices."""
    cfg_path = ROOT / "voices.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    used = {spec["voice"] for spec in cfg["cast"].values()}
    pool = [v for v in FALLBACK_VOICES if v not in used]
    added = []
    for s in speakers:
        if s in cfg["cast"] or s is None:
            continue
        voice = pool.pop(0) if pool else FALLBACK_VOICES[0]
        cfg["cast"][s] = {"engine": "kokoro", "voice": voice,
                          "description": f"auto-cast from chapter parse"}
        added.append((s, voice))
    if added:
        cfg_path.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
        for s, v in added:
            print(f"  cast: {s} -> {v}")
    return cfg


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("chapter", help="raw prose text file")
    ap.add_argument("--out", help="output .story.txt path")
    ap.add_argument("--heuristic", action="store_true", help="skip LLM even if available")
    ap.add_argument("--model-size", default="1.7B", choices=["0.6B", "1.7B", "4B"])
    args = ap.parse_args()

    src = Path(args.chapter)
    text = src.read_text(encoding="utf-8")
    use_llm = not args.heuristic and llm_available()
    print(f"mode: {'LLM (qwen3 ' + args.model_size + ')' if use_llm else 'heuristic'}")

    events = parse_llm(text, args.model_size) if use_llm else parse_heuristic(text)

    speakers = {s for s, _ in events if s}
    update_cast(speakers)

    out_path = Path(args.out) if args.out else ROOT / "stories" / (src.stem + ".story.txt")
    lines = [f"# auto-parsed from {src.name}"]
    for speaker, content in events:
        lines.append(f"{speaker or 'Narrator'}: {content}")
    out_path.parent.mkdir(exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {out_path} ({len(events)} lines, "
          f"{len(speakers)} character(s): {', '.join(sorted(speakers)) or 'none'})")


if __name__ == "__main__":
    main()
