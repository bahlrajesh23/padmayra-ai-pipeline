# Padmayra AI Pipeline 🎨

**Free-tier, open-source pipeline for saree catalogue automation:**
WhatsApp → Vision AI → Catalogue → Posters → Carousels → Instagram/Facebook

Runs entirely on **free tiers**: 
- **GitHub Actions** (2,000 min/mo free) + **Groq/Gemini APIs** (free tiers) — **NO server needed**
- Or **Hostinger VPS** + **Ollama local** for full control

---

## ☁️ Deployment Options

| Option | Cost | Best For | Setup Time |
|--------|------|----------|------------|
| **GitHub Actions** 🆓 | **$0/month** | Hands-off, auto-scaling, no server | 15 min |
| **Hostinger VPS** | ~$15-25/mo | Full control, webhook receiver, local models | 30 min |

> **Recommendation:** Start with **GitHub Actions** — zero cost, zero maintenance, runs daily automatically.

---

## 🏗 Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                           PADMAYRA AI PIPELINE                               │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  📸 SOURCE PHOTOS (C:\Users\RAJESH\Python\card\carousels\mah_src)           │
│        │                                                                     │
│        ▼                                                                     │
│  🔍 VISION AI (Fallback Chain)                                              │
│     ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐     │
│     │   GROQ      │──▶│   GEMINI    │──▶│  OLLAMA     │──▶│  OLLAMA     │     │
│     │ Llama 3.2   │   │ 1.5 Flash   │   │ Qwen2-VL 7B │   │ LLaVA 34B   │     │
│     │ Vision (Free)│   │ (1500/day)  │   │  (Local)    │   │  (Local)    │     │
│     └─────────────┘   └─────────────┘   └─────────────┘   └─────────────┘     │
│        │                                                                     │
│        ▼                                                                     │
│  🧠 LOGIC CHECKER (Ollama Llama 3.2 / Nemotron)                             │
│     • Collection validation (Gadwal→Paithani)                               │
│     • Colour normalization                                                  │
│     • Completeness & price sanity                                           │
│     • Duplicate detection (pHash + CLIP)                                    │
│        │                                                                     │
│        ▼                                                                     │
│  🎨 POSTER GENERATOR (Pillow)                                               │
│     • 1500×2000 PADMAYRA card with all details                              │
│     • Plain photo copy                                                      │
│        │                                                                     │
│        ▼                                                                     │
│  📱 CAROUSEL GENERATOR (Pillow)                                             │
│     • Cover (1080×1350) + Slides (4:5 padded)                               │
│     • Instagram version (plain)                                             │
│     • Facebook version (+ www.padmayra.com strip)                           │
│     • Captions + posts.json + contact sheet                                 │
│        │                                                                     │
│        ▼                                                                     │
│  📤 MANUAL POSTING via Meta Business Suite                                  │
│     (Claude in Chrome → Playwright automation ready)                        │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 🚀 Quick Start

### 1. Install Dependencies

```bash
cd padmayra_ai_pipeline
pip install -r requirements.txt
```

### 2. Configure Free Tier APIs

Create `.env` file:

```bash
# Groq (Primary Vision) — FREE, unlimited* — Get key at console.groq.com
GROQ_API_KEY=gsk_xxxxxxxxxxxxxxxxxxxxxxxx

# Google AI Studio (Backup Vision) — FREE 1500 req/day — Get key at aistudio.google.com
GEMINI_API_KEY=xxxxxxxxxxxxxxxxxxxxxxxx

# Ollama (Local Logic + Vision Backup) — FREE, runs locally
# Install: curl -fsSL https://ollama.com/install.sh | sh
# Pull models: ollama pull qwen2-vl:7b && ollama pull llama3.2:3b
OLLAMA_LOGIC_MODEL=llama3.2:3b  # or nemotron3-ultra

# Paths (adjust for your machine)
PADMAYRA_BASE_PATH=C:\Users\RAJESH\Python
LOG_LEVEL=INFO
```

> **Groq is recommended as primary** — fastest, highest quality, generous free tier.
> **Gemini 1.5 Flash** as backup — excellent quality, 1500 requests/day free.
> **Ollama local** as offline backup — privacy, no rate limits, runs on your GPU/CPU.

### 3. Install Ollama (for local logic/vision)

```bash
# Windows: Download from ollama.com/download
# Or via winget:
winget install Ollama.Ollama

# Pull models (choose based on your VRAM):
# Low VRAM (4-8 GB): qwen2-vl:7b + llama3.2:3b
ollama pull qwen2-vl:7b
ollama pull llama3.2:3b

# High VRAM (12+ GB): llava:34b + nemotron3-ultra
ollama pull llava:34b
ollama pull nemotron3-ultra

# Start Ollama server (runs on localhost:11434)
ollama serve
```

### 4. Prepare Source Photos

Place saree photos in:
```
C:\Users\RAJESH\Python\card\carousels\mah_src\
```
(Or update `PADMAYRA_BASE_PATH` in `.env`)

### 5. Run Pipeline

```bash
# Full pipeline (ingest → analyze → posters → carousels)
python -m padmayra_ai_pipeline run

# Process only 20 new photos
python -m padmayra_ai_pipeline run --limit 20

# Just analyze new photos
python -m padmayra_ai_pipeline analyze

# Re-analyze one record (Re-read button equivalent)
python -m padmayra_ai_pipeline analyze --code S0361

# Compare ALL vision providers on one record
python -m padmayra_ai_pipeline compare --code S0361

# Generate posters for approved records
python -m padmayra_ai_pipeline posters

# Generate carousels
python -m padmayra_ai_pipeline carousels

# Hide duplicates
python -m padmayra_ai_pipeline duplicates

# Export catalogue backup
python -m padmayra_ai_pipeline export -o catalogue_backup.json
```

---

## ☁️ GitHub Actions Deployment (FREE - No Server!)

Run the pipeline **automatically daily** on GitHub Actions free tier (2,000 min/mo).

### Quick Setup

1. **Push to GitHub**
   ```bash
   git remote add origin https://github.com/YOUR_USERNAME/padmayra-ai-pipeline.git
   git push -u origin master
   ```

2. **Add Secrets** (Settings → Secrets → Actions)
   | Secret | Required | Source |
   |--------|----------|--------|
   | `GROQ_API_KEY` | ✅ | console.groq.com |
   | `GEMINI_API_KEY` | ✅ | aistudio.google.com |
   | `WHATSAPP_VERIFY_TOKEN` | For webhook | Any string |
   | `WHATSAPP_ACCESS_TOKEN` | For webhook | Meta Developer Console |
   | `CATALOGUE_PHONES` | For webhook | `918085962825` |

3. **Enable Workflow**
   - Actions tab → Enable workflows
   - Runs daily at 6 AM UTC automatically
   - Or manual: Actions → Padmayra Daily Pipeline → Run workflow

4. **Download Artifacts**
   - Actions → Run → Artifacts → `padmayra-output-<run_id>.zip`
   - Contains: posters, carousels, captions, contact sheets

### Webhook Automation (Optional)
Deploy **Cloudflare Worker** (free, 100k req/day) to receive WhatsApp photos → trigger GitHub Actions:
```bash
cd webhook-receiver
wrangler secret put WHATSAPP_VERIFY_TOKEN
wrangler secret put WHATSAPP_ACCESS_TOKEN
wrangler secret put GITHUB_TOKEN    # GitHub PAT with repo scope
wrangler secret put GITHUB_REPO     # username/repo
wrangler deploy
```
Set WhatsApp webhook URL to: `https://padmayra-webhook.YOUR_SUBDOMAIN.workers.dev/webhook/whatsapp`

See [GITHUB_ACTIONS_DEPLOY.md](GITHUB_ACTIONS_DEPLOY.md) for complete guide.

---

## 🎯 Commands Reference

| Command | Description |
|---------|-------------|
| `run [--limit N]` | Full pipeline cycle |
| `analyze [--code SXXXX] [--limit N]` | Analyze new or specific record |
| `compare --code SXXXX` | Compare all vision providers on one record |
| `duplicates` | Detect & hide duplicate sarees |
| `posters` | Generate PADMAYRA posters + plain photos |
| `carousels` | Generate Instagram/Facebook carousel assets |
| `export -o file.json` | Export catalogue to JSON |

---

## 📁 Output Structure

```
C:\Users\RAJESH\Python\
├── card\
│   ├── out3\                    # Posters (S####-c34.jpg)
│   ├── out\                     # Plain photos (S####-photo.jpg)
│   ├── carousels\
│   │   ├── Maheshwari_p1\       # Carousel part 1
│   │   │   ├── cover_p1.jpg
│   │   │   ├── slide_1_p1.jpg
│   │   │   ├── slide_2_p1.jpg
│   │   │   ├── ...
│   │   │   ├── caption_p1.txt   # Instagram caption
│   │   │   ├── posts_p1.json    # Metadata
│   │   │   ├── contact_sheet_p1.jpg
│   │   │   └── fb\              # Facebook variants (with website strip)
│   │   │       ├── slide_1_p1.jpg
│   │   │       └── ...
│   │   └── ...
│   ├── posted.json              # Posted records tracking
│   └── social.json              # Daily/monthly limits state
└── logs\
    └── pipeline.log
```

---

## 🔧 Configuration

All settings in `config.py` or via environment variables:

| Variable | Default | Description |
|----------|---------|-------------|
| `GROQ_API_KEY` | Required | Groq API key (primary vision) |
| `GEMINI_API_KEY` | Optional | Google AI Studio key (backup vision) |
| `OLLAMA_LOGIC_MODEL` | `llama3.2:3b` | Ollama model for logic checking |
| `PADMAYRA_BASE_PATH` | `C:\Users\RAJESH\Python` | Base working directory |
| `LOG_LEVEL` | `INFO` | Logging level |

### Vision Provider Priority (configurable)

1. **Groq** — `llama-3.2-90b-vision-preview` (Free, Fast, Best)
2. **Gemini** — `gemini-1.5-flash` (Free 1500/day, Excellent)
3. **Ollama Qwen2-VL** — `qwen2-vl:7b` (Local, Good, Low VRAM)
4. **Ollama LLaVA** — `llava:34b` (Local, Best Local, High VRAM)

---

## 🧪 Testing Vision Providers

```bash
# Test Groq on one image
python -c "
from padmayra_ai_pipeline.vision import GroqVisionProvider
from padmayra_ai_pipeline.config import config
provider = GroqVisionProvider([p for p in config.vision_providers if p.name=='groq'][0])
result = provider.analyze(Path(r'C:\path\to\saree.jpg'), open('prompts.py').read())
print(result.attributes.product_name)
print(result.attributes.collection)
print(result.attributes.confidence)
"
```

```bash
# Compare all providers on one record
python -m padmayra_ai_pipeline compare --code S0361
```

Output:
```
Provider Comparison for S0361:
  ✓ groq (llama-3.2-90b-vision-preview) - 1234ms
      Maheshwari Silk Saree in Crimson | Maheshwari | Crimson | Conf: 0.94
  ✓ gemini (gemini-1.5-flash) - 2100ms
      Maheshwari Silk Saree in Red | Maheshwari | Red | Conf: 0.91
  ✓ ollama_qwen (qwen2-vl:7b) - 8500ms
      Maheshwari Saree Red | Maheshwari | Red | Conf: 0.78
  ✗ ollama_llava (llava:34b) - 15000ms
      ERROR: CUDA out of memory
```

---

## 🎨 Poster Template

The poster generator creates **1500×2000 (3:4)** cards with:

```
┌─────────────────────────────────────┐
│        [Saree Photo - 3:4 crop]     │
├─────────────────────────────────────┤
│        [COLLECTION BADGE]           │
│   Maheshwari Silk Saree in Crimson  │
│                                     │
│  Material: Silk      Weave: Handloom│
│  Colour: Crimson     Border: Gold   │
│                                     │
│           ₹12,500                   │
│                                     │
│  Elegant Maheshwari silk saree...   │
│                                     │
│              PADMAYRA               │
│            Code: S0361              │
└─────────────────────────────────────┘
```

Customize in `poster.py`:
- Fonts (place `.ttf` files in `padmayra_ai_pipeline/fonts/`)
- Colors, layout, logo
- Collection badge colors

---

## 📱 Carousel Output

**Instagram (10 slides max):**
- Cover: Logo + PADMAYRA + Collection + Features + 3×3 grid + Tagline
- Slides 1-9: Saree photos padded to 4:5 on white, numbered
- Caption: Title, Collection, Details, "Swipe to see 1–9", Numbered colours, CTA, 10 hashtags

**Facebook (separate folder `fb/`):**
- Identical slides + `www.padmayra.com` strip at bottom
- Same caption
- Posted separately (Meta link limit: 8/month with external link)

---

## 🔄 Integration with Existing Workflow

### Catalogue Sync (wa.geminitechlabs.com)

The pipeline works with your existing catalogue. To sync:

```python
# In your catalogue app, after human review:
from padmayra_ai_pipeline.pipeline import PadmayraPipeline

pipeline = PadmayraPipeline()
record = pipeline.get_record("S0361")

# Human corrected colour in catalogue UI
record.attributes.colour = "Crimson"  # Updated from UI
record.mark_edited(by="kanchan")      # Prevents AI overwrite

# Generate assets
pipeline.generate_poster_assets(record)
```

### Re-read Button Equivalent

```python
# Force re-analysis (overwrites unless edited)
attrs = pipeline.reanalyze_record("S0361")
```

### Daily/Monthly Limits

```python
# Check Instagram daily count
print(pipeline.state.ig_daily_count)  # Resets daily

# Check Facebook monthly link count
print(pipeline.state.fb_monthly_link_count)  # Resets 1st of month
```

---

## 🛠 Troubleshooting

### Groq Rate Limited (429)
- Groq free tier: ~30 RPM. Pipeline has built-in retry.
- If persistent, enable Gemini as primary in `config.py`.

### Ollama CUDA Out of Memory
- Use smaller model: `ollama pull qwen2-vl:7b` (needs ~6 GB VRAM)
- Or CPU-only: `OLLAMA_LOGIC_MODEL=llama3.2:3b` (runs on CPU, slower)

### Fonts Not Found
```bash
# Windows: Copy fonts to pipeline fonts dir
mkdir padmayra_ai_pipeline\fonts
copy C:\Windows\Fonts\dejavu*.ttf padmayra_ai_pipeline\fonts\
```

### Duplicate Detection Too Aggressive
Adjust in `config.py`:
```python
duplicate_threshold: float = 0.92  # Lower = more sensitive
clip_similarity_threshold: float = 0.88
```

---

## 📊 Free Tier Limits Summary

| Service | Free Limit | Cost After |
|---------|------------|------------|
| **Groq (Llama 3.2 Vision)** | 30 RPM, 14,400/day* | Pay-as-you-go |
| **Gemini 1.5 Flash** | 1,500 req/day | $0.075/1K |
| **Ollama (Local)** | Unlimited | Hardware only |
| **Pillow/OpenCV** | Unlimited | Free |
| **Meta Graph API** | Free (app review needed) | Free |

*Groq limits are generous but not officially published. Monitor usage.

---

## 🔐 Security Notes

- **API keys** in `.env` (never commit)
- **Photos** processed locally or sent to APIs (Groq/Gemini/Ollama)
- **No data** stored by pipeline except local JSON state
- **Ollama** runs 100% locally — zero data leaves your machine

---

## 🤝 Contributing

1. Fork & clone
2. Add vision provider in `vision.py` (implement `VisionProvider` ABC)
3. Add tests in `tests/`
4. PR with description

---

## 📄 License

MIT — Free for commercial use.

---

## 🙏 Acknowledgments

- **Groq** for blazing fast free vision API
- **Google AI Studio** for Gemini free tier
- **Ollama** for making local LLMs accessible
- **Pillow** for rock-solid image processing
- **Meta** for Business Suite (manual posting route)

---

**Built for Padmayra • Made with ❤️ in Python**