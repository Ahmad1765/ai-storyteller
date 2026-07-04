"""Storyteller pipeline v0: story script -> multi-voice audio with ambience/SFX.

Usage:
    python storyteller.py stories/lighthouse.story.txt

Story format (one item per line):
    [ambience: storm]         start a background ambience bed (key from voices.json)
    [sfx: creak]              insert a one-shot sound effect at this point
    [pause: 1.5]              insert silence (seconds)
    Narrator: The storm ...   a line spoken by that speaker (must exist in voices.json)

Requires the Voicebox app running (http://127.0.0.1:17493) and ffmpeg on PATH.
"""
import json
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

BASE = "http://127.0.0.1:17493"
ROOT = Path(__file__).parent
GAP_AFTER_LINE = 0.4  # seconds of breathing room between spoken lines
AMBIENCE_VOLUME = 0.35
AMBIENCE_FADE = 2.0


def api(path, method="GET", body=None, timeout=120):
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


def ensure_profiles(cast):
    """Make sure every speaker in the cast has a voicebox profile; return name->id."""
    existing = {p["name"]: p["id"] for p in api("/profiles")}
    ids = {}
    for name, spec in cast.items():
        if name in existing:
            ids[name] = existing[name]
            continue
        prof = api("/profiles", "POST", {
            "name": name,
            "description": spec.get("description", f"{name} ({spec['voice']})"),
            "language": "en",
            "voice_type": "preset",
            "preset_engine": spec.get("engine", "kokoro"),
            "preset_voice_id": spec["voice"],
            "default_engine": spec.get("engine", "kokoro"),
        })
        ids[name] = prof["id"]
        print(f"  created profile {name} -> {spec['voice']}")
    return ids


def generate_line(profile_id, text, engine):
    """Submit one line, poll until done, return (generation_id, duration)."""
    gen = api("/generate", "POST", {
        "profile_id": profile_id, "text": text, "language": "en", "engine": engine,
    })
    gen_id = gen["id"]
    deadline = time.time() + 600
    while time.time() < deadline:
        raw = api(f"/generate/{gen_id}/status")
        m = re.search(r"data:\s*(\{.*\})", raw if isinstance(raw, str) else "")
        st = json.loads(m.group(1)) if m else raw
        if st["status"] == "completed":
            return gen_id, st["duration"]
        if st["status"] not in ("generating", "pending", "queued"):
            raise RuntimeError(f"generation {gen_id} failed: {st.get('error')}")
        time.sleep(1.5)
    raise TimeoutError(f"generation {gen_id} timed out")


def download_audio(gen_id, dest):
    urllib.request.urlretrieve(f"{BASE}/audio/{gen_id}", dest)


def parse_story(path):
    """Return list of events: (kind, payload) preserving order."""
    events = []
    for lineno, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        tag = re.match(r"\[(ambience|sfx|pause):\s*([^\]]+)\]$", line, re.I)
        if tag:
            events.append((tag.group(1).lower(), tag.group(2).strip()))
            continue
        spoken = re.match(r"([A-Za-z0-9_ ]+):\s*(.+)$", line)
        if spoken:
            events.append(("line", (spoken.group(1).strip(), spoken.group(2).strip())))
            continue
        raise ValueError(f"line {lineno}: cannot parse: {line!r}")
    return events


def build_mix(timeline, ambiences, total, out_path):
    """timeline: list of (path, start_sec, volume). ambiences: (path, start, end)."""
    inputs, filters, labels = [], [], []
    idx = 0
    for path, start, vol in timeline:
        inputs += ["-i", str(path)]
        f = f"[{idx}:a]adelay={int(start*1000)}:all=1"
        if vol != 1.0:
            f += f",volume={vol}"
        f += f",aresample=44100,aformat=channel_layouts=stereo[s{idx}]"
        filters.append(f)
        labels.append(f"[s{idx}]")
        idx += 1
    for path, start, end in ambiences:
        inputs += ["-stream_loop", "-1", "-i", str(path)]
        dur = end - start
        fade_out = max(0.0, dur - AMBIENCE_FADE)
        filters.append(
            f"[{idx}:a]atrim=0:{dur:.3f},afade=t=in:d={AMBIENCE_FADE},"
            f"afade=t=out:st={fade_out:.3f}:d={AMBIENCE_FADE},volume={AMBIENCE_VOLUME},"
            f"adelay={int(start*1000)}:all=1,aresample=44100,"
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
           "-ar", "44100", str(out_path)]
    subprocess.run(cmd, check=True)


def main():
    story_path = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "stories" / "lighthouse.story.txt")
    config = json.loads((ROOT / "voices.json").read_text(encoding="utf-8"))
    cast, sounds = config["cast"], config["sounds"]

    health = api("/health")
    print(f"voicebox: {health['status']}, backend {health['backend_type']}/{health['backend_variant']}")

    print("ensuring voice profiles...")
    profile_ids = ensure_profiles(cast)

    events = parse_story(story_path)
    work = ROOT / "build" / story_path.stem
    work.mkdir(parents=True, exist_ok=True)

    timeline, ambiences = [], []
    open_ambience = None  # (path, start)
    cursor = 1.0  # lead-in silence
    for kind, payload in events:
        if kind == "line":
            speaker, text = payload
            if speaker not in profile_ids:
                raise ValueError(f"speaker {speaker!r} not in voices.json cast")
            engine = cast[speaker].get("engine", "kokoro")
            print(f"  [{cursor:6.2f}s] {speaker}: {text[:60]}...")
            gen_id, dur = generate_line(profile_ids[speaker], text, engine)
            wav = work / f"{len(timeline):03d}-{speaker}.wav"
            download_audio(gen_id, wav)
            timeline.append((wav, cursor, 1.0))
            cursor += dur + GAP_AFTER_LINE
        elif kind == "sfx":
            path = ROOT / sounds[payload]
            print(f"  [{cursor:6.2f}s] sfx: {payload}")
            timeline.append((path, cursor, 1.2))
            probe = subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration",
                 "-of", "csv=p=0", str(path)], capture_output=True, text=True)
            cursor += float(probe.stdout.strip()) + 0.2
        elif kind == "ambience":
            if open_ambience:
                ambiences.append((*open_ambience, cursor))
            path = ROOT / sounds[payload]
            print(f"  [{cursor:6.2f}s] ambience: {payload}")
            open_ambience = (path, max(0.0, cursor - 1.0))
        elif kind == "pause":
            cursor += float(payload)
    total = cursor + 2.0
    if open_ambience:
        ambiences.append((*open_ambience, total))

    out = ROOT / "output" / f"{story_path.stem}.mp3"
    out.parent.mkdir(exist_ok=True)
    print(f"mixing {len(timeline)} clips + {len(ambiences)} ambience bed(s) -> {out}")
    build_mix(timeline, ambiences, total, out)
    print(f"done: {out} ({total:.1f}s)")


if __name__ == "__main__":
    main()
