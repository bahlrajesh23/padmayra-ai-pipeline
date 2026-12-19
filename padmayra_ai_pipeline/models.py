"""
Data models for Padmayra catalogue records, saree attributes, and pipeline state.
"""
from __future__ import annotations
from dataclasses import dataclass, field, asdict
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Optional, Literal
import json


class CatalogueStatus(str, Enum):
    NEW = "new"
    APPROVED = "approved"
    HIDDEN = "hidden"
    FAILED = "failed"


class PostingPlatform(str, Enum):
    WEBSITE = "website"
    INSTAGRAM = "insta"
    FACEBOOK = "facebook"


@dataclass
class SareeAttributes:
    """Structured attributes extracted from a saree photo by vision AI."""
    # Required
    product_name: str
    collection: str  # Must match valid_collections
    group: str = "Saree"  # Style group
    colour: str = ""
    size: str = "Free Size"
    price: float = 0.0
    shipping: float = 0.0
    material: str = ""
    weave: str = ""
    blouse: str = ""
    border: str = ""
    pallu: str = ""
    pattern: str = ""
    description: str = ""

    # Metadata
    confidence: float = 0.0  # 0-1, overall extraction confidence
    extraction_notes: str = ""
    extracted_by: str = ""  # Provider name
    extracted_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())

    def to_catalogue_dict(self) -> dict:
        """Convert to catalogue record field dict."""
        return {
            "product_name": self.product_name,
            "collection": self.collection,
            "group": self.group,
            "colour": self.colour,
            "size": self.size,
            "price": self.price,
            "shipping": self.shipping,
            "material": self.material,
            "weave": self.weave,
            "blouse": self.blouse,
            "border": self.border,
            "pallu": self.pallu,
            "pattern": self.pattern,
            "description": self.description,
        }

    @classmethod
    def from_catalogue_dict(cls, data: dict, **meta) -> "SareeAttributes":
        return cls(
            product_name=data.get("product_name", ""),
            collection=data.get("collection", ""),
            group=data.get("group", "Saree"),
            colour=data.get("colour", ""),
            size=data.get("size", "Free Size"),
            price=float(data.get("price", 0) or 0),
            shipping=float(data.get("shipping", 0) or 0),
            material=data.get("material", ""),
            weave=data.get("weave", ""),
            blouse=data.get("blouse", ""),
            border=data.get("border", ""),
            pallu=data.get("pallu", ""),
            pattern=data.get("pattern", ""),
            description=data.get("description", ""),
            **meta,
        )


@dataclass
class CatalogueRecord:
    """A single catalogue record (one photo = one record)."""
    code: str  # e.g., "S0361"
    number: int  # e.g., 361
    photo_path: str  # Local path to downloaded photo
    photo_url: str = ""  # Original WhatsApp/Meta URL
    whatsapp_message_id: str = ""
    whatsapp_timestamp: str = ""

    # Attributes (filled by AI, corrected by human)
    attributes: SareeAttributes = field(default_factory=SareeAttributes)

    # State
    status: CatalogueStatus = CatalogueStatus.NEW
    is_edited: bool = False  # True if human manually saved — AI never overwrites
    edited_at: Optional[str] = None
    edited_by: str = ""

    # Posting tracking
    posting_ticks: dict[PostingPlatform, bool] = field(default_factory=lambda: {
        PostingPlatform.WEBSITE: False,
        PostingPlatform.INSTAGRAM: False,
        PostingPlatform.FACEBOOK: False,
    })
    posting_links: dict[PostingPlatform, str] = field(default_factory=dict)
    posted_at: dict[PostingPlatform, Optional[str]] = field(default_factory=lambda: {
        PostingPlatform.WEBSITE: None,
        PostingPlatform.INSTAGRAM: None,
        PostingPlatform.FACEBOOK: None,
    })

    # Generated assets
    poster_path: str = ""
    photo_out_path: str = ""
    carousel_slides: list[str] = field(default_factory=list)  # Paths to slide images
    carousel_cover_path: str = ""
    fb_carousel_slides: list[str] = field(default_factory=list)

    # Timestamps
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    updated_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())

    def touch(self):
        self.updated_at = datetime.utcnow().isoformat()

    def mark_edited(self, by: str = "human"):
        self.is_edited = True
        self.edited_at = datetime.utcnow().isoformat()
        self.edited_by = by
        self.touch()

    def to_dict(self) -> dict:
        d = asdict(self)
        d["attributes"] = asdict(self.attributes)
        d["status"] = self.status.value
        d["posting_ticks"] = {k.value: v for k, v in self.posting_ticks.items()}
        d["posted_at"] = {k.value: v for k, v in self.posted_at.items()}
        return d

    @classmethod
    def from_dict(cls, data: dict) -> "CatalogueRecord":
        # Handle nested dataclasses
        attrs_data = data.pop("attributes", {})
        record = cls(**data)
        record.attributes = SareeAttributes.from_catalogue_dict(attrs_data)
        record.status = CatalogueStatus(data.get("status", "new"))
        record.posting_ticks = {PostingPlatform(k): v for k, v in data.get("posting_ticks", {}).items()}
        record.posted_at = {PostingPlatform(k): v for k, v in data.get("posted_at", {}).items()}
        return record


@dataclass
class PipelineState:
    """Persistent pipeline state (saved to JSON)."""
    posted_records: dict[str, dict] = field(default_factory=dict)  # code -> {platform: link}
    ig_daily_count: int = 0
    ig_last_post_date: str = ""
    ig_last_post_time: str = ""
    fb_monthly_link_count: int = 0
    fb_month_start: str = ""
    last_run: str = ""
    errors: list[dict] = field(default_factory=list)

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2)

    @classmethod
    def from_json(cls, s: str) -> "PipelineState":
        return cls(**json.loads(s))

    def reset_daily_if_needed(self):
        today = datetime.utcnow().date().isoformat()
        if self.ig_last_post_date != today:
            self.ig_daily_count = 0
            self.ig_last_post_date = today

    def reset_monthly_if_needed(self):
        this_month = datetime.utcnow().strftime("%Y-%m")
        if self.fb_month_start != this_month:
            self.fb_monthly_link_count = 0
            self.fb_month_start = this_month


@dataclass
class VisionResult:
    """Result of a vision analysis call."""
    attributes: SareeAttributes
    raw_response: str
    provider: str
    model: str
    latency_ms: int
    success: bool = True
    error: str = ""


@dataclass
class DuplicateMatch:
    """Result of duplicate detection."""
    record_code: str
    similarity: float  # 0-1
    match_type: Literal["phash", "clip", "both"]
    is_duplicate: bool