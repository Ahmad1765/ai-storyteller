<div align="center">

# 🎙️ AI Storyteller

**Transform written stories into fully-voiced, multi-character audiobooks with ambient soundscapes — powered by local AI.**

[![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)](https://python.org)
[![Voicebox](https://img.shields.io/badge/Backend-Voicebox-FF6B6B)](https://github.com/search?q=voicebox)
[![FFmpeg](https://img.shields.io/badge/Audio-FFmpeg-007808?logo=ffmpeg&logoColor=white)](https://ffmpeg.org)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

<br>

*Write a script. Assign voices. Get a cinematic audiobook.*

</div>

---

## ✨ What It Does

AI Storyteller is a **local-first audio production pipeline** that turns simple text scripts into rich, multi-voice audio productions. It supports:

- 🗣️ **Multi-character dialogue** — each character gets a unique AI-generated voice
- 🌊 **Ambient soundscapes** — layer background audio like storms, wind, or city noise
- 🚪 **Sound effects** — insert one-shot SFX (door creaks, footsteps, etc.) at precise moments
- ⏸️ **Dramatic pauses** — control pacing with timed silence
- 🎬 **Professional mixing** — auto-balanced output with loudness normalization via FFmpeg
- 📖 **Chapter parser** — automatically convert raw book prose into voice-ready scripts using heuristic or local LLM attribution
- 🌐 **Web app** — upload a book in the browser, assign character voices, and play the finished audiobook (see below)

> Everything runs on your machine — no cloud APIs, no subscriptions, no data leaves your PC.

### Two ways to use it

| | Best for |
|---|---|
| 🌐 **Web app** (`webapp/`) | Uploading whole books, point-and-click voice casting, in-browser playback |
| ⌨️ **CLI** (`storyteller.py` / `parse_chapter.py`) | Scripting, batch runs, fine control over the `.story.txt` format |

Both share the same engine (parsing → voices → FFmpeg mixing) and the same Voicebox backend.

---

## 🏗️ Architecture

```
┌────────────────────────────────────────────────────────────┐
│                     Story Script (.story.txt)              │
│  [ambience: storm]                                         │
│  Narrator: The storm had chased them into the lighthouse…  │
│  [sfx: creak]                                              │
│  Mira: Did you hear that?                                  │
└──────────────────────────┬─────────────────────────────────┘
                           │
              ┌────────────▼────────────┐
              │    storyteller.py        │
              │  • Parses story script   │
              │  • Manages voice profiles│
              │  • Orchestrates TTS      │
              └────────────┬────────────┘
                           │
         ┌─────────────────┼─────────────────┐
         ▼                 ▼                 ▼
   ┌───────────┐   ┌─────────────┐   ┌───────────┐
   │ Voicebox   │   │ SFX Assets  │   │ Ambience  │
   │ (TTS API)  │   │ (.mp3/.wav) │   │ (.mp3)    │
   └─────┬─────┘   └──────┬──────┘   └─────┬─────┘
         │                │                 │
         └────────────────┼─────────────────┘
                          ▼
              ┌───────────────────────┐
              │    FFmpeg Mix Engine   │
              │  • Timeline assembly   │
              │  • Volume balancing    │
              │  • Loudness normalize  │
              └───────────┬───────────┘
                          ▼
              ┌───────────────────────┐
              │   Final Audiobook     │
              │   output/*.mp3        │
              └───────────────────────┘
```

---

## 📁 Project Structure

```
ai-storyteller/
├── storyteller.py          # CLI pipeline: script → multi-voice audio
├── parse_chapter.py        # Convert raw prose → .story.txt scripts
├── voices.json             # Voice cast & sound effect mappings
├── webapp/                 # Local web app (upload → cast → generate → play)
│   ├── server.py           #   FastAPI backend (upload, parse, jobs, serve audio)
│   ├── core.py             #   Shared engine (parse → voices → FFmpeg mix)
│   ├── static/             #   Browser UI (index.html, style.css, app.js)
│   ├── data/               #   Runtime uploads & generated audio (git-ignored)
│   └── README.md
├── stories/                # Story scripts (.story.txt format)
│   └── lighthouse.story.txt
├── chapters/               # Raw prose input for the chapter parser
│   └── test-chapter.txt
├── assets/
│   ├── sfx/                # Sound effects & ambience (door creaks, storm, etc.)
│   └── voice-refs/         # Reference audio for voice cloning
├── test-voicebox-api.ps1   # PowerShell smoke test for the Voicebox API
└── .gitignore
```

---

## 🚀 Getting Started

### Prerequisites

| Requirement | Purpose |
|---|---|
| **Python 3.10+** | Runtime — the CLI uses only the standard library; the web app adds a few packages (see [Web App](#-web-app)) |
| **[Voicebox](https://github.com/search?q=voicebox+desktop)** | Local TTS backend (runs on `127.0.0.1:17493`) |
| **FFmpeg** | Audio mixing & encoding (must be on `PATH`) |

### Installation

```bash
# Clone the repository
git clone https://github.com/Ahmad1765/ai-storyteller.git
cd ai-storyteller

# No pip install needed — the project uses only Python standard library!
```

### Quick Start

**1. Start the Voicebox desktop app** (ensure the API is running on port `17493`)

**2. Run the demo story:**
```bash
python storyteller.py stories/lighthouse.story.txt
```

**3. Find your audiobook at** `output/lighthouse.story.mp3` 🎧

---

## 🌐 Web App

A local, single-user website that wraps the whole pipeline: **upload a book → assign character voices → generate → play in the browser.** No `.story.txt` authoring required — it parses raw prose for you.

### Extra prerequisites

The web app needs a few Python packages (the CLI stays dependency-free):

```bash
pip install fastapi "uvicorn[standard]" python-multipart
```

### Run it

```bash
# 1. Start the Voicebox desktop app (API on port 17493)
# 2. Launch the web server
python webapp/server.py
# 3. Open http://127.0.0.1:8080
```

### Flow

1. **Upload** a `.txt`, `.md`, or `.epub` (EPUB text is extracted automatically). Best with public-domain books (e.g. [Project Gutenberg](https://www.gutenberg.org)) or your own writing.
2. **Cast** — every detected character is auto-assigned a distinct voice; change any of them, pick a narrator, and optionally add a background ambience.
3. **Generate** — a live progress bar as each line is synthesized, then an in-browser player and a download button.

Finished audiobooks are written to `webapp/data/output/`. See [`webapp/README.md`](webapp/README.md) for API details and the path to a hosted/multi-user version.

> **Content note:** generating audio of copyrighted books you don't hold the rights to is infringement. Stick to public-domain titles or your own text.

---

## 📝 Story Script Format

Create `.story.txt` files with this simple markup:

```text
# Scene title (comments start with #)

[ambience: storm]                          # Start a looping background soundscape
Narrator: The storm had chased them...    # Dialogue line (Speaker: Text)
[sfx: creak]                               # Insert a one-shot sound effect
Mira: Did you hear that?                   # Another character speaks
[pause: 0.8]                               # Insert silence (in seconds)
Keeper: Aye, that would be the door.       # Yet another character
```

### Directives

| Directive | Description | Example |
|---|---|---|
| `[ambience: key]` | Start a looping background track | `[ambience: storm]` |
| `[sfx: key]` | Insert a one-shot sound effect | `[sfx: creak]` |
| `[pause: N]` | Insert `N` seconds of silence | `[pause: 1.5]` |
| `Speaker: text` | A spoken line by the named character | `Mira: Hello!` |
| `# comment` | Ignored line | `# Act 2` |

Sound keys (`storm`, `creak`, etc.) are mapped to audio files in `voices.json` under `"sounds"`.

---

## 🎭 Voice Configuration

Edit `voices.json` to define your cast and sound mappings:

```json
{
  "cast": {
    "Narrator": {
      "engine": "kokoro",
      "voice": "am_adam",
      "description": "Story narrator - male"
    },
    "Mira": {
      "engine": "kokoro",
      "voice": "af_bella",
      "description": "Female character voice"
    }
  },
  "sounds": {
    "storm": "assets/sfx/sea-storm-ambience.mp3",
    "creak": "assets/sfx/door-creak.mp3"
  }
}
```

---

## 📖 Chapter Parser

Got a raw chapter from a novel? The chapter parser auto-converts prose into a voice-ready `.story.txt` script:

```bash
# Auto mode — uses local LLM if available, otherwise regex heuristics
python parse_chapter.py chapters/test-chapter.txt

# Force heuristic mode (no LLM needed)
python parse_chapter.py chapters/test-chapter.txt --heuristic

# Specify output path
python parse_chapter.py chapters/test-chapter.txt --out stories/my-scene.story.txt
```

**How it works:**
- **Heuristic mode** — regex-based detection of quoted dialogue and speaker attribution via speech verbs ("said", "whispered", etc.)
- **LLM mode** — sends paragraphs to a local Qwen3 model (via Voicebox) for accurate character attribution
- Newly discovered characters are **automatically added to `voices.json`** with unused preset voices

---

## ⚙️ Configuration Reference

### Tunable Constants (`storyteller.py`)

| Constant | Default | Description |
|---|---|---|
| `GAP_AFTER_LINE` | `0.4s` | Breathing room between spoken lines |
| `AMBIENCE_VOLUME` | `0.35` | Background ambience volume (0–1) |
| `AMBIENCE_FADE` | `2.0s` | Fade-in/fade-out duration for ambience beds |

### Supported TTS Engines

Any engine supported by your Voicebox installation. Default: **Kokoro** (fast, high-quality, runs locally).

---

## 🧪 Testing

Run the API smoke test to verify your Voicebox setup:

```powershell
# PowerShell
.\test-voicebox-api.ps1
```

This will:
1. ✅ Check Voicebox API health
2. ✅ List existing voice profiles
3. ✅ Generate a test speech clip
4. ✅ Download the audio to `test-output/`

---

## 🗺️ Roadmap

- [x] **Web UI for story upload and playback** — see [`webapp/`](webapp/)
- [x] **Voice cloning from reference audio** — wired up via Voicebox (Chatterbox engine + reference samples)
- [ ] GPU (CUDA) backend for near-instant, natural-sounding generation
- [ ] LLM-based scene detection to auto-select ambience per scene
- [ ] Multi-chapter batch processing
- [ ] Background music layer support
- [ ] SSML support for fine-grained speech control
- [ ] Export to audiobook formats (M4B, chapters metadata)
- [ ] Hosted / multi-user version (see `webapp/README.md`)

---

## 🤝 Contributing

Contributions are welcome! Feel free to:

1. **Fork** the repository
2. **Create** a feature branch (`git checkout -b feature/amazing-feature`)
3. **Commit** your changes (`git commit -m 'Add amazing feature'`)
4. **Push** to the branch (`git push origin feature/amazing-feature`)
5. **Open** a Pull Request

---

## 📄 License

This project is licensed under the MIT License — see the [LICENSE](LICENSE) file for details.

---

<div align="center">

**Built with ❤️ for storytellers who want their words heard.**

</div>
