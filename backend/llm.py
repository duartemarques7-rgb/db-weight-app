"""LLM client for AI-powered packaging weight suggestions.

Uses any Databricks Model Serving endpoint that speaks the chat API.
Default: databricks-claude-sonnet-4-6 (override via LLM_ENDPOINT).
"""
import json
import os
import re

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.serving import ChatMessage, ChatMessageRole

ENDPOINT = os.environ.get("LLM_ENDPOINT", "databricks-claude-sonnet-4-6")

SYSTEM_PROMPT = """You are a packaging engineering expert for Johnson & Johnson products.
Given a J&J product and its packaging layer, estimate the packaging weight in grams.
Base your estimate on typical industry specs for that category and material, with J&J-specific
assumptions where known (e.g., Amber Glass Vials ~12-45g for 1-15mL pharma; HDPE Pharma Bottles
~18-60g for 30-100 tablet counts; Blister packs ~3-12g for OTC; Neutrogena HDPE tube ~25-90g;
Corrugated shipper ~180-450g).

Return STRICT JSON only:
{
  "weight_grams": <number>,
  "confidence": <0-100 integer>,
  "rationale": "<one short sentence>",
  "range_grams": [<low>, <high>]
}
No markdown, no prose — JSON only."""


def _extract_json(content: str) -> dict:
    cleaned = content.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    m = re.search(r"\{.*\}", cleaned, re.DOTALL)
    return json.loads(m.group(0) if m else cleaned)


def suggest_weight(
    product_name: str,
    category: str,
    sub_category: str,
    brand: str,
    unit_size: str,
    packaging_tier: str,
    material_name: str,
    material_type: str,
) -> dict:
    w = WorkspaceClient()
    user_msg = (
        f"Product: {product_name}\n"
        f"Brand: {brand}\n"
        f"Category: {category} / {sub_category}\n"
        f"Unit size: {unit_size}\n"
        f"Packaging tier: {packaging_tier}\n"
        f"Material: {material_name} ({material_type})\n\n"
        f"Estimate the packaging weight in grams for the {packaging_tier} packaging layer."
    )
    resp = w.serving_endpoints.query(
        name=ENDPOINT,
        messages=[
            ChatMessage(role=ChatMessageRole.SYSTEM, content=SYSTEM_PROMPT),
            ChatMessage(role=ChatMessageRole.USER, content=user_msg),
        ],
        max_tokens=220,
        temperature=0.2,
    )
    try:
        content = resp.choices[0].message.content
    except Exception:
        content = str(resp)

    data = _extract_json(content)
    data["weight_grams"] = round(float(data.get("weight_grams", 0)), 1)
    data["confidence"] = max(0, min(100, int(data.get("confidence", 60))))
    data.setdefault("rationale", "")
    if "range_grams" not in data or not isinstance(data["range_grams"], list):
        wt = data["weight_grams"]
        data["range_grams"] = [round(wt * 0.85, 1), round(wt * 1.15, 1)]
    return data
