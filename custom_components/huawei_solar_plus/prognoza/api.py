"""Small Open-Meteo client with retries and rate-limit handling."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Any

import aiohttp

from .const import (
    API_VARIABLES,
    ENSEMBLE_URL,
    FORECAST_URL,
    HISTORICAL_URL,
    RATE_LIMIT_BACKOFF,
    REQUEST_TIMEOUT,
    RETRY_ATTEMPTS,
    RETRY_BASE_DELAY,
)

_LOGGER = logging.getLogger(__name__)


class OpenMeteoError(Exception):
    """The API could not be reached or answered with an error."""


class OpenMeteoRateLimited(OpenMeteoError):
    """The API refused the request because of its usage limits."""

    def __init__(self, message: str, retry_after: timedelta) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class OpenMeteoClient:
    """Fetch radiation forecasts from Open-Meteo (no API key needed)."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        latitude: float,
        longitude: float,
        retry_delay: float = RETRY_BASE_DELAY,
    ) -> None:
        """Initialize the client."""
        self._session = session
        self._lat = round(latitude, 4)
        self._lon = round(longitude, 4)
        self._retry_delay = retry_delay

    async def forecast(self, days: int, model: str | None = None) -> dict[str, Any]:
        """15-minute deterministic forecast, including yesterday (one weather model if given)."""
        params: dict[str, Any] = {
            "latitude": self._lat,
            "longitude": self._lon,
            "minutely_15": ",".join(API_VARIABLES),
            "past_days": 1,
            "forecast_days": days,
            "timezone": "UTC",
            "wind_speed_unit": "ms",
        }
        if model:
            params["models"] = model
        return await self._get(FORECAST_URL, params, "minutely_15")

    async def past_hourly(self, days: int) -> dict[str, Any]:
        """Hourly weather of the past days (for the orientation guess)."""
        return await self._get(
            FORECAST_URL,
            {
                "latitude": self._lat,
                "longitude": self._lon,
                "hourly": ",".join(API_VARIABLES),
                "past_days": days,
                "forecast_days": 1,
                "timezone": "UTC",
                "wind_speed_unit": "ms",
            },
            "hourly",
        )

    async def past_range(self, start: str, end: str) -> dict[str, Any]:
        """Hourly weather between two dates (YYYY-MM-DD), from the forecast archive."""
        return await self._get(
            HISTORICAL_URL,
            {
                "latitude": self._lat,
                "longitude": self._lon,
                "hourly": ",".join(API_VARIABLES),
                "start_date": start,
                "end_date": end,
                "timezone": "UTC",
                "wind_speed_unit": "ms",
            },
            "hourly",
        )

    async def ensemble(self, model: str, days: int) -> dict[str, Any]:
        """Hourly ensemble forecast (all members) for one model."""
        return await self._get(
            ENSEMBLE_URL,
            {
                "latitude": self._lat,
                "longitude": self._lon,
                "hourly": ",".join(API_VARIABLES),
                "models": model,
                "forecast_days": days,
                "timezone": "UTC",
                "wind_speed_unit": "ms",
            },
            "hourly",
        )

    async def _get(
        self, url: str, params: dict[str, Any], block: str
    ) -> dict[str, Any]:
        last_error: Exception | None = None
        for attempt in range(RETRY_ATTEMPTS):
            if attempt:
                await asyncio.sleep(self._retry_delay * 2 ** (attempt - 1))
            try:
                async with self._session.get(
                    url,
                    params=params,
                    timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
                    headers={"Accept": "application/json"},
                ) as resp:
                    if resp.status == 429:
                        raise OpenMeteoRateLimited(
                            "Open-Meteo usage limit reached",
                            _retry_after(resp.headers.get("Retry-After")),
                        )
                    payload: Any = None
                    try:
                        payload = await resp.json(content_type=None)
                    except aiohttp.ContentTypeError, ValueError:
                        payload = None
                    if resp.status >= 500:
                        last_error = OpenMeteoError(f"HTTP {resp.status}")
                        continue
                    if resp.status >= 400:
                        reason = (
                            payload.get("reason") if isinstance(payload, dict) else None
                        )
                        # A 4xx is our fault (bad parameters): retrying will not help.
                        raise OpenMeteoError(reason or f"HTTP {resp.status}")
                    if not isinstance(payload, dict) or block not in payload:
                        last_error = OpenMeteoError("Unexpected answer from Open-Meteo")
                        continue
                    return payload
            except OpenMeteoError:
                raise
            except (aiohttp.ClientError, TimeoutError) as err:
                last_error = OpenMeteoError(f"Cannot reach Open-Meteo: {err}")
                _LOGGER.debug("Attempt %s failed: %s", attempt + 1, err)
        raise last_error or OpenMeteoError("Unknown error")


def _retry_after(value: str | None) -> timedelta:
    """Parse a Retry-After header (seconds or HTTP date)."""
    wait = RATE_LIMIT_BACKOFF
    if not value:
        return wait
    try:
        return max(wait, timedelta(seconds=int(value)))
    except ValueError:
        pass
    try:
        from email.utils import parsedate_to_datetime

        when = parsedate_to_datetime(value)
        delta = when - datetime.now(when.tzinfo)
        return max(wait, delta)
    except TypeError, ValueError:
        return wait
