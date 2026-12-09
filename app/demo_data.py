"""Demo presets and intelligent offline/fallback analyzer when GEMINI_API_KEY is unset."""

from app.schemas import (
    AlertDraft,
    ChecklistItem,
    ExtractionOutput,
    GeminiAuditOutput,
    TriageForm,
    VerifiedField,
)


DEMO_PRESETS = [
    {
        "id": "flash-flood-underpass",
        "title": "Flash Flood + Trapped Vehicle (Messy SMS)",
        "description": "Typo-heavy citizen SMS during heavy rain with PII phone number.",
        "latitude": 29.7604,
        "longitude": -95.3698,
        "text": (
            "omg water rising super fast on 4th st underpass near central rail bridge!! "
            "silver sedan stuck half submerged 2 ppl inside incl elderly lady who cant walk fast. "
            "water already up to door handles pls send help asap call me 555-867-5309"
        ),
    },
    {
        "id": "downed-powerline-sparks",
        "title": "Downed Power Line & Transformer Sparks",
        "description": "Ambiguous location note + electrical hazard test (triggers verification warnings).",
        "latitude": 37.7749,
        "longitude": -122.4194,
        "text": (
            "huge tree branch snapped a power pole somewhere behind oak elementary school, "
            "wires sparking on wet pavement!! kids walking home soon. smells like burning plastic."
        ),
    },
    {
        "id": "gas-leak-spanish",
        "title": "Multilingual Gas Leak Report (Spanish)",
        "description": "Unstructured Spanish message testing translation + gas safety gate.",
        "latitude": 34.0522,
        "longitude": -118.2437,
        "text": (
            "Ayuda por favor! Olor muy fuerte a gas en el edificio 412 Calle Elm, apartamento 2B. "
            "Hay tres familias y una persona mayor con oxígeno. No sabemos si evacuar."
        ),
    },
    {
        "id": "missing-location-chaos",
        "title": "Incomplete Panic Note (Tests Verification Gate)",
        "description": "Intentionally vague input showing how the gate blocks unsafe blind dispatch.",
        "latitude": None,
        "longitude": None,
        "text": "Smoke coming out of the basement!! Someone is coughing badly hurry!!",
    },
]


def build_demo_extraction_and_audit(
    raw_text: str,
    has_image: bool = False,
    has_audio: bool = False,
) -> tuple[ExtractionOutput, GeminiAuditOutput]:
    """Produce a realistic structured extraction + Pass-2 audit for demo mode."""
    lower = (raw_text or "").lower()

    gas_demo = ("412" in lower and "elm" in lower) or "tres familias" in lower
    if ("gas" in lower or "olor" in lower) and gas_demo:
        extraction = ExtractionOutput(
            detected_language="Spanish (es)" if "ayuda" in lower else "English (en)",
            plain_summary=(
                "Strong natural gas odor reported inside a residential apartment building at "
                "412 Elm Street (Apt 2B), affecting three families including an older adult on oxygen."
            ),
            translated_english_summary=(
                "Help please! Very strong smell of gas in building 412 Elm Street, apartment 2B. "
                "There are three families and an elderly person on oxygen. We do not know whether to evacuate."
                if "ayuda" in lower
                else None
            ),
            triage_form=TriageForm(
                incident_type=VerifiedField(
                    value="Suspected Indoor Natural Gas Leak",
                    confidence=0.93,
                    evidence="Text states: 'Olor muy fuerte a gas'",
                    status="verified",
                ),
                severity="P1-CRITICAL",
                severity_rationale="Indoor gas accumulation with oxygen-dependent resident creates acute explosion and asphyxiation risk.",
                location=VerifiedField(
                    value="412 Elm Street, Apartment 2B",
                    confidence=0.91,
                    evidence="Explicit building number and apartment cited in report.",
                    status="verified",
                ),
                people_affected=VerifiedField(
                    value="3 families (approx. 6-10 residents), 1 elderly person on oxygen",
                    confidence=0.84,
                    evidence="Report mentions 'tres familias y una persona mayor con oxígeno'.",
                    status="verified",
                ),
                vulnerable_groups=["Elderly resident", "Medical oxygen user"],
                immediate_hazards=["Combustible gas leak", "Oxygen-enriched ignition risk"],
                recommended_agencies=["Fire/HazMat", "Gas Utility Emergency Crew", "EMS"],
            ),
            responder_checklist=[
                ChecklistItem(
                    id="resp-1",
                    audience="responder",
                    priority="immediate",
                    action="Dispatch HazMat/Fire engine and notify gas utility for external shutoff.",
                    rationale="Confirmed indoor gas odor near medical oxygen equipment.",
                ),
                ChecklistItem(
                    id="resp-2",
                    audience="responder",
                    priority="urgent",
                    action="Stage EMS ambulance upwind to assist oxygen-dependent elderly resident.",
                    rationale="Resident requires continuous respiratory support during evacuation.",
                ),
            ],
            citizen_safety_checklist=[
                ChecklistItem(
                    id="cit-1",
                    audience="citizen",
                    priority="immediate",
                    action="Evacuate the building immediately and move at least 100 meters upwind.",
                    rationale="Prevents asphyxiation and blast injury.",
                ),
                ChecklistItem(
                    id="cit-2",
                    audience="citizen",
                    priority="immediate",
                    action="Do NOT turn light switches on/off, use open flames, or trigger sparks inside.",
                    rationale="Electrical arcs can ignite accumulated gas.",
                ),
            ],
            alert_draft=AlertDraft(
                headline="P1 HAZMAT: Suspected Gas Leak at 412 Elm St",
                severity_level="P1-CRITICAL",
                broadcast_sms="EMERGENCY: Suspected gas leak at 412 Elm St. Evacuate outside immediately. Do not use switches or flames. Fire/HazMat en route.",
                full_alert_message=(
                    "CRITICAL SAFETY ALERT: Suspected natural gas leak reported at 412 Elm Street, Apt 2B. "
                    "All residents must evacuate calmly to an outdoor upwind assembly point. Do not operate "
                    "electrical switches, phones inside, or open flames."
                ),
                target_area="412 Elm Street & adjacent units",
                escalation_channel="Fire/HazMat Dispatch + Gas Utility Priority Line",
            ),
            extraction_notes="Translated from Spanish citizen message.",
        )
        audit = GeminiAuditOutput(
            cross_modal_consistency="single_modality" if not (has_image or has_audio) else "consistent",
            hallucination_risk="low",
            missing_critical_info=[],
            contradictions_found=[],
            unsafe_action_flags=[],
            clarifying_questions=["Are all residents safely outside the building already?"],
            auditor_summary="Location, hazard, and vulnerable resident details are clearly grounded in the Spanish message.",
        )
        return extraction, audit

    powerline_demo = "oak elementary" in lower and any(
        term in lower for term in ("wire", "power", "spark", "pole")
    )
    if powerline_demo:
        extraction = ExtractionOutput(
            detected_language="English (en)",
            plain_summary=(
                "A large tree branch reportedly snapped a utility pole behind Oak Elementary School, "
                "leaving live sparking wires on wet pavement near dismissal time."
            ),
            triage_form=TriageForm(
                incident_type=VerifiedField(
                    value="Downed Energized Power Line",
                    confidence=0.90,
                    evidence="Mentions 'snapped a power pole' and 'wires sparking on wet pavement'.",
                    status="verified",
                ),
                severity="P1-CRITICAL",
                severity_rationale="Active arcing wires on wet pavement near a school dismissal zone pose fatal electrocution risk.",
                location=VerifiedField(
                    value="Behind Oak Elementary School (exact street unconfirmed)",
                    confidence=0.58,
                    evidence="'somewhere behind oak elementary school'",
                    status="needs_review",
                ),
                people_affected=VerifiedField(
                    value="UNKNOWN (schoolchildren expected nearby soon)",
                    confidence=0.45,
                    evidence="'kids walking home soon'",
                    status="missing",
                ),
                vulnerable_groups=["Schoolchildren"],
                immediate_hazards=["Energized downed power lines", "Wet conductive pavement", "Potential electrical fire"],
                recommended_agencies=["Electric Utility Emergency", "Fire Department", "School Resource Officer / Police"],
            ),
            responder_checklist=[
                ChecklistItem(
                    id="resp-1",
                    audience="responder",
                    priority="immediate",
                    action="Establish a 35-foot (10m) perimeter behind Oak Elementary and alert school administration to hold dismissal.",
                    rationale="Prevents children from walking onto energized wet ground.",
                ),
                ChecklistItem(
                    id="resp-2",
                    audience="responder",
                    priority="immediate",
                    action="Request emergency grid de-energization from electric utility.",
                    rationale="Active sparking indicates energized conductor.",
                ),
            ],
            citizen_safety_checklist=[
                ChecklistItem(
                    id="cit-1",
                    audience="citizen",
                    priority="immediate",
                    action="Stay at least 35 feet away from downed wires, puddles, and metal fences; do not touch anything.",
                    rationale="Wet pavement conducts lethal step-potential current.",
                ),
                ChecklistItem(
                    id="cit-2",
                    audience="citizen",
                    priority="urgent",
                    action="Warn approaching pedestrians and school staff to reroute away from the rear school exit.",
                    rationale="Keeps students clear until utility confirms power is shut off.",
                ),
            ],
            alert_draft=AlertDraft(
                headline="P1 UTILITY HAZARD: Downed Power Line Behind Oak Elementary",
                severity_level="P1-CRITICAL",
                broadcast_sms="DANGER: Downed sparking power line behind Oak Elementary. Stay 35ft+ clear of wires & puddles. Avoid rear exit until cleared.",
                full_alert_message=(
                    "URGENT PUBLIC SAFETY ALERT: Reports of downed, sparking power lines behind Oak Elementary School. "
                    "Keep at least 35 feet away from all wires and wet pavement. Parents and students should avoid rear walkways."
                ),
                target_area="Oak Elementary School perimeter",
                escalation_channel="Electric Utility Priority + School District Safety Desk",
            ),
            extraction_notes="Caller used vague phrasing ('somewhere behind'); exact street name needs confirmation.",
        )
        audit = GeminiAuditOutput(
            cross_modal_consistency="single_modality" if not (has_image or has_audio) else "consistent",
            hallucination_risk="low",
            missing_critical_info=["Exact rear street name / gate number behind Oak Elementary"],
            contradictions_found=[],
            unsafe_action_flags=[],
            clarifying_questions=[
                "Which street or gate behind Oak Elementary has the downed pole?",
                "Has school staff already been notified to hold student dismissal?",
            ],
            auditor_summary="Hazard is clearly electrical, but exact rear street address needs confirmation before utility routing.",
        )
        return extraction, audit

    if "smoke" in lower and "basement" in lower and "cough" in lower:
        extraction = ExtractionOutput(
            detected_language="English (en)",
            plain_summary="Unlocated report of basement smoke with at least one person coughing badly.",
            triage_form=TriageForm(
                incident_type=VerifiedField(
                    value="Possible Structure Fire / Smoke Inhalation",
                    confidence=0.78,
                    evidence="'Smoke coming out of the basement!! Someone is coughing badly'",
                    status="needs_review",
                ),
                severity="P1-CRITICAL",
                severity_rationale="Active smoke and respiratory distress indicate potential life-threatening fire.",
                location=VerifiedField(
                    value="UNKNOWN",
                    confidence=0.0,
                    evidence="No address, intersection, or landmark supplied in input.",
                    status="missing",
                ),
                people_affected=VerifiedField(
                    value="At least 1 person coughing",
                    confidence=0.68,
                    evidence="'Someone is coughing badly'",
                    status="needs_review",
                ),
                vulnerable_groups=["Person experiencing smoke inhalation"],
                immediate_hazards=["Dense smoke", "Potential structural fire"],
                recommended_agencies=["Fire/Rescue", "EMS"],
            ),
            responder_checklist=[
                ChecklistItem(
                    id="resp-1",
                    audience="responder",
                    priority="immediate",
                    action="Attempt immediate callback/GPS ping to obtain street address before unit dispatch.",
                    rationale="Dispatch cannot route fire apparatus without location.",
                )
            ],
            citizen_safety_checklist=[
                ChecklistItem(
                    id="cit-1",
                    audience="citizen",
                    priority="immediate",
                    action="Exit the building immediately, stay low under smoke, and call 911 with your street address.",
                    rationale="Smoke inhalation can incapacitate rapidly.",
                )
            ],
            alert_draft=AlertDraft(
                headline="PENDING LOCATION: Reported Basement Smoke & Injury",
                severity_level="P1-CRITICAL",
                broadcast_sms="HOLD DISPATCH: Basement smoke & coughing reported; street address missing. Confirm location immediately.",
                full_alert_message="Pending location verification before external alert broadcast.",
                target_area="UNKNOWN",
                escalation_channel="911 Call-Back / Location Ping Desk",
            ),
            extraction_notes="Critical location data missing; verification gate should block automated dispatch.",
        )
        audit = GeminiAuditOutput(
            cross_modal_consistency="single_modality",
            hallucination_risk="medium",
            missing_critical_info=["Street address or GPS coordinates"],
            contradictions_found=[],
            unsafe_action_flags=[],
            clarifying_questions=[
                "What is the exact street address or nearest intersection?",
                "Is everyone out of the building safely?",
            ],
            auditor_summary="Location is completely absent; action gate must block dispatch until caller confirms address.",
        )
        return extraction, audit

    # Keep the offline simulator conservative for inputs it does not recognize.
    # The old generic branch below always returned a fabricated flood rescue.
    known_flood_demo = any(term in lower for term in ("4th st", "4th street", "central rail bridge"))
    if not known_flood_demo:
        extraction = ExtractionOutput(
            detected_language="Uncertain",
            plain_summary="A report was received, but the offline demo cannot reliably classify its details. Confirm the situation with the caller.",
            triage_form=TriageForm(
                incident_type=VerifiedField(
                    value="Unclassified emergency report", confidence=0.2,
                    evidence="Offline demo mode does not interpret arbitrary reports.", status="needs_review",
                ),
                severity="P3-MEDIUM",
                severity_rationale="The incident type and immediate risk have not been verified.",
                location=VerifiedField(
                    value="UNKNOWN", confidence=0.0,
                    evidence="No location was verified by the offline demo.", status="missing",
                ),
                people_affected=VerifiedField(
                    value="UNKNOWN", confidence=0.0,
                    evidence="No affected-person count was verified.", status="missing",
                ),
                immediate_hazards=[],
                recommended_agencies=["Local emergency services (confirm with dispatcher)"],
            ),
            responder_checklist=[ChecklistItem(
                id="resp-review", audience="responder", priority="urgent",
                action="Contact the reporter to verify the incident type, exact location, and immediate danger.",
                rationale="Offline demo output is not an interpretation of this report.",
            )],
            citizen_safety_checklist=[ChecklistItem(
                id="cit-emergency", audience="citizen", priority="immediate",
                action="If anyone is in immediate danger, contact your local emergency number and follow dispatcher instructions.",
                rationale="No hazard-specific advice can be safely verified in offline demo mode.",
            )],
            alert_draft=AlertDraft(
                headline="HOLD: Report requires human triage", severity_level="P3-MEDIUM",
                broadcast_sms="HOLD: Emergency report needs human verification. Confirm incident and location before sharing an alert.",
                full_alert_message="Do not broadcast. Verify the report and location with a human responder first.",
                target_area="UNKNOWN", escalation_channel="Human dispatcher review",
            ),
            extraction_notes="Offline demo mode only recognizes its sample scenarios; no unverified details were inferred.",
        )
        audit = GeminiAuditOutput(
            cross_modal_consistency="single_modality", hallucination_risk="high",
            missing_critical_info=["Incident type", "Exact location", "Affected-person count"],
            contradictions_found=[], unsafe_action_flags=[],
            clarifying_questions=["What happened?", "Where exactly is it happening?", "Is anyone injured, trapped, or in immediate danger?"],
            auditor_summary="Offline demo cannot verify this report. Human triage is required before any action.",
        )
        return extraction, audit

    # Known flash-flood demo scenario
    location_val = "4th Street Underpass near Central Rail Bridge" if "4th" in lower else "Location extracted from multimodal input"
    loc_conf = 0.92 if "4th" in lower else (0.72 if has_image or has_audio else 0.55)
    loc_status = "verified" if loc_conf >= 0.8 else "needs_review"

    extraction = ExtractionOutput(
        detected_language="English (en)",
        plain_summary=(
            "Rapidly rising floodwater at the 4th Street underpass has partially submerged a silver sedan "
            "with two occupants trapped inside, including an elderly passenger with limited mobility."
            if "4th" in lower or "flood" in lower or "water" in lower
            else f"Processed unstructured emergency report ({len(raw_text)} chars) for rapid civic triage."
        ),
        triage_form=TriageForm(
            incident_type=VerifiedField(
                value="Swift-Water / Flash Flood Vehicle Entrapment",
                confidence=0.95,
                evidence="Mentions 'water rising super fast', 'underpass', and 'silver sedan stuck half submerged'.",
                status="verified",
            ),
            severity="P1-CRITICAL",
            severity_rationale="Rising floodwater inside a trapped vehicle with an elderly occupant presents immediate drowning risk.",
            location=VerifiedField(
                value=location_val,
                confidence=loc_conf,
                evidence="Text states '4th st underpass near central rail bridge'." if "4th" in lower else "Derived from supplied context.",
                status=loc_status,
            ),
            people_affected=VerifiedField(
                value="2 occupants trapped inside vehicle (1 elderly)",
                confidence=0.92,
                evidence="'2 ppl inside incl elderly lady who cant walk fast'",
                status="verified",
            ),
            vulnerable_groups=["Elderly passenger with limited mobility"],
            immediate_hazards=["Rising floodwater", "Vehicle submersion", "Blocked underpass"],
            recommended_agencies=["Swift-Water Rescue / Fire", "EMS", "Traffic Police"],
        ),
        responder_checklist=[
            ChecklistItem(
                id="resp-1",
                audience="responder",
                priority="immediate",
                action="Deploy Swift-Water Rescue team and ambulance to 4th St underpass at Central Rail Bridge.",
                rationale="Two trapped occupants including mobility-limited senior.",
            ),
            ChecklistItem(
                id="resp-2",
                audience="responder",
                priority="urgent",
                action="Close 4th St approaches in both directions to prevent additional vehicles from entering floodwater.",
                rationale="Underpass flooding is actively rising.",
            ),
        ],
        citizen_safety_checklist=[
            ChecklistItem(
                id="cit-1",
                audience="citizen",
                priority="immediate",
                action="Do NOT drive or walk into the flooded underpass; move immediately to higher ground if safely possible.",
                rationale="Turn Around, Don't Drown — deep water conceals currents.",
            ),
            ChecklistItem(
                id="cit-2",
                audience="citizen",
                priority="immediate",
                action="If trapped inside the rising vehicle, unbuckle seatbelts and prepare to exit through windows onto the roof if water enters cabin.",
                rationale="Door pressure prevents opening once water exceeds door sills.",
            ),
        ],
        alert_draft=AlertDraft(
            headline="P1 WATER RESCUE: Flooded 4th St Underpass — Road Closed",
            severity_level="P1-CRITICAL",
            broadcast_sms="FLASH FLOOD ALERT: 4th St underpass near Central Rail Bridge is submerged. Avoid area immediately; Turn Around Don't Drown.",
            full_alert_message=(
                "EMERGENCY TRAFFIC & FLOOD ALERT: Flash flooding has submerged the 4th Street underpass near "
                "Central Rail Bridge. Rescue crews are responding to a trapped vehicle. All drivers must reroute "
                "and avoid flooded roadways."
            ),
            target_area="4th Street Underpass & Central Rail Bridge corridor",
            escalation_channel="Swift-Water Rescue Dispatch + Municipal Traffic Alerts",
        ),
        extraction_notes="Caller phone number detected in raw input and redacted from public alert previews.",
    )
    audit = GeminiAuditOutput(
        cross_modal_consistency="single_modality" if not (has_image or has_audio) else "consistent",
        hallucination_risk="low",
        missing_critical_info=[],
        contradictions_found=[],
        unsafe_action_flags=[],
        clarifying_questions=["Is water currently entering the vehicle cabin?"],
        auditor_summary="Incident type, location landmark, headcount, and vulnerability are directly grounded in the input.",
    )
    return extraction, audit
