"""
PosterGenerator — Creates PADMAYRA poster cards (1500x2000, 3:4) from saree photos.
Wraps existing Pillow/OpenCV logic with configurable templates.
"""
from __future__ import annotations
import logging
from pathlib import Path
from typing import Optional, Tuple

from PIL import Image, ImageDraw, ImageFont, ImageFilter
import textwrap

from .config import config
from .models import SareeAttributes

logger = logging.getLogger(__name__)


class PosterGenerator:
    """
    Generates PADMAYRA poster cards.
    Template: Tall 3:4 card (1500x2000) with photo, collection, name, material, weave,
    colour, border, price, description.
    """

    def __init__(
        self,
        width: int = None,
        height: int = None,
        bg_color: Tuple[int, int, int] = None,
        logo_path: Optional[Path] = None,
        fonts_dir: Optional[Path] = None,
    ):
        self.width = width or config.poster_width
        self.height = height or config.poster_height
        self.bg_color = bg_color or config.poster_bg_color
        self.logo_path = logo_path or config.logo_path
        self.fonts_dir = fonts_dir or Path(__file__).parent / "fonts"

        # Font configuration (adjust paths as needed)
        self.fonts = self._load_fonts()

        # Layout constants
        self.margin = 60
        self.photo_top = 80
        self.photo_height = 1100
        self.info_start_y = self.photo_top + self.photo_height + 40
        self.line_height = 42
        self.section_gap = 20

    def _load_fonts(self) -> dict:
        """Load fonts with fallbacks."""
        fonts = {}
        font_files = {
            "title_bold": ("DejaVuSans-Bold.ttf", 48),
            "title": ("DejaVuSans.ttf", 42),
            "heading": ("DejaVuSans-Bold.ttf", 36),
            "body": ("DejaVuSans.ttf", 32),
            "body_bold": ("DejaVuSans-Bold.ttf", 32),
            "price": ("DejaVuSans-Bold.ttf", 44),
            "footer": ("DejaVuSans.ttf", 28),
        }

        for name, (filename, size) in font_files.items():
            font_path = self.fonts_dir / filename
            try:
                if font_path.exists():
                    fonts[name] = ImageFont.truetype(str(font_path), size)
                else:
                    # Try system fonts
                    fonts[name] = ImageFont.truetype(filename, size)
            except Exception:
                # Ultimate fallback
                fonts[name] = ImageFont.load_default()

        return fonts

    def generate(
        self,
        photo_path: Path,
        attributes: SareeAttributes,
        output_path: Path,
        code: str = "",
    ) -> Path:
        """
        Generate poster and save to output_path.
        Returns output_path.
        """
        logger.info(f"Generating poster for {code or attributes.product_name}")

        # Create base canvas
        canvas = Image.new("RGB", (self.width, self.height), self.bg_color)
        draw = ImageDraw.Draw(canvas)

        # 1. Place photo (centered, max height photo_height)
        photo = self._prepare_photo(photo_path)
        photo_x = (self.width - photo.width) // 2
        canvas.paste(photo, (photo_x, self.photo_top))

        # 2. Draw info section
        y = self.info_start_y

        # Collection badge
        y = self._draw_collection_badge(draw, y, attributes.collection)

        # Product name
        y = self._draw_wrapped_text(
            draw, y, attributes.product_name,
            font=self.fonts["title_bold"], color=(30, 30, 30), max_width=self.width - 2 * self.margin
        )
        y += self.section_gap

        # Details grid: Material | Weave | Colour | Border
        details = [
            ("Material", attributes.material),
            ("Weave", attributes.weave),
            ("Colour", attributes.colour),
            ("Border", attributes.border),
        ]
        y = self._draw_details_grid(draw, y, details)

        y += self.section_gap

        # Price (prominent)
        if attributes.price > 0:
            y = self._draw_price(draw, y, attributes.price, attributes.shipping)

        y += self.section_gap

        # Description
        if attributes.description:
            y = self._draw_wrapped_text(
                draw, y, attributes.description,
                font=self.fonts["body"], color=(80, 80, 80), max_width=self.width - 2 * self.margin
            )

        # 3. Footer: PADMAYRA branding + code
        self._draw_footer(draw, code)

        # 4. Save
        output_path.parent.mkdir(parents=True, exist_ok=True)
        canvas.save(output_path, quality=95, optimize=True)
        logger.info(f"Poster saved to {output_path}")
        return output_path

    def _prepare_photo(self, photo_path: Path) -> Image.Image:
        """Load, crop to 3:4 if needed, resize to fit photo_height."""
        with Image.open(photo_path) as img:
            if img.mode != "RGB":
                img = img.convert("RGB")

            # Crop to 3:4 aspect ratio (center crop)
            target_ratio = 3 / 4
            current_ratio = img.width / img.height

            if current_ratio > target_ratio:
                # Too wide — crop sides
                new_width = int(img.height * target_ratio)
                left = (img.width - new_width) // 2
                img = img.crop((left, 0, left + new_width, img.height))
            elif current_ratio < target_ratio:
                # Too tall — crop top/bottom
                new_height = int(img.width / target_ratio)
                top = (img.height - new_height) // 2
                img = img.crop((0, top, img.width, top + new_height))

            # Resize to fit photo_height
            scale = self.photo_height / img.height
            new_width = int(img.width * scale)
            img = img.resize((new_width, self.photo_height), Image.Resampling.LANCZOS)

            # Add subtle shadow/frame
            framed = Image.new("RGB", (new_width + 8, self.photo_height + 8), (240, 240, 240))
            framed.paste(img, (4, 4))
            return framed

    def _draw_collection_badge(self, draw: ImageDraw.Draw, y: int, collection: str) -> int:
        """Draw collection badge at top of info section."""
        badge_text = f"  {collection.upper()}  "
        font = self.fonts["heading"]
        bbox = draw.textbbox((0, 0), badge_text, font=font)
        text_w = bbox[2] - bbox[0]
        text_h = bbox[3] - bbox[1]

        badge_w = text_w + 30
        badge_h = text_h + 16
        badge_x = (self.width - badge_w) // 2

        # Badge background
        collection_colors = {
            "Kosa": (139, 69, 19),       # Brown
            "Maheshwari": (0, 100, 0),   # Dark green
            "Paithani": (139, 0, 0),     # Dark red
            "Arani": (184, 134, 11),     # Dark goldenrod
            "Gadwal": (75, 0, 130),      # Indigo
            "Kanjeevaram": (128, 0, 0),  # Maroon
            "Irkal": (0, 0, 139),        # Dark blue
        }
        bg_color = collection_colors.get(collection, (60, 60, 60))

        draw.rounded_rectangle(
            [badge_x, y, badge_x + badge_w, y + badge_h],
            radius=8, fill=bg_color
        )
        draw.text((badge_x + 15, y + 8), badge_text, font=font, fill=(255, 255, 255))
        return y + badge_h + 15

    def _draw_details_grid(self, draw: ImageDraw.Draw, y: int, details: list[tuple[str, str]]) -> int:
        """Draw 2x2 grid of label:value pairs."""
        col_width = (self.width - 2 * self.margin - 40) // 2
        row_height = 50
        x_start = self.margin

        for i, (label, value) in enumerate(details):
            row = i // 2
            col = i % 2
            x = x_start + col * (col_width + 40)
            row_y = y + row * (row_height + 10)

            # Label
            draw.text((x, row_y), f"{label}:", font=self.fonts["body_bold"], fill=(60, 60, 60))
            # Value
            draw.text((x, row_y + 28), value or "—", font=self.fonts["body"], fill=(30, 30, 30))

        return y + 2 * (row_height + 10)

    def _draw_price(self, draw: ImageDraw.Draw, y: int, price: float, shipping: float) -> int:
        """Draw price prominently."""
        price_text = f"₹{price:,.0f}"
        if shipping > 0:
            price_text += f"  +  ₹{shipping:,.0f} shipping"

        font = self.fonts["price"]
        bbox = draw.textbbox((0, 0), price_text, font=font)
        text_w = bbox[2] - bbox[0]
        x = (self.width - text_w) // 2

        # Background highlight
        pad = 15
        draw.rounded_rectangle(
            [x - pad, y - 5, x + text_w + pad, y + bbox[3] - bbox[1] + 5],
            radius=8, fill=(255, 248, 220)  # Light yellow
        )
        draw.text((x, y), price_text, font=font, fill=(180, 120, 0))
        return y + (bbox[3] - bbox[1]) + 20

    def _draw_wrapped_text(
        self,
        draw: ImageDraw.Draw,
        y: int,
        text: str,
        font: ImageFont.FreeTypeFont,
        color: Tuple[int, int, int],
        max_width: int,
    ) -> int:
        """Draw text with word wrapping."""
        lines = textwrap.wrap(text, width=max_width // (font.size // 2))
        for line in lines:
            bbox = draw.textbbox((0, 0), line, font=font)
            text_w = bbox[2] - bbox[0]
            x = (self.width - text_w) // 2
            draw.text((x, y), line, font=font, fill=color)
            y += self.line_height
        return y

    def _draw_footer(self, draw: ImageDraw.Draw, code: str):
        """Draw footer with PADMAYRA branding and product code."""
        footer_y = self.height - 80

        # PADMAYRA text
        padmayra_text = "PADMAYRA"
        font = self.fonts["title_bold"]
        bbox = draw.textbbox((0, 0), padmayra_text, font=font)
        text_w = bbox[2] - bbox[0]
        x = (self.width - text_w) // 2
        draw.text((x, footer_y), padmayra_text, font=font, fill=(100, 100, 100))

        # Code
        if code:
            code_text = f"Code: {code}"
            font = self.fonts["footer"]
            bbox = draw.textbbox((0, 0), code_text, font=font)
            text_w = bbox[2] - bbox[0]
            x = (self.width - text_w) // 2
            draw.text((x, footer_y + 45), code_text, font=font, fill=(150, 150, 150))


def generate_plain_photo_copy(photo_path: Path, output_path: Path) -> Path:
    """Copy photo to output directory with standardized naming."""
    import shutil
    output_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(photo_path, output_path)
    return output_path