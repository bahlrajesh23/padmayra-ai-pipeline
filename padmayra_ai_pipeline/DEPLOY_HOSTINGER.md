# Deploying Padmayra AI Pipeline on Hostinger

## 🎯 Choose Your Hostinger Plan

| Plan | Suitability | Notes |
|------|-------------|-------|
| **Shared Hosting** | ❌ Not suitable | No root access, no Docker, no Ollama, no Chrome |
| **VPS (KVM 2+)** | ✅ **Recommended** | Full root, 4-8 GB RAM, 2-4 vCPU — runs Ollama + Python + Chrome |
| **Cloud Hosting** | ✅ Good | Managed, scalable, but limited root access |
| **CyberPanel VPS** | ✅ Good | Pre-installed control panel, easier management |

**Minimum VPS Specs for Free-Tier Pipeline:**
- **RAM**: 8 GB (6 GB for Ollama qwen2-vl:7b + 2 GB for Python/Chrome)
- **vCPU**: 2-4 cores
- **Storage**: 50 GB SSD (images + models + OS)
- **OS**: Ubuntu 22.04 or 24.04 LTS

---

## 🚀 Option A: VPS Deployment (Recommended)

### 1. Provision VPS
```bash
# In Hostinger hPanel → VPS → Create New
# Choose: Ubuntu 22.04, 8 GB RAM, 2 vCPU, 100 GB SSD
# Set root password / SSH key
```

### 2. Initial Server Setup
```bash
# SSH into your VPS
ssh root@YOUR_VPS_IP

# Update system
apt update && apt upgrade -y

# Install essentials
apt install -y git curl wget htop vim python3 python3-pip python3-venv \
    chromium-browser chromium-chromedriver \
    nginx certbot python3-certbot-nginx \
    supervisor redis-server postgresql postgresql-contrib

# Create app user
adduser --disabled-password --gecos "" padmayra
usermod -aG sudo padmayra
su - padmayra
```

### 3. Install Ollama (Local LLM)
```bash
# As padmayra user
curl -fsSL https://ollama.com/install.sh | sh

# Start Ollama service
sudo systemctl enable ollama
sudo systemctl start ollama

# Pull models (choose based on your RAM)
# 8 GB RAM: qwen2-vl:7b (vision) + llama3.2:3b (logic)
ollama pull qwen2-vl:7b
ollama pull llama3.2:3b

# Verify
ollama list
```

### 4. Deploy Pipeline Code
```bash
# As padmayra user
cd /home/padmayra
git clone https://github.com/YOUR_REPO/padmayra_ai_pipeline.git
cd padmayra_ai_pipeline

# Create virtual environment
python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

# Install Playwright browsers
playwright install chromium
playwright install-deps
```

### 5. Configure Environment
```bash
# Create .env file
cat > .env << 'EOF'
# API Keys (get from respective consoles)
GROQ_API_KEY=gsk_xxxxxxxxxxxxxxxxxxxxxxxx
GEMINI_API_KEY=xxxxxxxxxxxxxxxxxxxxxxxx

# Ollama (local)
OLLAMA_LOGIC_MODEL=llama3.2:3b

# Paths
PADMAYRA_BASE_PATH=/home/padmayra/padmayra_data
LOG_LEVEL=INFO

# Database (if using PostgreSQL on same server)
DATABASE_URL=postgresql://padmayra:password@localhost:5432/padmayra
EOF

# Create data directories
mkdir -p /home/padmayra/padmayra_data/{card/carousels/mah_src,card/out3,card/out,card/carousels,logs}
mkdir -p /home/padmayra/padmayra_ai_pipeline/fonts

# Copy fonts
cp /usr/share/fonts/truetype/dejavu/DejaVuSans*.ttf /home/padmayra/padmayra_ai_pipeline/fonts/ 2>/dev/null || \
    cp /usr/share/fonts/truetype/liberation/LiberationSans*.ttf /home/padmayra/padmayra_ai_pipeline/fonts/
```

### 6. Set Up PostgreSQL Database
```bash
# As root
sudo -u postgres psql << 'EOF'
CREATE DATABASE padmayra;
CREATE USER padmayra WITH ENCRYPTED PASSWORD 'your_secure_password';
GRANT ALL PRIVILEGES ON DATABASE padmayra TO padmayra;
\q
EOF

# Run migrations (create tables)
cd /home/padmayra/padmayra_ai_pipeline
source venv/bin/activate
python -c "
from padmayra_ai_pipeline.database import init_db
init_db()
print('Database initialized')
"
```

### 7. Create Systemd Services

#### Main Pipeline Service (runs daily)
```bash
sudo tee /etc/systemd/system/padmayra-pipeline.service << 'EOF'
[Unit]
Description=Padmayra AI Pipeline - Daily Run
After=network.target ollama.service postgresql.service

[Service]
Type=oneshot
User=padmayra
WorkingDirectory=/home/padmayra/padmayra_ai_pipeline
Environment=PATH=/home/padmayra/padmayra_ai_pipeline/venv/bin
ExecStart=/home/padmayra/padmayra_ai_pipeline/venv/bin/python -m padmayra_ai_pipeline run
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
EOF
```

#### Pipeline Timer (daily at 6 AM)
```bash
sudo tee /etc/systemd/system/padmayra-pipeline.timer << 'EOF'
[Unit]
Description=Run Padmayra Pipeline daily at 6 AM

[Timer]
OnCalendar=*-*-* 06:00:00
Persistent=true
RandomizedDelaySec=30m

[Install]
WantedBy=timers.target
EOF
```

#### Webhook Receiver (for WhatsApp messages)
```bash
sudo tee /etc/systemd/system/padmayra-webhook.service << 'EOF'
[Unit]
Description=Padmayra WhatsApp Webhook Receiver
After=network.target postgresql.service

[Service]
Type=simple
User=padmayra
WorkingDirectory=/home/padmayra/padmayra_ai_pipeline
Environment=PATH=/home/padmayra/padmayra_ai_pipeline/venv/bin
EnvironmentFile=/home/padmayra/padmayra_ai_pipeline/.env
ExecStart=/home/padmayra/padmayra_ai_pipeline/venv/bin/python -m padmayra_ai_pipeline.webhook
Restart=always
RestartSec=10
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
EOF
```

#### Nginx Reverse Proxy (for webhook + web UI)
```bash
sudo tee /etc/nginx/sites-available/padmayra << 'EOF'
server {
    listen 80;
    server_name wa.yourdomain.com;  # Change to your domain

    # Webhook endpoint
    location /webhook/whatsapp {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    # Web UI (optional)
    location / {
        proxy_pass http://127.0.0.1:8001;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
    }
}
EOF

sudo ln -s /etc/nginx/sites-available/padmayra /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
```

### 8. Enable Services
```bash
sudo systemctl daemon-reload
sudo systemctl enable padmayra-pipeline.timer
sudo systemctl start padmayra-pipeline.timer
sudo systemctl enable padmayra-webhook
sudo systemctl start padmayra-webhook

# Check status
sudo systemctl status padmayra-webhook
sudo systemctl list-timers padmayra-pipeline.timer
```

### 9. SSL Certificate (Let's Encrypt)
```bash
sudo certbot --nginx -d wa.yourdomain.com
# Follow prompts, choose redirect HTTP to HTTPS
```

### 10. Configure WhatsApp Webhook
In Meta Developer Console → WhatsApp Business API → Configuration:
- **Webhook URL**: `https://wa.yourdomain.com/webhook/whatsapp`
- **Verify Token**: Set in `.env` as `WHATSAPP_VERIFY_TOKEN`
- **Fields**: messages, message_deliveries, message_reads

---

## 🔧 Option B: Docker Deployment (Cleaner)

### docker-compose.yml
```yaml
version: '3.8'

services:
  # Main pipeline
  pipeline:
    build: .
    container_name: padmayra-pipeline
    user: "1000:1000"
    volumes:
      - ./padmayra_data:/home/padmayra/padmayra_data
      - ./padmayra_ai_pipeline:/app/padmayra_ai_pipeline
      - ./fonts:/app/padmayra_ai_pipeline/fonts
      - /etc/localtime:/etc/localtime:ro
    environment:
      - GROQ_API_KEY=${GROQ_API_KEY}
      - GEMINI_API_KEY=${GEMINI_API_KEY}
      - OLLAMA_LOGIC_MODEL=llama3.2:3b
      - PADMAYRA_BASE_PATH=/home/padmayra/padmayra_data
      - LOG_LEVEL=INFO
      - DATABASE_URL=postgresql://padmayra:password@db:5432/padmayra
    depends_on:
      - ollama
      - db
    deploy:
      resources:
        limits:
          memory: 4G

  # Ollama service
  ollama:
    image: ollama/ollama:latest
    container_name: padmayra-ollama
    volumes:
      - ollama_data:/root/.ollama
    ports:
      - "11434:11434"
    deploy:
      resources:
        limits:
          memory: 6G
        reservations:
          devices:
            - driver: nvidia
              count: 1
              capabilities: [gpu]

  # PostgreSQL
  db:
    image: postgres:16
    container_name: padmayra-db
    environment:
      POSTGRES_DB: padmayra
      POSTGRES_USER: padmayra
      POSTGRES_PASSWORD: password
    volumes:
      - pg_data:/var/lib/postgresql/data
    ports:
      - "5432:5432"

  # Redis for caching/queue
  redis:
    image: redis:7-alpine
    container_name: padmayra-redis
    ports:
      - "6379:6379"
    volumes:
      - redis_data:/data

  # Nginx reverse proxy
  nginx:
    image: nginx:alpine
    container_name: padmayra-nginx
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./nginx.conf:/etc/nginx/nginx.conf:ro
      - ./certbot/conf:/etc/letsencrypt:ro
      - ./certbot/www:/var/www/certbot:ro
    depends_on:
      - pipeline
      - webhook

  # Webhook receiver
  webhook:
    build: .
    container_name: padmayra-webhook
    command: python -m padmayra_ai_pipeline.webhook
    user: "1000:1000"
    volumes:
      - ./padmayra_ai_pipeline:/app/padmayra_ai_pipeline
      - ./padmayra_data:/home/padmayra/padmayra_data
    environment:
      - GROQ_API_KEY=${GROQ_API_KEY}
      - GEMINI_API_KEY=${GEMINI_API_KEY}
      - DATABASE_URL=postgresql://padmayra:password@db:5432/padmayra
    depends_on:
      - db
      - ollama

  # Certbot for SSL
  certbot:
    image: certbot/certbot
    container_name: padmayra-certbot
    volumes:
      - ./certbot/conf:/etc/letsencrypt
      - ./certbot/www:/var/www/certbot
    entrypoint: "/bin/sh -c 'trap exit TERM; while :; do certbot renew; sleep 12h & wait $${!}; done'"

volumes:
  ollama_data:
  pg_data:
  redis_data:
```

### Dockerfile
```dockerfile
FROM python:3.11-slim

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    git curl wget \
    chromium chromium-driver \
    libnss3 libnspr4 libatk1.0-0 libatk-bridge2.0-0 libcups2 libdrm2 \
    libxkbcommon0 libxcomposite1 libxdamage1 libxfixes3 libxrandr2 \
    libgbm1 libasound2 libpango-1.0-0 libcairo2 \
    && rm -rf /var/lib/apt/lists/*

# Create user
RUN useradd -m -u 1000 padmayra
USER padmayra
WORKDIR /home/padmayra

# Install Python deps
COPY --chown=padmayra:padmayra padmayra_ai_pipeline/requirements.txt .
RUN pip install --user --no-cache-dir -r requirements.txt

# Install Playwright
RUN python -m playwright install chromium --with-deps

# Copy app
COPY --chown=padmayra:padmayra padmayra_ai_pipeline /home/padmayra/padmayra_ai_pipeline
COPY --chown=padmayra:padmayra fonts /home/padmayra/padmayra_ai_pipeline/fonts

ENV PATH="/home/padmayra/.local/bin:${PATH}"
ENV PADMAYRA_BASE_PATH=/home/padmayra/padmayra_data

WORKDIR /home/padmayra/padmayra_ai_pipeline

CMD ["python", "-m", "padmayra_ai_pipeline", "run"]
```

### Deploy with Docker
```bash
# On VPS
git clone https://github.com/YOUR_REPO/padmayra_ai_pipeline.git
cd padmayra_ai_pipeline

# Create .env
cp .env.example .env
# Edit .env with your keys

# Start
docker-compose up -d

# Pull Ollama models
docker-compose exec ollama ollama pull qwen2-vl:7b
docker-compose exec ollama ollama pull llama3.2:3b

# Check logs
docker-compose logs -f pipeline
```

---

## 📊 Monitoring & Maintenance

### Health Check Script
```bash
cat > /home/padmayra/health_check.sh << 'EOF'
#!/bin/bash
echo "=== Padmayra Health Check $(date) ==="

# Check services
systemctl is-active --quiet padmayra-webhook && echo "✓ Webhook: RUNNING" || echo "✗ Webhook: DOWN"
systemctl is-active --quiet ollama && echo "✓ Ollama: RUNNING" || echo "✗ Ollama: DOWN"
systemctl is-active --quiet postgresql && echo "✓ PostgreSQL: RUNNING" || echo "✗ PostgreSQL: DOWN"
systemctl is-active --quiet nginx && echo "✓ Nginx: RUNNING" || echo "✗ Nginx: DOWN"

# Check Ollama models
ollama list | grep -q "qwen2-vl:7b" && echo "✓ qwen2-vl:7b: LOADED" || echo "✗ qwen2-vl:7b: MISSING"
ollama list | grep -q "llama3.2:3b" && echo "✓ llama3.2:3b: LOADED" || echo "✗ llama3.2:3b: MISSING"

# Check disk space
df -h /home/padmayra | awk 'NR==2 {print "Disk: " $3 "/" $2 " (" $5 " used)"}'

# Check memory
free -h | awk 'NR==2 {print "RAM: " $3 "/" $2}'

# Check pipeline last run
if [ -f /home/padmayra/padmayra_data/card/social.json ]; then
    last_run=$(jq -r '.last_run' /home/padmayra/padmayra_data/card/social.json 2>/dev/null || echo "never")
    echo "Last pipeline run: $last_run"
fi

# Check IG daily count
ig_count=$(jq -r '.ig_daily_count' /home/padmayra/padmayra_data/card/social.json 2>/dev/null || echo "0")
echo "Instagram posts today: $ig_count/50"
EOF

chmod +x /home/padmayra/health_check.sh
# Add to cron every 30 min
echo "*/30 * * * * /home/padmayra/health_check.sh >> /home/padmayra/logs/health.log 2>&1" | crontab -
```

### Log Rotation
```bash
sudo tee /etc/logrotate.d/padmayra << 'EOF'
/home/padmayra/padmayra_data/logs/*.log {
    daily
    rotate 14
    compress
    delaycompress
    missingok
    notifempty
    create 644 padmayra padmayra
}
EOF
```

### Backup Script
```bash
cat > /home/padmayra/backup.sh << 'EOF'
#!/bin/bash
BACKUP_DIR="/home/padmayra/backups"
DATE=$(date +%Y%m%d_%H%M%S)
mkdir -p $BACKUP_DIR

# Backup database
pg_dump -h localhost -U padmayra padmayra | gzip > $BACKUP_DIR/db_$DATE.sql.gz

# Backup data (exclude large model files)
tar -czf $BACKUP_DIR/data_$DATE.tar.gz \
    --exclude='*/.ollama' \
    --exclude='*/__pycache__' \
    --exclude='*.log' \
    /home/padmayra/padmayra_data /home/padmayra/padmayra_ai_pipeline/.env

# Keep last 7 days
find $BACKUP_DIR -name "*.gz" -mtime +7 -delete
find $BACKUP_DIR -name "*.tar.gz" -mtime +7 -delete

echo "Backup completed: $DATE"
EOF

chmod +x /home/padmayra/backup.sh
# Daily at 2 AM
echo "0 2 * * * /home/padmayra/backup.sh >> /home/padmayra/logs/backup.log 2>&1" | crontab -
```

---

## 🌐 Webhook Receiver Code (Add to Pipeline)

Create `padmayra_ai_pipeline/webhook.py`:
```python
"""
WhatsApp Webhook Receiver for Hostinger VPS.
Receives messages from Meta WhatsApp Cloud API.
"""
from __future__ import annotations
import os
import logging
from pathlib import Path
from fastapi import FastAPI, Request, Header, HTTPException, Query
from fastapi.responses import PlainTextResponse
import httpx

from .config import config
from .pipeline import PadmayraPipeline

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Padmayra WhatsApp Webhook")
pipeline = PadmayraPipeline()

WHATSAPP_VERIFY_TOKEN = os.getenv("WHATSAPP_VERIFY_TOKEN", "padmayra_verify_2026")
META_APP_SECRET = os.getenv("META_APP_SECRET", "")


@app.get("/webhook/whatsapp")
async def verify_webhook(
    hub_mode: str = Query(alias="hub.mode"),
    hub_challenge: str = Query(alias="hub.challenge"),
    hub_verify_token: str = Query(alias="hub.verify_token"),
):
    """Meta webhook verification."""
    if hub_mode == "subscribe" and hub_verify_token == WHATSAPP_VERIFY_TOKEN:
        logger.info("Webhook verified successfully")
        return PlainTextResponse(hub_challenge)
    logger.warning("Webhook verification failed")
    raise HTTPException(status_code=403, detail="Verification failed")


@app.post("/webhook/whatsapp")
async def receive_whatsapp(
    request: Request,
    x_hub_signature_256: str = Header(None, alias="X-Hub-Signature-256"),
):
    """Receive WhatsApp messages from Meta."""
    body = await request.body()
    
    # Verify signature (optional but recommended)
    if META_APP_SECRET and x_hub_signature_256:
        import hmac, hashlib
        expected = "sha256=" + hmac.new(
            META_APP_SECRET.encode(), body, hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(expected, x_hub_signature_256):
            raise HTTPException(status_code=401, detail="Invalid signature")

    data = await request.json()
    logger.info(f"Received webhook: {data}")

    # Process WhatsApp message
    try:
        await process_whatsapp_message(data)
    except Exception as e:
        logger.exception(f"Error processing message: {e}")

    return {"status": "ok"}


async def process_whatsapp_message(data: dict):
    """Process incoming WhatsApp message and save to catalogue."""
    entry = data.get("entry", [])
    for e in entry:
        changes = e.get("changes", [])
        for change in changes:
            value = change.get("value", {})
            messages = value.get("messages", [])
            contacts = value.get("contacts", [])
            
            for msg in messages:
                from_number = msg.get("from", "")
                msg_type = msg.get("type", "")
                msg_id = msg.get("id", "")
                timestamp = msg.get("timestamp", "")
                
                # Only process from catalogue numbers
                catalogue_phones = os.getenv("CATALOGUE_PHONES", "").split(",")
                if from_number not in catalogue_phones:
                    logger.info(f"Ignoring message from non-catalogue number: {from_number}")
                    continue
                
                if msg_type == "image":
                    # Download image from Meta
                    media_id = msg["image"]["id"]
                    image_url = await download_media(media_id)
                    
                    # Save to source directory
                    source_dir = config.source_photos_dir
                    source_dir.mkdir(parents=True, exist_ok=True)
                    
                    # Generate filename
                    import time
                    filename = f"{from_number}_{msg_id}_{int(time.time())}.jpg"
                    filepath = source_dir / filename
                    
                    async with httpx.AsyncClient() as client:
                        resp = await client.get(image_url)
                        resp.raise_for_status()
                        filepath.write_bytes(resp.content)
                    
                    logger.info(f"Saved image: {filepath}")
                    
                    # Trigger pipeline for new photo (or let daily cron handle it)
                    # pipeline.ingest_new_photos(limit=1)


async def download_media(media_id: str) -> str:
    """Get media URL from Meta Graph API."""
    access_token = os.getenv("WHATSAPP_ACCESS_TOKEN")
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"https://graph.facebook.com/v18.0/{media_id}",
            headers={"Authorization": f"Bearer {access_token}"}
        )
        resp.raise_for_status()
        return resp.json()["url"]


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
```

Add to `requirements.txt`:
```
fastapi>=0.100.0
uvicorn>=0.23.0
python-multipart>=0.0.6
```

---

## 📝 Quick Deploy Checklist

- [ ] Provision Hostinger VPS (8 GB RAM, Ubuntu 22.04)
- [ ] SSH in, run initial setup script
- [ ] Install Ollama + pull models (qwen2-vl:7b, llama3.2:3b)
- [ ] Clone pipeline repo, create venv, install deps
- [ ] Configure `.env` with API keys
- [ ] Set up PostgreSQL database
- [ ] Create systemd services (webhook, pipeline timer)
- [ ] Configure Nginx + SSL (Certbot)
- [ ] Set up Meta WhatsApp webhook URL
- [ ] Test: `python -m padmayra_ai_pipeline run --limit 5`
- [ ] Set up monitoring (health check + backup cron)
- [ ] Configure log rotation

---

## 💰 Estimated Monthly Cost on Hostinger

| Component | Cost |
|-----------|------|
| **VPS KVM 2** (8 GB RAM, 2 vCPU, 100 GB SSD) | ~$15-25/mo |
| **Domain + SSL** | Free with Hostinger / ~$10/yr |
| **API Usage** (Groq, Gemini free tiers) | $0 |
| **Total** | **~$15-25/mo** |

---

## 🆘 Troubleshooting

| Issue | Solution |
|-------|----------|
| Ollama OOM | Use smaller model: `ollama pull qwen2-vl:2b` or run on CPU only |
| Playwright fails | `playwright install-deps chromium` as root |
| Webhook 403 | Check `WHATSAPP_VERIFY_TOKEN` matches Meta console |
| Pipeline stuck | Check `journalctl -u padmayra-pipeline -f` |
| Disk full | Run backup script, clean old carousels in `card/carousels/` |
| SSL renewal fails | Check `certbot renew --dry-run`, ensure port 80 open |

---

## 🔗 Useful Commands

```bash
# View pipeline logs
journalctl -u padmayra-pipeline -f

# View webhook logs
journalctl -u padmayra-webhook -f

# Manual pipeline run
sudo -u padmayra bash -c "cd /home/padmayra/padmayra_ai_pipeline && source venv/bin/activate && python -m padmayra_ai_pipeline run --limit 10"

# Check Ollama status
ollama ps
ollama list

# Restart services
sudo systemctl restart padmayra-webhook
sudo systemctl restart nginx

# Check timer next run
systemctl list-timers padmayra-pipeline.timer
```

---

**Your pipeline is now production-ready on Hostinger VPS! 🎉**