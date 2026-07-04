"""Core storytelling engine: prose -> attributed script -> multi-voice audio + ambience.

Importable, callable from the web server. Reuses the logic proven in the CLI
scripts (parse_chapter.py, storyteller.py) but with progress callbacks and no
global state. Talks to the local Voicebox API and ffmpeg.
"""
from __future__ import annotations

import json
import re
import subprocess
import time
import urllib.request
import urllib.error
from dataclasses import dataclass, field
from pathlib import Path

BASE = "http://127.0.0.1:17493"

GAP_AFTER_LINE = 0.4
AMBIENCE_VOLUME = 0.35
AMBIENCE_FADE = 2.0
LEAD_IN = 1.0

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

# Preset voices offered to auto-cast new characters (gender-mixed, distinct).
# Restricted to Kokoro's higher-graded voices — the low-graded ones (e.g. bf_alice,
# bm_daniel, grade D) have pronunciation artifacts such as spurious plurals
# ("wine" -> "wines", "table" -> "tables"). Only A/B/C+ grade voices are listed.
FALLBACK_VOICES = [
    "af_bella", "am_michael", "af_heart", "am_fenrir", "af_nicole", "am_puck",
    "bf_emma", "am_eric", "af_aoede", "am_onyx", "af_kore", "am_liam",
]
# Voices known to produce artifacts; auto-cast avoids these (users may still pick them).
LOW_QUALITY_VOICES = {
    "bf_alice", "bm_daniel", "bm_lewis", "af_jessica", "af_river",
    "ef_dora", "em_alex", "am_santa", "em_santa",
}
NARRATOR_VOICE = "am_michael"


# --------------------------------------------------------------------------- #
# Voicebox API helpers
# --------------------------------------------------------------------------- #

def api(path: str, method: str = "GET", body=None, timeout: int = 300):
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


def voicebox_up() -> bool:
    try:
        return api("/health", timeout=5).get("status") == "healthy"
    except Exception:
        return False


def list_preset_voices(engine: str = "kokoro") -> list[dict]:
    try:
        return api(f"/profiles/presets/{engine}", timeout=30).get("voices", [])
    except Exception:
        return []


def llm_available() -> bool:
    try:
        return any(m["model_name"].startswith("qwen3-") and m["downloaded"]
                   for m in api("/models/status")["models"])
    except Exception:
        return False


# --------------------------------------------------------------------------- #
# Parsing prose -> script events
# --------------------------------------------------------------------------- #

@dataclass
class Line:
    speaker: str | None   # None => narration
    text: str


def _split_quotes(paragraph: str):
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


def _find_speaker(before: str, after: str):
    name = r"([A-Z][a-z]+(?:\s[A-Z][a-z]+)?)"
    for text in (after, before):
        if not text:
            continue
        m = (re.search(rf"(?:{SPEECH_VERBS})\s+{name}", text)
             or re.search(rf"{name}\s+(?:{SPEECH_VERBS})", text))
        if m:
            return m.group(1)
    return None


def parse_heuristic(text: str) -> list[Line]:
    events: list[Line] = []
    seen: list[str] = []
    last: str | None = None
    for para in re.split(r"\n\s*\n", text):
        para = " ".join(para.split())
        if not para:
            continue
        chunks = list(_split_quotes(para))
        for i, (kind, chunk) in enumerate(chunks):
            if kind == "narration":
                events.append(Line(None, chunk))
                continue
            before = chunks[i - 1][1] if i > 0 and chunks[i - 1][0] == "narration" else ""
            after = chunks[i + 1][1] if i + 1 < len(chunks) and chunks[i + 1][0] == "narration" else ""
            speaker = _find_speaker(before, after)
            if speaker is None:
                if len(seen) >= 2 and last:
                    speaker = [s for s in seen if s != last][-1]
                else:
                    speaker = last or "Unknown"
            if speaker not in seen:
                seen.append(speaker)
            last = speaker
            events.append(Line(speaker, chunk))
    return events


LLM_SYSTEM = (
    "You label dialogue in fiction. Given a passage, output ONLY lines in this "
    "exact format, preserving original order and wording:\n"
    "NARRATOR| <narration>\n<CharacterName>| <spoken text without quotes>\n"
    "Attribute every quoted span to its speaker from context. Use consistent "
    "names. No commentary. /no_think"
)


def parse_llm(text: str, model_size: str = "1.7B") -> list[Line]:
    events: list[Line] = []
    known: list[str] = []
    paras = [" ".join(p.split()) for p in re.split(r"\n\s*\n", text) if p.strip()]
    for para in paras:
        prompt = f"Known characters so far: {', '.join(known) or 'none'}\n\nPassage:\n{para}"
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
                events.append(Line(None, content))
            else:
                if speaker not in known:
                    known.append(speaker)
                events.append(Line(speaker, content))
    return events or parse_heuristic(text)


def parse_prose(text: str, use_llm: bool | None = None, model_size: str = "1.7B") -> list[Line]:
    if use_llm is None:
        use_llm = llm_available()
    return parse_llm(text, model_size) if use_llm else parse_heuristic(text)


def characters_in(lines: list[Line]) -> list[str]:
    seen: list[str] = []
    for ln in lines:
        if ln.speaker and ln.speaker not in seen:
            seen.append(ln.speaker)
    return seen


def auto_cast(characters: list[str]) -> dict[str, dict]:
    """Assign each character a distinct preset voice. Returns name -> spec."""
    cast: dict[str, dict] = {}
    pool = list(FALLBACK_VOICES)
    for i, name in enumerate(characters):
        voice = pool[i % len(pool)]
        cast[name] = {"engine": "kokoro", "voice": voice}
    return cast


# --------------------------------------------------------------------------- #
# Voice profiles + generation
# --------------------------------------------------------------------------- #

def ensure_profile(name: str, spec: dict) -> str:
    """Return a Voicebox profile id for this character, creating one if needed."""
    existing = {p["name"]: p for p in api("/profiles")}
    key = f"web::{name}"
    if key in existing:
        return existing[key]["id"]
    prof = api("/profiles", "POST", {
        "name": key,
        "description": f"{name} ({spec['voice']})",
        "language": "en",
        "voice_type": "preset",
        "preset_engine": spec.get("engine", "kokoro"),
        "preset_voice_id": spec["voice"],
        "default_engine": spec.get("engine", "kokoro"),
    })
    return prof["id"]


def generate_line(profile_id: str, text: str, engine: str, timeout: int = 900):
    """Submit one line, poll to completion, return (generation_id, duration)."""
    gen = api("/generate", "POST", {
        "profile_id": profile_id, "text": text, "language": "en", "engine": engine,
    })
    gen_id = gen["id"]
    deadline = time.time() + timeout
    while time.time() < deadline:
        raw = api(f"/generate/{gen_id}/status")
        m = re.search(r"data:\s*(\{.*?\})", raw if isinstance(raw, str) else "")
        st = json.loads(m.group(1)) if m else raw
        if st["status"] == "completed":
            return gen_id, st["duration"]
        if st["status"] not in ("generating", "pending", "queued"):
            raise RuntimeError(f"generation failed: {st.get('error')}")
        time.sleep(1.0)
    raise TimeoutError("generation timed out")


def download_audio(gen_id: str, dest: Path):
    urllib.request.urlretrieve(f"{BASE}/audio/{gen_id}", dest)


# --------------------------------------------------------------------------- #
# Mixing
# --------------------------------------------------------------------------- #

def _probe_duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(path)], capture_output=True, text=True)
    try:
        return float(out.stdout.strip())
    except ValueError:
        return 0.0


def mix_scene(clips: list[tuple[Path, float, float]],
              ambiences: list[tuple[Path, float, float]],
              out_path: Path):
    """clips: (path, start_s, volume). ambiences: (path, start_s, end_s)."""
    inputs: list[str] = []
    filters: list[str] = []
    labels: list[str] = []
    idx = 0
    for path, start, vol in clips:
        inputs += ["-i", str(path)]
        f = f"[{idx}:a]adelay={int(start * 1000)}:all=1"
        if vol != 1.0:
            f += f",volume={vol}"
        f += f",aresample=44100,aformat=channel_layouts=stereo[s{idx}]"
        filters.append(f)
        labels.append(f"[s{idx}]")
        idx += 1
    for path, start, end in ambiences:
        inputs += ["-stream_loop", "-1", "-i", str(path)]
        dur = max(0.1, end - start)
        fade_out = max(0.0, dur - AMBIENCE_FADE)
        filters.append(
            f"[{idx}:a]atrim=0:{dur:.3f},afade=t=in:d={AMBIENCE_FADE},"
            f"afade=t=out:st={fade_out:.3f}:d={AMBIENCE_FADE},volume={AMBIENCE_VOLUME},"
            f"adelay={int(start * 1000)}:all=1,aresample=44100,"
            f"aformat=channel_layouts=stereo[s{idx}]"
        )
        labels.append(f"[s{idx}]")
        idx += 1
    filters.append(
        "".join(labels) + f"amix=inputs={idx}:duration=longest:normalize=0,"
        "loudnorm=I=-16:TP=-1.5[out]"
    )
    cmd = ["ffmpeg", "-y", "-v", "error", *inputs,
           "-filter_complex", ";".join(filters), "-map", "[out]",
           "-ar", "44100", "-b:a", "192k", str(out_path)]
    subprocess.run(cmd, check=True)


# --------------------------------------------------------------------------- #
# Full render orchestration (with progress callback)
# --------------------------------------------------------------------------- #

@dataclass
class RenderResult:
    out_path: Path
    duration: float
    line_count: int


def render_book(lines: list[Line],
                cast: dict[str, dict],
                narrator_spec: dict,
                work_dir: Path,
                out_path: Path,
                ambience: tuple[Path, float, float] | None = None,
                progress=lambda done, total, msg: None) -> RenderResult:
    """Generate every line and mix into one audiobook file.

    cast maps character-name -> {engine, voice}. Narration uses narrator_spec.
    ambience, if given, is (path, 0, end) covering the whole piece.
    """
    work_dir.mkdir(parents=True, exist_ok=True)

    # resolve profiles once
    profile_ids: dict[str, str] = {}
    for name, spec in {**cast, "__narrator__": narrator_spec}.items():
        profile_ids[name] = ensure_profile(name, spec)

    clips: list[tuple[Path, float, float]] = []
    cursor = LEAD_IN
    total = len(lines)
    for i, ln in enumerate(lines):
        name = ln.speaker or "__narrator__"
        spec = cast.get(name, narrator_spec)
        engine = spec.get("engine", "kokoro")
        label = ln.speaker or "Narrator"
        progress(i, total, f"{label}: {ln.text[:48]}")
        gen_id, dur = generate_line(profile_ids[name], ln.text, engine)
        wav = work_dir / f"{i:04d}-{(ln.speaker or 'narrator')}.wav"
        download_audio(gen_id, wav)
        clips.append((wav, cursor, 1.0))
        cursor += dur + GAP_AFTER_LINE

    total_len = cursor + 2.0
    ambiences = []
    if ambience:
        path, _, _ = ambience
        ambiences = [(path, 0.0, total_len)]

    progress(total, total, "Mixing final audiobook…")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    mix_scene(clips, ambiences, out_path)
    return RenderResult(out_path, total_len, total)
