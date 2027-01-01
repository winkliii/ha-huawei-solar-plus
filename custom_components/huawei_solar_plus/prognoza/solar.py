"""PV physics: sun position, transposition to the panel plane, losses.

Pure Python, no Home Assistant imports, so it can be tested on its own.

Conventions
-----------
* Azimuths are compass degrees: 0 = north, 90 = east, 180 = south, 270 = west.
* Tilt is degrees from horizontal (0 = flat, 90 = vertical).
* Irradiance in W/m², temperature in °C, wind in m/s, power in kW.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime

SOLAR_CONSTANT = 1361.0  # W/m²
# Martin & Ruiz angle-of-incidence loss coefficient (glass, typical module).
IAM_AR = 0.16
# Faiman module temperature model (open-rack, glass/backsheet).
FAIMAN_U0 = 25.0  # W/m²K
FAIMAN_U1 = 6.84  # W s/m³K
# Wind at 10 m is reduced to roughly module height.
WIND_HEIGHT_FACTOR = 0.7
# Below this sun elevation the beam part is ignored (very noisy near horizon).
MIN_COS_ZENITH = 0.0175  # ~89°


@dataclass(frozen=True, slots=True)
class Plane:
    """One orientation of panels."""

    azimuth: float
    tilt: float
    kwp: float


@dataclass(frozen=True, slots=True)
class SystemParams:
    """Parameters common to the whole PV system."""

    losses_pct: float = 10.0
    temp_coeff_pct: float = -0.37
    albedo: float = 0.2


@dataclass(frozen=True, slots=True)
class Weather:
    """Interval-averaged weather for one period."""

    ghi: float
    dhi: float
    dni: float
    temp: float
    wind: float


def solar_position(when: datetime, lat: float, lon: float) -> tuple[float, float]:
    """Return (zenith, azimuth) in degrees for an aware datetime.

    NOAA solar calculator algorithm; accuracy is well under 0.1° which is more
    than enough for energy forecasting.
    """
    ts = when.timestamp()
    jd = ts / 86400.0 + 2440587.5
    jc = (jd - 2451545.0) / 36525.0

    geom_mean_long = (280.46646 + jc * (36000.76983 + jc * 0.0003032)) % 360
    geom_mean_anom = 357.52911 + jc * (35999.05029 - 0.0001537 * jc)
    eccent = 0.016708634 - jc * (0.000042037 + 0.0000001267 * jc)
    m_rad = math.radians(geom_mean_anom)
    eq_ctr = (
        math.sin(m_rad) * (1.914602 - jc * (0.004817 + 0.000014 * jc))
        + math.sin(2 * m_rad) * (0.019993 - 0.000101 * jc)
        + math.sin(3 * m_rad) * 0.000289
    )
    true_long = geom_mean_long + eq_ctr
    omega = 125.04 - 1934.136 * jc
    app_long = true_long - 0.00569 - 0.00478 * math.sin(math.radians(omega))
    mean_obliq = (
        23 + (26 + (21.448 - jc * (46.815 + jc * (0.00059 - jc * 0.001813))) / 60) / 60
    )
    obliq_corr = mean_obliq + 0.00256 * math.cos(math.radians(omega))
    declin = math.degrees(
        math.asin(math.sin(math.radians(obliq_corr)) * math.sin(math.radians(app_long)))
    )
    var_y = math.tan(math.radians(obliq_corr / 2)) ** 2
    l_rad = math.radians(geom_mean_long)
    eq_time = 4 * math.degrees(
        var_y * math.sin(2 * l_rad)
        - 2 * eccent * math.sin(m_rad)
        + 4 * eccent * var_y * math.sin(m_rad) * math.cos(2 * l_rad)
        - 0.5 * var_y * var_y * math.sin(4 * l_rad)
        - 1.25 * eccent * eccent * math.sin(2 * m_rad)
    )
    minutes_utc = (ts % 86400.0) / 60.0
    true_solar_time = (minutes_utc + eq_time + 4 * lon) % 1440
    hour_angle = true_solar_time / 4 - 180

    lat_r = math.radians(lat)
    dec_r = math.radians(declin)
    ha_r = math.radians(hour_angle)
    cos_zen = math.sin(lat_r) * math.sin(dec_r) + math.cos(lat_r) * math.cos(
        dec_r
    ) * math.cos(ha_r)
    cos_zen = max(-1.0, min(1.0, cos_zen))
    zenith = math.degrees(math.acos(cos_zen))

    sin_zen = math.sin(math.radians(zenith))
    if abs(sin_zen) < 1e-9 or abs(math.cos(lat_r)) < 1e-9:
        azimuth = 180.0
    else:
        cos_az = (math.sin(lat_r) * cos_zen - math.sin(dec_r)) / (
            math.cos(lat_r) * sin_zen
        )
        cos_az = max(-1.0, min(1.0, cos_az))
        az = math.degrees(math.acos(cos_az))
        azimuth = (az + 180) % 360 if hour_angle > 0 else (540 - az) % 360
    return zenith, azimuth


def extraterrestrial_normal(when: datetime) -> float:
    """Extraterrestrial normal irradiance for the day of year."""
    doy = when.timetuple().tm_yday
    return SOLAR_CONSTANT * (1 + 0.033 * math.cos(2 * math.pi * doy / 365.0))


def iam_beam(cos_aoi: float) -> float:
    """Martin & Ruiz incidence angle modifier for the direct beam."""
    if cos_aoi <= 0:
        return 0.0
    return (1 - math.exp(-cos_aoi / IAM_AR)) / (1 - math.exp(-1 / IAM_AR))


def iam_diffuse(tilt: float) -> tuple[float, float]:
    """Martin & Ruiz modifiers for isotropic sky and ground diffuse light."""
    c1 = 4 / (3 * math.pi)
    c2 = 0.5 * IAM_AR - 0.154
    beta = math.radians(max(0.1, min(179.9, tilt)))
    sin_b = math.sin(beta)
    cos_b = math.cos(beta)
    t_sky = sin_b + (math.pi - beta - sin_b) / (1 + cos_b)
    t_gnd = sin_b + (beta - sin_b) / (1 - cos_b)
    norm = 1 - math.exp(-1 / IAM_AR)
    sky = (1 - math.exp(-(c1 + c2 * t_sky) * t_sky / IAM_AR)) / norm
    gnd = (1 - math.exp(-(c1 + c2 * t_gnd) * t_gnd / IAM_AR)) / norm
    return sky, gnd


def plane_irradiance(
    plane: Plane,
    weather: Weather,
    zenith: float,
    sun_azimuth: float,
    dni_extra: float,
    albedo: float,
) -> tuple[float, float]:
    """Return (plane-of-array irradiance, effective irradiance after IAM).

    Hay-Davies transposition. The beam part is derived from GHI - DHI so it
    stays consistent with the interval average of the global irradiance.
    """
    ghi = max(0.0, weather.ghi)
    dhi = min(max(0.0, weather.dhi), ghi)
    cos_zen = math.cos(math.radians(zenith))
    tilt_r = math.radians(plane.tilt)

    if cos_zen <= MIN_COS_ZENITH:
        # Sun at / below the horizon: only diffuse light, treated isotropic.
        dhi = ghi
        dni = 0.0
        cos_aoi = 0.0
    else:
        beam_h = ghi - dhi
        dni = beam_h / cos_zen
        # Do not trust closure values above what the model said or physics allows.
        if weather.dni > 0:
            dni = min(dni, max(weather.dni, beam_h) * 1.5)
        dni = min(dni, dni_extra)
        cos_aoi = cos_zen * math.cos(tilt_r) + math.sin(
            math.radians(zenith)
        ) * math.sin(tilt_r) * math.cos(math.radians(sun_azimuth - plane.azimuth))

    beam = dni * max(0.0, cos_aoi)
    anisotropy = min(1.0, dni / dni_extra) if dni_extra > 0 else 0.0
    rb = max(0.0, cos_aoi) / max(cos_zen, 0.087) if cos_zen > MIN_COS_ZENITH else 0
    sky_iso = dhi * (1 - anisotropy) * (1 + math.cos(tilt_r)) / 2
    sky_circ = dhi * anisotropy * rb
    ground = ghi * albedo * (1 - math.cos(tilt_r)) / 2

    poa = beam + sky_iso + sky_circ + ground
    iam_sky, iam_gnd = iam_diffuse(plane.tilt)
    effective = (
        (beam + sky_circ) * iam_beam(cos_aoi) + sky_iso * iam_sky + ground * iam_gnd
    )
    return poa, effective


def cell_temperature(poa: float, temp: float, wind: float) -> float:
    """Faiman module temperature."""
    wind_m = max(0.0, wind) * WIND_HEIGHT_FACTOR
    return temp + poa / (FAIMAN_U0 + FAIMAN_U1 * wind_m)


def plane_power(
    plane: Plane,
    params: SystemParams,
    weather: Weather,
    zenith: float,
    sun_azimuth: float,
    dni_extra: float,
) -> float:
    """AC-side power of one plane in kW, before inverter clipping."""
    if plane.kwp <= 0 or weather.ghi <= 0:
        return 0.0
    poa, effective = plane_irradiance(
        plane, weather, zenith, sun_azimuth, dni_extra, params.albedo
    )
    if effective <= 0:
        return 0.0
    t_cell = cell_temperature(poa, weather.temp, weather.wind)
    temp_factor = 1 + params.temp_coeff_pct / 100 * (t_cell - 25)
    power = plane.kwp * effective / 1000 * temp_factor
    return max(0.0, power * (1 - params.losses_pct / 100))


def system_power(
    planes: list[Plane],
    params: SystemParams,
    weather: Weather,
    when_mid: datetime,
    lat: float,
    lon: float,
) -> float:
    """Total power of all planes (kW, unclipped) for a period centred on when_mid."""
    if weather.ghi <= 0:
        return 0.0
    zenith, az = solar_position(when_mid, lat, lon)
    dni_extra = extraterrestrial_normal(when_mid)
    return sum(
        plane_power(plane, params, weather, zenith, az, dni_extra) for plane in planes
    )


def clip(power: float, limit: float | None) -> float:
    """Clip to the inverter / grid limit."""
    if limit is None or limit <= 0:
        return power
    return min(power, limit)


def percentile(values: list[float], pct: float) -> float:
    """Linear-interpolated percentile (pct in 0..100) of a non-empty list."""
    data = sorted(values)
    if len(data) == 1:
        return data[0]
    pos = (len(data) - 1) * pct / 100
    low = math.floor(pos)
    high = min(low + 1, len(data) - 1)
    return data[low] + (data[high] - data[low]) * (pos - low)
