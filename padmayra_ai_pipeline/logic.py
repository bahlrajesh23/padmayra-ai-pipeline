"""
LogicChecker — Validates, corrects, and normalizes saree attributes per business rules.
Also handles duplicate detection via perceptual hashing and CLIP embeddings.
"""
from __future__ import annotations
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import imagehash
from PIL import Image

from .config import config
from .models import SareeAttributes, CatalogueRecord, DuplicateMatch, CatalogueStatus

logger = logging.getLogger(__name__)


@dataclass
class LogicIssue:
    field: str
    issue: str
    severity: str  # "error", "warning", "info"


class LogicChecker:
    """
    Applies business rules to saree attributes:
    - Collection validation & normalization (Gadwal/Kanjeevaram/Irkal → Paithani)
    - Colour normalization via aliases
    - Enum validation
    - Completeness checks
    - Price sanity
    """

    # Price ranges per collection (INR) for sanity checks
    PRICE_RANGES = {
        "Kosa": (1500, 20000),
        "Maheshwari": (2000, 15000),
        "Paithani": (5000, 50000),
        "Arani": (2000, 12000),
        "Gadwal": (5000, 30000),  # Will be reclassified to Paithani
        "Kanjeevaram": (8000, 100000),  # Will be reclassified to Paithani
        "Irkal": (3000, 15000),  # Will be reclassified to Paithani
    }

    def __init__(self):
        self.colour_aliases = config.colour_aliases
        self.valid_collections = set(config.valid_collections)
        self.valid_groups = set(config.valid_groups)

    def check_and_correct(
        self,
        attributes: SareeAttributes,
        existing_record: Optional[CatalogueRecord] = None,
    ) -> SareeAttributes:
        """
        Main entry: validate and correct attributes.
        Returns corrected SareeAttributes (new instance).
        """
        issues = []
        corrected = SareeAttributes(**attributes.__dict__)  # Copy

        # 1. Collection validation & normalization
        corrected.collection, coll_issues = self._validate_collection(corrected.collection)
        issues.extend(coll_issues)

        # 2. Colour normalization
        corrected.colour, colour_issues = self._normalize_colour(corrected.colour)
        issues.extend(colour_issues)

        # 3. Group validation
        corrected.group, group_issues = self._validate_group(corrected.group)
        issues.extend(group_issues)

        # 4. Completeness check
        completeness_issues = self._check_completeness(corrected)
        issues.extend(completeness_issues)

        # 5. Price sanity
        price_issues = self._check_price_sanity(corrected)
        issues.extend(price_issues)

        # 6. Consistency checks (border/pallu/pattern vs collection)
        consistency_issues = self._check_consistency(corrected)
        issues.extend(consistency_issues)

        # Log issues
        for issue in issues:
            log_level = logging.ERROR if issue.severity == "error" else logging.WARNING
            logger.log(log_level, f"Logic check [{issue.severity}] {issue.field}: {issue.issue}")

        # Update confidence based on issues
        error_count = sum(1 for i in issues if i.severity == "error")
        warning_count = sum(1 for i in issues if i.severity == "warning")
        corrected.confidence = max(0.1, corrected.confidence - (error_count * 0.15) - (warning_count * 0.05))
        corrected.extraction_notes = "; ".join([i.issue for i in issues]) if issues else "All checks passed"

        return corrected

    def _validate_collection(self, collection: str) -> tuple[str, list[LogicIssue]]:
        issues = []
        coll = collection.strip().title()

        # Direct match
        if coll in self.valid_collections:
            # Business rule: Gadwal, Kanjeevaram, Irkal → Paithani
            if coll in ("Gadwal", "Kanjeevaram", "Irkal"):
                issues.append(LogicIssue(
                    field="collection",
                    issue=f"{coll} saree reclassified to Paithani collection (business rule)",
                    severity="warning",
                ))
                return "Paithani", issues
            return coll, issues

        # Fuzzy match
        for valid in self.valid_collections:
            if valid.lower() in coll.lower() or coll.lower() in valid.lower():
                issues.append(LogicIssue(
                    field="collection",
                    issue=f"Fuzzy matched '{collection}' to '{valid}'",
                    severity="info",
                ))
                if valid in ("Gadwal", "Kanjeevaram", "Irkal"):
                    return "Paithani", issues
                return valid, issues

        # Default to Paithani with warning
        issues.append(LogicIssue(
            field="collection",
            issue=f"Unknown collection '{collection}', defaulting to Paithani",
            severity="error",
        ))
        return "Paithani", issues

    def _normalize_colour(self, colour: str) -> tuple[str, list[LogicIssue]]:
        issues = []
        colour = colour.strip().title()

        # Check aliases (case-insensitive)
        for alias, standard in self.colour_aliases.items():
            if alias.lower() in colour.lower():
                issues.append(LogicIssue(
                    field="colour",
                    issue=f"Normalized '{colour}' to '{standard}' (alias: {alias})",
                    severity="info",
                ))
                return standard, issues

        # Standard colours list
        standard_colours = {
            "Red", "Blue", "Green", "Yellow", "Pink", "Purple", "Orange",
            "White", "Black", "Beige", "Gold", "Silver", "Maroon", "Navy Blue",
            "Turquoise", "Magenta", "Peach", "Cream", "Mustard", "Olive",
            "Brown", "Grey", "Crimson", "Teal", "Lavender", "Coral", "Indigo",
        }

        # Find closest match
        for std in standard_colours:
            if std.lower() in colour.lower() or colour.lower() in std.lower():
                if std != colour:
                    issues.append(LogicIssue(
                        field="colour",
                        issue=f"Mapped '{colour}' to standard '{std}'",
                        severity="info",
                    ))
                return std, issues

        # Return as-is with warning if not recognized
        if colour and colour not in standard_colours:
            issues.append(LogicIssue(
                field="colour",
                issue=f"Non-standard colour: '{colour}'",
                severity="warning",
            ))
        return colour, issues

    def _validate_group(self, group: str) -> tuple[str, list[LogicIssue]]:
        issues = []
        group = group.strip().title()
        if group in self.valid_groups:
            return group, issues
        # Default
        issues.append(LogicIssue(
            field="group",
            issue=f"Invalid group '{group}', defaulting to 'Saree'",
            severity="warning",
        ))
        return "Saree", issues

    def _check_completeness(self, attrs: SareeAttributes) -> list[LogicIssue]:
        issues = []
        required = ["product_name", "collection", "colour", "material"]
        for field in required:
            value = getattr(attrs, field, "")
            if not value or not str(value).strip():
                issues.append(LogicIssue(
                    field=field,
                    issue=f"Missing required field: {field}",
                    severity="error",
                ))
        return issues

    def _check_price_sanity(self, attrs: SareeAttributes) -> list[LogicIssue]:
        issues = []
        if attrs.price > 0:
            collection = attrs.collection
            min_price, max_price = self.PRICE_RANGES.get(collection, (0, 100000))
            if attrs.price < min_price or attrs.price > max_price:
                issues.append(LogicIssue(
                    field="price",
                    issue=f"Price ₹{attrs.price:,.0f} outside typical range for {collection} (₹{min_price:,.0f}–₹{max_price:,.0f})",
                    severity="warning",
                ))
        return issues

    def _check_consistency(self, attrs: SareeAttributes) -> list[LogicIssue]:
        issues = []
        # Collection-specific expectations
        if attrs.collection == "Maheshwari":
            if "silk" not in attrs.material.lower() and "cotton" not in attrs.material.lower():
                issues.append(LogicIssue(
                    field="material",
                    issue="Maheshwari typically Silk or Cotton Silk",
                    severity="info",
                ))
        elif attrs.collection == "Paithani":
            if "zari" not in attrs.border.lower() and "gold" not in attrs.border.lower():
                issues.append(LogicIssue(
                    field="border",
                    issue="Paithani typically has gold/zari border",
                    severity="info",
                ))
        return issues


# ─── Duplicate Detection ───

class DuplicateDetector:
    """
    Detects duplicate saree photos using:
    1. Perceptual Hash (pHash) — fast, good for exact/near-exact duplicates
    2. CLIP Embeddings (optional) — semantic similarity for different angles/lighting
    """

    def __init__(
        self,
        phash_threshold: float = None,
        clip_threshold: float = None,
        use_clip: bool = False,
    ):
        self.phash_threshold = phash_threshold or config.duplicate_threshold
        self.clip_threshold = clip_threshold or config.clip_similarity_threshold
        self.use_clip = use_clip
        self._clip_model = None
        self._clip_preprocess = None

        if use_clip:
            self._load_clip()

    def _load_clip(self):
        """Lazy load CLIP model."""
        try:
            import clip
            import torch
            self._clip_model, self._clip_preprocess = clip.load("ViT-B/32", device="cpu")
            logger.info("CLIP model loaded for duplicate detection")
        except ImportError:
            logger.warning("CLIP not installed (pip install clip-by-openai). Disabling CLIP duplicate detection.")
            self.use_clip = False

    def compute_phash(self, image_path: Path) -> imagehash.ImageHash:
        """Compute perceptual hash of an image."""
        with Image.open(image_path) as img:
            # Convert to RGB if needed
            if img.mode != "RGB":
                img = img.convert("RGB")
            return imagehash.phash(img, hash_size=16)

    def phash_similarity(self, hash1: imagehash.ImageHash, hash2: imagehash.ImageHash) -> float:
        """Normalized similarity (0-1) from hamming distance."""
        max_bits = 16 * 16  # hash_size^2
        distance = hash1 - hash2
        return 1.0 - (distance / max_bits)

    def compute_clip_embedding(self, image_path: Path):
        """Compute CLIP embedding for an image."""
        if not self.use_clip or self._clip_model is None:
            return None
        import torch
        with Image.open(image_path) as img:
            if img.mode != "RGB":
                img = img.convert("RGB")
            image_input = self._clip_preprocess(img).unsqueeze(0)
            with torch.no_grad():
                embedding = self._clip_model.encode_image(image_input)
                embedding = embedding / embedding.norm(dim=-1, keepdim=True)
        return embedding.squeeze(0)

    def clip_similarity(self, emb1, emb2) -> float:
        """Cosine similarity between CLIP embeddings."""
        import torch
        return float((emb1 @ emb2.T).item())

    def check_duplicate(
        self,
        new_image_path: Path,
        existing_records: list[CatalogueRecord],
    ) -> list[DuplicateMatch]:
        """
        Check new image against existing records for duplicates.
        Returns list of DuplicateMatch sorted by similarity (highest first).
        """
        new_phash = self.compute_phash(new_image_path)
        new_clip_emb = self.compute_clip_embedding(new_image_path) if self.use_clip else None

        matches = []
        for record in existing_records:
            if record.status == CatalogueStatus.HIDDEN:
                continue
            if not record.photo_path or not Path(record.photo_path).exists():
                continue

            # Perceptual hash
            existing_phash = self.compute_phash(Path(record.photo_path))
            phash_sim = self.phash_similarity(new_phash, existing_phash)

            # CLIP embedding
            clip_sim = 0.0
            if self.use_clip and new_clip_emb is not None:
                existing_clip_emb = self.compute_clip_embedding(Path(record.photo_path))
                if existing_clip_emb is not None:
                    clip_sim = self.clip_similarity(new_clip_emb, existing_clip_emb)

            # Determine match
            is_phash_match = phash_sim >= self.phash_threshold
            is_clip_match = clip_sim >= self.clip_threshold if self.use_clip else False

            if is_phash_match or is_clip_match:
                match_type = "both" if (is_phash_match and is_clip_match) else ("phash" if is_phash_match else "clip")
                matches.append(DuplicateMatch(
                    record_code=record.code,
                    similarity=max(phash_sim, clip_sim),
                    match_type=match_type,
                    is_duplicate=True,
                ))

        # Sort by similarity descending
        matches.sort(key=lambda m: m.similarity, reverse=True)
        return matches

    def find_best_duplicate(
        self,
        new_image_path: Path,
        existing_records: list[CatalogueRecord],
    ) -> Optional[DuplicateMatch]:
        """Return the best duplicate match or None."""
        matches = self.check_duplicate(new_image_path, existing_records)
        return matches[0] if matches else None