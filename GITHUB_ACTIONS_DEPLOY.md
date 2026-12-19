# Padmayra Pipeline on GitHub Actions (Free Tier)

Run the entire Padmayra pipeline **for free** on GitHub Actions:
- **2,000 minutes/month** free for private repos
- **Unlimited** for public repos
- Uses **Groq + Gemini APIs** (free tiers) — NO local Ollama needed

---

## 🏗 Architecture on GitHub Actions

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        GITHUB ACTIONS WORKFLOW                               │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ⏰ SCHEDULE (Daily 6 AM UTC) ──▶ 🔄 WORKFLOW TRIGGER                       │
│         │                                                                    │
│         ▼                                                                    │
│  ☁️ CACHE RESTORE ──▶ Source photos from previous run                        │
│         │                                                                    │
│         ▼                                                                    │
│  🐍 PYTHON + DEPS ──▶ pip install + Playwright Chromium                     │
│         │                                                                    │
│         ▼                                                                    │
│  🔍 VISION AI (API Only)                                                    │
│     ┌─────────────┐  ┌─────────────┐                                        │
│     │   GROQ      │──▶│   GEMINI    │  (Free tiers, no local models)        │
│     │ Llama 3.2   │   │ 1.5 Flash   │                                        │
│     │ Vision      │   │ (1500/day)  │                                        │
│     └─────────────┘   └─────────────┘                                        │
│         │                                                                    │
│         ▼                                                                    │
│  🧠 LOGIC CHECK (Groq Llama 3.2 3B - fast, free)                           │
│         │                                                                    │
│         ▼                                                                    │
│  🎨 POSTER GEN ──▶ 1500×2000 cards (Pillow)                                 │
│  📱 CAROUSEL GEN ──▶ IG/FB slides + captions                                │
│         │                                                                    │
│         ▼                                                                    │
│  📦 ARTIFACTS UPLOAD ──▶ Posters, Carousels, Logs (30-day retention)        │
│         │                                                                    │
│         ▼                                                                    │
│  💾 CACHE SAVE ──▶ Source photos for next run                               │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────────────────┐
│                    EXTERNAL WEBHOOK RECEIVER (Cloudflare Worker)            │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  📱 WhatsApp ──▶ Cloudflare Worker (FREE: 100k req/day)                    │
│                    │                                                         │
│                    ├─▶ Save photo to Cloudflare R2 (FREE: 10 GB)            │
│                    │                                                         │
│                    └─▶ Trigger GitHub Actions via repository_dispatch       │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 🚀 Quick Setup (15 minutes)

### 1. Push to GitHub
```bash
git remote add origin https://github.com/YOUR_USERNAME/padmayra-ai-pipeline.git
git push -u origin master
```

### 2. Add GitHub Secrets
Go to **Settings → Secrets and variables → Actions → New repository secret**

| Secret Name | Value | Required |
|-------------|-------|----------|
| `GROQ_API_KEY` | `gsk_xxx` from console.groq.com | ✅ Yes |
| `GEMINI_API_KEY` | `xxx` from aistudio.google.com | ✅ Yes |
| `WHATSAPP_VERIFY_TOKEN` | `padmayra_verify_2026` | For webhook |
| `WHATSAPP_ACCESS_TOKEN` | Meta WhatsApp token | For webhook |
| `CATALOGUE_PHONES` | `918085962825` | For webhook |
| `DATABASE_URL` | `postgresql://...` | Optional (uses SQLite fallback) |
| `TELEGRAM_BOT_TOKEN` | Bot token | Optional notifications |
| `TELEGRAM_CHAT_ID` | Chat ID | Optional notifications |
| `EMAIL_USERNAME` | Gmail address | Optional failure emails |
| `EMAIL_PASSWORD` | Gmail app password | Optional failure emails |
| `NOTIFICATION_EMAIL` | Your email | Optional failure emails |

### 3. Enable Workflow
- Go to **Actions tab** → Enable workflows
- The workflow runs **daily at 6 AM UTC** automatically
- Or trigger manually: **Actions → Padmayra Daily Pipeline → Run workflow**

### 4. (Optional) Deploy Webhook Receiver
**Cloudflare Worker (Free, 100k req/day):**
```bash
# Install Wrangler
npm install -g wrangler

# Login
wrangler login

# Configure secrets
cd webhook-receiver
wrangler secret put WHATSAPP_VERIFY_TOKEN
wrangler secret put WHATSAPP_ACCESS_TOKEN
wrangler secret put META_APP_SECRET
wrangler secret put GITHUB_TOKEN    # GitHub PAT with repo scope
wrangler secret put GITHUB_REPO     # e.g., username/padmayra-ai-pipeline

# Create R2 bucket
wrangler r2 bucket create padmayra-source-photos

# Deploy
wrangler deploy
```

**Set WhatsApp webhook URL to:** `https://padmayra-webhook.YOUR_SUBDOMAIN.workers.dev/webhook/whatsapp`

---

## 💰 Cost Breakdown

| Component | Free Tier | Monthly Cost |
|-----------|-----------|--------------|
| **GitHub Actions** | 2,000 min (private) / Unlimited (public) | $0 |
| **Groq API** | 30 RPM, ~14K req/day | $0 |
| **Gemini 1.5 Flash** | 1,500 req/day | $0 |
| **Cloudflare Workers** | 100,000 req/day | $0 |
| **Cloudflare R2** | 10 GB storage, 1M reads/mo | $0 |
| **Total** | | **$0/month** |

---

## 📁 Artifacts & Outputs

After each run, download artifacts from **Actions → Run → Artifacts**:

```
padmayra-output-<run_id>.zip/
├── card/
│   ├── out3/           # Posters (S####-c34.jpg)
│   ├── out/            # Plain photos (S####-photo.jpg)
│   ├── carousels/      # Carousel folders
│   │   ├── Maheshwari_p1/
│   │   │   ├── cover_p1.jpg
│   │   │   ├── slide_1_p1.jpg ...
│   │   │   ├── caption_p1.txt
│   │   │   ├── posts_p1.json
│   │   │   ├── contact_sheet_p1.jpg
│   │   │   └── fb/     # Facebook variants
│   └── logs/           # pipeline.log
```

**Retention:** 30 days (configurable in workflow)

---

## ⚙️ Configuration

### Pipeline Options (workflow_dispatch inputs)

| Input | Default | Description |
|-------|---------|-------------|
| `limit` | 20 | Max new photos to process |
| `skip_posters` | false | Skip poster generation |
| `skip_carousels` | false | Skip carousel generation |
| `force_reanalyze` | false | Re-analyze all records |

### Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `PADMAYRA_BASE_PATH` | `/home/runner/work/padmayra/padmayra_data` | Workspace path |
| `LOG_LEVEL` | `INFO` | Logging level |

---

## 🔄 How It Works

### Source Photos Flow
1. **WhatsApp** → Kanchan sends photos
2. **Cloudflare Worker** receives webhook → saves to **R2** → triggers **GitHub Actions**
3. **GitHub Actions** runs → restores photos from **cache** (or downloads from R2)
4. Pipeline processes → generates outputs → uploads **artifacts**
5. Next run → **cache** has previous photos for duplicate detection

### Database
- Uses **SQLite** by default (file in workspace, cached between runs)
- For PostgreSQL: Set `DATABASE_URL` secret + use external DB (Neon, Supabase free tiers)

### Duplicate Detection
- Uses **pHash** (perceptual hash) — works perfectly in GitHub Actions
- CLIP embeddings disabled (needs PyTorch, too heavy for CI)

---

## 🛠 Troubleshooting

| Issue | Solution |
|-------|----------|
| **Workflow timeout (6h)** | Reduce `--limit`, split into multiple runs |
| **Groq rate limit (429)** | Workflow has retry logic; reduce parallel requests |
| **Playwright fails** | `playwright install chromium --with-deps` in workflow |
| **Cache not restoring** | Check cache key matches; artifacts ≠ cache |
| **Webhook not triggering** | Verify Cloudflare Worker logs; check GitHub PAT permissions |
| **Out of disk space** | Clean old artifacts; reduce retention days |

### Debug Commands
```bash
# Check workflow logs
gh run view --log

# Download artifacts locally
gh run download <run_id>

# Trigger manually
gh workflow run padmayra-pipeline.yml -f limit=10

# View cache
gh cache list
```

---

## 📊 Monitoring

### GitHub Actions Dashboard
- **Actions tab** → See all runs, duration, success/failure
- **Artifacts** → Download outputs
- **Cache** → Monitor cache hits/misses

### Notifications (Optional)
- **Telegram**: Set `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID`
- **Email**: Set Gmail secrets for failure alerts

### Health Check Endpoint
Cloudflare Worker: `https://your-worker.workers.dev/health`

---

## 🔐 Security

- **All secrets** in GitHub Secrets (encrypted)
- **No API keys** in code or logs
- **R2 bucket** private by default
- **GitHub PAT** for webhook trigger: `repo` scope only
- **Workflows** run in isolated VMs (ephemeral)

---

## 🎯 Next Steps

1. **Push repo** → Enable Actions
2. **Add secrets** → Groq + Gemini keys minimum
3. **Run manually** first: Actions → Run workflow
4. **Check artifacts** → Verify posters/carousels
5. **Deploy webhook** → Cloudflare Worker for automation
6. **Set schedule** → Daily at your preferred time

---

## 📝 Example: Manual Run for Testing

```bash
# Trigger with custom options
gh workflow run padmayra-pipeline.yml \
  -f limit=5 \
  -f skip_posters=false \
  -f skip_carousels=false

# Watch logs
gh run watch
```

---

**Your pipeline now runs 100% free on GitHub! 🎉**

No VPS, no server maintenance, no monthly bills — just push code and GitHub runs it.