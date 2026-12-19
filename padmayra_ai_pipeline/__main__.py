"""
Padmayra AI Pipeline — Command Line Interface
Run: python -m padmayra_ai_pipeline [command] [options]
"""
from __future__ import annotations
import argparse
import logging
import sys
from pathlib import Path

from .config import config
from .pipeline import PadmayraPipeline, run_pipeline
from .models import CatalogueStatus


def setup_logging(level: str = "INFO"):
    logging.basicConfig(
        level=getattr(logging, level.upper()),
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%H:%M:%S",
        handlers=[
            logging.StreamHandler(sys.stdout),
            logging.FileHandler(config.log_file) if config.log_file else logging.NullHandler(),
        ],
    )


def cmd_run(args):
    """Run full pipeline cycle."""
    setup_logging(args.log_level)
    pipeline = PadmayraPipeline(base_path=Path(args.base_path) if args.base_path else None)
    summary = pipeline.run_full_cycle(limit=args.limit)
    print("\n=== PIPELINE SUMMARY ===")
    for k, v in summary.items():
        print(f"  {k}: {v}")


def cmd_analyze(args):
    """Analyze a specific record (or all new)."""
    setup_logging(args.log_level)
    pipeline = PadmayraPipeline(base_path=Path(args.base_path) if args.base_path else None)

    if args.code:
        # Single record
        record = pipeline.get_record(args.code)
        if not record:
            print(f"Record not found: {args.code}")
            return
        attrs = pipeline.reanalyze_record(args.code)
        print(f"\n{args.code} Analysis Result:")
        print(f"  Product: {attrs.product_name}")
        print(f"  Collection: {attrs.collection}")
        print(f"  Colour: {attrs.colour}")
        print(f"  Material: {attrs.material}")
        print(f"  Border: {attrs.border}")
        print(f"  Pallu: {attrs.pallu}")
        print(f"  Pattern: {attrs.pattern}")
        print(f"  Price: ₹{attrs.price:,.0f}")
        print(f"  Confidence: {attrs.confidence:.2f}")
        print(f"  Notes: {attrs.extraction_notes}")
    else:
        # All new records
        pipeline.ingest_new_photos(limit=args.limit)
        new_records = [r for r in pipeline.records.values() if r.status == CatalogueStatus.NEW]
        for record in new_records:
            pipeline.analyze_record(record)
        print(f"Analyzed {len(new_records)} new records")


def cmd_duplicates(args):
    """Run duplicate detection."""
    setup_logging(args.log_level)
    pipeline = PadmayraPipeline(base_path=Path(args.base_path) if args.base_path else None)
    hidden = pipeline.detect_and_hide_duplicates()
    print(f"Hidden {hidden} duplicate records")


def cmd_posters(args):
    """Generate posters for approved records."""
    setup_logging(args.log_level)
    pipeline = PadmayraPipeline(base_path=Path(args.base_path) if args.base_path else None)
    approved = [r for r in pipeline.records.values() if r.status == CatalogueStatus.APPROVED and not r.poster_path]
    for record in approved:
        pipeline.generate_poster_assets(record)
    print(f"Generated posters for {len(approved)} records")


def cmd_carousels(args):
    """Generate carousels for all collections."""
    setup_logging(args.log_level)
    pipeline = PadmayraPipeline(base_path=Path(args.base_path) if args.base_path else None)
    results = pipeline.generate_all_carousels()
    print(f"Generated {len(results)} carousel parts")
    for r in results:
        print(f"  {r['collection']} Part {r['part']}/{r['total_parts']}: {len(r['slides'])} slides")


def cmd_compare(args):
    """Compare all vision providers on one record."""
    setup_logging(args.log_level)
    pipeline = PadmayraPipeline(base_path=Path(args.base_path) if args.base_path else None)
    results = pipeline.compare_providers(args.code)
    print(f"\nProvider Comparison for {args.code}:")
    for name, result in results.items():
        status = "✓" if result.success else "✗"
        print(f"  {status} {name} ({result.model}) - {result.latency_ms}ms")
        if result.success:
            attrs = result.attributes
            print(f"      {attrs.product_name} | {attrs.collection} | {attrs.colour} | Conf: {attrs.confidence:.2f}")
        else:
            print(f"      ERROR: {result.error}")


def cmd_export(args):
    """Export catalogue to JSON."""
    setup_logging(args.log_level)
    pipeline = PadmayraPipeline(base_path=Path(args.base_path) if args.base_path else None)
    output = Path(args.output) if args.output else Path("catalogue_export.json")
    pipeline.export_catalogue(output)
    print(f"Exported to {output}")


def main():
    parser = argparse.ArgumentParser(
        description="Padmayra AI Pipeline — Free-tier saree analysis & content generation",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python -m padmayra_ai_pipeline run                    # Full pipeline
  python -m padmayra_ai_pipeline run --limit 20         # Process 20 new photos
  python -m padmayra_ai_pipeline analyze --code S0361   # Re-analyze one record
  python -m padmayra_ai_pipeline compare --code S0361   # Compare all AI providers
  python -m padmayra_ai_pipeline posters                # Generate posters
  python -m padmayra_ai_pipeline carousels              # Generate carousels
  python -m padmayra_ai_pipeline duplicates             # Hide duplicates
  python -m padmayra_ai_pipeline export -o backup.json  # Export catalogue
        """,
    )
    parser.add_argument("--base-path", help="Base path (default: from config)")
    parser.add_argument("--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING", "ERROR"])

    subparsers = parser.add_subparsers(dest="command", required=True)

    # run
    p_run = subparsers.add_parser("run", help="Run full pipeline cycle")
    p_run.add_argument("--limit", type=int, help="Max new photos to process")
    p_run.set_defaults(func=cmd_run)

    # analyze
    p_analyze = subparsers.add_parser("analyze", help="Analyze record(s)")
    p_analyze.add_argument("--code", help="Specific record code (e.g., S0361)")
    p_analyze.add_argument("--limit", type=int, help="Max new records to analyze")
    p_analyze.set_defaults(func=cmd_analyze)

    # duplicates
    p_dup = subparsers.add_parser("duplicates", help="Detect and hide duplicates")
    p_dup.set_defaults(func=cmd_duplicates)

    # posters
    p_posters = subparsers.add_parser("posters", help="Generate posters for approved records")
    p_posters.set_defaults(func=cmd_posters)

    # carousels
    p_car = subparsers.add_parser("carousels", help="Generate Instagram/Facebook carousels")
    p_car.set_defaults(func=cmd_carousels)

    # compare
    p_comp = subparsers.add_parser("compare", help="Compare all vision providers on one record")
    p_comp.add_argument("code", help="Record code (e.g., S0361)")
    p_comp.set_defaults(func=cmd_compare)

    # export
    p_exp = subparsers.add_parser("export", help="Export catalogue to JSON")
    p_exp.add_argument("-o", "--output", help="Output file path")
    p_exp.set_defaults(func=cmd_export)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()