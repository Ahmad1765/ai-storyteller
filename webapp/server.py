"""Storyteller web app backend.

A local, single-user FastAPI server that wraps the storytelling engine:
upload a book -> parse to an attributed script -> assign character voices ->
generate an enhanced audiobook (voices + ambience) -> play in the browser.

Run:  python webapp/server.py      (or: uvicorn webapp.server:app --reload)
Open: http://127.0.0.1:8080
Requires the Voicebox desktop app running on port 17493.
"""
from __future__ import annotations

import json
import threading
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path

from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.responses import FileResponse, StreamingResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

import core

ROOT = Path(__file__).parent
DATA = ROOT / "data"
UPLOADS = DATA / "uploads"
OUTPUT = DATA / "output"
WORK = DATA / "work"
for d in (UPLOADS, OUTPUT, WORK):
    d.mkdir(parents=True, exist_ok=True)

# ambience library (key -> file). Extend freely.
AMBIENCE_LIBRARY = {
    "none": None,
    "storm": ROOT.parent / "assets" / "sfx" / "sea-storm-ambience.mp3",
}

app = FastAPI(title="Storyteller")


# --------------------------------------------------------------------------- #
# In-memory project + job state (single-user, local)
# --------------------------------------------------------------------------- #

@dataclass
class Project:
    id: str
    title: str
    lines: list[dict]                 # [{speaker, text}]
    characters: list[str]
    cast: dict[str, dict]             # name -> {engine, voice}
    parse_mode: str

@dataclass
class Job:
    id: str
    project_id: str
    status: str = "pending"           # pending|running|done|error
    done: int = 0
    total: int = 0
    message: str = ""
    error: str | None = None
    audio_url: str | None = None
    duration: float = 0.0

PROJECTS: dict[str, Project] = {}
JOBS: dict[str, Job] = {}


# --------------------------------------------------------------------------- #
# Book text extraction
# --------------------------------------------------------------------------- #

def extract_text(filename: str, raw: bytes) -> str:
    name = filename.lower()
    if name.endswith(".txt") or name.endswith(".md"):
        return raw.decode("utf-8", errors="replace")
    if name.endswith(".epub"):
        return _epub_to_text(raw)
    # best-effort: treat as utf-8 text
    return raw.decode("utf-8", errors="replace")


def _epub_to_text(raw: bytes) -> str:
    import io
    import zipfile
    import html.parser

    class Stripper(html.parser.HTMLParser):
        def __init__(self):
            super().__init__()
            self.parts: list[str] = []
            self.skip = 0
        def handle_starttag(self, tag, attrs):
            if tag in ("script", "style"):
                self.skip += 1
            if tag in ("p", "br", "div", "h1", "h2", "h3"):
                self.parts.append("\n")
        def handle_endtag(self, tag):
            if tag in ("script", "style") and self.skip:
                self.skip -= 1
            if tag in ("p", "div", "h1", "h2", "h3"):
                self.parts.append("\n")
        def handle_data(self, data):
            if not self.skip:
                self.parts.append(data)

    chunks: list[str] = []
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names = [n for n in z.namelist() if n.lower().endswith((".xhtml", ".html", ".htm"))]
        names.sort()
        for n in names:
            s = Stripper()
            try:
                s.feed(z.read(n).decode("utf-8", errors="replace"))
            except Exception:
                continue
            text = "".join(s.parts)
            text = "\n".join(line.strip() for line in text.splitlines())
            chunks.append(text)
    return "\n\n".join(chunks)


# --------------------------------------------------------------------------- #
# API
# --------------------------------------------------------------------------- #

@app.get("/api/status")
def status():
    up = core.voicebox_up()
    return {
        "voicebox": up,
        "llm": core.llm_available() if up else False,
    }


@app.get("/api/voices")
def voices():
    out = {}
    for engine in ("kokoro", "chatterbox_turbo"):
        out[engine] = core.list_preset_voices(engine)
    return out


@app.get("/api/ambiences")
def ambiences():
    return [{"key": k, "available": (v is None or Path(v).exists())}
            for k, v in AMBIENCE_LIBRARY.items()]


@app.post("/api/books")
async def upload_book(file: UploadFile = File(...),
                      use_llm: str = Form("auto")):
    raw = await file.read()
    if not raw:
        raise HTTPException(400, "empty file")
    text = extract_text(file.filename, raw)
    if len(text.strip()) < 20:
        raise HTTPException(400, "could not extract readable text from file")

    mode = {"auto": None, "true": True, "false": False}.get(use_llm, None)
    lines = core.parse_prose(text, use_llm=mode)
    chars = core.characters_in(lines)
    cast = core.auto_cast(chars)

    pid = uuid.uuid4().hex[:12]
    proj = Project(
        id=pid,
        title=Path(file.filename).stem,
        lines=[asdict(core.Line(l.speaker, l.text)) for l in lines],
        characters=chars,
        cast=cast,
        parse_mode="llm" if (mode or (mode is None and core.llm_available())) else "heuristic",
    )
    PROJECTS[pid] = proj
    (UPLOADS / f"{pid}.txt").write_text(text, encoding="utf-8")
    return asdict(proj)


@app.get("/api/books/{pid}")
def get_book(pid: str):
    proj = PROJECTS.get(pid)
    if not proj:
        raise HTTPException(404, "project not found")
    return asdict(proj)


@app.put("/api/books/{pid}/cast")
def set_cast(pid: str, cast: dict):
    proj = PROJECTS.get(pid)
    if not proj:
        raise HTTPException(404, "project not found")
    proj.cast = cast
    return {"ok": True, "cast": proj.cast}


@app.post("/api/books/{pid}/generate")
def start_generation(pid: str, payload: dict):
    proj = PROJECTS.get(pid)
    if not proj:
        raise HTTPException(404, "project not found")
    if not core.voicebox_up():
        raise HTTPException(503, "Voicebox is not running (start the desktop app)")

    if "cast" in payload:
        proj.cast = payload["cast"]
    narrator = payload.get("narrator", {"engine": "kokoro", "voice": core.NARRATOR_VOICE})
    ambience_key = payload.get("ambience", "none")
    amb_path = AMBIENCE_LIBRARY.get(ambience_key)
    ambience = (amb_path, 0.0, 0.0) if amb_path and Path(amb_path).exists() else None

    jid = uuid.uuid4().hex[:12]
    job = Job(id=jid, project_id=pid, total=len(proj.lines))
    JOBS[jid] = job

    lines = [core.Line(d["speaker"], d["text"]) for d in proj.lines]

    def run():
        job.status = "running"
        def prog(done, total, msg):
            job.done, job.total, job.message = done, total, msg
        try:
            res = core.render_book(
                lines=lines, cast=proj.cast, narrator_spec=narrator,
                work_dir=WORK / jid, out_path=OUTPUT / f"{pid}.mp3",
                ambience=ambience, progress=prog,
            )
            job.duration = res.duration
            job.audio_url = f"/api/books/{pid}/audio"
            job.message = "Done"
            job.status = "done"
        except Exception as e:  # noqa: BLE001
            job.error = str(e)
            job.status = "error"

    threading.Thread(target=run, daemon=True).start()
    return {"job_id": jid}


@app.get("/api/jobs/{jid}")
def job_status(jid: str):
    job = JOBS.get(jid)
    if not job:
        raise HTTPException(404, "job not found")
    return asdict(job)


@app.get("/api/books/{pid}/audio")
def get_audio(pid: str):
    path = OUTPUT / f"{pid}.mp3"
    if not path.exists():
        raise HTTPException(404, "audio not generated yet")
    return FileResponse(path, media_type="audio/mpeg",
                        filename=f"{PROJECTS[pid].title if pid in PROJECTS else pid}.mp3")


# static frontend (mounted last so /api wins)
app.mount("/", StaticFiles(directory=ROOT / "static", html=True), name="static")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8080)
