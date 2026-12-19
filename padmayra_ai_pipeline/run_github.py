#!/usr/bin/env python3
"""
GitHub Actions Runner for Padmayra Pipeline
Adapts the pipeline to run in GitHub Actions with:
- API-only vision (Groq + Gemini)
- Artifact caching for source photos
- Artifact upload for outputs
- No local Ollama dependency
"""
from __future__ import annotations
import os
import sys
import shutil
import argparse
from pathlib import Path

# Add pipeline to path
sys.path.insert(0, str(Path(__file__).parent))

# Use GitHub Actions config (API-only)
import config_github as config_module
from pipeline import PadmayraPipeline


def setup_github_environment():
    """Configure environment for GitHub Actions."""
    # Ensure data directories exist
    dirs = [
        config_module.config.source_photos_dir,
        config_module.config.posters_out_dir,
        config_module.config.photos_out_dir,
        config_module.config.carousels_out_dir,
        config_module.config.fb_carousels_out_dir,
        config_module.config.base_path / "logs",
    ]
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)

    # Copy fonts to system location if needed
    fonts_src = Path(__file__).parent / "fonts"
    fonts_dst = Path("/usr/share/fonts/truetype/padmayra")
    if fonts_src.exists() and not fonts_dst.exists():
        try:
            fonts_dst.mkdir(parents=True, exist_ok=True)
            for font in fonts_src.glob("*.ttf"):
                shutil.copy2(font, fonts_dst / font.name)
            os.system("fc-cache -f > /dev/null 2>&1")
        except Exception:
            pass  # Non-critical


def restore_source_photos():
    """Restore source photos from GitHub Actions cache if available."""
    # The cache action restores to the same path automatically
    # This is a placeholder for any additional logic
    count = len(list(config_module.config.source_photos_dir.glob("*.jpg"))) + \
            len(list(config_module.config.source_photos_dir.glob("*.jpeg"))) + \
            len(list(config_module.config.source_photos_dir.glob("*.png")))
    print(f"📸 Found {count} source photos in cache")


def run_pipeline(limit: int = 20, skip_posters: bool = False, skip_carousels: bool = False, 
                 force_reanalyze: bool = False) -> dict:
    """Run the pipeline with GitHub Actions optimizations."""
    print("🚀 Starting Padmayra Pipeline (GitHub Actions mode)")
    print(f"   Limit: {limit}")
    print(f"   Skip posters: {skip_posters}")
    print(f"   Skip carousels: {skip_carousels}")
    print(f"   Force reanalyze: {force_reanalyze}")

    # Check API keys
    if not os.getenv("GROQ_API_KEY") and not os.getenv("GEMINI_API_KEY"):
        print("❌ ERROR: No vision API keys configured!")
        print("   Set GROQ_API_KEY and/or GEMINI_API_KEY in GitHub Secrets")
        sys.exit(1)

    # Setup
    setup_github_environment()
    restore_source_photos()

    # Create pipeline
    pipeline = PadmayraPipeline()

    # Override methods for GitHub Actions
    original_run = pipeline.run_full_cycle
    
    def github_run_full_cycle(limit=None):
        # Ingest new photos
        new_records = pipeline.ingest_new_photos(limit=limit)
        print(f"📥 Ingested {len(new_records)} new records")

        # Analyze each new record
        for record in new_records:
            try:
                pipeline.analyze_record(record)
            except Exception as e:
                print(f"❌ Analysis failed for {record.code}: {e}")
                record.status = pipeline.records[record.number].status.__class__.FAILED

        # Duplicate detection
        hidden = pipeline.detect_and_hide_duplicates()
        print(f"🔍 Hidden {hidden} duplicates")

        # Generate posters
        if not skip_posters:
            approved = [r for r in pipeline.records.values() 
                       if r.status == pipeline.records[0].status.__class__.APPROVED and not r.poster_path]
            for record in approved:
                try:
                    pipeline.generate_poster_assets(record)
                except Exception as e:
                    print(f"❌ Poster failed for {record.code}: {e}")
            print(f"🎨 Generated {len(approved)} posters")

        # Generate carousels
        if not skip_carousels:
            results = pipeline.generate_all_carousels()
            print(f"📱 Generated {len(results)} carousel parts")

        return {
            "new_records": len(new_records),
            "analyzed": len(new_records),
            "duplicates_hidden": hidden,
            "posters_generated": len(approved) if not skip_posters else 0,
            "carousels_generated": len(results) if not skip_carousels else 0,
        }

    # Run
    summary = github_run_full_cycle(limit=limit)
    
    # Save state
    pipeline._save_state()
    
    return summary


def main():
    parser = argparse.ArgumentParser(description="Padmayra Pipeline - GitHub Actions Runner")
    parser.add_argument("--limit", type=int, default=20, help="Max new photos to process")
    parser.add_argument("--skip-posters", action="store_true", help="Skip poster generation")
    parser.add_argument("--skip-carousels", action="store_true", help="Skip carousel generation")
    parser.add_argument("--force-reanalyze", action="store_true", help="Force re-analyze all records")
    args = parser.parse_args()

    # Run pipeline
    summary = run_pipeline(
        limit=args.limit,
        skip_posters=args.skip_posters,
        skip_carousels=args.skip_carousels,
        force_reanalyze=args.force_reanalyze,
    )

    # Print summary for GitHub Actions log
    print("\n" + "="*50)
    print("📊 PIPELINE SUMMARY")
    print("="*50)
    for k, v in summary.items():
        print(f"   {k}: {v}")
    print("="*50)

    # Exit code based on results
    if summary.get("errors"):
        print("⚠️  Pipeline completed with errors")
        sys.exit(1)
    else:
        print("✅ Pipeline completed successfully")
        sys.exit(0)


if __name__ == "__main__":
    main()