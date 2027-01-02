"""The orientation of each optimizer string, learned from the recorder history."""

from __future__ import annotations

import math
from datetime import UTC, timedelta
from typing import Any
from unittest.mock import AsyncMock, patch

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.huawei_solar_plus import string_orient
from custom_components.huawei_solar_plus.prognoza import orient
from custom_components.huawei_solar_plus.prognoza.solar import (
    Plane,
    SystemParams,
    solar_position,
    system_power,
)

LAT, LON = 46.2, 24.8
DAYS = 30


def _weather() -> dict[str, Any]:
    keys = (
        "time",
        "shortwave_radiation",
        "diffuse_radiation",
        "direct_normal_irradiance",
        "temperature_2m",
        "wind_speed_10m",
    )
    block: dict[str, list] = {k: [] for k in keys}
    t0 = (dt_util.utcnow() - timedelta(days=DAYS)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    for i in range(DAYS * 24):
        end = t0 + timedelta(hours=i + 1)
        zen, _ = solar_position(end - timedelta(minutes=30), LAT, LON)
        cz = math.cos(math.radians(zen))
        if cz <= 0:
            ghi = dhi = dni = 0.0
        else:
            dni = 900 * math.exp(-0.15 / max(cz, 0.05))
            dhi = 90 * cz**0.5
            ghi = dni * cz + dhi
        block["time"].append(end.strftime("%Y-%m-%dT%H:%M"))
        block["shortwave_radiation"].append(round(ghi, 1))
        block["diffuse_radiation"].append(round(dhi, 1))
        block["direct_normal_irradiance"].append(round(dni, 1))
        block["temperature_2m"].append(10.0)
        block["wind_speed_10m"].append(2.0)
    return {"hourly": block}


def _string(weather: dict[str, Any], az: float, tilt: float, kwp: float):
    hours = orient.weather_hours(weather, LAT, LON)
    one = [Plane(azimuth=az, tilt=tilt, kwp=kwp)]
    out: dict[str, dict[str, float]] = {}
    for h, (w, mid, _cs) in hours.items():
        p = system_power(one, SystemParams(), w, mid, LAT, LON)
        if p <= 0:
            continue
        day = dt_util.as_local(dt_util.parse_datetime(h)).date().isoformat()
        out.setdefault(day, {})[h] = p
    return out


async def test_each_string_gets_its_own_orientation(hass: HomeAssistant) -> None:
    hass.config.latitude, hass.config.longitude = LAT, LON
    weather = _weather()
    prod = {
        "INV:1": _string(weather, 180, 30, 9.0),
        "INV:2": _string(weather, 270, 25, 5.0),
    }
    so = string_orient.StringOrientation(hass)
    opts = [{"key": "INV:1", "rated": 450}] * 20 + [{"key": "INV:2", "rated": 450}] * 11
    with (
        patch.object(so, "_history", AsyncMock(return_value=(prod, {}))),
        patch.object(
            string_orient.OpenMeteoClient,
            "past_range",
            AsyncMock(return_value=weather),
        ),
        patch.object(string_orient.layout, "optimizers", return_value=opts),
    ):
        res = await so.async_run()
    s1, s2 = res["strings"]["INV:1"], res["strings"]["INV:2"]
    assert abs(s1["azimuth"] - 180) <= 10 and abs(s1["tilt"] - 30) <= 10
    assert abs(s2["azimuth"] - 270) <= 10 and abs(s2["tilt"] - 25) <= 10
    assert s1["clear_days"] >= 20 and s1["precision"] > 50
    assert (await so._store.async_load())["strings"]["INV:2"]["azimuth"] == s2[
        "azimuth"
    ]


def test_strings_go_to_the_face_they_point_to() -> None:
    from custom_components.huawei_solar_plus import layout

    planes = [
        {"id": "a", "azimuth": 198, "tilt": 25, "kwp": 9.3},
        {"id": "b", "azimuth": 270, "tilt": 25, "kwp": 5.0},
    ]
    opts = [{"key": "INV:1", "rated": 450}] * 26 + [{"key": "INV:2", "rated": 450}] * 12
    # the longer string points west: it goes on the west face, not the biggest one
    learned = {
        "INV:1": {"azimuth": 260, "tilt": 25},
        "INV:2": {"azimuth": 190, "tilt": 30},
    }
    lay = layout.default_layout(planes, opts, 0, learned)
    assert lay["strings"] == {"INV:1": "b", "INV:2": "a"}


async def test_production_sums_the_optimizers_of_a_string(hass: HomeAssistant) -> None:
    from types import SimpleNamespace

    start = dt_util.start_of_local_day() - timedelta(days=1) + timedelta(hours=12)
    ts = dt_util.as_utc(start).timestamp()
    stats = {
        "sensor.a": [{"start": ts, "mean": 300.0}],
        "sensor.b": [{"start": ts, "mean": 100.0}],
        "sensor.c": [{"start": ts, "mean": None}],
    }
    opts = [
        {"key": "I:1", "entity": "sensor.a", "rated": 450},
        {"key": "I:1", "entity": "sensor.b", "rated": 450},
        {"key": "I:2", "entity": "sensor.c", "rated": 450},
    ]
    so = string_orient.StringOrientation(hass)

    async def run(func, *args):
        return stats

    with (
        patch.object(string_orient.layout, "optimizers", return_value=opts),
        patch(
            "homeassistant.components.recorder.get_instance",
            return_value=SimpleNamespace(async_add_executor_job=run),
        ),
    ):
        prod = await so.production()
    day = dt_util.as_local(start).date().isoformat()
    assert prod == {"I:1": {day: {dt_util.as_utc(start).isoformat(): 0.4}}}


async def test_panels_on_five_faces_across_three_strings(hass: HomeAssistant) -> None:
    """3 strings, 5 real orientations: each panel is fitted alone, then grouped."""
    hass.config.latitude, hass.config.longitude = LAT, LON
    weather = _weather()
    faces = [(180, 30), (90, 35), (270, 35), (135, 20), (225, 45)]
    # string 1: faces 0 and 1; string 2: faces 2 and 3; string 3: faces 3 and 4
    plan = {
        "I:1": [0] * 6 + [1] * 4,
        "I:2": [2] * 5 + [3] * 3,
        "I:3": [3] * 2 + [4] * 5,
    }
    opts, panels, prod = [], {}, {}
    for key, fl in plan.items():
        for pos, f in enumerate(fl, 1):
            sn = f"{key}-{pos}"
            opts.append({"key": key, "sn": sn, "position": pos, "rated": 450})
            panels[sn] = _string(weather, *faces[f], 0.45)
        prod[key] = _string(weather, 180, 30, 0.45 * len(fl))
    so = string_orient.StringOrientation(hass)
    with (
        patch.object(so, "_history", AsyncMock(return_value=(prod, panels))),
        patch.object(
            string_orient.OpenMeteoClient,
            "past_range",
            AsyncMock(return_value=weather),
        ),
        patch.object(string_orient.layout, "optimizers", return_value=opts),
    ):
        res = await so.async_run()
    found = res["faces"]
    assert len(found) == 5
    for az, tilt in faces:
        f = min(found, key=lambda f: string_orient._adist(f["azimuth"], az))
        assert (
            string_orient._adist(f["azimuth"], az) <= 10 and abs(f["tilt"] - tilt) <= 10
        )
    by_face = {sn: f["id"] for f in found for sn in f["panels"]}
    assert by_face["I:3-1"] == by_face["I:2-6"]  # same face, different strings

    from custom_components.huawei_solar_plus import layout

    planes = [{"id": "p0", "azimuth": 180, "tilt": 30, "kwp": 11.7}]
    allp = planes + layout.detected_planes(res)
    lay = layout._clean(layout.detected_layout(allp, res, 0), allp)
    assert lay["buildings"][0]["planes"] == [f["id"] for f in found]
    assert lay["hidden"] == ["p0"] and lay["panels"] == by_face


def test_lone_noisy_panel_joins_the_nearest_face() -> None:
    per = {
        **{
            f"a{i}": {
                "key": "k",
                "azimuth": 180,
                "tilt": 30,
                "kwp": 0.45,
                "precision": 80,
            }
            for i in range(5)
        },
        "odd": {"key": "k", "azimuth": 195, "tilt": 35, "kwp": 0.45, "precision": 20},
        **{
            f"w{i}": {
                "key": "k",
                "azimuth": 270,
                "tilt": 30,
                "kwp": 0.45,
                "precision": 80,
            }
            for i in range(4)
        },
    }
    faces = string_orient.group_faces(per)
    assert [len(f["panels"]) for f in faces] == [6, 4]


def test_real_roof_house_and_garage() -> None:
    """One user's 38 optimizers (serials replaced): house south 12 / east 9 / west 9,
    garage east 4 / west 4. The garage's west panels fit as north-west (unsure, shaded
    in the morning); they go back to the building's west direction."""
    import json
    from pathlib import Path

    per = json.loads((Path(__file__).parent / "fixtures_real_roof.json").read_text())
    faces = {
        (round(f["azimuth"] / 10) * 10, f["tilt"] >= 25): len(f["panels"])
        for f in string_orient.group_faces(per)
    }
    assert faces[(170, False)] == 12  # house, south
    assert faces[(260, True)] == 9  # house, west
    assert faces[(90, True)] == 9  # house, east
    assert (
        sum(n for (az, steep), n in faces.items() if not steep and az != 170) == 8
    )  # garage
    assert all(not (az >= 300 or az <= 60) for az, _ in faces)  # nothing facing north


def test_marked_faces_decide_the_split_on_the_real_roof() -> None:
    """Faces marked on the satellite image (direction + panel count): the history only
    decides which panel goes where and the tilt."""
    import json
    from collections import Counter
    from pathlib import Path

    per = json.loads((Path(__file__).parent / "fixtures_real_roof.json").read_text())
    marked = [
        {"id": "hs", "azimuth": 170, "count": 12},
        {"id": "he", "azimuth": 80, "count": 9},
        {"id": "hw", "azimuth": 260, "count": 9},
        {"id": "ge", "azimuth": 80, "count": 4},
        {"id": "gw", "azimuth": 260, "count": 4},
    ]
    panels, tilts = string_orient.assign_marked(per, marked)
    assert Counter(panels.values()) == {"hs": 12, "he": 9, "hw": 9, "ge": 4, "gw": 4}
    assert tilts["he"] > tilts["ge"] + 8 and tilts["hw"] > tilts["gw"] + 8


async def test_layout_uses_marked_faces(hass) -> None:
    import json
    from pathlib import Path

    from custom_components.huawei_solar_plus import layout

    per = json.loads((Path(__file__).parent / "fixtures_real_roof.json").read_text())
    learned = {"optimizers": per}
    marked = [{"id": "hs", "name": "Sud", "azimuth": 170, "count": 38, "pts": []}]
    planes, panels = layout.marked_planes(marked, learned, 450)
    assert planes[0]["kwp"] == round(38 * 0.45, 3) and len(panels) == 38


def test_weeks_with_a_wrong_clock_are_left_out():
    """History recorded while Home Assistant's clock was hours off is not used."""
    from datetime import datetime, timedelta

    from custom_components.huawei_solar_plus.string_orient import shifted_days

    hours = {}
    t0 = datetime(2026, 2, 2, tzinfo=UTC)
    for d in range(70):
        shift = 3 if d < 21 else 0  # the first three weeks: clock 3 h late
        for h in range(6, 16):
            w = max(0.0, 300 - 40 * abs(h + 0.5 - 10.5))
            when = t0 + timedelta(days=d, hours=h + shift)
            hours[when.isoformat()] = w
    bad = shifted_days({"sensor.x": hours})
    assert "2026-02-03" in bad and "2026-02-20" in bad
    assert "2026-03-10" not in bad and "2026-04-01" not in bad
    assert (
        shifted_days(
            {"sensor.x": {k: v for k, v in hours.items() if k >= "2026-02-23"}}
        )
        == set()
    )


def test_hours_cut_by_an_oversized_inverter_are_left_out():
    """A flat midday at the inverter's limit is not used; an inverter that never caps is untouched."""
    import math
    from datetime import datetime, timedelta

    from custom_components.huawei_solar_plus.string_orient import clipped_hours

    t0 = datetime(2026, 6, 1, tzinfo=UTC)
    big, small = {}, {}
    for d in range(40):
        for h in range(3, 18):
            s = max(0.0, math.sin(math.pi * (h + 0.5 - 3) / 15))
            when = (t0 + timedelta(days=d, hours=h)).isoformat()
            big[when] = min(12000.0, 20000.0 * s)  # 20 kWp on 12 kW: flat for hours
            small[when] = 8000.0 * s  # never capped
    out = clipped_hours({"a": big, "b": small}, {"inv1": ["a"], "inv2": ["b"]})
    assert "inv2" not in out
    hours = {datetime.fromisoformat(h).hour for h in out["inv1"]}
    assert hours and all(6 <= h <= 14 for h in hours)
    assert (t0 + timedelta(hours=4)).isoformat() not in out["inv1"]


def test_a_string_put_on_a_face_by_hand_takes_its_places():
    """Strings pinned to faces (another building's inverter) do not push panels elsewhere."""
    from custom_components.huawei_solar_plus.layout import marked_planes

    per = {}
    for i in range(
        6
    ):  # the other building's inverter, history unsure (points to the west)
        per[f"b{i}"] = {
            "key": "INV2:1",
            "azimuth": 250,
            "tilt": 20,
            "kwp": 0.45,
            "precision": 20,
        }
    for i in range(8):
        per[f"h{i}"] = {
            "key": "INV1:1",
            "azimuth": 230,
            "tilt": 30,
            "kwp": 0.45,
            "precision": 70,
        }
    for i in range(2):
        per[f"n{i}"] = {
            "key": "INV1:2",
            "azimuth": 50,
            "tilt": 30,
            "kwp": 0.45,
            "precision": 70,
        }
    marked = [
        {"id": "sw", "azimuth": 225, "tilt": None, "count": 8},
        {"id": "ne", "azimuth": 45, "tilt": None, "count": 2},
        {"id": "se", "azimuth": 135, "tilt": None, "count": 6},
    ]
    planes, panels = marked_planes(marked, {"optimizers": per}, 450, {"INV2:1": "se"})
    assert all(panels[f"b{i}"] == "se" for i in range(6))
    assert all(panels[f"h{i}"] == "sw" for i in range(8))
    assert panels["n0"] == panels["n1"] == "ne"
    assert {p["id"]: round(p["kwp"], 2) for p in planes} == {
        "sw": 3.6,
        "ne": 0.9,
        "se": 2.7,
    }
