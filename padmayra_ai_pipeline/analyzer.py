"""
SareeAnalyzer — Orchestrates vision providers with fallback, retry, and logic checking.
"""
from __future__ import annotations
import logging
import time
from pathlib import Path
from typing import Optional

from .config import config
from .models import SareeAttributes, CatalogueRecord, VisionResult
from .vision import get_vision_providers, VisionProvider
from .prompts import build_extraction_prompt, build_logic_check_prompt
from .logic import LogicChecker

logger = logging.getLogger(__name__)


class SareeAnalyzer:
    """
    Main analyzer: tries vision providers in priority order, applies logic checks,
    respects 'edited' flag, handles retries.
    """

    def __init__(self, logic_checker: Optional[LogicChecker] = None):
        self.providers = get_vision_providers()
        self.logic_checker = logic_checker or LogicChecker()
        self.extraction_prompt = build_extraction_prompt()

        if not self.providers:
            logger.warning("No vision providers enabled! Check API keys and Ollama.")

    def analyze_photo(
        self,
        image_path: Path,
        existing_record: Optional[CatalogueRecord] = None,
        force_reanalyze: bool = False,
    ) -> SareeAttributes:
        """
        Analyze a saree photo with full fallback chain.
        Returns SareeAttributes with logic corrections applied.
        """
        # Skip if record exists, is edited, and not forced
        if existing_record and existing_record.is_edited and not force_reanalyze:
            logger.info(f"Record {existing_record.code} is manually edited, skipping AI re-analysis")
            return existing_record.attributes

        # Try each vision provider in order
        last_error = None
        for provider in self.providers:
            logger.info(f"Trying vision provider: {provider.config.name} ({provider.config.model})")
            result = self._analyze_with_provider(provider, image_path)

            if result.success and result.attributes.confidence >= 0.5:
                logger.info(f"Success with {provider.config.name} (confidence: {result.attributes.confidence:.2f})")
                # Apply logic checks
                corrected = self.logic_checker.check_and_correct(
                    result.attributes, existing_record
                )
                corrected.extracted_by = f"{provider.config.name}→logic"
                return corrected
            else:
                last_error = result.error or f"Low confidence: {result.attributes.confidence:.2f}"
                logger.warning(f"{provider.config.name} failed: {last_error}")

        # All providers failed
        logger.error(f"All vision providers failed for {image_path}. Last error: {last_error}")
        return SareeAttributes(
            product_name="",
            collection="",
            confidence=0.0,
            extraction_notes=f"All providers failed: {last_error}",
            extracted_by="failed",
        )

    def _analyze_with_provider(self, provider: VisionProvider, image_path: Path) -> VisionResult:
        """Single provider analysis with retries."""
        for attempt in range(provider.config.max_retries):
            result = provider.analyze(image_path, self.extraction_prompt)
            if result.success:
                return result
            logger.debug(f"Attempt {attempt+1} failed for {provider.config.name}: {result.error}")
            if attempt < provider.config.max_retries - 1:
                time.sleep(2 ** attempt)  # Exponential backoff
        return result  # Return last failed result

    def test_provider(self, provider_name: str, image_path: Path) -> VisionResult:
        """Test a specific provider on one image (for comparison)."""
        provider = next((p for p in self.providers if p.config.name == provider_name), None)
        if not provider:
            raise ValueError(f"Provider {provider_name} not found or not enabled")
        return self._analyze_with_provider(provider, image_path)

    def compare_providers(self, image_path: Path) -> dict[str, VisionResult]:
        """Run all enabled providers on one image for comparison."""
        results = {}
        for provider in self.providers:
            logger.info(f"Comparing with {provider.config.name}...")
            results[provider.config.name] = self._analyze_with_provider(provider, image_path)
        return results