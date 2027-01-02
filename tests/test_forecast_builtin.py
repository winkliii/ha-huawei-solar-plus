"""The built-in production forecast: only without another one, detects the system, learns."""

from __future__ import annotations

import math
from datetime import datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import (
    device_registry as dr,
    entity_registry as er,
    issue_registry as ir,
)
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry

from custom_components.huawei_solar_plus import forecast
from custom_components.huawei_solar_plus.const import (
    CONF_FORECAST,
    DOMAIN,
    FORECAST_OFF,
    FORECAST_ON,
)
from custom_components.huawei_solar_plus.prognoza.coordinator import (
    ForecastCoordinator,
    calibration_ratio,
    detect_system,
)
from custom_components.huawei_solar_plus.prognoza.sensor import forecast_entities
from custom_components.huawei_solar_plus.prognoza.solar import solar_position

LAT, LON = 45.75, 21.23


def _clear_sky(when: datetime) -> tuple[float, float, float]:
    zen, _ = solar_position(when, LAT, LON)
    cz = math.cos(math.radians(zen))
    if cz <= 0:
        return 0.0, 0.0, 0.0
    dni = 900 * math.exp(-0.15 / max(cz, 0.05))
    dhi = 90 * cz**0.5
    return dni * cz + dhi, dhi, dni


def _answer(days: int = 9) -> dict[str, Any]:
    keys = (
        "time",
        "shortwave_radiation",
        "diffuse_radiation",
        "direct_normal_irradiance",
        "temperature_2m",
        "wind_speed_10m",
    )
    block: dict[str, list] = {k: [] for k in keys}
    t = (dt_util.utcnow() - timedelta(days=1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    for i in range(days * 96):
        end = t + timedelta(minutes=15 * (i + 1))
        ghi, dhi, dni = _clear_sky(end - timedelta(minutes=7.5))
        block["time"].append(end.strftime("%Y-%m-%dT%H:%M"))
        block["shortwave_radiation"].append(round(ghi, 1))
        block["diffuse_radiation"].append(round(dhi, 1))
        block["direct_normal_irradiance"].append(round(dni, 1))
        block["temperature_2m"].append(15.0)
        block["wind_speed_10m"].append(2.0)
    return {"minutely_15": block}


@pytest.fixture(autouse=True)
def _location(hass: HomeAssistant) -> None:
    hass.config.latitude = LAT
    hass.config.longitude = LON


def _huawei_entry(hass: HomeAssistant, **options: Any) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, options=options)
    entry.add_to_hass(hass)
    return entry


@pytest.mark.builtin_forecast
async def test_only_without_another_forecast(hass: HomeAssistant) -> None:
    entry = _huawei_entry(hass)
    assert forecast.wanted(hass, entry)
    other = MockConfigEntry(domain="solcast_solar")
    other.add_to_hass(hass)
    assert not forecast.wanted(hass, entry)  # automatic: Solcast is there
    assert forecast.wanted(hass, _huawei_entry(hass, **{CONF_FORECAST: FORECAST_ON}))
    assert not forecast.wanted(
        hass, _huawei_entry(hass, **{CONF_FORECAST: FORECAST_OFF})
    )


@pytest.mark.builtin_forecast
async def test_one_entry_runs_it(hass: HomeAssistant) -> None:
    first, second = _huawei_entry(hass), _huawei_entry(hass)
    with patch.object(ForecastCoordinator, "async_refresh", AsyncMock()):
        assert await forecast.async_start(hass, first) is not None
        assert await forecast.async_start(hass, second) is None
    assert forecast.coordinator(hass, first.entry_id) is not None
    assert forecast.check_forecast(hass) == []
    assert (
        ir.async_get(hass).async_get_issue(DOMAIN, forecast.ISSUE_NO_FORECAST) is None
    )
    await forecast.async_stop(hass, first)
    assert forecast.coordinator(hass, first.entry_id) is None


async def test_issue_only_when_no_forecast_at_all(hass: HomeAssistant) -> None:
    assert forecast.check_forecast(hass) == []
    assert ir.async_get(hass).async_get_issue(DOMAIN, forecast.ISSUE_NO_FORECAST)
    MockConfigEntry(domain="solar_forecast_free").add_to_hass(hass)
    assert forecast.check_forecast(hass) == ["solar_forecast_free"]
    assert (
        ir.async_get(hass).async_get_issue(DOMAIN, forecast.ISSUE_NO_FORECAST) is None
    )


async def test_detects_panels_inverter_and_production(hass: HomeAssistant) -> None:
    entry = _huawei_entry(hass)
    devs = dr.async_get(hass)
    inv = devs.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, "inv")},
        model="SUN2000-8K-LC0",
    )
    ents = er.async_get(hass)
    y = ents.async_get_or_create(
        "sensor",
        DOMAIN,
        "y",
        config_entry=entry,
        device_id=inv.id,
        translation_key="daily_yield_energy",
    )
    s = detect_system(hass)
    assert s["kwp"] == pytest.approx(9.6) and s["kwp_source"] == "inverter"
    assert s["inverter_kw"] == 8 and s["production"] == [y.entity_id]
    for i in range(20):
        devs.async_get_or_create(
            config_entry_id=entry.entry_id,
            identifiers={(DOMAIN, f"o{i}")},
            model="SUN2000-450W-P2",
        )
    pv = ents.async_get_or_create(
        "sensor", DOMAIN, "pv", config_entry=entry, translation_key="pv_yield_today"
    )
    s = detect_system(hass)
    assert s["kwp"] == 9.0 and s["kwp_source"] == "optimizers" and s["optimizers"] == 20
    assert s["production"] == [pv.entity_id]  # the whole plant (EMMA) first


async def test_forecast_values(hass: HomeAssistant) -> None:
    entry = _huawei_entry(hass)
    coord = ForecastCoordinator(hass, entry)
    with (
        patch.object(coord.client, "forecast", AsyncMock(return_value=_answer())),
        patch.object(coord.client, "ensemble", AsyncMock(side_effect=forecast_error())),
    ):
        await coord.async_refresh()
    assert coord.last_update_success, coord.last_error
    vals = {
        e.entity_description.key: e.native_value for e in forecast_entities(coord)[:-1]
    }
    assert (
        vals["forecast_today"] > 5 and vals["forecast_tomorrow"] > 5
    )  # 5 kWp, clear sky
    assert 0 <= vals["forecast_remaining_today"] <= vals["forecast_today"]
    assert vals["peak_forecast_today"] > 1000
    cal = forecast_entities(coord)[-1]
    assert (
        cal.native_value == 1.0
        and cal.extra_state_attributes["kwp_source"] == "default"
    )


def forecast_error() -> Exception:
    from custom_components.huawei_solar_plus.prognoza.api import OpenMeteoError

    return OpenMeteoError("no ensemble in the test")


async def test_calibration_ratio_skips_clipping_and_bad_days() -> None:
    hist = {f"h{i}": 2.0 for i in range(6)}
    assert calibration_ratio(
        {f"h{i}": 1.6 for i in range(6)}, hist, 1.0, None, 5
    ) == pytest.approx(0.8)
    assert (
        calibration_ratio({f"h{i}": 0.1 for i in range(6)}, hist, 1.0, None, 5) is None
    )  # snow
    assert (
        calibration_ratio({f"h{i}": 1.6 for i in range(6)}, hist, 1.0, 2.0, 5) is None
    )  # clipped


async def test_learns_the_orientation(hass: HomeAssistant) -> None:
    entry = _huawei_entry(hass)
    coord = ForecastCoordinator(hass, entry)
    coord.system = {"kwp": 9.0, "production": ["sensor.x"], "inverter_kw": 8}
    fit = {
        "days": ["2027-01-01", "2026-12-30", "2026-12-29"],
        "worth": True,
        "improvement": 0.4,
        "planes": [
            {"azimuth": 100, "tilt": 20, "kwp": 4.5},
            {"azimuth": 280, "tilt": 20, "kwp": 4.5},
        ],
    }
    with (
        patch.object(coord.client, "past_hourly", AsyncMock(return_value={})),
        patch.object(coord, "actual_hours", AsyncMock(return_value={"h": 1.0})),
        patch(
            "custom_components.huawei_solar_plus.prognoza.orient.fit", return_value=fit
        ),
        patch.object(coord, "async_request_refresh", AsyncMock()),
        patch(
            "custom_components.huawei_solar_plus.prognoza.coordinator.persistent_notification.async_create"
        ) as note,
    ):
        await coord.async_learn_orientation()
    assert [(p.azimuth, p.tilt, p.kwp) for p in coord.planes] == [
        (100, 20, 4.5),
        (280, 20, 4.5),
    ]
    assert coord.learned["orientation_learned"]
    assert "100° / 20°" in note.call_args.args[1]


@pytest.mark.builtin_forecast
async def test_announce_says_orientation_takes_sunny_days(hass: HomeAssistant) -> None:
    hass.config.language = "ro"
    entry = _huawei_entry(hass)
    with patch.object(ForecastCoordinator, "async_refresh", AsyncMock()):
        await forecast.async_start(hass, entry)
    target = "custom_components.huawei_solar_plus.forecast.persistent_notification.async_create"
    with patch(target) as note:
        await forecast.async_announce(hass, entry)
    assert "mai multor zile însorite" in note.call_args.args[1]
    await forecast.async_stop(hass, entry)


async def test_precision() -> None:
    from custom_components.huawei_solar_plus.prognoza.precision import precision

    assert precision(None) is None and precision({"planes": []}) is None
    sure = {
        "clear_days": list(range(8)),
        "planes": [{"azimuth_pm": 0}],
        "err_best": 0.0,
        "err_flat": 1.0,
    }
    assert precision(sure) == 100
    assert precision({**sure, "clear_days": [1, 2]}) == 25  # few clear days
    assert precision({**sure, "planes": [{"azimuth_pm": 45}]}) == 50  # wide spread
    assert precision({**sure, "err_best": 0.5}) == 50  # the shape fits half


async def test_roof_websocket(hass: HomeAssistant, hass_ws_client) -> None:
    from custom_components.huawei_solar_plus import roof

    entry = _huawei_entry(hass)
    coord = ForecastCoordinator(hass, entry)
    coord.system = {"kwp": 9.0, "kwp_source": "optimizers", "optimizers": 20}
    coord._cache = {
        "orient": [
            {"azimuth": 100.0, "tilt": 20.0, "share": 0.5},
            {"azimuth": 280.0, "tilt": 20.0, "share": 0.5},
        ],
        "orient_result": {
            "clear_days": list(range(8)),
            "planes": [{"azimuth_pm": 10}, {"azimuth_pm": 20}],
            "err_best": 0.1,
            "err_flat": 1.0,
        },
    }
    hass.data.setdefault(forecast.DATA_KEY, {})[entry.entry_id] = coord
    roof.async_register(hass)
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "huawei_solar_plus/roof"})
    res = (await ws.receive_json())["result"]
    assert res["learned"] and res["precision"] == round(100 * (1 - 20 / 90) * 0.9)
    assert [(p["azimuth"], p["kwp"]) for p in res["planes"]] == [
        (100.0, 4.5),
        (280.0, 4.5),
    ]
    hass.data[forecast.DATA_KEY].clear()


async def test_roof_from_dynamic_battery(hass: HomeAssistant) -> None:
    from types import SimpleNamespace

    from custom_components.huawei_solar_plus import roof

    subs = {
        "a": SimpleNamespace(
            subentry_id="a",
            subentry_type="plane",
            title="Casa (9.28 kWp, 198° / 25°)",
            data={"azimuth": 198, "tilt": 25, "kwp": 9.28},
        ),
        "b": SimpleNamespace(
            subentry_id="b",
            subentry_type="plane",
            title="CasaVest (5 kWp, 270° / 25°)",
            data={"azimuth": 270, "tilt": 25, "kwp": 5},
        ),
    }
    learning = SimpleNamespace(
        orientation=lambda: {
            "clear_days": ["d1", "d2"],
            "planes": [],
            "reason": "few_clear_days",
        }
    )
    res = roof._dynamic_battery(SimpleNamespace(subentries=subs), learning)
    assert [p["name"] for p in res["planes"]] == ["Casa", "CasaVest"]
    assert res["precision"] is None and res["clear_days"] == 2 and not res["learned"]
    found = {
        "clear_days": list(range(8)),
        "planes": [{"subentry_id": "b", "azimuth": 260, "tilt": 30, "azimuth_pm": 10}],
    }
    res = roof._dynamic_battery(
        SimpleNamespace(subentries=subs), SimpleNamespace(orientation=lambda: found)
    )
    assert (
        res["planes"][0].get("azimuth_found") is None
        and res["planes"][1]["azimuth_found"] == 260
    )
