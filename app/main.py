"""FastAPI entrypoint for Gemini Life Bridge — Civic Crisis & Disaster Triage."""

from collections import OrderedDict
from datetime import datetime, timezone
import hashlib
import hmac
import logging
import os
from pathlib import Path
import secrets
from typing import Optional
import uuid

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.demo_data import DEMO_PRESETS
from app.gemini_service import run_gemini_pipeline
from app.privacy import inspect_and_mask_pii, sanitize_image_bytes, validate_audio_mime
from app.schemas import ActionConfirmRequest, ActionConfirmResponse, BridgeResponse
from app.verifier import run_verification_gate
from app.weather import fetch_live_weather


BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
MAX_AUDIT_CACHE = 200
logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    """Application factory for Gemini Life Bridge."""
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        description="Converts unstructured crisis text, photos, voice, and weather feeds into verified triage actions.",
    )
    app.state.audit_store = OrderedDict()

    @app.middleware("http")
    async def security_headers_middleware(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), geolocation=(self), microphone=(self)"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self'; "
            "style-src 'self'; "
            "img-src 'self' blob: data:; "
            "media-src 'self' blob:; "
            "connect-src 'self'; "
            "font-src 'self'; "
            "frame-ancestors 'none'"
        )
        return response

    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/healthz")
    async def healthz() -> dict:
        current_settings = get_settings()
        return {
            "status": "ok",
            "gemini_configured": current_settings.has_gemini_key,
            "model": current_settings.gemini_model,
            "mode": (
                "gemini_live" if current_settings.has_gemini_key
                else "demo_fallback" if current_settings.allow_demo_fallback
                else "unconfigured"
            ),
        }

    @app.get("/api/presets")
    async def get_presets() -> dict:
        return {"presets": DEMO_PRESETS}

    @app.post("/api/triage", response_model=BridgeResponse)
    async def triage_incident(
        raw_text: str = Form(default=""),
        latitude: Optional[float] = Form(default=None),
        longitude: Optional[float] = Form(default=None),
        image: Optional[UploadFile] = File(default=None),
        audio: Optional[UploadFile] = File(default=None),
    ) -> BridgeResponse:
        current_settings = get_settings()
        cleaned_text = (raw_text or "").strip()

        if len(cleaned_text) > current_settings.max_text_chars:
            raise HTTPException(
                status_code=413,
                detail=f"Text exceeds maximum length of {current_settings.max_text_chars} characters.",
            )

        image_bytes: Optional[bytes] = None
        image_mime: Optional[str] = None
        exif_stripped = False

        if image is not None and image.filename:
            raw_img = await image.read()
            if len(raw_img) > current_settings.max_upload_bytes:
                raise HTTPException(
                    status_code=413,
                    detail=f"Image exceeds {current_settings.max_upload_mb} MB limit.",
                )
            if raw_img:
                try:
                    image_bytes, image_mime, exif_stripped = sanitize_image_bytes(
                        raw_img, image.content_type or "image/jpeg"
                    )
                except ValueError as exc:
                    raise HTTPException(status_code=400, detail=str(exc)) from exc

        audio_bytes: Optional[bytes] = None
        audio_mime: Optional[str] = None
        if audio is not None and audio.filename:
            raw_audio = await audio.read()
            if len(raw_audio) > current_settings.max_upload_bytes:
                raise HTTPException(
                    status_code=413,
                    detail=f"Audio exceeds {current_settings.max_upload_mb} MB limit.",
                )
            if raw_audio:
                try:
                    audio_mime = validate_audio_mime(audio.content_type or "audio/webm")
                    audio_bytes = raw_audio
                except ValueError as exc:
                    raise HTTPException(status_code=400, detail=str(exc)) from exc

        if not cleaned_text and not image_bytes and not audio_bytes:
            raise HTTPException(
                status_code=400,
                detail="Provide at least one input: messy text, a photo, or a voice recording.",
            )

        modalities: list[str] = []
        if cleaned_text:
            modalities.append("text")
        if image_bytes:
            modalities.append("image")
        if audio_bytes:
            modalities.append("audio")

        privacy_report = inspect_and_mask_pii(cleaned_text)
        privacy_report.exif_stripped = exif_stripped

        weather = await fetch_live_weather(latitude, longitude)
        if weather and weather.available:
            modalities.append("live_weather")

        try:
            extraction, ai_audit, mode = await run_in_threadpool(
                run_gemini_pipeline,
                settings=current_settings,
                # Do not send phone numbers, email addresses, or government IDs to Gemini.
                raw_text=privacy_report.masked_preview_text,
                image_bytes=image_bytes,
                image_mime=image_mime,
                audio_bytes=audio_bytes,
                audio_mime=audio_mime,
                weather=weather,
            )
        except Exception as exc:
            logger.exception("Gemini triage pipeline failed")
            # Never return provider exception text to the browser: SDK errors can
            # contain internal request details. Give people a safe next step and
            # be explicit that no verified triage was produced.
            error_name = type(exc).__name__
            if error_name in {"ServerError", "ServiceUnavailable", "ResourceExhausted"}:
                message = (
                    "Gemini is temporarily unavailable or busy. No triage was verified; "
                    "please retry in a moment. If anyone may be in immediate danger, "
                    "contact local emergency services now."
                )
            elif error_name in {"DeadlineExceeded", "TimeoutError", "Timeout"}:
                message = (
                    "Gemini took too long to respond. No triage was verified; "
                    "please retry with a shorter input. If anyone may be in immediate "
                    "danger, contact local emergency services now."
                )
            else:
                message = (
                    "Gemini could not complete this request. No triage was verified; "
                    "please retry shortly. If anyone may be in immediate danger, "
                    "contact local emergency services now."
                )
            raise HTTPException(
                status_code=502,
                detail=message,
            ) from exc

        verification = run_verification_gate(
            raw_text=cleaned_text,
            extraction=extraction,
            ai_audit=ai_audit,
            privacy=privacy_report,
        )

        audit_id = f"GLB-{uuid.uuid4().hex[:10].upper()}"
        signing_secret = (
            os.getenv("AUDIT_SIGNING_SECRET", "").strip()
            or current_settings.gemini_api_key
            or "gemini-life-bridge-demo-salt"
        )
        signing_key = hashlib.sha256(signing_secret.encode("utf-8")).digest()
        audit_signature = hmac.new(signing_key, audit_id.encode("utf-8"), hashlib.sha256).hexdigest()[:24]
        processed_at = datetime.now(timezone.utc).isoformat()

        response = BridgeResponse(
            audit_id=audit_id,
            audit_signature=audit_signature,
            processed_at=processed_at,
            mode=mode,
            model_used=current_settings.gemini_model if mode == "gemini_live" else "demo-simulator",
            input_modalities=modalities,
            extraction=extraction,
            verification=verification,
            privacy=privacy_report,
            live_weather=weather,
        )

        store: OrderedDict = app.state.audit_store
        store[audit_id] = {
            "created_at": processed_at,
            "status": verification.overall_status,
            "approved": False,
        }
        while len(store) > MAX_AUDIT_CACHE:
            store.popitem(last=False)

        return response

    @app.post("/api/confirm-action", response_model=ActionConfirmResponse)
    async def confirm_action(payload: ActionConfirmRequest) -> ActionConfirmResponse:
        store: OrderedDict = app.state.audit_store
        current_settings = get_settings()
        signing_secret = (
            os.getenv("AUDIT_SIGNING_SECRET", "").strip()
            or current_settings.gemini_api_key
            or "gemini-life-bridge-demo-salt"
        )
        signing_key = hashlib.sha256(signing_secret.encode("utf-8")).digest()
        expected_sig = hmac.new(
            signing_key, payload.audit_id.encode("utf-8"), hashlib.sha256
        ).hexdigest()[:24]
        if not payload.audit_signature or not hmac.compare_digest(
            payload.audit_signature, expected_sig
        ):
            raise HTTPException(status_code=404, detail="Audit record not found or expired.")

        in_memory = payload.audit_id in store

        approved_at = datetime.now(timezone.utc).isoformat()
        token = f"DISP-{secrets.token_hex(4).upper()}"
        if in_memory:
            store[payload.audit_id]["approved"] = True
            store[payload.audit_id]["approved_by"] = payload.reviewer_name
            store[payload.audit_id]["approved_at"] = approved_at

        return ActionConfirmResponse(
            audit_id=payload.audit_id,
            approved_by=payload.reviewer_name.strip(),
            approved_at=approved_at,
            gate_status="human_approved",
            dispatch_token=token,
        )

    @app.exception_handler(HTTPException)
    async def http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"error": exc.detail})

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(_request: Request, exc: RequestValidationError):
        # Keep form validation errors consumable by the browser client.
        details = exc.errors()
        message = "; ".join(
            f"{'.'.join(str(part) for part in item.get('loc', []) if part != 'body')}: {item.get('msg', 'Invalid value')}"
            for item in details
        ) or "Some input fields are invalid. Check the coordinates and try again."
        return JSONResponse(status_code=422, content={"error": message})

    return app


app = create_app()
