# Storyteller (local web app)

Turn a book into a voiced storybook: upload a text, each character gets its own
voice, optional ambience underneath, play the result in your browser.

This is the **local, single-user** version — it runs on your machine and uses the
Voicebox desktop app as its voice engine. Multi-user / hosted / paid comes later.

## Requirements

- **Voicebox desktop app running** (provides the TTS API on `127.0.0.1:17493`).
- **ffmpeg** on PATH (used for mixing).
- Python 3.11+ with `fastapi`, `uvicorn`, `python-multipart` (already installed).

## Run

```bash
python webapp/server.py
```

Then open <http://127.0.0.1:8080>.

## Flow

1. **Upload** a `.txt`, `.md`, or `.epub`. The parser splits it into narration and
   per-character dialogue. With Qwen3 downloaded, "smarter speaker detection" uses
   the LLM; otherwise it falls back to rule-based attribution.
2. **Cast** — each detected character is auto-assigned a distinct voice; change any
   of them, pick a narrator voice, and optionally add a background ambience.
3. **Generate** — every line is synthesized through Voicebox and mixed into one
   loudness-normalized MP3 with the ambience ducked underneath. Play or download it.

## Content

Use **public-domain books** (e.g. Project Gutenberg) or **your own writing**.
Generating audio of copyrighted books you don't have rights to is infringement.

## Layout

```
webapp/
  server.py     FastAPI app: upload, parse, cast, generate (background jobs), serve audio
  core.py       engine: prose -> attributed script -> voices -> ffmpeg mix (talks to Voicebox)
  static/       browser UI (index.html, style.css, app.js) — no build step
  data/         uploads/, output/ (finished MP3s), work/ (per-job segment wavs)
```

## Notes / roadmap

- Voice quality: Kokoro (fast, CPU) by default. Chatterbox (cloned, natural) is
  wired up but slow on CPU — it gets fast once the Voicebox CUDA/GPU backend is active.
- Ambience library lives in `AMBIENCE_LIBRARY` in `server.py`; add files under
  `assets/sfx/` and a key there. Auto-selecting ambience per scene is a future step.
- To make this public later, the piece that changes is the voice backend (Voicebox
  is desktop-only) — swap `core.generate_line` for a hosted GPU TTS service; the
  parsing/casting/mixing all carry over.
```
