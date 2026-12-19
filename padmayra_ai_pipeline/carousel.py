"""
CarouselGenerator — Creates Instagram/Facebook carousel posts from saree records.
Cover (1080x1350) + up to 9 slides (4:5 padded on white).
Facebook variant adds www.padmayra.com strip at bottom.
"""
from __future__ import annotations
import logging
import math
from pathlib import Path
from typing import Optional, List, Tuple

from PIL import Image, ImageDraw, ImageFont

from .config import config
from .models import SareeAttributes, CatalogueRecord
from .prompts import build_caption_prompt
from .logic import LogicChecker

logger = logging.getLogger(__name__)


class CarouselGenerator:
    """
    Generates carousel assets:
    - Cover: lotus logo + PADMAYRA, collection title, features, grid, tagline
    - Slides: each saree photo padded to 4:5 (1080x1350) on white
    - Facebook variant: same slides with website strip at bottom
    - Caption files (caption_p1.txt, caption_p2.txt, ...)
    - posts.json metadata
    - contact_sheet.jpg for quick review
    """

    def __init__(
        self,
        cover_size: Tuple[int, int] = None,
        slide_size: Tuple[int, int] = None,
        max_slides: int = None,
        logo_path: Optional[Path] = None,
        fonts_dir: Optional[Path] = None,
    ):
        self.cover_size = cover_size or config.carousel_cover_size
        self.slide_size = slide_size or config.carousel_slide_size
        self.max_slides = max_slides or config.max_slides_per_carousel
        self.logo_path = logo_path
        self.fonts_dir = fonts_dir or Path(__file__).parent / "fonts"
        self.fonts = self._load_fonts()

        # Hashtags (fixed per business rules)
        self.hashtags = [
            "#SareeLove", "#100SareePact", "#SareeLovers", "#IndianSaree",
            "#SareesOfInstagram", "#SixYardsOfElegance", "#IndianWomen",
            "#WomenOfIndia", "#EthnicWear", "#HandloomSaree"
        ]

    def _load_fonts(self) -> dict:
        fonts = {}
        font_files = {
            "title": ("DejaVuSans-Bold.ttf", 56),
            "subtitle": ("DejaVuSans.ttf", 36),
            "body": ("DejaVuSans.ttf", 32),
            "body_bold": ("DejaVuSans-Bold.ttf", 32),
            "number": ("DejaVuSans-Bold.ttf", 48),
            "tagline": ("DejaVuSans-Oblique.ttf", 28),
            "footer": ("DejaVuSans.ttf", 28),
        }
        for name, (filename, size) in font_files.items():
            font_path = self.fonts_dir / filename
            try:
                if font_path.exists():
                    fonts[name] = ImageFont.truetype(str(font_path), size)
                else:
                    fonts[name] = ImageFont.truetype(filename, size)
            except Exception:
                fonts[name] = ImageFont.load_default()
        return fonts

    def generate_carousel(
        self,
        records: List[CatalogueRecord],
        collection: str,
        output_dir: Path,
        part_num: int = 1,
        total_parts: int = 1,
    ) -> dict:
        """
        Generate complete carousel for a batch of records (max 9 sarees = 10 slides with cover).
        Returns dict with paths and metadata.
        """
        if not records:
            raise ValueError("No records provided")

        # Limit to max_slides - 1 (cover takes 1)
        saree_records = records[:self.max_slides - 1]

        output_dir.mkdir(parents=True, exist_ok=True)
        fb_dir = output_dir / "fb"
        fb_dir.mkdir(parents=True, exist_ok=True)

        # 1. Generate cover
        cover_path = output_dir / f"cover_p{part_num}.jpg"
        self._generate_cover(cover_path, collection, saree_records, part_num, total_parts)

        # 2. Generate slides (Instagram version)
        slide_paths = []
        fb_slide_paths = []
        for i, record in enumerate(saree_records, 1):
            slide_path = output_dir / f"slide_{i}_p{part_num}.jpg"
            fb_slide_path = fb_dir / f"slide_{i}_p{part_num}.jpg"

            self._generate_slide(slide_path, record, i)
            self._generate_fb_slide(fb_slide_path, record, i)

            slide_paths.append(str(slide_path))
            fb_slide_paths.append(str(fb_slide_path))

        # 3. Generate caption
        caption_path = output_dir / f"caption_p{part_num}.txt"
        caption = self._generate_caption(collection, saree_records, part_num, total_parts)
        caption_path.write_text(caption, encoding="utf-8")

        # 4. Generate posts.json
        posts_json = output_dir / f"posts_p{part_num}.json"
        self._generate_posts_json(posts_json, collection, saree_records, part_num, total_parts,
                                   str(cover_path), slide_paths, caption)

        # 5. Generate contact sheet
        contact_sheet_path = output_dir / f"contact_sheet_p{part_num}.jpg"
        self._generate_contact_sheet(contact_sheet_path, str(cover_path), slide_paths, collection, part_num)

        logger.info(f"Carousel part {part_num}/{total_parts} generated in {output_dir}")

        return {
            "part": part_num,
            "total_parts": total_parts,
            "collection": collection,
            "cover": str(cover_path),
            "slides": slide_paths,
            "fb_slides": fb_slide_paths,
            "caption": str(caption_path),
            "posts_json": str(posts_json),
            "contact_sheet": str(contact_sheet_path),
            "saree_codes": [r.code for r in saree_records],
        }

    def generate_all_carousels(
        self,
        records: List[CatalogueRecord],
        collection: str,
        base_output_dir: Path,
    ) -> List[dict]:
        """Split records into multiple carousels (max 9 sarees each) and generate all."""
        results = []
        sarees_per_carousel = self.max_slides - 1

        for i in range(0, len(records), sarees_per_carousel):
            batch = records[i:i + sarees_per_carousel]
            part_num = (i // sarees_per_carousel) + 1
            total_parts = math.ceil(len(records) / sarees_per_carousel)
            output_dir = base_output_dir / f"{collection.replace(' ', '_')}_p{part_num}"
            result = self.generate_carousel(batch, collection, output_dir, part_num, total_parts)
            results.append(result)

        return results

    def _generate_cover(
        self,
        output_path: Path,
        collection: str,
        records: List[CatalogueRecord],
        part_num: int,
        total_parts: int,
    ):
        """Generate cover image (1080x1350)."""
        w, h = self.cover_size
        canvas = Image.new("RGB", (w, h), (255, 255, 255))
        draw = ImageDraw.Draw(canvas)

        y = 80

        # Lotus logo placeholder (if available)
        if self.logo_path and self.logo_path.exists():
            try:
                logo = Image.open(self.logo_path).convert("RGBA")
                logo.thumbnail((120, 120), Image.Resampling.LANCZOS)
                logo_x = (w - logo.width) // 2
                canvas.paste(logo, (logo_x, y), logo)
                y += logo.height + 20
            except Exception:
                pass

        # PADMAYRA
        padmayra_text = "PADMAYRA"
        bbox = draw.textbbox((0, 0), padmayra_text, font=self.fonts["title"])
        text_w = bbox[2] - bbox[0]
        draw.text(((w - text_w) // 2, y), padmayra_text, font=self.fonts["title"], fill=(30, 30, 30))
        y += bbox[3] - bbox[1] + 10

        # Collection title
        coll_text = collection.upper()
        bbox = draw.textbbox((0, 0), coll_text, font=self.fonts["subtitle"])
        text_w = bbox[2] - bbox[0]
        draw.text(((w - text_w) // 2, y), coll_text, font=self.fonts["subtitle"], fill=(80, 80, 80))
        y += bbox[3] - bbox[1] + 10

        # Part indicator
        if total_parts > 1:
            part_text = f"Part {part_num} of {total_parts}"
            bbox = draw.textbbox((0, 0), part_text, font=self.fonts["body"])
            text_w = bbox[2] - bbox[0]
            draw.text(((w - text_w) // 2, y), part_text, font=self.fonts["body"], fill=(120, 120, 120))
            y += bbox[3] - bbox[1] + 20

        # Features line (from first record)
        if records:
            first = records[0].attributes
            features = []
            if first.material: features.append(first.material)
            if first.pattern: features.append(first.pattern)
            if first.border: features.append(first.border.replace("border", "").strip())
            features_text = "  •  ".join(features[:4])
            if features_text:
                bbox = draw.textbbox((0, 0), features_text, font=self.fonts["body"])
                text_w = bbox[2] - bbox[0]
                draw.text(((w - text_w) // 2, y), features_text, font=self.fonts["body"], fill=(100, 100, 100))
                y += bbox[3] - bbox[1] + 30

        # Grid of saree thumbnails (max 9, 3x3)
        thumb_size = 200
        gap = 20
        cols = 3
        rows = math.ceil(len(records) / cols)
        grid_w = cols * thumb_size + (cols - 1) * gap
        grid_h = rows * thumb_size + (rows - 1) * gap
        start_x = (w - grid_w) // 2

        for idx, record in enumerate(records):
            row = idx // cols
            col = idx % cols
            x = start_x + col * (thumb_size + gap)
            thumb_y = y + row * (thumb_size + gap)

            # Load and resize saree photo
            if record.photo_path and Path(record.photo_path).exists():
                try:
                    with Image.open(record.photo_path) as img:
                        if img.mode != "RGB":
                            img = img.convert("RGB")
                        img.thumbnail((thumb_size, thumb_size), Image.Resampling.LANCZOS)
                        # Center in thumb_size x thumb_size box
                        thumb_canvas = Image.new("RGB", (thumb_size, thumb_size), (245, 245, 245))
                        tx = (thumb_size - img.width) // 2
                        ty = (thumb_size - img.height) // 2
                        thumb_canvas.paste(img, (tx, ty))
                        canvas.paste(thumb_canvas, (x, thumb_y))
                except Exception:
                    pass  # Placeholder

        y += grid_h + 30

        # Tagline
        tagline = "Six yards of elegance, woven with love"
        bbox = draw.textbbox((0, 0), tagline, font=self.fonts["tagline"])
        text_w = bbox[2] - bbox[0]
        draw.text(((w - text_w) // 2, y), tagline, font=self.fonts["tagline"], fill=(150, 150, 150))

        output_path.parent.mkdir(parents=True, exist_ok=True)
        canvas.save(output_path, quality=95, optimize=True)

    def _generate_slide(self, output_path: Path, record: CatalogueRecord, slide_num: int):
        """Generate Instagram slide (1080x1350, photo padded to 4:5 on white)."""
        w, h = self.slide_size
        canvas = Image.new("RGB", (w, h), (255, 255, 255))

        if record.photo_path and Path(record.photo_path).exists():
            with Image.open(record.photo_path) as img:
                if img.mode != "RGB":
                    img = img.convert("RGB")

                # Pad to 4:5 aspect ratio
                target_ratio = 4 / 5
                current_ratio = img.width / img.height

                if current_ratio > target_ratio:
                    # Too wide — pad top/bottom
                    new_height = int(img.width / target_ratio)
                    padded = Image.new("RGB", (img.width, new_height), (255, 255, 255))
                    padded.paste(img, (0, (new_height - img.height) // 2))
                    img = padded
                elif current_ratio < target_ratio:
                    # Too tall — pad sides
                    new_width = int(img.height * target_ratio)
                    padded = Image.new("RGB", (new_width, img.height), (255, 255, 255))
                    padded.paste(img, ((new_width - img.width) // 2, 0))
                    img = padded

                # Resize to fit slide (with margin)
                margin = 60
                max_w = w - 2 * margin
                max_h = h - 2 * margin
                scale = min(max_w / img.width, max_h / img.height)
                new_w = int(img.width * scale)
                new_h = int(img.height * scale)
                img = img.resize((new_w, new_h), Image.Resampling.LANCZOS)

                # Paste centered
                x = (w - new_w) // 2
                y = (h - new_h) // 2
                canvas.paste(img, (x, y))

        # Slide number (small, bottom right)
        draw = ImageDraw.Draw(canvas)
        num_text = str(slide_num)
        bbox = draw.textbbox((0, 0), num_text, font=self.fonts["number"])
        text_w = bbox[2] - bbox[0]
        text_h = bbox[3] - bbox[1]
        draw.text((w - text_w - 30, h - text_h - 30), num_text, font=self.fonts["number"], fill=(200, 200, 200))

        output_path.parent.mkdir(parents=True, exist_ok=True)
        canvas.save(output_path, quality=95, optimize=True)

    def _generate_fb_slide(self, output_path: Path, record: CatalogueRecord, slide_num: int):
        """Generate Facebook slide (same as Instagram + www.padmayra.com strip at bottom)."""
        # First generate base slide
        self._generate_slide(output_path, record, slide_num)

        # Then add website strip
        with Image.open(output_path) as img:
            w, h = img.size
            strip_height = 80
            new_img = Image.new("RGB", (w, h + strip_height), (255, 255, 255))
            new_img.paste(img, (0, 0))

            # Draw strip
            draw = ImageDraw.Draw(new_img)
            strip_y = h
            draw.rectangle([0, strip_y, w, h + strip_height], fill=(30, 30, 30))

            # Website text
            web_text = "www.padmayra.com"
            font = self.fonts["footer"]
            bbox = draw.textbbox((0, 0), web_text, font=font)
            text_w = bbox[2] - bbox[0]
            text_h = bbox[3] - bbox[1]
            draw.text(((w - text_w) // 2, strip_y + (strip_height - text_h) // 2),
                      web_text, font=font, fill=(255, 255, 255))

            new_img.save(output_path, quality=95, optimize=True)

    def _generate_caption(
        self,
        collection: str,
        records: List[CatalogueRecord],
        part_num: int,
        total_parts: int,
    ) -> str:
        """Generate Instagram caption per business rules."""
        lines = []

        # Title
        title = f"{collection} Sarees"
        if total_parts > 1:
            title += f" — Part {part_num} of {total_parts}"
        lines.append(title)
        lines.append("")

        # Collection
        lines.append(f"Collection: {collection}")
        lines.append("")

        # Details from first record
        if records:
            first = records[0].attributes
            details = []
            if first.material: details.append(first.material)
            if first.pattern: details.append(first.pattern)
            if first.border: details.append(first.border)
            if first.pallu: details.append(first.pallu)
            if first.blouse: details.append(first.blouse)
            if details:
                lines.append("Details: " + ", ".join(details))
                lines.append("")

        # Swipe instruction
        count = len(records)
        lines.append(f"Swipe to see 1–{count}")
        lines.append("")

        # Numbered colours
        for i, record in enumerate(records, 1):
            colour = record.attributes.colour or "Unknown"
            material = record.attributes.material
            line = f"{i}. {colour}"
            if material:
                line += f" {material}"
            lines.append(line)

        lines.append("")

        # Engaging sentence
        lines.append("Each drape tells a story — which one speaks to you?")
        lines.append("")

        # Call to action
        lines.append("Tell us your favourite number in the comments")
        lines.append("")

        # Hashtags
        lines.append(" ".join(self.hashtags))

        return "\n".join(lines)

    def _generate_posts_json(
        self,
        output_path: Path,
        collection: str,
        records: List[CatalogueRecord],
        part_num: int,
        total_parts: int,
        cover_path: str,
        slide_paths: List[str],
        caption: str,
    ):
        """Generate posts.json metadata."""
        import json
        data = {
            "collection": collection,
            "part": part_num,
            "total_parts": total_parts,
            "cover": cover_path,
            "slides": slide_paths,
            "caption": caption,
            "sarees": [
                {
                    "code": r.code,
                    "number": r.number,
                    "colour": r.attributes.colour,
                    "material": r.attributes.material,
                    "price": r.attributes.price,
                }
                for r in records
            ],
            "hashtags": self.hashtags,
            "ig_rules": {
                "max_photos_per_post": 10,
                "max_photos_per_day": 50,
                "break_minutes": 15,
            },
            "fb_rules": {
                "max_posts_per_month_with_link": 8,
                "website_on_image": True,
            },
        }
        output_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def _generate_contact_sheet(
        self,
        output_path: Path,
        cover_path: str,
        slide_paths: List[str],
        collection: str,
        part_num: int,
    ):
        """Generate contact sheet for quick visual review."""
        images = [cover_path] + slide_paths
        valid_images = []

        for p in images:
            if Path(p).exists():
                try:
                    with Image.open(p) as img:
                        valid_images.append(img.copy())
                except Exception:
                    pass

        if not valid_images:
            return

        # Layout: 2 rows, 5 cols (cover + 9 slides max)
        thumb_w, thumb_h = 300, 375  # 4:5 ratio
        cols = 5
        rows = math.ceil(len(valid_images) / cols)
        gap = 10

        sheet_w = cols * thumb_w + (cols + 1) * gap
        sheet_h = rows * thumb_h + (rows + 1) * gap + 60  # Extra for title

        canvas = Image.new("RGB", (sheet_w, sheet_h), (250, 250, 250))
        draw = ImageDraw.Draw(canvas)

        # Title
        title = f"{collection} — Part {part_num} Contact Sheet"
        font = self.fonts["title"]
        bbox = draw.textbbox((0, 0), title, font=font)
        draw.text(((sheet_w - bbox[2]) // 2, 15), title, font=font, fill=(30, 30, 30))

        for idx, img in enumerate(valid_images):
            row = idx // cols
            col = idx % cols
            x = gap + col * (thumb_w + gap)
            y = gap + 60 + row * (thumb_h + gap)

            img.thumbnail((thumb_w, thumb_h), Image.Resampling.LANCZOS)
            # Center in thumb box
            tx = x + (thumb_w - img.width) // 2
            ty = y + (thumb_h - img.height) // 2
            canvas.paste(img, (tx, ty))

            # Label
            label = "Cover" if idx == 0 else f"Slide {idx}"
            label_font = self.fonts["footer"]
            bbox = draw.textbbox((0, 0), label, font=label_font)
            lx = x + (thumb_w - bbox[2]) // 2
            ly = y + thumb_h + 2
            draw.text((lx, ly), label, font=label_font, fill=(100, 100, 100))

        canvas.save(output_path, quality=90, optimize=True)