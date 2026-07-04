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

> Everything runs on your machine — no cloud APIs, no subscriptions, no data leaves your PC.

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
├── storyteller.py          # Main pipeline: script → multi-voice audio
├── parse_chapter.py        # Convert raw prose → .story.txt scripts
├── voices.json             # Voice cast & sound effect mappings
├── stories/                # Story scripts (.story.txt format)
│   └── lighthouse.story.txt
├── chapters/               # Raw prose input for the chapter parser
│   └── test-chapter.txt
├── assets/
│   ├── sfx/                # Sound effects (door creaks, etc.)
│   └── voice-refs/         # Reference audio for voice cloning
├── test-voicebox-api.ps1   # PowerShell smoke test for the Voicebox API
└── .gitignore
```

---

## 🚀 Getting Started

### Prerequisites

| Requirement | Purpose |
|---|---|
| **Python 3.10+** | Runtime (no pip dependencies — stdlib only!) |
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

- [ ] Multi-chapter batch processing
- [ ] Background music layer support
- [ ] Voice cloning from reference audio
- [ ] Web UI for story editing and playback
- [ ] SSML support for fine-grained speech control
- [ ] Export to audiobook formats (M4B, chapters metadata)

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
