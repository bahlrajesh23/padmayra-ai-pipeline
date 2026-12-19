"""
WhatsApp Webhook Receiver for Hostinger VPS.
Receives messages from Meta WhatsApp Cloud API and saves to catalogue.
"""
from __future__ import annotations
import os
import logging
import time
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, Request, Header, HTTPException, Query
from fastapi.responses import PlainTextResponse
import httpx

from .config import config
from .models import CatalogueRecord, CatalogueStatus, SareeAttributes
from .pipeline import PadmayraPipeline

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Padmayra WhatsApp Webhook")
pipeline = PadmayraPipeline()

WHATSAPP_VERIFY_TOKEN = os.getenv("WHATSAPP_VERIFY_TOKEN", "padmayra_verify_2026")
META_APP_SECRET = os.getenv("META_APP_SECRET", "")
WHATSAPP_ACCESS_TOKEN = os.getenv("WHATSAPP_ACCESS_TOKEN", "")
CATALOGUE_PHONES = set(os.getenv("CATALOGUE_PHONES", "").split(","))


@app.get("/webhook/whatsapp")
async def verify_webhook(
    hub_mode: str = Query(alias="hub.mode"),
    hub_challenge: str = Query(alias="hub.challenge"),
    hub_verify_token: str = Query(alias="hub.verify_token"),
):
    """Meta webhook verification endpoint."""
    if hub_mode == "subscribe" and hub_verify_token == WHATSAPP_VERIFY_TOKEN:
        logger.info("Webhook verified successfully")
        return PlainTextResponse(hub_challenge)
    logger.warning(f"Webhook verification failed: mode={hub_mode}, token={hub_verify_token}")
    raise HTTPException(status_code=403, detail="Verification failed")


@app.post("/webhook/whatsapp")
async def receive_whatsapp(
    request: Request,
    x_hub_signature_256: Optional[str] = Header(None, alias="X-Hub-Signature-256"),
):
    """Receive WhatsApp messages from Meta Cloud API."""
    body = await request.body()
    
    # Verify signature (recommended for production)
    if META_APP_SECRET and x_hub_signature_256:
        import hmac, hashlib
        expected = "sha256=" + hmac.new(
            META_APP_SECRET.encode(), body, hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(expected, x_hub_signature_256):
            logger.warning("Invalid webhook signature")
            raise HTTPException(status_code=401, detail="Invalid signature")

    data = await request.json()
    logger.info(f"Received webhook: {data}")

    # Process WhatsApp message asynchronously
    try:
        await process_whatsapp_message(data)
    except Exception as e:
        logger.exception(f"Error processing message: {e}")

    return {"status": "ok"}


async def process_whatsapp_message(data: dict):
    """Process incoming WhatsApp message and save media to catalogue source."""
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
                
                # Only process from configured catalogue numbers
                if CATALOGUE_PHONES and from_number not in CATALOGUE_PHONES:
                    logger.info(f"Ignoring message from non-catalogue number: {from_number}")
                    continue
                
                if msg_type == "image":
                    # Download image from Meta
                    media_id = msg["image"]["id"]
                    mime_type = msg["image"].get("mime_type", "image/jpeg")
                    ext = mime_type.split("/")[-1]
                    if ext == "jpeg":
                        ext = "jpg"
                    
                    image_url = await download_media(media_id)
                    
                    # Save to source directory
                    source_dir = config.source_photos_dir
                    source_dir.mkdir(parents=True, exist_ok=True)
                    
                    # Generate filename: phone_msgid_timestamp.ext
                    filename = f"{from_number}_{msg_id}_{timestamp}.{ext}"
                    filepath = source_dir / filename
                    
                    async with httpx.AsyncClient(timeout=30.0) as client:
                        resp = await client.get(image_url)
                        resp.raise_for_status()
                        filepath.write_bytes(resp.content)
                    
                    logger.info(f"Saved WhatsApp image: {filepath} (from {from_number})")
                    
                    # Optionally trigger immediate analysis (or let daily cron handle it)
                    # For now, just log - the daily pipeline will pick it up
                    
                elif msg_type == "text":
                    # Text message with price/details - could be matched with recent photos
                    text_body = msg["text"]["body"]
                    logger.info(f"Text from {from_number}: {text_body[:100]}")
                    # TODO: Match text with recent photos from same sender (within 30 min)


async def download_media(media_id: str) -> str:
    """Get media download URL from Meta Graph API."""
    if not WHATSAPP_ACCESS_TOKEN:
        raise ValueError("WHATSAPP_ACCESS_TOKEN not configured")
    
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(
            f"https://graph.facebook.com/v18.0/{media_id}",
            headers={"Authorization": f"Bearer {WHATSAPP_ACCESS_TOKEN}"}
        )
        resp.raise_for_status()
        data = resp.json()
        return data["url"]


@app.get("/health")
async def health_check():
    """Health check endpoint for monitoring."""
    return {
        "status": "healthy",
        "service": "padmayra-webhook",
        "pipeline_base_path": str(config.base_path),
    }


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("WEBHOOK_PORT", "8000"))
    uvicorn.run(app, host="0.0.0.0", port=port, log_level="info")