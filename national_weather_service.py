"""Retrieves local temperature and conditions at GRR airport from the NWS for reporting with an event."""

import json
import math
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


OBSERVATION_URL = "https://api.weather.gov/stations/KGRR/observations/latest"
USER_AGENT = "GardenGuard/1.0 (Raspberry Pi soil monitoring)"
CACHE_SECONDS = 600
REQUEST_TIMEOUT_SECONDS = 10

_cached_observation = None
_cache_updated_at = 0.0


class WeatherAPIError(RuntimeError):
    pass


def get_current_conditions():
    """Return Grand Rapids airport temperature (Celsius) and conditions."""
    global _cached_observation, _cache_updated_at
    now = time.monotonic()
    if _cached_observation is not None and now - _cache_updated_at < CACHE_SECONDS:
        return dict(_cached_observation)

    request = Request(
        OBSERVATION_URL,
        headers={"User-Agent": USER_AGENT, "Accept": "application/geo+json"},
    )
    try:
        with urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            observation = json.loads(response.read())
    except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError) as error:
        raise WeatherAPIError(f"Unable to fetch NWS observation: {error}") from error

    try:
        properties = observation["properties"]
        temperature = properties["temperature"]["value"]
        conditions = properties["textDescription"]
    except (KeyError, TypeError) as error:
        raise WeatherAPIError("NWS response is missing temperature or conditions") from error

    if (
        isinstance(temperature, bool)
        or not isinstance(temperature, (int, float))
        or not math.isfinite(temperature)
    ):
        raise WeatherAPIError("NWS response has an invalid temperature")
    if not isinstance(conditions, str):
        raise WeatherAPIError("NWS response has invalid conditions")
    if not conditions.strip():
        conditions = "Unavailable"

    _cached_observation = {
        "localTemperature": round(float(temperature), 1),
        "localConditions": conditions,
    }
    _cache_updated_at = now
    return dict(_cached_observation)
