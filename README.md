# Subtitle Assistant

[Magyar](README.hu.md) · [Editor guide (HU)](docs/gui-preview.md) · [Agent workflow](docs/workflow-m4.md)

Translate a single SRT, a TV season or a collection of films. The browser editor
(**Feliratműhely**, currently in Hungarian), CLI and external agent share one
local workspace. You can edit manually, supervise an agent or request a second
agent's bilingual review before downloading the results.

## Open the editor

1. Extract the repository into a writable folder. Install [Python 3.10 or newer](https://www.python.org/downloads/) and a browser. On Windows enable the Python launcher or add Python to PATH.
2. **Windows users can double-click [Start-SubtitleAssistant.cmd](Start-SubtitleAssistant.cmd).** The console may close once the server starts. On Linux and macOS run `python3 -S -m subtitle_translator.tool gui` from the repository root.
3. Choose **Felirat megnyitása** (open subtitle), pick an SRT, check the language pair and encoding and click **Projekt létrehozása** (create project). Click a cue's target text to start editing.

The editor and demo use Python's standard library. You can skip Docker,
`requirements.txt`, model downloads and API keys. **Automatic translation needs
an external agent.** Starting the app or queuing subtitles leaves them waiting
until an agent picks up the work.

**Reopen and stop.** Run the same launcher again to reopen saved projects in
`.local/subtitle-assistant`. Save edits and use **Bezárás** to stop the local
server. Closing the tab alone leaves it running. To use another workspace,
run the following from the repository root in PowerShell.

```powershell
.\Start-SubtitleAssistant.cmd --workspace ".local\my season"
```

If the browser stays closed, set a default browser and rerun the launcher
from a terminal to see any errors. A saved browser address alone cannot open
a fresh session. Keep the workspace private, including its launch and connection
files. For an older workspace, stop old clients and use **Munkatér frissítése**
to upgrade to schema 5 with a verified backup.

## Try it without an agent

Follow the [Hungarian Felhőposta walkthrough](docs/gui-tutorial.hu.md) with
the [eight-cue practice subtitle](examples/cloud-mail/cloud-mail.en.srt).
A local demo sends preset translations in a fresh workspace. Keep the terminal
open and press Enter when prompted. On Windows run the following in PowerShell.

```powershell
.\Start-SubtitleAssistant.cmd --demo
```

On Linux and macOS run `python3 -S examples/cloud-mail/demo.py`.

## Inspect a scene with local video

With FFmpeg and FFprobe on PATH, run `.\Start-SubtitleAssistant.cmd --video-demo`
to try the synthetic three-cue project. For your own film, launch with
`--allowed-root "D:\Media\Current episode"` and use **Videó** to link a file in
that folder. **Videó a sornál** jumps to a saved cue. Compare the text-only
reading with a cited frame before adding an observation to context.
[Video guide, privacy and optional image probes](docs/video-context.md).
Text work remains available without media tools or a vision model.

## From import to delivery

| Task | Where to start |
| --- | --- |
| Rename, edit, move, trash and restore a project | **…** in the [project library](docs/project-library.hu.md) |
| Group films, alternate cuts and episodes, share language rules and set processing order | [Collections and seasons](docs/workflow-m4.md#select-the-input) |
| Edit text and timing, protect manual changes, inspect history, pause and resume | [Editor guide](docs/gui-preview.md) |
| Record scenes, glossary and forms of address, compare targeted translation proposals | [Context and proposals](docs/agent-tool-workflow.md#context-and-proposals) |
| Search across subtitles, preview the impact of corrections, request independent review | **Keresés és ellenőrzés** → **Futás és letöltések** · [Proofreading](docs/workflow-m4.md#independent-proofreading) |

Keep the original, export an edited source or download a marked draft with a
review list while work is in progress. Completed projects support individual
target SRTs and a checked collection ZIP with separate reports. See the
[20-episode trial](docs/m41-acceptance.hu.md) for readability results.
Video alignment still needs a separate check.

## Connect an agent or develop locally

M8 · API 1.6 · workspace schema 5. Give the agent the **absolute workspace path**
shown in the sidebar, the selected projects and the target language. Ask it to
follow the [skill](skills/subtitle-assistant/SKILL.md) and [season workflow](docs/workflow-m4.md)
through verification. If proofreading is enabled, assign a separate reviewer.
Keep credentials and launch URLs out of prompts.

```powershell
python -S -m subtitle_translator.tool doctor --json
python -S -m subtitle_translator.tool capabilities --json
python -S -m unittest discover -s tests/tool -q
```

[CLI and local HTTP examples](docs/agent-tool-workflow.md) · [API contract](docs/tool-v1-contract.md) · [Development plan](docs/tool-first-development-plan.md)

## Optional standalone translation backends

The instructions below apply to the older `main.py` command. Its model packages
and provider configuration are separate from the editor. Gemini sends submitted
content to an external service.

<details>
<summary>MarianMT, Gemini and Ollama setup and usage</summary>

🎬 **AI-powered subtitle translation tool** primarily designed for **hearing-impaired users** and others who **need** subtitles to access multimedia content.

## 🎯 Project Mission

**Primary Goal**: This project serves people who **cannot** watch or understand movies and TV shows without subtitles - primarily the hearing-impaired community who depend on subtitles for accessibility.

**Secondary Goals**: Support those who don't understand the original language and language learners.

While mainstream perception often views subtitles as some kind of luxury or convenience tool, **my priority is accessibility for those who have no alternative**. To bridge communication gaps by providing high-quality subtitle translations that make entertainment truly accessible to everyone.

## ⚡ Recommended: Gemini for Online Use, MarianMT for Local Use

**Gemini** is the best choice when you have reliable internet access and want the strongest translation quality.

**MarianMT** remains the best local/offline option, and it can still produce acceptable subtitle quality with very fast processing.

> **Note:** English→Hungarian (EN→HU) and Chinese↔English (ZH↔EN) translations have been tested. MarianMT supports many other language pairs (e.g., German→Hungarian, Japanese→Hungarian, etc.), but their translation quality is untested and may vary. You can specify any supported language pair using the `--source`, `--target`, and `--model` parameters.

### Key Features
- ⚡ **Ultra-Fast**: 40x faster than Ollama (0.14s vs 5-6s per entry)
- 🧠 **Intelligent Processing**: Cross-entry sentence detection spanning multiple timestamps
- 🎭 **Smart Detection**: Automatically distinguishes dialogue from cross-entry sentences
- ⏱️ **Timing Preserved**: Maintains original subtitle timing with proportional text distribution
- 🖥️ **Local Processing**: No internet required, works completely offline
- 💾 **Auto-Model Management**: Downloads and caches models automatically (project-relative cache)
- 🔄 **GPU Acceleration**: CUDA support with CPU fallback

### Quick Start
```bash
# English to Hungarian (tested)
python main.py "movie.srt" --backend marian --source en --target hu

# Chinese to English (tested)
python main.py "movie.srt" --backend marian --source zh --target en

# English to Chinese (tested)
python main.py "movie.srt" --backend marian --source en --target zh

# Other language pairs (quality untested)
python main.py "movie.srt" --backend marian --source ja --target hu

# For unsupported language pairs (e.g., Chinese→Hungarian)
python main.py "movie.srt" --backend ollama --source zh --target hu
```

> **Note:** MarianMT only supports language pairs with available pre-trained models. If your language pair is not supported, use the Ollama backend instead.

> **Tip:** For most common language pairs, you only need to set `--source` and `--target` (the app will select the correct MarianMT model automatically). Use `--model` only if you want to override with a custom or non-standard model. Translation quality may depend on the language pair and subtitle style. You can tweak results using parameters:
> - `--cross-entry-detection` or `--no-cross-entry-detection`
> - `--multiline-strategy smart|preserve_lines|join_all`
> Try different combinations for best results with your language and subtitle format.

## 🛠️ Installation & Setup

### Prerequisites
- Python 3.10+
- For MarianMT: PyTorch and Transformers

### Setup
```bash
# Clone repository
git clone https://github.com/VargaJoe/subtitle-assistant.git
cd subtitle-assistant

# Install dependencies
pip install -r requirements.txt

# Test installation
python main.py --help
```

## 🏗️ Translation Backends

### MarianMT Backend (Recommended for Local / Offline Use)
- **Best Local Option:** Reliable translation quality for offline workflows, typically good enough for subtitle production.
- **Known Limitations:** May struggle with slang, formal/informal consistency, and rare unclear outputs.
- **Languages:** EN↔HU (tested), ZH↔EN (tested), DE↔HU, FR↔HU, ES↔HU, RU↔HU, UK↔HU, JA↔HU, KO↔HU.
- **Model:** Helsinki-NLP/opus-mt-* models (auto-downloaded to project cache).

### Gemini Backend (Recommended for Online Use)
- **Best Quality:** Produces noticeably stronger translations when internet access is available.
- **Best For:** Higher-quality cloud translation, especially when you want the most natural result.
- **Considerations:** Requires an API key and is subject to Gemini rate limits.

### Ollama Backend (For Unsupported Language Pairs)
- **Use Case:** Required for language pairs not supported by MarianMT (e.g., Chinese→Hungarian, Arabic→Hungarian).
- **Warning:** Extensive testing showed poor translation quality for EN↔HU, not suitable for production.
- **Best for:** Experimental research, custom AI model exploration, and unsupported language pairs.
- **Cons:** Slower, requires installation, experimental status.

## 🎓 Train Custom Models

**NEW!** Train your own MarianMT models optimized for specific genres and subtitle styles!

### Why Train Custom Models?
- **Genre-specific optimization**: Drama, comedy, action, sci-fi, etc.
- **Better consistency**: Maintain character voices and terminology
- **Domain adaptation**: Technical terms, slang, idioms
- **Quality improvement**: Fine-tune for your specific use case

### Quick Start with GUI
```powershell
# Launch the PowerShell GUI
.\train_marian_gui.ps1
```

### CLI Training
```bash
# Train from SRT file pairs
python train_marian.py train-srt \
  --source en --target hu \
  --genre drama \
  --source-files movie1.en.srt movie2.en.srt \
  --target-files movie1.hu.srt movie2.hu.srt

# List trained models
python train_marian.py list

# Use trained model
# Update config.yaml: marian.model = "./trained_models/your-model"
python main.py movie.srt --backend marian
```

📖 **Documentation**: 
- [Quick Start Guide](docs/TRAINING_QUICK_START.md) - Get started in minutes
- [Full Training Guide](docs/MARIANMT_TRAINING_GUIDE.md) - Complete documentation

## 📚 Advanced Features

### Automatic Filename Cleanup
Automatically removes source language indicators from filenames to prevent duplication:

```
Input:  moviename.eng.srt            → Output: moviename.hun.srt
        tvshow.s01e01.en.srt         → Output: tvshow.s01e01.hun.srt
        movie_track4_eng_1.srt       → Output: movie_track4_1.hun.srt
```

Supports 40+ language codes (en, eng, de, deu, fr, fra, etc.) with flexible separators (`.`, `_`, `-`).  
See [Filename Cleanup Guide](docs/FILENAME_CLEANUP_GUIDE.md) for details.

### Cross-Entry Sentence Detection
Automatically detects sentences spanning multiple subtitle timestamps:

```
Input:  Entry 1: "This is now"
        Entry 2: "an NYPD homicide investigation,"  
        Entry 3: "so if we collar Hughes, we'll let you know."

Result: Translates as unified sentence while preserving original timing
        Entry 1: "Ez"
        Entry 2: "most egy rendőrségi gyilkossági"
        Entry 3: "nyomozás, szóval ha elkapjuk Hughest, szólunk."
```

## 🔍 Performance Comparison

| Backend    | Speed per Entry | Features                                 | Quality         | Recommended Use         |
|------------|----------------|------------------------------------------|-----------------|------------------------|
| **Gemini** | Varies | Cloud batch translation, HTML-safe output | **Best online quality** ⭐⭐⭐⭐⭐ | **Online / cloud** |
| **MarianMT** | **0.14s** ⚡⚡⚡⚡⚡ | Cross-entry detection, Smart multiline   | **Good (80-90%)** ⭐⭐⭐⭐ | **Offline / local production** |
| Ollama     | 5-6s ⚡         | Multi-model pipeline, Context analysis   | **Unsatisfactory** | Experimental/Not Recommended |

## 📋 Supported Language Pairs

### MarianMT (Helsinki-NLP Models)
- **Primary**: English ↔ Hungarian ✅ (Fully tested)

### Ollama
- Any language pair supported by the selected model

## 📖 Documentation

- **[MarianMT User Guide](docs/MARIANMT_USER_GUIDE.md)** - Complete MarianMT setup and usage for local/offline workflows
- **[Multi-Model Architecture Guide](docs/multi-model-guide.md)** - Advanced Ollama pipeline documentation
- **[Implementation Tasks](docs/implementation-tasks.md)** - Development progress tracking
- **[Traditional Translation Guide](docs/traditional-translation-guide.md)** - Basic translation modes

## 🧪 Testing
```bash
# Run cross-entry detection tests
python -m pytest tests/unit/test_cross_entry_detection.py

# Test translation with sample file
python main.py "examples/cloud-mail/cloud-mail.en.srt" --backend marian --verbose
```

## ⚠️ Important Notes

- **MarianMT provides the best local/offline translation quality** and typically achieves 80-90% satisfactory results for subtitle needs, though it may occasionally struggle with specialized argot, formal/informal consistency, and rare unclear outputs.
- If you have internet access and want the strongest overall translation quality, Gemini is the better choice.
- Cross-entry sentence detection is a unique MarianMT feature providing superior translation quality.
- MarianMT translation runs locally after the model download.
- **This tool prioritizes accessibility for hearing-impaired users** who depend on subtitles, not convenience features for casual users.

## 📜 Model License & Attribution

This project uses the Helsinki-NLP/opus-mt-en-hu model for English↔Hungarian translation via MarianMT.

- **Model:** [Helsinki-NLP/opus-mt-en-hu on Hugging Face](https://huggingface.co/Helsinki-NLP/opus-mt-en-hu)
- **License:** MIT License (see [model card](https://huggingface.co/Helsinki-NLP/opus-mt-en-hu))
- **Attribution:** © Tiedemann, Jörg, OPUS-MT, University of Helsinki

Please review the model's license and terms before using in commercial or public projects.

## 🤝 Contributing

We welcome contributions! Please see our development documentation for implementation guidelines.

## 📄 License

This project is licensed under the MIT License - see the LICENSE file for details.

---

**🎬 Enjoy your translated subtitles with MarianMT's lightning-fast processing and intelligent cross-entry detection!**

</details>
