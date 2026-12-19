"""
Playwright Automation for Instagram/Facebook Posting via Meta Business Suite.
Automates the manual posting flow: login → composer → upload → caption → publish.
Supports headless mode with cookie-based authentication for CI/CD.
"""
from __future__ import annotations
import asyncio
import json
import logging
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, List, Literal
from playwright.async_api import async_playwright, Browser, BrowserContext, Page, ElementHandle

from .config import config
from .models import CatalogueRecord, PostingPlatform

logger = logging.getLogger(__name__)


@dataclass
class PostResult:
    """Result of a posting attempt."""
    success: bool
    platform: PostingPlatform
    post_url: str = ""
    error: str = ""
    carousel_dir: str = ""


class MetaBusinessSuitePoster:
    """
    Automates posting to Instagram and Facebook via Meta Business Suite.
    Supports:
    - Persistent profile mode (local development)
    - Headless mode with cookie injection (CI/CD)
    """

    def __init__(
        self,
        chrome_user_data_dir: Optional[Path] = None,
        headless: bool = False,
        slow_mo: int = 500,
        cookies_json: Optional[str] = None,  # JSON string of cookies for headless auth
    ):
        self.chrome_user_data_dir = chrome_user_data_dir or Path.home() / "AppData" / "Local" / "PadmayraMetaProfile"
        self.headless = headless
        self.slow_mo = slow_mo
        self.cookies_json = cookies_json or os.getenv("META_COOKIES_JSON")
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None
        self.page: Optional[Page] = None
        self.playwright = None

        # Meta Business Suite URLs
        self.base_url = "https://business.facebook.com"
        self.composer_url = "https://business.facebook.com/latest/composer"

        # Account identifiers (from your doc)
        self.ig_account_name = "padmayra.weave"
        self.fb_page_name = "Padmayra Page"

    async def __aenter__(self):
        await self.start()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()

    async def start(self):
        """Launch Chrome with persistent profile or headless with cookies."""
        logger.info(f"Starting Chrome (headless={self.headless})...")

        self.playwright = await async_playwright().start()

        if self.headless and self.cookies_json:
            # Headless mode with cookie injection (CI/CD)
            self.context = await self.playwright.chromium.launch_persistent_context(
                user_data_dir="/tmp/padmayra_meta_profile",
                headless=True,
                slow_mo=0,
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--disable-web-security",
                    "--no-sandbox",
                    "--disable-dev-shm-usage",
                ],
                viewport={"width": 1366, "height": 768},
            )
            self.page = self.context.pages[0] if self.context.pages else await self.context.new_page()

            # Inject cookies for authentication
            await self._inject_cookies()
            logger.info("Headless Chrome started with injected cookies")

        else:
            # Persistent profile mode (local development)
            self.chrome_user_data_dir.mkdir(parents=True, exist_ok=True)
            logger.info(f"Starting Chrome with profile: {self.chrome_user_data_dir}")

            self.context = await self.playwright.chromium.launch_persistent_context(
                user_data_dir=str(self.chrome_user_data_dir),
                headless=self.headless,
                slow_mo=self.slow_mo,
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--disable-web-security",
                    "--no-sandbox",
                ],
                viewport={"width": 1366, "height": 768},
            )
            self.page = self.context.pages[0] if self.context.pages else await self.context.new_page()
            logger.info("Chrome started with persistent profile")

        # Stealth: hide webdriver property
        await self.page.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
        """)

    async def _inject_cookies(self):
        """Inject cookies from JSON string for headless authentication."""
        if not self.cookies_json:
            logger.warning("No cookies provided for headless mode")
            return

        try:
            cookies = json.loads(self.cookies_json)
            # Filter cookies for facebook.com domain
            fb_cookies = [
                {**c, "domain": ".facebook.com"} if not c.get("domain", "").startswith(".") else c
                for c in cookies
                if "facebook.com" in c.get("domain", "") or "business.facebook.com" in c.get("domain", "")
            ]
            if fb_cookies:
                await self.context.add_cookies(fb_cookies)
                logger.info(f"Injected {len(fb_cookies)} cookies for authentication")
            else:
                logger.warning("No valid Facebook cookies found in provided JSON")
        except Exception as e:
            logger.error(f"Failed to inject cookies: {e}")

    async def close(self):
        """Close browser and cleanup."""
        if self.context:
            await self.context.close()
        if self.playwright:
            await self.playwright.stop()
        logger.info("Browser closed")

    async def ensure_logged_in(self) -> bool:
        """Navigate to Business Suite and ensure we're logged in."""
        logger.info("Navigating to Meta Business Suite...")
        await self.page.goto(self.base_url, wait_until="networkidle", timeout=60000)

        # Check if login is needed
        if await self._is_login_page():
            if self.headless:
                logger.error("Headless mode: Not logged in and cannot perform interactive login")
                logger.error("Ensure META_COOKIES_JSON is set with valid session cookies")
                return False
            else:
                logger.warning("Login required. Please log in manually in the browser window.")
                logger.info("Waiting for login to complete (check for 2FA)...")
                await self.page.wait_for_url("**/business.facebook.com/**", timeout=300000)
                logger.info("Login detected!")

        # Verify we're in Business Suite
        await self.page.wait_for_selector('[data-testid="composer-button"], [aria-label*="Create"], [aria-label*="composer"]', timeout=30000)
        logger.info("Successfully in Meta Business Suite")
        return True

    async def _is_login_page(self) -> bool:
        """Check if we're on a login page."""
        url = self.page.url
        return any(x in url for x in ["login", "checkpoint", "auth", "facebook.com/login"])

    # ... (rest of the methods remain the same)

    async def __aenter__(self):
        await self.start()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()

    async def start(self):
        """Launch Chrome with persistent profile."""
        self.chrome_user_data_dir.mkdir(parents=True, exist_ok=True)
        logger.info(f"Starting Chrome with profile: {self.chrome_user_data_dir}")

        self.playwright = await async_playwright().start()
        self.browser = await self.playwright.chromium.launch_persistent_context(
            user_data_dir=str(self.chrome_user_data_dir),
            headless=self.headless,
            slow_mo=self.slow_mo,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--disable-web-security",
                "--no-sandbox",
            ],
            viewport={"width": 1366, "height": 768},
        )
        self.context = self.browser
        self.page = self.context.pages[0] if self.context.pages else await self.context.new_page()

        # Stealth: hide webdriver property
        await self.page.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
        """)

        logger.info("Chrome started successfully")

    async def close(self):
        """Close browser and cleanup."""
        if self.context:
            await self.context.close()
        if self.playwright:
            await self.playwright.stop()
        logger.info("Browser closed")

    async def ensure_logged_in(self) -> bool:
        """Navigate to Business Suite and ensure we're logged in."""
        logger.info("Navigating to Meta Business Suite...")
        await self.page.goto(self.base_url, wait_until="networkidle", timeout=60000)

        # Check if login is needed
        if await self._is_login_page():
            logger.warning("Login required. Please log in manually in the browser window.")
            logger.info("Waiting for login to complete (check for 2FA)...")
            await self.page.wait_for_url("**/business.facebook.com/**", timeout=300000)
            logger.info("Login detected!")

        # Verify we're in Business Suite
        await self.page.wait_for_selector('[data-testid="composer-button"], [aria-label*="Create"], [aria-label*="composer"]', timeout=30000)
        logger.info("Successfully in Meta Business Suite")
        return True

    async def _is_login_page(self) -> bool:
        """Check if we're on a login page."""
        url = self.page.url
        return any(x in url for x in ["login", "checkpoint", "auth", "facebook.com/login"])

    async def open_composer(self) -> bool:
        """Open the post composer."""
        logger.info("Opening composer...")
        try:
            # Click composer button (multiple possible selectors)
            composer_selectors = [
                '[data-testid="composer-button"]',
                '[aria-label*="Create post"]',
                '[aria-label*="Create"]',
                'a[href*="/composer"]',
                'button:has-text("Create")',
            ]
            for selector in composer_selectors:
                try:
                    await self.page.click(selector, timeout=5000)
                    break
                except Exception:
                    continue
            else:
                # Fallback: navigate directly
                await self.page.goto(self.composer_url, wait_until="networkidle")

            # Wait for composer to load
            await self.page.wait_for_selector('[data-testid="composer"], [role="dialog"][aria-label*="Create"]', timeout=30000)
            logger.info("Composer opened")
            return True
        except Exception as e:
            logger.error(f"Failed to open composer: {e}")
            return False

    async def close_tips_popups(self):
        """Close any tip popups (especially 'Improve captions with AI')."""
        logger.info("Closing tip popups...")
        try:
            # Common popup close buttons
            close_selectors = [
                '[aria-label="Close"]',
                '[data-testid="modal-close-button"]',
                'button:has-text("Not now")',
                'button:has-text("Maybe later")',
                'div[role="button"][aria-label="Close"]',
            ]
            for selector in close_selectors:
                try:
                    elements = await self.page.query_selector_all(selector)
                    for el in elements:
                        if await el.is_visible():
                            await el.click()
                            await asyncio.sleep(0.3)
                except Exception:
                    pass
        except Exception as e:
            logger.debug(f"Popup close attempt: {e}")

    async def select_accounts(self, platform: PostingPlatform):
        """Select which accounts to post to (IG only, FB only, or both)."""
        logger.info(f"Selecting accounts for {platform.value}...")
        try:
            # Click account selector dropdown
            account_selectors = [
                '[data-testid="composer-audience-selector"]',
                '[aria-label*="Audience"]',
                'button:has-text("Placements")',
                '[role="button"]:has-text("Instagram")',
            ]
            for selector in account_selectors:
                try:
                    await self.page.click(selector, timeout=5000)
                    break
                except Exception:
                    continue

            await asyncio.sleep(1)

            # Uncheck/select based on platform
            if platform == PostingPlatform.INSTAGRAM:
                # Untick Facebook, keep Instagram
                await self._toggle_account("Facebook", False)
                await self._toggle_account("Instagram", True)
            elif platform == PostingPlatform.FACEBOOK:
                await self._toggle_account("Instagram", False)
                await self._toggle_account("Facebook", True)

            await asyncio.sleep(0.5)
        except Exception as e:
            logger.warning(f"Account selection issue: {e}")

    async def _toggle_account(self, name: str, should_be_checked: bool):
        """Toggle an account checkbox."""
        try:
            # Find checkbox by label text
            checkbox = await self.page.query_selector(f'label:has-text("{name}") input[type="checkbox"]')
            if checkbox:
                is_checked = await checkbox.is_checked()
                if is_checked != should_be_checked:
                    await checkbox.click()
                    logger.info(f"Toggled {name} to {'checked' if should_be_checked else 'unchecked'}")
        except Exception as e:
            logger.debug(f"Toggle {name} failed: {e}")

    async def upload_media(self, media_paths: List[Path]) -> bool:
        """Upload photos/videos to the composer."""
        logger.info(f"Uploading {len(media_paths)} media files...")
        try:
            # Find file input (usually hidden)
            file_input = await self.page.query_selector('input[type="file"][accept*="image"], input[type="file"][accept*="video"]')
            if not file_input:
                # Try clicking "Add photo/video" button first
                add_media_selectors = [
                    '[data-testid="composer-media-button"]',
                    'button:has-text("Add photo")',
                    'button:has-text("Add media")',
                    '[aria-label*="Add photo"]',
                ]
                for selector in add_media_selectors:
                    try:
                        await self.page.click(selector, timeout=3000)
                        await asyncio.sleep(1)
                        file_input = await self.page.query_selector('input[type="file"]')
                        if file_input:
                            break
                    except Exception:
                        continue

            if not file_input:
                logger.error("Could not find file input for media upload")
                return False

            # Upload files (multiple at once)
            file_paths = [str(p.absolute()) for p in media_paths]
            await file_input.set_input_files(file_paths)
            logger.info(f"Uploading: {[p.name for p in media_paths]}")

            # Wait for upload to complete (look for thumbnails)
            await self.page.wait_for_selector('[data-testid="media-thumbnail"], img[src*="blob:"], [role="img"]', timeout=120000)
            await asyncio.sleep(3)  # Extra time for processing
            logger.info("Media upload complete")
            return True

        except Exception as e:
            logger.error(f"Media upload failed: {e}")
            return False

    async def set_caption(self, caption: str) -> bool:
        """Set the post caption."""
        logger.info("Setting caption...")
        try:
            # Find caption textarea
            caption_selectors = [
                '[data-testid="composer-text-input"]',
                'textarea[aria-label*="Caption"]',
                'textarea[placeholder*="caption" i]',
                '[contenteditable="true"][data-testid*="text"]',
                'div[contenteditable="true"][role="textbox"]',
            ]
            caption_area = None
            for selector in caption_selectors:
                try:
                    caption_area = await self.page.wait_for_selector(selector, timeout=5000)
                    if caption_area:
                        break
                except Exception:
                    continue

            if not caption_area:
                logger.error("Could not find caption input area")
                return False

            # Clear and type caption
            await caption_area.click()
            await asyncio.sleep(0.5)
            await self.page.keyboard.press("Control+A")
            await self.page.keyboard.press("Delete")
            await asyncio.sleep(0.3)

            # Type in chunks to avoid issues
            for chunk in [caption[i:i+100] for i in range(0, len(caption), 100)]:
                await caption_area.type(chunk, delay=10)
                await asyncio.sleep(0.1)

            # Close hashtag suggestions if they appear
            await self.page.keyboard.press("Escape")
            await asyncio.sleep(0.5)

            logger.info("Caption set successfully")
            return True

        except Exception as e:
            logger.error(f"Failed to set caption: {e}")
            return False

    async def verify_before_publish(self, expected_media_count: int, platform: PostingPlatform) -> bool:
        """Verify media count and account before publishing."""
        logger.info("Verifying before publish...")
        try:
            # Check media count (thumbnails)
            thumbnails = await self.page.query_selector_all('[data-testid="media-thumbnail"], [role="img"]')
            actual_count = len(thumbnails)
            if actual_count != expected_media_count:
                logger.warning(f"Media count mismatch: expected {expected_media_count}, found {actual_count}")

            # Check account indicator
            account_indicators = {
                PostingPlatform.INSTAGRAM: ["padmayra.weave", "Instagram"],
                PostingPlatform.FACEBOOK: ["Padmayra Page", "Facebook"],
            }
            page_content = await self.page.content()
            found = False
            for indicator in account_indicators.get(platform, []):
                if indicator.lower() in page_content.lower():
                    found = True
                    break
            if not found:
                logger.warning(f"Could not verify {platform.value} account is selected")

            logger.info("Verification complete")
            return True
        except Exception as e:
            logger.warning(f"Verification issue: {e}")
            return True  # Don't fail on verification

    async def publish(self) -> tuple[bool, str]:
        """Click Publish and handle post-publish dialogs."""
        logger.info("Publishing...")
        try:
            # Click Publish button
            publish_selectors = [
                '[data-testid="composer-publish-button"]',
                'button:has-text("Publish")',
                '[aria-label*="Publish"]',
                'div[role="button"]:has-text("Publish")',
            ]
            for selector in publish_selectors:
                try:
                    await self.page.click(selector, timeout=5000)
                    break
                except Exception:
                    continue
            else:
                logger.error("Could not find Publish button")
                return False, ""

            # Wait for success confirmation
            await self.page.wait_for_selector(
                'text="Your post is published", text="Post published", [data-testid="publish-success"]',
                timeout=60000
            )
            logger.info("Post published!")

            # Click "Maybe later" on ad offers
            await self._dismiss_ad_offers()

            # Try to get post URL (optional)
            post_url = await self._extract_post_url()

            return True, post_url

        except Exception as e:
            logger.error(f"Publish failed: {e}")
            return False, ""

    async def _dismiss_ad_offers(self):
        """Click 'Maybe later' on all ad offer dialogs."""
        logger.info("Dismissing ad offers...")
        try:
            for _ in range(5):  # Max 5 dialogs
                dismissed = False
                dismiss_selectors = [
                    'button:has-text("Maybe later")',
                    'button:has-text("Not now")',
                    '[aria-label="Close"]',
                    '[data-testid="modal-close-button"]',
                ]
                for selector in dismiss_selectors:
                    try:
                        btn = await self.page.wait_for_selector(selector, timeout=3000)
                        if btn and await btn.is_visible():
                            await btn.click()
                            await asyncio.sleep(1)
                            dismissed = True
                            break
                    except Exception:
                        continue
                if not dismissed:
                    break
        except Exception as e:
            logger.debug(f"Ad offer dismissal: {e}")

    async def _extract_post_url(self) -> str:
        """Try to extract the published post URL."""
        try:
            # Look for "View post" link
            view_link = await self.page.query_selector('a:has-text("View post"), a[href*="/posts/"]')
            if view_link:
                href = await view_link.get_attribute("href")
                if href:
                    return href if href.startswith("http") else f"https://www.facebook.com{href}"
        except Exception:
            pass
        return ""

    async def post_carousel(
        self,
        carousel_dir: Path,
        platform: PostingPlatform,
        caption: Optional[str] = None,
    ) -> PostResult:
        """
        Post a complete carousel to Instagram or Facebook.
        carousel_dir should contain: cover_p1.jpg, slide_1_p1.jpg, ..., caption_p1.txt
        """
        logger.info(f"Starting carousel post to {platform.value} from {carousel_dir}")

        try:
            # 1. Ensure logged in
            if not await self.ensure_logged_in():
                return PostResult(False, platform, error="Login failed", carousel_dir=str(carousel_dir))

            # 2. Open composer
            if not await self.open_composer():
                return PostResult(False, platform, error="Composer failed", carousel_dir=str(carousel_dir))

            # 3. Close tip popups
            await self.close_tips_popups()

            # 4. Select accounts
            await self.select_accounts(platform)

            # 5. Get media files (cover + slides, in order)
            media_files = self._get_media_files(carousel_dir, platform)
            if not media_files:
                return PostResult(False, platform, error="No media files found", carousel_dir=str(carousel_dir))

            # 6. Upload media
            if not await self.upload_media(media_files):
                return PostResult(False, platform, error="Media upload failed", carousel_dir=str(carousel_dir))

            # 7. Get caption
            if caption is None:
                caption_file = carousel_dir / "caption_p1.txt"
                if caption_file.exists():
                    caption = caption_file.read_text(encoding="utf-8")
                else:
                    caption = ""
                    logger.warning("No caption file found")

            # 8. Set caption
            if caption and not await self.set_caption(caption):
                return PostResult(False, platform, error="Caption failed", carousel_dir=str(carousel_dir))

            # 9. Verify
            await self.verify_before_publish(len(media_files), platform)

            # 10. Publish
            success, post_url = await self.publish()
            if not success:
                return PostResult(False, platform, error="Publish failed", carousel_dir=str(carousel_dir))

            logger.info(f"Successfully posted to {platform.value}: {post_url}")
            return PostResult(True, platform, post_url=post_url, carousel_dir=str(carousel_dir))

        except Exception as e:
            logger.exception(f"Carousel post failed: {e}")
            return PostResult(False, platform, error=str(e), carousel_dir=str(carousel_dir))

    def _get_media_files(self, carousel_dir: Path, platform: PostingPlatform) -> List[Path]:
        """Get ordered list of media files for the carousel."""
        if platform == PostingPlatform.FACEBOOK:
            # Facebook uses fb/ subdirectory with website strip
            fb_dir = carousel_dir / "fb"
            if fb_dir.exists():
                slides = sorted(fb_dir.glob("slide_*.jpg"))
                cover = fb_dir / "cover_p1.jpg"
                if cover.exists():
                    return [cover] + slides
        # Instagram uses main directory
        slides = sorted(carousel_dir.glob("slide_*.jpg"))
        cover = carousel_dir / "cover_p1.jpg"
        if cover.exists():
            return [cover] + slides
        return []


async def post_carousel_to_platform(
    carousel_dir: Path,
    platform: PostingPlatform,
    caption: Optional[str] = None,
    headless: bool = False,
) -> PostResult:
    """Convenience function to post a single carousel."""
    async with MetaBusinessSuitePoster(headless=headless) as poster:
        return await poster.post_carousel(carousel_dir, platform, caption)


async def post_multiple_carousels(
    carousel_dirs: List[Path],
    platform: PostingPlatform,
    delay_between_posts: int = 900,  # 15 minutes default
    max_per_day: int = 50,
    headless: bool = False,
) -> List[PostResult]:
    """Post multiple carousels with rate limiting."""
    results = []
    posted_today = 0

    async with MetaBusinessSuitePoster(headless=headless) as poster:
        if not await poster.ensure_logged_in():
            return [PostResult(False, platform, error="Login failed") for _ in carousel_dirs]

        for i, carousel_dir in enumerate(carousel_dirs):
            if posted_today >= max_per_day:
                logger.warning(f"Daily limit ({max_per_day}) reached, stopping")
                break

            logger.info(f"Posting {i+1}/{len(carousel_dirs)}: {carousel_dir.name}")
            result = await poster.post_carousel(carousel_dir, platform)
            results.append(result)

            if result.success:
                posted_today += 1
                if i < len(carousel_dirs) - 1:  # Not the last one
                    logger.info(f"Waiting {delay_between_posts}s before next post...")
                    await asyncio.sleep(delay_between_posts)
            else:
                logger.error(f"Post failed: {result.error}")
                # Continue with next carousel

    return results


# ─── CLI Entry Point ───

def main():
    """CLI for automated posting to Instagram/Facebook."""
    import argparse
    import sys

    parser = argparse.ArgumentParser(
        description="Padmayra Auto-Poster: Automatically post carousels to Instagram/Facebook via Meta Business Suite"
    )
    parser.add_argument("platform", choices=["instagram", "facebook", "both"], help="Target platform")
    parser.add_argument("carousel_dirs", nargs="+", type=Path, help="Path(s) to carousel directory(ies)")
    parser.add_argument("--headless", action="store_true", help="Run in headless mode (requires META_COOKIES_JSON)")
    parser.add_argument("--delay", type=int, default=900, help="Delay between posts in seconds (default: 900)")
    parser.add_argument("--max-per-day", type=int, default=50, help="Max posts per day (default: 50)")
    parser.add_argument("--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    args = parser.parse_args()

    # Setup logging
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%H:%M:%S",
    )

    # Map platform
    platform_map = {
        "instagram": PostingPlatform.INSTAGRAM,
        "facebook": PostingPlatform.FACEBOOK,
        "both": None,  # Handle separately
    }
    platform = platform_map[args.platform]

    async def run():
        if args.platform == "both":
            # Post to Instagram first, then Facebook
            for p in [PostingPlatform.INSTAGRAM, PostingPlatform.FACEBOOK]:
                logger.info(f"\n{'='*50}")
                logger.info(f"POSTING TO {p.value.upper()}")
                logger.info(f"{'='*50}")
                results = await post_multiple_carousels(
                    carousel_dirs=args.carousel_dirs,
                    platform=p,
                    delay_between_posts=args.delay,
                    max_per_day=args.max_per_day,
                    headless=args.headless,
                )
                _print_results(results)
        else:
            results = await post_multiple_carousels(
                carousel_dirs=args.carousel_dirs,
                platform=platform,
                delay_between_posts=args.delay,
                max_per_day=args.max_per_day,
                headless=args.headless,
            )
            _print_results(results)

    def _print_results(results: List[PostResult]):
        for r in results:
            status = "✅" if r.success else "❌"
            logger.info(f"{status} {r.carousel_dir} -> {r.post_url or r.error}")

    asyncio.run(run())


if __name__ == "__main__":
    main()