"""
Product identification pipeline (Gemini free tier):
  1. Gemini vision  → identify brand + model from photo
  2. DuckDuckGo     → search official specs page
  3. Gemini text    → extract W×H×D from search snippets
  4. Fallback       → Gemini uses training knowledge if web search fails

Free API key: aistudio.google.com → Get API Key (no credit card needed)
Set in .env:  GEMINI_API_KEY=AIza...
"""

import base64
import json
import os
import re
from typing import Optional

from duckduckgo_search import DDGS

CATEGORY_MAP = {
    "coffee_maker": "coffee_maker",
    "coffee machine": "coffee_maker",
    "espresso machine": "coffee_maker",
    "fan": "fan",
    "printer": "printer",
    "mini_pc": "mini_pc",
    "nuc": "mini_pc",
    "computer": "mini_pc",
    "air_purifier": "air_purifier",
    "purifier": "air_purifier",
    "custom": "custom",
    "other": "custom",
}

MODEL = "gemini-2.5-flash"


def _client():
    from google import genai
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        return None
    return genai.Client(api_key=key)


def _parse_json(text: str) -> Optional[dict]:
    # Strip markdown code fences if present
    text = re.sub(r"```(?:json)?", "", text).strip()
    match = re.search(r'\{.*\}', text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group())
        except json.JSONDecodeError:
            pass
    try:
        return json.loads(text)
    except Exception:
        return None


def _to_mm(val, unit: str = "mm") -> Optional[float]:
    if val is None:
        return None
    try:
        v = float(val)
    except (TypeError, ValueError):
        return None
    u = unit.lower().strip()
    if u in ("cm", "centimeter", "centimeters"):
        return round(v * 10, 1)
    if u in ("in", "inch", "inches", '"'):
        return round(v * 25.4, 1)
    return round(v, 1)


def identify_product(image_bytes: bytes, media_type: str = "image/jpeg") -> dict:
    """
    Photo → brand/model + dimensions in mm.
    Uses Gemini free tier (gemini-2.0-flash).
    """
    client = _client()
    if not client:
        return {"error": "GEMINI_API_KEY no configurada. Consíguela gratis en aistudio.google.com"}

    from google.genai import types

    # ── Step 1: Identify product from image ──────────────────────────────
    try:
        id_response = client.models.generate_content(
            model=MODEL,
            contents=[
                types.Part.from_bytes(data=image_bytes, mime_type=media_type),
                types.Part.from_text(text=(
                    "Identify this product precisely for acoustic enclosure design. "
                    "Return ONLY a JSON object, no markdown, no explanation:\n"
                    '{"brand":"manufacturer","model":"exact model name",'
                    '"product_type":"coffee_maker|fan|printer|mini_pc|air_purifier|other",'
                    '"search_query":"brand model technical specifications dimensions mm",'
                    '"confidence":0.0}'
                    "\nconfidence: 1.0=certain, 0.5=probable, 0.2=guessing. "
                    "If unsure of model, use the most likely one."
                )),
            ],
        )
        product = _parse_json(id_response.text)
        if not product:
            return {"error": "No se pudo identificar el producto en la imagen."}
    except Exception as e:
        return {"error": f"Error de visión: {e}"}

    brand        = product.get("brand", "").strip()
    model        = product.get("model", "").strip()
    product_type = product.get("product_type", "other")
    confidence   = float(product.get("confidence", 0.5))
    search_q     = product.get("search_query") or f"{brand} {model} dimensions specifications mm"
    category     = CATEGORY_MAP.get(product_type, "custom")

    # ── Step 2: Web search for specs ─────────────────────────────────────
    snippets   = ""
    source_urls = []
    try:
        with DDGS() as ddgs:
            results = list(ddgs.text(search_q, max_results=6, timelimit="y"))
        if results:
            snippets = "\n\n".join(
                f"URL: {r['href']}\nTitle: {r['title']}\n{r['body']}"
                for r in results
            )
            source_urls = [r["href"] for r in results]
    except Exception:
        pass

    # ── Step 3: Extract dimensions ────────────────────────────────────────
    if snippets:
        dim_prompt = (
            f"Product: {brand} {model}\n\n"
            f"Search results:\n{snippets}\n\n"
            "Extract physical dimensions (W×H×D) from the search results. "
            "Convert to millimetres. "
            "Return ONLY JSON, no markdown:\n"
            '{"width_mm":N,"height_mm":N,"depth_mm":N,'
            '"unit_original":"mm|cm|in","source_url":"url or null"}\n'
            "If exact dimensions are not in the snippets, return nulls."
        )
    else:
        dim_prompt = (
            f"Product: {brand} {model} ({product_type})\n\n"
            "I could not find online specs. Using your training knowledge, "
            "provide typical physical dimensions for this exact product. "
            "Return ONLY JSON, no markdown:\n"
            '{"width_mm":N,"height_mm":N,"depth_mm":N,'
            '"unit_original":"mm","source_url":null}'
        )

    try:
        dim_response = client.models.generate_content(
            model=MODEL,
            contents=dim_prompt,
        )
        dims = _parse_json(dim_response.text)
    except Exception:
        dims = None

    # ── Build result ──────────────────────────────────────────────────────
    dimensions_mm = None
    source        = None

    if dims:
        unit = dims.get("unit_original", "mm")
        w = _to_mm(dims.get("width_mm"),  unit)
        h = _to_mm(dims.get("height_mm"), unit)
        d = _to_mm(dims.get("depth_mm"),  unit)
        if w and h and d and w > 10 and h > 10 and d > 10:
            dimensions_mm = {"width": w, "height": h, "depth": d}
        source = dims.get("source_url") or (source_urls[0] if source_urls else None)

    return {
        "brand":           brand,
        "model":           model,
        "category":        category,
        "confidence":      confidence,
        "dimensions_mm":   dimensions_mm,
        "source":          source,
        "web_search_used": bool(snippets),
    }
