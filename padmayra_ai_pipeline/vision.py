"""
Vision Provider Abstraction — pluggable backends for image analysis.
Supports: Groq, Gemini, Ollama (local), Hugging Face Inference API.
"""
from __future__ import annotations
import base64
import os
import time
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional
import httpx
from PIL import Image

from .config import VisionProviderConfig, config
from .models import SareeAttributes, VisionResult


class VisionProvider(ABC):
    """Abstract base class for vision providers."""

    def __init__(self, provider_config: VisionProviderConfig):
        self.config = provider_config
        self.client: Optional[httpx.Client] = None

    @abstractmethod
    def analyze(self, image_path: Path, prompt: str) -> VisionResult:
        """Analyze an image with the given prompt. Returns structured SareeAttributes."""
        pass

    def _encode_image(self, image_path: Path) -> str:
        """Encode image as base64 data URL."""
        with open(image_path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode()
        suffix = image_path.suffix.lower()
        mime = "jpeg" if suffix in (".jpg", ".jpeg") else "png" if suffix == ".png" else "webp"
        return f"data:image/{mime};base64,{b64}"

    def _resize_if_needed(self, image_path: Path, max_dim: int = 1024) -> Path:
        """Resize image if larger than max_dim, return temp path."""
        with Image.open(image_path) as img:
            if max(img.size) <= max_dim:
                return image_path
            img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
            temp_path = image_path.with_suffix(f".resized{image_path.suffix}")
            img.save(temp_path, quality=85)
            return temp_path


class GroqVisionProvider(VisionProvider):
    """Groq API — Llama 3.2 Vision (free, fast)."""

    def __init__(self, provider_config: VisionProviderConfig):
        super().__init__(provider_config)
        self.api_key = os.getenv(provider_config.api_key_env)
        if not self.api_key:
            raise ValueError(f"Missing {provider_config.api_key_env} for Groq")
        self.client = httpx.Client(
            base_url=provider_config.base_url,
            headers={"Authorization": f"Bearer {self.api_key}"},
            timeout=provider_config.timeout_seconds,
        )

    def analyze(self, image_path: Path, prompt: str) -> VisionResult:
        start = time.perf_counter()
        img_b64 = self._encode_image(self._resize_if_needed(image_path))

        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": img_b64}},
                ],
            }
        ]

        try:
            resp = self.client.post(
                "/chat/completions",
                json={
                    "model": self.config.model,
                    "messages": messages,
                    "temperature": 0.1,
                    "max_tokens": 2000,
                    "response_format": {"type": "json_object"},
                },
            )
            resp.raise_for_status()
            data = resp.json()
            content = data["choices"][0]["message"]["content"]
            latency = int((time.perf_counter() - start) * 1000)

            # Parse JSON response into SareeAttributes
            attrs = self._parse_response(content)
            attrs.extracted_by = "groq"
            return VisionResult(
                attributes=attrs,
                raw_response=content,
                provider="groq",
                model=self.config.model,
                latency_ms=latency,
            )
        except Exception as e:
            latency = int((time.perf_counter() - start) * 1000)
            return VisionResult(
                attributes=SareeAttributes(product_name="", collection="", confidence=0.0),
                raw_response="",
                provider="groq",
                model=self.config.model,
                latency_ms=latency,
                success=False,
                error=str(e),
            )

    def _parse_response(self, content: str) -> SareeAttributes:
        """Parse JSON response into SareeAttributes with validation."""
        import json
        try:
            data = json.loads(content)
        except json.JSONDecodeError:
            # Try to extract JSON from markdown code block
            import re
            match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", content, re.DOTALL)
            if match:
                data = json.loads(match.group(1))
            else:
                raise ValueError(f"Invalid JSON response: {content[:200]}")

        # Map and validate fields
        return SareeAttributes(
            product_name=data.get("product_name", "").strip(),
            collection=data.get("collection", "").strip(),
            group=data.get("group", "Saree").strip(),
            colour=data.get("colour", "").strip(),
            size=data.get("size", "Free Size").strip(),
            price=float(data.get("price", 0) or 0),
            shipping=float(data.get("shipping", 0) or 0),
            material=data.get("material", "").strip(),
            weave=data.get("weave", "").strip(),
            blouse=data.get("blouse", "").strip(),
            border=data.get("border", "").strip(),
            pallu=data.get("pallu", "").strip(),
            pattern=data.get("pattern", "").strip(),
            description=data.get("description", "").strip(),
            confidence=float(data.get("confidence", 0.8)),
            extraction_notes=data.get("notes", ""),
        )


class GeminiVisionProvider(VisionProvider):
    """Google AI Studio — Gemini 1.5 Flash (free tier: 1500 req/day)."""

    def __init__(self, provider_config: VisionProviderConfig):
        super().__init__(provider_config)
        self.api_key = os.getenv(provider_config.api_key_env)
        if not self.api_key:
            raise ValueError(f"Missing {provider_config.api_key_env} for Gemini")
        self.client = httpx.Client(
            base_url=provider_config.base_url,
            timeout=provider_config.timeout_seconds,
        )

    def analyze(self, image_path: Path, prompt: str) -> VisionResult:
        start = time.perf_counter()
        img_b64 = self._encode_image(self._resize_if_needed(image_path, max_dim=2048))

        try:
            resp = self.client.post(
                f"/models/{self.config.model}:generateContent",
                params={"key": self.api_key},
                json={
                    "contents": [{
                        "parts": [
                            {"text": prompt},
                            {"inline_data": {"mime_type": "image/jpeg", "data": img_b64.split(",")[1]}},
                        ]
                    }],
                    "generationConfig": {
                        "temperature": 0.1,
                        "maxOutputTokens": 2000,
                        "responseMimeType": "application/json",
                    },
                },
            )
            resp.raise_for_status()
            data = resp.json()
            content = data["candidates"][0]["content"]["parts"][0]["text"]
            latency = int((time.perf_counter() - start) * 1000)

            attrs = self._parse_response(content)
            attrs.extracted_by = "gemini"
            return VisionResult(
                attributes=attrs,
                raw_response=content,
                provider="gemini",
                model=self.config.model,
                latency_ms=latency,
            )
        except Exception as e:
            latency = int((time.perf_counter() - start) * 1000)
            return VisionResult(
                attributes=SareeAttributes(product_name="", collection="", confidence=0.0),
                raw_response="",
                provider="gemini",
                model=self.config.model,
                latency_ms=latency,
                success=False,
                error=str(e),
            )

    def _parse_response(self, content: str) -> SareeAttributes:
        import json, re
        try:
            data = json.loads(content)
        except json.JSONDecodeError:
            match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", content, re.DOTALL)
            if match:
                data = json.loads(match.group(1))
            else:
                raise ValueError(f"Invalid JSON response: {content[:200]}")

        return SareeAttributes(
            product_name=data.get("product_name", "").strip(),
            collection=data.get("collection", "").strip(),
            group=data.get("group", "Saree").strip(),
            colour=data.get("colour", "").strip(),
            size=data.get("size", "Free Size").strip(),
            price=float(data.get("price", 0) or 0),
            shipping=float(data.get("shipping", 0) or 0),
            material=data.get("material", "").strip(),
            weave=data.get("weave", "").strip(),
            blouse=data.get("blouse", "").strip(),
            border=data.get("border", "").strip(),
            pallu=data.get("pallu", "").strip(),
            pattern=data.get("pattern", "").strip(),
            description=data.get("description", "").strip(),
            confidence=float(data.get("confidence", 0.8)),
            extraction_notes=data.get("notes", ""),
        )


class OllamaVisionProvider(VisionProvider):
    """Ollama local — any vision model (LLaVA, Qwen2-VL, MiniCPM-V, etc.)."""

    def __init__(self, provider_config: VisionProviderConfig):
        super().__init__(provider_config)
        self.client = httpx.Client(
            base_url=provider_config.base_url,
            timeout=provider_config.timeout_seconds,
        )

    def analyze(self, image_path: Path, prompt: str) -> VisionResult:
        start = time.perf_counter()
        img_b64 = self._encode_image(self._resize_if_needed(image_path, max_dim=1024))

        try:
            resp = self.client.post(
                "/chat/completions",
                json={
                    "model": self.config.model,
                    "messages": [{
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt},
                            {"type": "image_url", "image_url": {"url": img_b64}},
                        ],
                    }],
                    "temperature": 0.1,
                    "max_tokens": 2000,
                    "format": "json",
                },
            )
            resp.raise_for_status()
            data = resp.json()
            content = data["choices"][0]["message"]["content"]
            latency = int((time.perf_counter() - start) * 1000)

            attrs = self._parse_response(content)
            attrs.extracted_by = f"ollama_{self.config.name}"
            return VisionResult(
                attributes=attrs,
                raw_response=content,
                provider=f"ollama_{self.config.name}",
                model=self.config.model,
                latency_ms=latency,
            )
        except Exception as e:
            latency = int((time.perf_counter() - start) * 1000)
            return VisionResult(
                attributes=SareeAttributes(product_name="", collection="", confidence=0.0),
                raw_response="",
                provider=f"ollama_{self.config.name}",
                model=self.config.model,
                latency_ms=latency,
                success=False,
                error=str(e),
            )

    def _parse_response(self, content: str) -> SareeAttributes:
        import json, re
        try:
            data = json.loads(content)
        except json.JSONDecodeError:
            match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", content, re.DOTALL)
            if match:
                data = json.loads(match.group(1))
            else:
                raise ValueError(f"Invalid JSON response: {content[:200]}")

        return SareeAttributes(
            product_name=data.get("product_name", "").strip(),
            collection=data.get("collection", "").strip(),
            group=data.get("group", "Saree").strip(),
            colour=data.get("colour", "").strip(),
            size=data.get("size", "Free Size").strip(),
            price=float(data.get("price", 0) or 0),
            shipping=float(data.get("shipping", 0) or 0),
            material=data.get("material", "").strip(),
            weave=data.get("weave", "").strip(),
            blouse=data.get("blouse", "").strip(),
            border=data.get("border", "").strip(),
            pallu=data.get("pallu", "").strip(),
            pattern=data.get("pattern", "").strip(),
            description=data.get("description", "").strip(),
            confidence=float(data.get("confidence", 0.7)),
            extraction_notes=data.get("notes", ""),
        )


def create_vision_provider(provider_config: VisionProviderConfig) -> VisionProvider:
    """Factory to create vision provider from config."""
    if provider_config.name == "groq":
        return GroqVisionProvider(provider_config)
    elif provider_config.name == "gemini":
        return GeminiVisionProvider(provider_config)
    elif provider_config.name.startswith("ollama"):
        return OllamaVisionProvider(provider_config)
    else:
        raise ValueError(f"Unknown vision provider: {provider_config.name}")


def get_vision_providers() -> list[VisionProvider]:
    """Get all enabled vision providers, sorted by priority."""
    from .config import get_enabled_vision_providers
    return [create_vision_provider(cfg) for cfg in get_enabled_vision_providers()]