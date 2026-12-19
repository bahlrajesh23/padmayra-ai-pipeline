"""
Prompt templates for saree attribute extraction and checking logic.
Optimized for vision LLMs (LLaVA, Qwen2-VL, Llama 3.2 Vision, Gemini).
"""
from .config import config


SAREE_EXTRACTION_PROMPT = """You are an expert in Indian sarees. Analyze this saree photo and extract structured attributes.
Return ONLY valid JSON. No markdown, no explanations.

JSON Schema:
{
  "product_name": "string - Descriptive name (e.g., 'Maheshwari Silk Saree in Red with Gold Border')",
  "collection": "string - ONE of: Kosa, Maheshwari, Paithani, Arani, Gadwal, Kanjeevaram, Irkal",
  "group": "string - Saree, Blouse Piece, Dupatta, or Fabric",
  "colour": "string - Dominant colour (e.g., 'Red', 'Navy Blue', 'Mustard Yellow', 'Maroon')",
  "size": "string - Usually 'Free Size'",
  "price": "number - Price in INR (0 if not visible)",
  "shipping": "number - Shipping cost in INR (0 if not known)",
  "material": "string - Fabric (e.g., 'Silk', 'Cotton Silk', 'Tussar Silk', 'Kosa Silk')",
  "weave": "string - Weave type (e.g., 'Handloom', 'Powerloom', 'Kadhwa', 'Jamdani')",
  "blouse": "string - Blouse description (e.g., 'Running blouse piece', 'Contrast blouse')",
  "border": "string - Border style (e.g., 'Gold zari border', 'Temple border', 'Plain border')",
  "pallu": "string - Pallu design (e.g., 'Heavy zari pallu', 'Butta pallu', 'Plain pallu')",
  "pattern": "string - Overall pattern (e.g., 'Butta', 'Striped', 'Checks', 'Floral', 'Plain')",
  "description": "string - 1-2 sentence appealing description for customers",
  "confidence": "number - 0.0 to 1.0, your confidence in this extraction",
  "notes": "string - Any uncertainties or observations"
}

Critical Rules:
1. Collection MUST be one of the 7 listed. If uncertain, use closest match.
   - Gadwal, Kanjeevaram, Irkal → classify as "Paithani" collection (per business rule)
2. Colour: Use standard names (Red, Blue, Green, Yellow, Pink, Purple, Orange, White, Black, Beige, Gold, Silver, Maroon, Navy Blue, Turquoise, Magenta, Peach, Cream, Mustard, Olive, Brown, Grey)
3. Price/Shipping: Only extract if clearly visible in photo. Otherwise 0.
4. Be specific: "Gold zari border" not just "border". "Running blouse piece" not just "blouse".
5. Description: Make it appealing for customers. Mention key features.
6. Confidence: Be honest. 0.9+ for clear photos, 0.5-0.7 for blurry/partial.
7. If photo is not a saree (blouse piece, fabric, etc.), set group accordingly and fill what you can.

Example Output:
{
  "product_name": "Maheshwari Silk Saree in Crimson with Gold Zari Border",
  "collection": "Maheshwari",
  "group": "Saree",
  "colour": "Crimson",
  "size": "Free Size",
  "price": 0,
  "shipping": 0,
  "material": "Silk",
  "weave": "Handloom",
  "blouse": "Running blouse piece in matching silk",
  "border": "Gold zari border with temple motif",
  "pallu": "Heavy gold zari pallu with butta design",
  "pattern": "Butta",
  "description": "Elegant Maheshwari silk saree in rich crimson with intricate gold zari border and heavy pallu. Perfect for festive occasions.",
  "confidence": 0.92,
  "notes": "Price not visible in photo. Colour appears vibrant under good lighting."
}"""


LOGIC_CHECK_PROMPT = """You are a saree catalogue quality checker. Review the extracted attributes for accuracy and consistency.
Return ONLY valid JSON.

Input:
- Extracted attributes (from vision AI)
- Existing catalogue record (if any)
- Business rules

Checks to perform:
1. Collection validation: Must be one of {collections}. Gadwal/Kanjeevaram/Irkal → Paithani.
2. Colour normalization: Map variants to standard names (see colour_aliases).
3. Enum validation: group, size, material, weave should be sensible.
4. Completeness: Flag missing critical fields (product_name, collection, colour, material).
5. Consistency: Border/pallu/pattern should align with collection style.
6. Price sanity: If price > 0, should be reasonable for collection (Maheshwari: 2000-15000, Paithani: 5000-50000, etc.).

Output JSON:
{{
  "corrected_attributes": {{ ... corrected SareeAttributes fields ... }},
  "issues": [
    {{"field": "collection", "issue": "Gadwal saree classified as Gadwal, must be Paithani", "severity": "error"}},
    {{"field": "colour", "issue": "Magenta normalized to Pink", "severity": "warning"}}
  ],
  "overall_confidence": 0.85,
  "recommendation": "approve|review|hide",
  "notes": "Summary for human reviewer"
}}

Collections: {collections}
Colour Aliases: {colour_aliases}""".format(
    collections=config.valid_collections,
    colour_aliases=config.colour_aliases,
)


DUPLICATE_CHECK_PROMPT = """You are comparing two saree photos to determine if they show the SAME saree.
Return ONLY valid JSON.

Consider:
- Same design, colour, border, pallu, pattern
- Different angles, lighting, folds are OK
- Different sarees even if similar style = NOT duplicate

Output:
{{
  "is_duplicate": true/false,
  "confidence": 0.0-1.0,
  "reasoning": "Brief explanation",
  "matching_features": ["colour", "border", "pallu", "pattern"],
  "differing_features": []
}}"""


CAPTION_GENERATION_PROMPT = """Generate an Instagram caption for a carousel post of sarees.
Return ONLY the caption text (no JSON).

Rules:
- NO prices (₹, Rs, price, shipping)
- NO contact info (phone, website, www, .com, 10-digit numbers)
- NO hashtags in the main caption (added separately)
- Tone: Warm, engaging, community-focused
- Structure:
  1. Title + "Part N of M" if applicable
  2. Collection name
  3. Details: material, pattern, border, pallu, blouse (comma-separated)
  4. "Swipe to see 1–X" with numbered lines for each saree colour
  5. One engaging sentence
  6. "Tell us your favourite number in the comments"

Hashtags (ALWAYS these 10, appended separately):
#SareeLove #100SareePact #SareeLovers #IndianSaree #SareesOfInstagram #SixYardsOfElegance #IndianWomen #WomenOfIndia #EthnicWear #HandloomSaree

Input:
- Collection: {collection}
- Sarees: {saree_list}  # List of {number: 1, colour: "Red", material: "Silk", ...}
- Part: {part_num} of {total_parts}"""


def build_extraction_prompt() -> str:
    """Return the saree extraction prompt."""
    return SAREE_EXTRACTION_PROMPT


def build_logic_check_prompt(attributes: dict, existing_record: dict = None) -> str:
    """Build prompt for logic checking with context."""
    import json
    ctx = {
        "extracted_attributes": attributes,
        "existing_record": existing_record or {},
        "business_rules": {
            "valid_collections": list(config.valid_collections),
            "colour_aliases": config.colour_aliases,
            "gadwal_kanjeevaram_irkal_to_paithani": True,
        },
    }
    return LOGIC_CHECK_PROMPT + "\n\nContext:\n" + json.dumps(ctx, indent=2)


def build_duplicate_prompt() -> str:
    return DUPLICATE_CHECK_PROMPT


def build_caption_prompt(collection: str, sarees: list[dict], part_num: int, total_parts: int) -> str:
    """Build caption generation prompt."""
    saree_lines = []
    for i, s in enumerate(sarees, 1):
        colour = s.get("colour", "Unknown")
        material = s.get("material", "")
        line = f"{i}. {colour}"
        if material:
            line += f" {material}"
        saree_lines.append(line)

    saree_list_str = "\n".join(saree_lines)

    return CAPTION_GENERATION_PROMPT.format(
        collection=collection,
        saree_list=saree_list_str,
        part_num=part_num,
        total_parts=total_parts,
    ) + f"\n\nSarees:\n{saree_list_str}"