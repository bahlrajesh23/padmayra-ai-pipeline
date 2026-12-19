"""
Pipeline Orchestrator — Runs the full Padmayra process:
ingest → analyze → check → generate posters → generate carousels → post.
"""
from __future__ import annotations
import json
import logging
import shutil
from datetime import datetime
from pathlib import Path
from typing import Optional, List

from .config import config
from .models import (
    CatalogueRecord, CatalogueStatus, PipelineState, PostingPlatform,
    SareeAttributes,
)
from .analyzer import SareeAnalyzer
from .logic import LogicChecker, DuplicateDetector
from .poster import PosterGenerator, generate_plain_photo_copy
from .carousel import CarouselGenerator

logger = logging.getLogger(__name__)


class PadmayraPipeline:
    """
    Main pipeline orchestrator.
    Usage:
        pipeline = PadmayraPipeline()
        pipeline.run_full_cycle()
    """

    def __init__(
        self,
        base_path: Path = None,
        source_dir: Path = None,
        posters_dir: Path = None,
        photos_dir: Path = None,
        carousels_dir: Path = None,
        fb_carousels_dir: Path = None,
    ):
        self.base_path = base_path or config.base_path
        self.source_dir = source_dir or config.source_photos_dir
        self.posters_dir = posters_dir or config.posters_out_dir
        self.photos_dir = photos_dir or config.photos_out_dir
        self.carousels_dir = carousels_dir or config.carousels_out_dir
        self.fb_carousels_dir = fb_carousels_dir or config.fb_carousels_out_dir

        # State persistence
        self.posted_json = config.posted_json
        self.social_json = config.social_json
        self.state = self._load_state()

        # Components
        self.logic_checker = LogicChecker()
        self.duplicate_detector = DuplicateDetector()
        self.analyzer = SareeAnalyzer(logic_checker=self.logic_checker)
        self.poster_gen = PosterGenerator()
        self.carousel_gen = CarouselGenerator()

        # Catalogue records (loaded from DB in real implementation)
        self.records: dict[int, CatalogueRecord] = {}  # number -> record

    def _load_state(self) -> PipelineState:
        if self.social_json.exists():
            try:
                return PipelineState.from_json(self.social_json.read_text())
            except Exception as e:
                logger.warning(f"Failed to load state: {e}")
        return PipelineState()

    def _save_state(self):
        self.state.last_run = datetime.utcnow().isoformat()
        self.social_json.parent.mkdir(parents=True, exist_ok=True)
        self.social_json.write_text(self.state.to_json())

    def _load_posted_records(self) -> dict:
        if self.posted_json.exists():
            try:
                return json.loads(self.posted_json.read_text())
            except Exception:
                pass
        return {}

    def _save_posted_records(self, posted: dict):
        self.posted_json.parent.mkdir(parents=True, exist_ok=True)
        self.posted_json.write_text(json.dumps(posted, indent=2))

    # ─── Main Entry Points ───

    def run_full_cycle(self, limit: Optional[int] = None) -> dict:
        """
        Run complete pipeline:
        1. Load new photos from source_dir
        2. Create catalogue records
        3. Analyze with vision AI (with fallback)
        4. Check duplicates & logic
        5. Generate posters & plain photos
        6. Generate carousels
        7. Return summary (posting is manual via Business Suite)
        """
        logger.info("Starting full pipeline cycle")
        summary = {
            "new_records": 0,
            "analyzed": 0,
            "duplicates_hidden": 0,
            "posters_generated": 0,
            "carousels_generated": 0,
            "errors": [],
        }

        try:
            # 1. Ingest new photos
            new_records = self.ingest_new_photos(limit)
            summary["new_records"] = len(new_records)

            # 2. Analyze each new record
            for record in new_records:
                try:
                    self.analyze_record(record)
                    summary["analyzed"] += 1
                except Exception as e:
                    logger.error(f"Analysis failed for {record.code}: {e}")
                    summary["errors"].append(f"{record.code}: {e}")
                    record.status = CatalogueStatus.FAILED

            # 3. Duplicate detection across all records
            hidden = self.detect_and_hide_duplicates()
            summary["duplicates_hidden"] = hidden

            # 4. Generate posters for approved records
            approved = [r for r in self.records.values() if r.status == CatalogueStatus.APPROVED and not r.poster_path]
            for record in approved:
                try:
                    self.generate_poster_assets(record)
                    summary["posters_generated"] += 1
                except Exception as e:
                    logger.error(f"Poster generation failed for {record.code}: {e}")
                    summary["errors"].append(f"{record.code} poster: {e}")

            # 5. Generate carousels by collection
            carousel_results = self.generate_all_carousels()
            summary["carousels_generated"] = len(carousel_results)
            summary["carousel_details"] = carousel_results

            self._save_state()
            logger.info(f"Pipeline cycle complete: {summary}")
            return summary

        except Exception as e:
            logger.exception("Pipeline cycle failed")
            summary["errors"].append(f"Pipeline: {e}")
            return summary

    def ingest_new_photos(self, limit: Optional[int] = None) -> List[CatalogueRecord]:
        """
        Scan source_dir for new photos, create catalogue records.
        In real implementation, this reads from wa.geminitechlabs.com database.
        """
        logger.info(f"Scanning {self.source_dir} for new photos")
        new_records = []

        # Get existing record numbers
        existing_numbers = set(self.records.keys())
        next_number = max(existing_numbers) + 1 if existing_numbers else 1

        # Find image files
        image_extensions = {".jpg", ".jpeg", ".png", ".webp", ".heic"}
        photo_files = sorted([
            f for f in self.source_dir.iterdir()
            if f.suffix.lower() in image_extensions
        ])

        if limit:
            photo_files = photo_files[:limit]

        for photo_file in photo_files:
            # Check if already in catalogue (by filename or hash)
            if any(r.photo_path == str(photo_file) for r in self.records.values()):
                continue

            record = CatalogueRecord(
                code=f"S{next_number:04d}",
                number=next_number,
                photo_path=str(photo_file),
                status=CatalogueStatus.NEW,
            )
            self.records[next_number] = record
            new_records.append(record)
            logger.info(f"Created record {record.code} for {photo_file.name}")
            next_number += 1

        return new_records

    def analyze_record(self, record: CatalogueRecord) -> SareeAttributes:
        """Analyze a single record with vision AI + logic checking."""
        photo_path = Path(record.photo_path)
        if not photo_path.exists():
            raise FileNotFoundError(f"Photo not found: {photo_path}")

        logger.info(f"Analyzing {record.code} ({photo_path.name})")

        # Run vision analysis with fallback
        attributes = self.analyzer.analyze_photo(photo_path, existing_record=record)

        # Update record
        record.attributes = attributes
        record.status = CatalogueStatus.APPROVED if attributes.confidence >= 0.6 else CatalogueStatus.NEW
        record.touch()

        logger.info(f"{record.code}: {attributes.product_name} | {attributes.collection} | "
                    f"{attributes.colour} | Confidence: {attributes.confidence:.2f}")
        return attributes

    def detect_and_hide_duplicates(self) -> int:
        """Run duplicate detection on all approved records, hide duplicates."""
        logger.info("Running duplicate detection")
        approved = [r for r in self.records.values() if r.status == CatalogueStatus.APPROVED]
        hidden_count = 0

        for i, record in enumerate(approved):
            if record.status == CatalogueStatus.HIDDEN:
                continue

            # Check against later records
            for other in approved[i+1:]:
                if other.status == CatalogueStatus.HIDDEN:
                    continue

                match = self.duplicate_detector.find_best_duplicate(
                    Path(record.photo_path), [other]
                )
                if match and match.is_duplicate:
                    logger.info(f"Duplicate found: {record.code} ~ {other.code} "
                                f"(similarity: {match.similarity:.3f}, type: {match.match_type})")
                    # Hide the later record (keep first)
                    other.status = CatalogueStatus.HIDDEN
                    other.touch()
                    hidden_count += 1

        logger.info(f"Hidden {hidden_count} duplicate records")
        return hidden_count

    def generate_poster_assets(self, record: CatalogueRecord) -> tuple[Path, Path]:
        """Generate poster and plain photo copy for a record."""
        photo_path = Path(record.photo_path)
        code = record.code

        # Poster
        poster_path = self.posters_dir / f"{code}-c34.jpg"
        self.poster_gen.generate(photo_path, record.attributes, poster_path, code=code)
        record.poster_path = str(poster_path)

        # Plain photo copy
        photo_out_path = self.photos_dir / f"{code}-photo.jpg"
        generate_plain_photo_copy(photo_path, photo_out_path)
        record.photo_out_path = str(photo_out_path)

        record.touch()
        logger.info(f"Generated poster assets for {code}")
        return poster_path, photo_out_path

    def generate_all_carousels(self) -> List[dict]:
        """Generate carousels grouped by collection for all approved records."""
        approved = [r for r in self.records.values()
                    if r.status == CatalogueStatus.APPROVED and r.photo_out_path]

        # Group by collection
        by_collection: dict[str, List[CatalogueRecord]] = {}
        for record in approved:
            coll = record.attributes.collection
            if coll not in by_collection:
                by_collection[coll] = []
            by_collection[coll].append(record)

        all_results = []
        for collection, records in by_collection.items():
            # Sort by code/number
            records.sort(key=lambda r: r.number)
            output_dir = self.carousels_dir / collection.replace(" ", "_")
            results = self.carousel_gen.generate_all_carousels(records, collection, output_dir)
            all_results.extend(results)

        return all_results

    # ─── Posting Helpers (for manual Business Suite posting) ───

    def get_instagram_ready_carousels(self) -> List[dict]:
        """Get carousels ready for Instagram posting (with captions, respecting daily limits)."""
        self.state.reset_daily_if_needed()
        ready = []

        for carousel_dir in self.carousels_dir.iterdir():
            if not carousel_dir.is_dir():
                continue
            for part_dir in carousel_dir.iterdir():
                if not part_dir.is_dir():
                    continue
                caption_file = part_dir / "caption_p1.txt"  # Adjust for part number
                posts_json = part_dir / "posts_p1.json"
                if caption_file.exists() and posts_json.exists():
                    # Check daily limit
                    if self.state.ig_daily_count >= config.ig_max_posts_per_day:
                        logger.warning(f"Daily IG limit reached ({config.ig_max_posts_per_day})")
                        break
                    ready.append({
                        "dir": part_dir,
                        "caption": caption_file.read_text(encoding="utf-8"),
                        "slides": sorted(part_dir.glob("slide_*.jpg")),
                        "cover": part_dir / "cover_p1.jpg",
                    })

        return ready

    def mark_instagram_posted(self, carousel_dir: Path, post_url: str):
        """Mark a carousel as posted on Instagram."""
        self.state.ig_daily_count += 1
        self.state.ig_last_post_time = datetime.utcnow().isoformat()
        # Update record ticks
        for record in self.records.values():
            if carousel_dir.name in record.carousel_slides[0] if record.carousel_slides else False:
                record.posting_ticks[PostingPlatform.INSTAGRAM] = True
                record.posting_links[PostingPlatform.INSTAGRAM] = post_url
                record.posted_at[PostingPlatform.INSTAGRAM] = datetime.utcnow().isoformat()
        self._save_state()

    def mark_facebook_posted(self, carousel_dir: Path, post_url: str):
        """Mark a carousel as posted on Facebook."""
        self.state.fb_monthly_link_count += 1
        self.state.reset_monthly_if_needed()
        for record in self.records.values():
            if carousel_dir.name in record.fb_carousel_slides[0] if record.fb_carousel_slides else False:
                record.posting_ticks[PostingPlatform.FACEBOOK] = True
                record.posting_links[PostingPlatform.FACEBOOK] = post_url
                record.posted_at[PostingPlatform.FACEBOOK] = datetime.utcnow().isoformat()
        self._save_state()

    # ─── Utility ───

    def get_record(self, code: str) -> Optional[CatalogueRecord]:
        """Get record by code (e.g., 'S0361')."""
        try:
            number = int(code[1:])
            return self.records.get(number)
        except (ValueError, IndexError):
            return None

    def reanalyze_record(self, code: str) -> SareeAttributes:
        """Force re-analysis of a record (Re-read button equivalent)."""
        record = self.get_record(code)
        if not record:
            raise ValueError(f"Record not found: {code}")
        return self.analyzer.analyze_photo(Path(record.photo_path), existing_record=record, force_reanalyze=True)

    def compare_providers(self, code: str) -> dict:
        """Compare all vision providers on one record."""
        record = self.get_record(code)
        if not record:
            raise ValueError(f"Record not found: {code}")
        return self.analyzer.compare_providers(Path(record.photo_path))

    def export_catalogue(self, output_path: Path):
        """Export all records to JSON for backup/sync."""
        data = {code: record.to_dict() for code, record in self.records.items()}
        output_path.write_text(json.dumps(data, indent=2))
        logger.info(f"Exported {len(data)} records to {output_path}")


# ─── Convenience Function ───

def run_pipeline(
    base_path: Path = None,
    limit: int = None,
    only_collection: str = None,
) -> dict:
    """Convenience function to run pipeline with optional filters."""
    pipeline = PadmayraPipeline(base_path=base_path)
    return pipeline.run_full_cycle(limit=limit)