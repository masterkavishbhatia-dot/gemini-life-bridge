# Gemini Life Bridge

An accessible civic emergency triage demo that turns messy text, photos, voice recordings, and optional weather context into structured reports. With a Gemini API key, the server runs a two-pass extraction and safety audit. Deterministic checks then flag missing information, unsafe guidance, and leaked personal information before any actions unlock.

## Run locally

Requires Python 3.11 or newer.

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:GEMINI_API_KEY = "your-key-from-aistudio"
uvicorn app.main:app --reload --port 8080
```

Open <http://localhost:8080>.

If `GEMINI_API_KEY` is unset, the app runs in a clearly labeled offline demo mode by default. The demo recognizes its sample scenarios; other reports are marked unverified and held for human review. Set `ALLOW_DEMO_FALLBACK=false` to require Gemini and return an error when the key is missing.

## Environment settings

| Variable | Default | Purpose |
| --- | --- | --- |
| `GEMINI_API_KEY` | unset | Enables live Gemini processing |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Gemini model name |
| `ALLOW_DEMO_FALLBACK` | `true` | Enables safe offline demo behavior without a key |
| `PORT` | `8080` | Server port |
| `MAX_UPLOAD_MB` | `2` | Maximum size per uploaded image/audio file (keeps combined form data within Vercel's default request limit) |
| `MAX_TEXT_CHARS` | `12000` | Maximum report text length |
| `AUDIT_SIGNING_SECRET` | derived fallback | Optional dedicated secret for audit signatures |

## API

- `GET /healthz` reports engine configuration and mode.
- `GET /api/presets` returns sample input scenarios.
- `POST /api/triage` accepts multipart form fields `raw_text`, `latitude`, `longitude`, `image`, and `audio`.
- `POST /api/confirm-action` records a human review sign-off for a valid audit ID and signature.

The app is a Python/FastAPI project with a vanilla HTML, CSS, and JavaScript frontend. Run it with Uvicorn; there is no separate Node build step.

## Deploy to Vercel

Connect this repository to Vercel and import it as a Python project. The entrypoint is set to `app.main:app` in `pyproject.toml`. Add `GEMINI_API_KEY` in the Vercel project’s Environment Variables for Production (and Preview if needed), then deploy. Never commit the API key. Without it, the public app runs in the safe, limited offline demo mode.
