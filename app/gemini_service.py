"""Two-pass Google Gemini extraction & verification pipeline using google-genai."""

import json
from typing import Optional
from google import genai
from google.genai import types

from app.config import Settings
from app.demo_data import build_demo_extraction_and_audit
from app.schemas import ExtractionOutput, GeminiAuditOutput, WeatherContext


EXTRACTION_SYSTEM_PROMPT = """You are Gemini Life Bridge, an emergency-response AI triage analyst assisting public safety dispatchers and citizens.
Your job is to convert messy, unstructured real-world inputs (typos, frantic SMS, non-English text, photos, or voice recordings) into accurate, structured triage data.

Strict rules:
1. NEVER invent or guess missing addresses, headcounts, or hazards. If a field is not stated or visible/audible, set value to "UNKNOWN", confidence <= 0.2, and status to "missing".
2. Always include exact quotes or concrete visual/audio observations in each VerifiedField's `evidence` field.
3. For `citizen_safety_checklist`, always prioritize life-safety basics (staying clear of downed wires, moving to higher ground in floods, evacuating without sparks in gas leaks, calling local emergency services).
4. Keep `broadcast_sms` concise (<= 160 characters) and NEVER include private caller phone numbers, emails, or personal IDs in `alert_draft`.
5. If input is non-English, populate `translated_english_summary` with a faithful English translation.
"""

AUDIT_SYSTEM_PROMPT = """You are an independent Safety & Grounding Auditor for emergency triage AI.
Compare the raw citizen inputs against the Pass-1 JSON extraction.
Your job is to catch hallucinations, missing critical rescue facts, contradictions across text/image/audio, or any unsafe checklist instructions BEFORE human responders act.
Be conservative: flag any unsupported claim or vague location so a human dispatcher can verify it."""


def _build_multimodal_parts(
    *,
    raw_text: str,
    image_bytes: Optional[bytes],
    image_mime: Optional[str],
    audio_bytes: Optional[bytes],
    audio_mime: Optional[str],
    weather: Optional[WeatherContext],
) -> list[types.Part | str]:
    parts: list[types.Part | str] = []

    text_sections: list[str] = []
    if raw_text.strip():
        text_sections.append(f"CITIZEN_RAW_TEXT:\n{raw_text.strip()}")
    if weather and weather.available:
        text_sections.append(f"LIVE_WEATHER_CONTEXT:\n{weather.weather_summary}")
    if not text_sections:
        text_sections.append("No text was provided; analyze the attached image/audio evidence carefully.")

    parts.append("\n\n".join(text_sections))

    if image_bytes and image_mime:
        parts.append(types.Part.from_bytes(data=image_bytes, mime_type=image_mime))
    if audio_bytes and audio_mime:
        parts.append(types.Part.from_bytes(data=audio_bytes, mime_type=audio_mime))

    return parts


def run_gemini_pipeline(
    *,
    settings: Settings,
    raw_text: str,
    image_bytes: Optional[bytes] = None,
    image_mime: Optional[str] = None,
    audio_bytes: Optional[bytes] = None,
    audio_mime: Optional[str] = None,
    weather: Optional[WeatherContext] = None,
) -> tuple[ExtractionOutput, GeminiAuditOutput, str]:
    """Execute Pass-1 extraction and Pass-2 verification audit via Gemini.

    Returns:
        Tuple of (ExtractionOutput, GeminiAuditOutput, mode_label)
    """
    if not settings.has_gemini_key:
        if not settings.allow_demo_fallback:
            raise RuntimeError("GEMINI_API_KEY is not configured on the server.")
        extraction, audit = build_demo_extraction_and_audit(
            raw_text=raw_text,
            has_image=bool(image_bytes),
            has_audio=bool(audio_bytes),
        )
        return extraction, audit, "demo_fallback"

    client = genai.Client(
        api_key=settings.gemini_api_key,
        http_options=types.HttpOptions(timeout=45000),
    )
    input_parts = _build_multimodal_parts(
        raw_text=raw_text,
        image_bytes=image_bytes,
        image_mime=image_mime,
        audio_bytes=audio_bytes,
        audio_mime=audio_mime,
        weather=weather,
    )

    # Pass 1: Structured Extraction
    pass1_response = client.models.generate_content(
        model=settings.gemini_model,
        contents=input_parts,
        config=types.GenerateContentConfig(
            system_instruction=EXTRACTION_SYSTEM_PROMPT,
            response_mime_type="application/json",
            response_schema=ExtractionOutput,
            temperature=0.1,
        ),
    )

    if pass1_response.parsed is not None and isinstance(pass1_response.parsed, ExtractionOutput):
        extraction = pass1_response.parsed
    else:
        extraction = ExtractionOutput.model_validate_json(pass1_response.text)

    # Pass 2: Grounding & Safety Audit
    audit_parts = list(input_parts)
    audit_parts.append(
        "PASS_1_EXTRACTION_JSON:\n"
        + json.dumps(extraction.model_dump(mode="json"), ensure_ascii=False, indent=2)
    )

    pass2_response = client.models.generate_content(
        model=settings.gemini_model,
        contents=audit_parts,
        config=types.GenerateContentConfig(
            system_instruction=AUDIT_SYSTEM_PROMPT,
            response_mime_type="application/json",
            response_schema=GeminiAuditOutput,
            temperature=0.0,
        ),
    )

    if pass2_response.parsed is not None and isinstance(pass2_response.parsed, GeminiAuditOutput):
        audit = pass2_response.parsed
    else:
        audit = GeminiAuditOutput.model_validate_json(pass2_response.text)

    return extraction, audit, "gemini_live"
