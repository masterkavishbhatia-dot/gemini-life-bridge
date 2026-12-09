"""Privacy, PII masking, and image EXIF sanitization helpers."""

from io import BytesIO
import re
from PIL import Image, ImageOps, UnidentifiedImageError

from app.schemas import PrivacyReport


PHONE_PATTERN = re.compile(
    r"(?<!\w)(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{3}\)?[\s.-]?)\d{3}[\s.-]?\d{4}(?!\w)"
)
EMAIL_PATTERN = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
ID_PATTERN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")

ALLOWED_IMAGE_MIME = {"image/jpeg", "image/jpg", "image/png", "image/webp"}
ALLOWED_AUDIO_MIME = {
    "audio/webm",
    "audio/wav",
    "audio/x-wav",
    "audio/mpeg",
    "audio/mp3",
    "audio/ogg",
    "audio/mp4",
    "audio/aac",
}


def inspect_and_mask_pii(text: str) -> PrivacyReport:
    """Detect and mask sensitive personal identifiers (phone, email, SSN) for preview."""
    if not text:
        return PrivacyReport(exif_stripped=False, pii_types_detected=[], masked_preview_text="")

    pii_types: list[str] = []
    masked = text

    if PHONE_PATTERN.search(masked):
        pii_types.append("phone_number")
        masked = PHONE_PATTERN.sub("[REDACTED_PHONE]", masked)

    if EMAIL_PATTERN.search(masked):
        pii_types.append("email_address")
        masked = EMAIL_PATTERN.sub("[REDACTED_EMAIL]", masked)

    if ID_PATTERN.search(masked):
        pii_types.append("government_id")
        masked = ID_PATTERN.sub("[REDACTED_ID]", masked)

    return PrivacyReport(
        exif_stripped=False,
        pii_types_detected=pii_types,
        masked_preview_text=masked,
    )


def contains_raw_pii(text: str) -> list[str]:
    """Return list of PII types present in generated alert text."""
    found: list[str] = []
    if PHONE_PATTERN.search(text):
        found.append("phone_number")
    if EMAIL_PATTERN.search(text):
        found.append("email_address")
    if ID_PATTERN.search(text):
        found.append("government_id")
    return found


def sanitize_image_bytes(raw_bytes: bytes, content_type: str) -> tuple[bytes, str, bool]:
    """Validate an uploaded image and strip EXIF metadata.

    Returns:
        Tuple of (sanitized_bytes, normalized_mime_type, exif_stripped).
    """
    normalized_type = content_type.lower().split(";")[0].strip()
    if normalized_type not in ALLOWED_IMAGE_MIME:
        raise ValueError(f"Unsupported image media type: {normalized_type}")

    try:
        with Image.open(BytesIO(raw_bytes)) as img:
            had_exif = bool(img.info.get("exif"))
            oriented = ImageOps.exif_transpose(img)
            output = BytesIO()
            if normalized_type == "image/png":
                if oriented.mode not in ("RGB", "RGBA"):
                    oriented = oriented.convert("RGBA")
                oriented.save(output, format="PNG", optimize=True)
                out_mime = "image/png"
            else:
                if oriented.mode != "RGB":
                    oriented = oriented.convert("RGB")
                oriented.save(output, format="JPEG", quality=88)
                out_mime = "image/jpeg"
            return output.getvalue(), out_mime, had_exif or True
    except UnidentifiedImageError as exc:
        raise ValueError("Uploaded file is not a valid image.") from exc


def validate_audio_mime(content_type: str) -> str:
    """Normalize and validate uploaded audio MIME type."""
    normalized_type = content_type.lower().split(";")[0].strip()
    if normalized_type not in ALLOWED_AUDIO_MIME:
        raise ValueError(f"Unsupported audio media type: {normalized_type}")
    return "audio/mp3" if normalized_type == "audio/mpeg" else normalized_type
