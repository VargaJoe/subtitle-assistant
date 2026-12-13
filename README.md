# Subtitle Assistant

## Agent-operated subtitle tool (M3 and M7b)

Persistent projects, grouped external-agent translation, protected manual edits
and timing-safe export work with Python 3.10+, without an app-side model login:

```powershell
python -S -m subtitle_translator.tool capabilities --json
python -S -m subtitle_translator.tool project import --input "episode.eng.srt" --source en --target hu --json
python -S -m subtitle_translator.tool project status --project "<returned-project-id>" --json
python -S -m subtitle_translator.tool entry list --project "<returned-project-id>" --limit 50 --json
python -S -m subtitle_translator.tool project export --project "<returned-project-id>" --output "episode.source.srt" --json
```

The original bytes are archived in SQLite. The agent translates whole units and
maps results to fixed timed cue IDs; display wrapping never shifts cue anchors.
Use the [repo skill](skills/subtitle-assistant/SKILL.md) and
[CLI/HTTP workflow](docs/agent-tool-workflow.md). The local API discovers its own
credentials without an account or MCP registration. See the
[contract](docs/tool-v1-contract.md), [M2 pilot](docs/m2-agent-pilot.md) and
[development plan](docs/tool-first-development-plan.md). The [supervised editor](docs/gui-preview.md)
shares versioned story, scene and glossary decisions with the agent. Review a proposed
translation against the saved wording before accepting it. See the [context pilot](docs/m3-m7b-pilot.md).
The [project library](docs/project-library.hu.md) groups films and seasons,
shares context across matching language pairs and queues subtitles for an external agent.
Existing workspaces need an explicit backed-up migration to schema 5. See the [complete season and collection workflow](docs/workflow-m4.md). OAuth remains separate. Partial wording can
be saved and downloaded as a confirmed, visibly marked `draft`, with a separate
review list for video testing. The legacy provider
workflow below is retained separately.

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
- Python 3.8+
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
python tests/test_cross_entry_detection.py

# Test translation with sample file
python main.py "test_sample.srt" --backend marian --verbose
```

## ⚠️ Important Notes

- **MarianMT provides the best local/offline translation quality** and typically achieves 80-90% satisfactory results for subtitle needs, though it may occasionally struggle with specialized argot, formal/informal consistency, and rare unclear outputs.
- If you have internet access and want the strongest overall translation quality, Gemini is the better choice.
- Cross-entry sentence detection is a unique MarianMT feature providing superior translation quality.
- All processing is done locally - no data sent to external services.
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
