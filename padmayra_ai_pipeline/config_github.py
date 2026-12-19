"""
GitHub Actions Optimized Configuration
Uses ONLY free API tiers (Groq, Gemini) - NO local Ollama needed.
This config is used when running in GitHub Actions.
"""
import os
from dataclasses import dataclass, field
from typing import Literal, Optional
from pathlib import Path


@dataclass
class VisionProviderConfig:
    name: str
    enabled: bool = True
    priority: int = 0
    model: str = ""
    api_key_env: str = ""
    base_url: str = ""
    max_retries: int = 3
    timeout_seconds: int = 60
    rate_limit_rpm: int = 30


@dataclass
class Config:
    # ─── Vision Providers (API-only, no local Ollama) ───
    vision_providers: list[VisionProviderConfig] = field(default_factory=lambda: [
        # Groq — Primary (Free, Fast, High Quality)
        VisionProviderConfig(
            name="groq",
            enabled=bool(os.getenv("GROQ_API_KEY")),
            priority=10,
            model="llama-3.2-90b-vision-preview",
            api_key_env="GROQ_API_KEY",
            base_url="https://api.groq.com/openai/v1",
            rate_limit_rpm=30,
        ),
        # Google AI Studio — Backup (Free 1500/day)
        VisionProviderConfig(
            name="gemini",
            enabled=bool(os.getenv("GEMINI_API_KEY")),
            priority=20,
            model="gemini-1.5-flash",
            api_key_env="GEMINI_API_KEY",
            base_url="https://generativelanguage.googleapis.com/v1beta",
            rate_limit_rpm=15,
        ),
    ])

    # ─── Logic Provider (Use Groq for logic too - no local Ollama) ───
    logic_provider: VisionProviderConfig = field(default_factory=lambda: VisionProviderConfig(
        name="groq_logic",
        enabled=bool(os.getenv("GROQ_API_KEY")),
        priority=10,
        model="llama-3.2-3b-preview",  # Fast, free logic model
        api_key_env="GROQ_API_KEY",
        base_url="https://api.groq.com/openai/v1",
        rate_limit_rpm=30,
    ))

    # ─── Duplicate Detection (pHash only - no CLIP in GitHub Actions) ───
    duplicate_threshold: float = 0.92
    clip_similarity_threshold: float = 0.88

    # ─── Paths (GitHub Actions workspace) ───
    base_path: Path = Path(os.getenv("PADMAYRA_BASE_PATH", "/home/runner/work/padmayra/padmayra_data"))
    source_photos_dir: Path = base_path / "card" / "carousels" / "mah_src"
    posters_out_dir: Path = base_path / "card" / "out3"
    photos_out_dir: Path = base_path / "card" / "out"
    carousels_out_dir: Path = base_path / "card" / "carousels"
    fb_carousels_out_dir: Path = base_path / "card" / "carousels" / "fb"
    posted_json: Path = base_path / "card" / "posted.json"
    social_json: Path = base_path / "card" / "social.json"

    # ─── Poster Generation ───
    poster_width: int = 1500
    poster_height: int = 2000
    poster_bg_color: tuple = (255, 255, 255)
    logo_path: Optional[Path] = None

    # ─── Carousel Generation ───
    carousel_cover_size: tuple = (1080, 1350)
    carousel_slide_size: tuple = (1080, 1350)
    max_slides_per_carousel: int = 10

    # ─── Instagram/Facebook Limits ───
    ig_max_posts_per_day: int = 50
    ig_max_photos_per_post: int = 10
    ig_break_minutes: int = 15
    fb_max_posts_per_month_with_link: int = 8

    # ─── Catalogue Fields & Enums ───
    valid_collections: tuple = ("Kosa", "Maheshwari", "Paithani", "Arani", "Gadwal", "Kanjeevaram", "Irkal")
    valid_groups: tuple = ("Saree", "Blouse Piece", "Dupatta", "Fabric")
    valid_statuses: tuple = ("new", "approved", "hidden", "failed")
    colour_aliases: dict = field(default_factory=lambda: {
        "magenta": "Pink", "fuschia": "Pink", "hot pink": "Pink",
        "navy": "Navy Blue", "dark blue": "Navy Blue",
        "maroon": "Maroon", "wine": "Maroon",
        "beige": "Beige", "cream": "Beige", "off white": "Beige",
        "golden": "Gold", "mustard": "Yellow",
    })

    # ─── Retry & Resilience ───
    vision_retry_delays: tuple = (1, 2, 5, 15, 60, 360)
    max_vision_retries: int = 6

    # ─── Logging ───
    log_level: str = os.getenv("LOG_LEVEL", "INFO")
    log_file: Optional[Path] = base_path / "logs" / "pipeline.log"


# Global config instance
config = Config()


def get_enabled_vision_providers() -> list[VisionProviderConfig]:
    """Return enabled vision providers sorted by priority."""
    return sorted([p for p in config.vision_providers if p.enabled], key=lambda x: x.priority)