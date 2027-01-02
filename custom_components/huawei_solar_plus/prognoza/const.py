"""Constants of the built-in production forecast (Open-Meteo)."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

FORECAST_URL: Final = "https://api.open-meteo.com/v1/forecast"
ENSEMBLE_URL: Final = "https://ensemble-api.open-meteo.com/v1/ensemble"
# past weather of any date range (forecast archive, from 2022): the history used for the orientation
HISTORICAL_URL: Final = "https://historical-forecast-api.open-meteo.com/v1/forecast"
API_VARIABLES: Final = (
    "shortwave_radiation",
    "diffuse_radiation",
    "direct_normal_irradiance",
    "temperature_2m",
    "wind_speed_10m",
)
REQUEST_TIMEOUT: Final = 30
RETRY_ATTEMPTS: Final = 3
RETRY_BASE_DELAY: Final = 5  # seconds, doubled on each retry
RATE_LIMIT_BACKOFF: Final = timedelta(minutes=60)

# Fallback spread when no ensemble data covers a period.
FALLBACK_P10: Final = 0.7
FALLBACK_P90: Final = 1.15

FORECAST_DAYS: Final = 7
ENSEMBLE_MODELS: Final = ("icon_seamless", "ecmwf_ifs025")
API_INTERVAL: Final = timedelta(minutes=30)
ENSEMBLE_INTERVAL: Final = timedelta(hours=2)
MIN_API_INTERVAL: Final = timedelta(minutes=10)
CACHE_MAX_AGE: Final = timedelta(hours=36)
TICK: Final = timedelta(minutes=5)

# Learning from the real production.
CALIBRATION_DAYS: Final = 14
CALIBRATION_MIN_DAYS: Final = 3
CALIBRATION_MIN: Final = 0.4
CALIBRATION_MAX: Final = 1.8
ORIENT_DAYS: Final = 14
# Without any optimizer, the panels are guessed at this much of the inverter power.
DC_AC_GUESS: Final = 1.2
DEFAULT_KWP: Final = 5.0
