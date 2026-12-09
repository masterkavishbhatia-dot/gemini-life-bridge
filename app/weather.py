"""Optional live weather context enrichment via Open-Meteo."""

import httpx

from app.schemas import WeatherContext


async def fetch_live_weather(
    latitude: float | None,
    longitude: float | None,
) -> WeatherContext | None:
    """Fetch current weather conditions if valid coordinates are provided."""
    if latitude is None or longitude is None:
        return None
    if not (-90.0 <= latitude <= 90.0 and -180.0 <= longitude <= 180.0):
        return None

    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": round(latitude, 4),
        "longitude": round(longitude, 4),
        "current": "temperature_2m,precipitation,wind_speed_10m",
        "timezone": "auto",
    }

    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            data = resp.json()
        current = data.get("current", {})
        temp = current.get("temperature_2m")
        precip = current.get("precipitation")
        wind = current.get("wind_speed_10m")
        summary = (
            f"Live conditions near ({latitude:.3f}, {longitude:.3f}): "
            f"{temp}°C, wind {wind} km/h, precipitation {precip} mm."
        )
        return WeatherContext(
            available=True,
            latitude=latitude,
            longitude=longitude,
            temperature_c=temp,
            wind_kmh=wind,
            precipitation_mm=precip,
            weather_summary=summary,
        )
    except Exception:
        return WeatherContext(
            available=False,
            latitude=latitude,
            longitude=longitude,
            weather_summary="Live weather feed unavailable; relying on caller-provided evidence.",
        )
