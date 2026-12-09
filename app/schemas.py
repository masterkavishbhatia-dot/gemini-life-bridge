"""Pydantic schemas for Gemini extraction, verification, and API responses."""

from typing import Literal, Optional
from pydantic import BaseModel, Field


SeverityCode = Literal["P1-CRITICAL", "P2-HIGH", "P3-MEDIUM", "P4-LOW"]
FieldStatus = Literal["verified", "needs_review", "missing"]
GateStatus = Literal["verified", "review_required", "blocked"]


class VerifiedField(BaseModel):
    """A single structured field paired with confidence and source grounding."""

    value: str = Field(description="Extracted field value or 'UNKNOWN' if absent.")
    confidence: float = Field(
        ge=0.0,
        le=1.0,
        description="Confidence score between 0.0 and 1.0.",
    )
    evidence: str = Field(
        description="Direct quote or visual/audio observation supporting the value."
    )
    status: FieldStatus = Field(
        description="Field verification status: verified, needs_review, or missing."
    )


class TriageForm(BaseModel):
    """Structured civic emergency triage record."""

    incident_type: VerifiedField
    severity: SeverityCode = Field(
        description="Triage priority from P1-CRITICAL to P4-LOW."
    )
    severity_rationale: str = Field(
        description="Brief explanation of why this severity level was assigned."
    )
    location: VerifiedField
    people_affected: VerifiedField
    vulnerable_groups: list[str] = Field(
        default_factory=list,
        description="Mentioned vulnerable populations (elderly, infants, wheelchair users, etc.).",
    )
    immediate_hazards: list[str] = Field(
        default_factory=list,
        description="Identified physical hazards (flooding, downed power line, gas smell, fire, etc.).",
    )
    recommended_agencies: list[str] = Field(
        default_factory=list,
        description="Suggested municipal/emergency response units (Fire/Rescue, EMS, Utility, Public Works).",
    )


class ChecklistItem(BaseModel):
    """Actionable step for either responders or affected citizens."""

    id: str
    audience: Literal["responder", "citizen"]
    priority: Literal["immediate", "urgent", "standard"]
    action: str
    rationale: str


class AlertDraft(BaseModel):
    """Public or dispatch alert ready for review before broadcast."""

    headline: str
    severity_level: SeverityCode
    broadcast_sms: str = Field(
        description="Concise alert text suitable for SMS (target <= 160 chars)."
    )
    full_alert_message: str
    target_area: str
    escalation_channel: str


class ExtractionOutput(BaseModel):
    """Pass-1 structured extraction produced by Gemini from messy multimodal input."""

    detected_language: str = Field(
        description="ISO or human-readable language detected in the input."
    )
    plain_summary: str = Field(
        description="Clear, jargon-free 2-4 sentence summary of the situation."
    )
    translated_english_summary: Optional[str] = Field(
        default=None,
        description="English translation if the source input is not in English.",
    )
    triage_form: TriageForm
    responder_checklist: list[ChecklistItem] = Field(default_factory=list)
    citizen_safety_checklist: list[ChecklistItem] = Field(default_factory=list)
    alert_draft: AlertDraft
    extraction_notes: str = Field(
        default="",
        description="Any ambiguities, background noise, or illegible details noticed during extraction.",
    )


class GeminiAuditOutput(BaseModel):
    """Pass-2 Gemini verification audit comparing extraction against source inputs."""

    cross_modal_consistency: Literal["consistent", "minor_discrepancy", "conflict", "single_modality"]
    hallucination_risk: Literal["low", "medium", "high"]
    missing_critical_info: list[str] = Field(default_factory=list)
    contradictions_found: list[str] = Field(default_factory=list)
    unsafe_action_flags: list[str] = Field(
        default_factory=list,
        description="Any checklist or alert advice that could endanger citizens/responders.",
    )
    clarifying_questions: list[str] = Field(
        default_factory=list,
        description="Short questions a dispatcher should ask the caller to close gaps.",
    )
    auditor_summary: str


class VerificationIssue(BaseModel):
    """Single deterministic or AI-detected verification finding."""

    code: str
    severity: Literal["blocker", "warning", "info"]
    field: str
    message: str
    suggested_question: Optional[str] = None


class VerificationReport(BaseModel):
    """Combined AI + deterministic verification gate report."""

    overall_status: GateStatus
    readiness_score: int = Field(ge=0, le=100)
    action_gate_unlocked: bool
    checks_passed: list[str] = Field(default_factory=list)
    issues: list[VerificationIssue] = Field(default_factory=list)
    pii_detected: list[str] = Field(default_factory=list)
    cross_modal_consistency: str
    auditor_summary: str
    clarifying_questions: list[str] = Field(default_factory=list)


class WeatherContext(BaseModel):
    """Optional live weather enrichment from Open-Meteo."""

    available: bool
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    temperature_c: Optional[float] = None
    wind_kmh: Optional[float] = None
    precipitation_mm: Optional[float] = None
    weather_summary: str = ""


class PrivacyReport(BaseModel):
    """Summary of privacy protections applied to inputs."""

    exif_stripped: bool = False
    pii_types_detected: list[str] = Field(default_factory=list)
    masked_preview_text: str = ""


class BridgeResponse(BaseModel):
    """Full API response returned to the frontend."""

    audit_id: str
    audit_signature: str = ""
    processed_at: str
    mode: Literal["gemini_live", "demo_fallback"]
    model_used: str
    input_modalities: list[str]
    extraction: ExtractionOutput
    verification: VerificationReport
    privacy: PrivacyReport
    live_weather: Optional[WeatherContext] = None


class ActionConfirmRequest(BaseModel):
    """Request to record human-in-the-loop sign-off before dispatching/exporting."""

    audit_id: str
    audit_signature: str = ""
    reviewer_name: str = Field(min_length=1, max_length=80)
    confirmed_checks: list[str] = Field(default_factory=list)
    override_notes: str = Field(default="", max_length=500)


class ActionConfirmResponse(BaseModel):
    """Audit confirmation receipt."""

    audit_id: str
    approved_by: str
    approved_at: str
    gate_status: Literal["human_approved"]
    dispatch_token: str
