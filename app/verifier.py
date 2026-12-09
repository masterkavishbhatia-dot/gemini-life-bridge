"""Deterministic + Gemini-assisted verification gate before actions are unlocked."""

from app.privacy import contains_raw_pii
from app.schemas import (
    ExtractionOutput,
    GeminiAuditOutput,
    PrivacyReport,
    VerificationIssue,
    VerificationReport,
)


def _combined_text(raw_text: str, extraction: ExtractionOutput) -> str:
    parts = [
        raw_text or "",
        extraction.plain_summary,
        extraction.triage_form.incident_type.value,
        " ".join(extraction.triage_form.immediate_hazards),
    ]
    return " ".join(parts).lower()


def run_verification_gate(
    *,
    raw_text: str,
    extraction: ExtractionOutput,
    ai_audit: GeminiAuditOutput,
    privacy: PrivacyReport,
) -> VerificationReport:
    """Run deterministic safety, completeness, PII, and AI-audit verification checks."""
    issues: list[VerificationIssue] = []
    checks_passed: list[str] = []
    score = 100

    form = extraction.triage_form

    # 1. Location verification (critical for dispatch)
    loc_val = form.location.value.strip().upper()
    if form.location.status == "missing" or loc_val in {"", "UNKNOWN", "N/A", "NONE"}:
        score -= 35
        issues.append(
            VerificationIssue(
                code="MISSING_LOCATION",
                severity="blocker",
                field="location",
                message="Exact location or nearest cross-street is missing; dispatch cannot route units safely.",
                suggested_question="What is the nearest street address, intersection, or landmark?",
            )
        )
    elif form.location.confidence < 0.65 or form.location.status == "needs_review":
        score -= 15
        issues.append(
            VerificationIssue(
                code="LOW_CONFIDENCE_LOCATION",
                severity="warning",
                field="location",
                message=f"Location confidence is low ({form.location.confidence:.0%}); confirm landmark before routing.",
                suggested_question="Can you confirm the exact street number or nearby landmark?",
            )
        )
    else:
        checks_passed.append("Location verified with sufficient confidence")

    # 2. Incident type verification
    inc_val = form.incident_type.value.strip().upper()
    if form.incident_type.status == "missing" or inc_val in {"", "UNKNOWN", "N/A"}:
        score -= 30
        issues.append(
            VerificationIssue(
                code="MISSING_INCIDENT_TYPE",
                severity="blocker",
                field="incident_type",
                message="Incident category could not be verified from inputs.",
                suggested_question="What type of emergency or hazard is occurring right now?",
            )
        )
    elif form.incident_type.confidence < 0.65 or form.incident_type.status == "needs_review":
        score -= 12
        issues.append(
            VerificationIssue(
                code="AMBIGUOUS_INCIDENT",
                severity="warning",
                field="incident_type",
                message=f"Incident classification confidence is {form.incident_type.confidence:.0%}.",
            )
        )
    else:
        checks_passed.append("Incident classification grounded in input evidence")

    # 3. People affected / life safety check
    if form.people_affected.status == "missing" or form.people_affected.value.strip().upper() == "UNKNOWN":
        score -= 10
        issues.append(
            VerificationIssue(
                code="UNCONFIRMED_HEADCOUNT",
                severity="warning",
                field="people_affected",
                message="Number of people trapped or injured is unconfirmed.",
                suggested_question="How many people are affected, and is anyone injured or trapped?",
            )
        )
    else:
        checks_passed.append("Affected population estimate documented")

    # 4. Hazard-specific safety advice verification
    context_blob = _combined_text(raw_text, extraction)
    citizen_actions_blob = " ".join(c.action.lower() for c in extraction.citizen_safety_checklist)

    if any(k in context_blob for k in ("power line", "downed wire", "electric", "transformer", "live wire")):
        if not any(k in citizen_actions_blob for k in ("stay away", "stay at least", "keep clear", "do not touch", "35 feet", "keep at least")):
            score -= 20
            issues.append(
                VerificationIssue(
                    code="MISSING_ELECTRICAL_SAFETY",
                    severity="blocker",
                    field="citizen_safety_checklist",
                    message="Electrical hazard detected, but citizen checklist lacks explicit 'stay clear / do not touch' warning.",
                )
            )
        else:
            checks_passed.append("Electrical hazard isolation warning verified")

    if any(k in context_blob for k in ("flood", "water", "rising", "submerged", "underpass")):
        if not any(k in citizen_actions_blob for k in ("higher ground", "do not drive", "turn around", "avoid water", "move up")):
            score -= 12
            issues.append(
                VerificationIssue(
                    code="MISSING_FLOOD_SAFETY",
                    severity="warning",
                    field="citizen_safety_checklist",
                    message="Flood hazard detected; verify citizen checklist warns against entering floodwater.",
                )
            )
        else:
            checks_passed.append("Flood safety guidance verified")

    if any(k in context_blob for k in ("gas", "odor", "smell", "leak")):
        if not any(k in citizen_actions_blob for k in ("evacuate", "leave", "no flame", "spark", "switch")):
            score -= 18
            issues.append(
                VerificationIssue(
                    code="MISSING_GAS_SAFETY",
                    severity="blocker",
                    field="citizen_safety_checklist",
                    message="Potential gas leak detected; checklist must instruct immediate evacuation and no ignition sources.",
                )
            )
        else:
            checks_passed.append("Gas leak ignition-prevention warning verified")

    # 5. Public alert quality & PII leakage guard
    sms = extraction.alert_draft.broadcast_sms.strip()
    if len(sms) > 160:
        score -= 8
        issues.append(
            VerificationIssue(
                code="SMS_LENGTH_EXCEEDED",
                severity="warning",
                field="alert_draft.broadcast_sms",
                message=f"Broadcast SMS is {len(sms)} characters (recommended <= 160 for single-segment emergency SMS).",
            )
        )
    else:
        checks_passed.append("Emergency SMS fits 160-char carrier limit")

    alert_pii = contains_raw_pii(extraction.alert_draft.full_alert_message + " " + sms)
    if alert_pii:
        score -= 15
        issues.append(
            VerificationIssue(
                code="PII_IN_PUBLIC_ALERT",
                severity="blocker",
                field="alert_draft",
                message=f"Public alert draft contains unredacted PII ({', '.join(alert_pii)}). Redact before broadcast.",
            )
        )
    else:
        checks_passed.append("Public alert draft contains zero leaked PII")

    # 6. Merge Gemini Pass-2 AI Audit findings
    if ai_audit.hallucination_risk == "high":
        score -= 25
        issues.append(
            VerificationIssue(
                code="HIGH_HALLUCINATION_RISK",
                severity="blocker",
                field="ai_audit",
                message="Verification auditor flagged high risk of unsupported assumptions.",
            )
        )
    elif ai_audit.hallucination_risk == "medium":
        score -= 10
        issues.append(
            VerificationIssue(
                code="MEDIUM_HALLUCINATION_RISK",
                severity="warning",
                field="ai_audit",
                message="Verification auditor noted moderate ambiguity in source evidence.",
            )
        )
    else:
        checks_passed.append("Pass-2 Gemini audit confirmed low hallucination risk")

    if ai_audit.cross_modal_consistency == "conflict":
        score -= 22
        issues.append(
            VerificationIssue(
                code="CROSS_MODAL_CONFLICT",
                severity="blocker",
                field="cross_modal",
                message="Text, photo, or audio inputs contain conflicting details requiring human review.",
            )
        )
    elif ai_audit.cross_modal_consistency == "minor_discrepancy":
        score -= 8
        issues.append(
            VerificationIssue(
                code="CROSS_MODAL_DISCREPANCY",
                severity="warning",
                field="cross_modal",
                message="Minor discrepancy detected across input modalities.",
            )
        )
    else:
        checks_passed.append("Inputs consistent across modalities")

    for contradiction in ai_audit.contradictions_found:
        score -= 10
        issues.append(
            VerificationIssue(
                code="CONTRADICTION",
                severity="warning",
                field="ai_audit",
                message=contradiction,
            )
        )

    for unsafe_flag in ai_audit.unsafe_action_flags:
        score -= 25
        issues.append(
            VerificationIssue(
                code="UNSAFE_ACTION_FLAG",
                severity="blocker",
                field="checklists",
                message=unsafe_flag,
            )
        )

    for missing in ai_audit.missing_critical_info:
        score -= 5
        issues.append(
            VerificationIssue(
                code="AUDIT_MISSING_INFO",
                severity="info",
                field="triage_form",
                message=missing,
            )
        )

    bounded_score = max(0, min(100, score))
    has_blocker = any(i.severity == "blocker" for i in issues)
    has_warning = any(i.severity == "warning" for i in issues)

    if has_blocker:
        overall_status = "blocked"
    elif has_warning or bounded_score < 85:
        overall_status = "review_required"
    else:
        overall_status = "verified"

    return VerificationReport(
        overall_status=overall_status,
        readiness_score=bounded_score,
        action_gate_unlocked=(overall_status == "verified"),
        checks_passed=checks_passed,
        issues=issues,
        pii_detected=privacy.pii_types_detected,
        cross_modal_consistency=ai_audit.cross_modal_consistency,
        auditor_summary=ai_audit.auditor_summary,
        clarifying_questions=ai_audit.clarifying_questions,
    )
