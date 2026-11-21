"""Fetches data from the Open-Meteo Marine and Forecast APIs."""
from datetime import datetime

import requests

from . import config
from .models import SeaConditions


class DataFetchError(Exception):
    """Raised when data cannot be fetched or is incomplete."""


def _get(url: str, params: dict) -> dict:
    try:
        response = requests.get(url, params=params, timeout=config.REQUEST_TIMEOUT)
        response.raise_for_status()
        return response.json()
    except requests.RequestException as exc:
        raise DataFetchError(f"Request to {url} failed: {exc}") from exc


def fetch_marine() -> dict:
    data = _get(config.MARINE_URL, {
        "latitude": config.MARINE_LAT,
        "longitude": config.MARINE_LON,
        "current": ",".join([
            "wave_height", "wave_direction", "wave_period",
            "swell_wave_height", "swell_wave_period",
        ]),
        "timezone": config.TIMEZONE,
    })
    current = data.get("current", {})
    if current.get("wave_height") is None:
        raise DataFetchError(
            "Marine API returned no wave data. Try moving MARINE_LON "
            "in config.py further west (open sea)."
        )
    return current


def fetch_weather() -> dict:
    data = _get(config.WEATHER_URL, {
        "latitude": config.LAT,
        "longitude": config.LON,
        "current": "wind_speed_10m,wind_direction_10m,wind_gusts_10m,is_day",
        "daily": "sunset",
        "wind_speed_unit": "kn",
        "timezone": config.TIMEZONE,
        "forecast_days": 1,
    })
    current = data.get("current", {})
    for key in ("time", "wind_speed_10m", "wind_direction_10m",
                "wind_gusts_10m", "is_day"):
        if current.get(key) is None:
            raise DataFetchError(f"Weather API returned no '{key}'.")
    sunsets = data.get("daily", {}).get("sunset") or []
    if not sunsets or sunsets[0] is None:
        raise DataFetchError("Weather API returned no sunset time.")
    current["sunset"] = sunsets[0]
    return current


def _or_default(value, default):
    """Use default only when the value is missing (None), not when it is 0."""
    return default if value is None else value


def get_conditions() -> SeaConditions:
    """Fetch both APIs and merge into one SeaConditions object."""
    marine = fetch_marine()
    weather = fetch_weather()

    now = datetime.fromisoformat(weather["time"])
    sunset = datetime.fromisoformat(weather["sunset"])
    hours_to_sunset = (sunset - now).total_seconds() / 3600

    wave_h = marine["wave_height"]
    wave_p = _or_default(marine.get("wave_period"), 0.0)

    return SeaConditions(
        timestamp=now,
        wave_height=wave_h,
        wave_direction=_or_default(marine.get("wave_direction"), 0.0),
        wave_period=wave_p,
        # Fall back to the total wave values if swell data is missing
        # (a real 0 m swell is kept as 0)
        swell_height=_or_default(marine.get("swell_wave_height"), wave_h),
        swell_period=_or_default(marine.get("swell_wave_period"), wave_p),
        wind_speed_kn=weather["wind_speed_10m"],
        wind_direction=weather["wind_direction_10m"],
        wind_gust_kn=weather["wind_gusts_10m"],
        is_day=bool(weather["is_day"]),
        hours_to_sunset=hours_to_sunset,
    )