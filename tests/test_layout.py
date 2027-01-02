"""The buildings of the roof card: default layout, optimizers, saving, the optimizer question."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

from homeassistant.core import HomeAssistant
from pytest_homeassistant.common import MockConfigEntry

from custom_components.huawei_solar_plus import layout, roof
from custom_components.huawei_solar_plus.const import (
    CONF_ALL_OPTIMIZERS,
    CONF_PANEL_WP,
    CONF_PANELS_WITHOUT_OPTIMIZER,
    DOMAIN,
)

PLANES = [
    {"id": "a", "name": "Casa", "azimuth": 198, "tilt": 25, "kwp": 9.0},
    {"id": "b", "name": "Vest", "azimuth": 270, "tilt": 25, "kwp": 4.5},
]


def _opt(string: int, pos: int) -> SimpleNamespace:
    return SimpleNamespace(
        optimizer_address=string * 100 + pos,
        string_number=string,
        position_in_current_string=pos,
        sn=f"SN{string}-{pos}",
        model="SUN2000-450W-P2",
        rated_power=None,
    )


def _entry_with_optimizers(hass: HomeAssistant, options: dict | None = None):
    entry = MockConfigEntry(domain=DOMAIN, data={}, options=options or {})
    entry.add_to_hass(hass)
    infos = {}
    data = {}
    for s, n in ((1, 20), (2, 10)):
        for p in range(1, n + 1):
            o = _opt(s, p)
            infos[o.optimizer_address] = o
            data[o.optimizer_address] = SimpleNamespace(
                output_power=200.0 if (s, p) != (1, 5) else None,
                input_voltage=38.0,
                temperature=30.0,
                running_status=SimpleNamespace(name="RUNNING"),
            )
    dd = SimpleNamespace(
        device=SimpleNamespace(serial_number="INV1"),
        optimizer_system_infos=infos,
        optimizer_update_coordinator=SimpleNamespace(data=data),
    )
    entry.runtime_data = [dd]
    return entry


async def test_optimizers_listed(hass: HomeAssistant) -> None:
    _entry_with_optimizers(hass)
    opts = layout.optimizers(hass)
    assert len(opts) == 30
    first = opts[0]
    assert first["key"] == "INV1:1" and first["position"] == 1
    assert (
        first["rated"] == 450
        and first["power"] == 200.0
        and first["status"] == "running"
    )
    assert next(o for o in opts if o["sn"] == "SN1-5")["power"] is None


def test_default_layout_puts_strings_on_faces() -> None:
    opts = [{"key": "INV1:1", "rated": 450}] * 20 + [
        {"key": "INV1:2", "rated": 450}
    ] * 10
    lay = layout.default_layout(PLANES, opts, extra=3)
    assert lay["buildings"] == [{"id": "b1", "name": "Casa", "planes": ["a", "b"]}]
    # the longest string on the biggest face, the next one where kWp is left
    assert lay["strings"] == {"INV1:1": "a", "INV1:2": "b"}
    assert sum(lay["extra"].values()) == 3


def test_clean_layout_drops_gone_faces() -> None:
    lay = layout._clean(
        {
            "buildings": [
                {"id": "b1", "name": "Casa", "planes": ["a", "gone"]},
                {"id": "b2", "name": "Garaj", "planes": []},
            ],
            "strings": {"INV1:1": "gone", "INV1:2": "a"},
            "extra": {"gone": 2, "a": 1},
        },
        PLANES,
    )
    assert lay["buildings"][0]["planes"] == ["a", "b"]
    assert lay["strings"] == {"INV1:2": "a"} and lay["extra"] == {"a": 1}


async def test_without_optimizer_from_options(hass: HomeAssistant) -> None:
    assert layout.without_optimizer(hass) == (0, 450)
    MockConfigEntry(
        domain=DOMAIN,
        data={},
        options={
            CONF_ALL_OPTIMIZERS: False,
            CONF_PANELS_WITHOUT_OPTIMIZER: 4,
            CONF_PANEL_WP: 500,
        },
    ).add_to_hass(hass)
    assert layout.without_optimizer(hass) == (4, 500)


async def test_layout_websocket_and_save(
    hass: HomeAssistant, hass_ws_client, hass_admin_user
) -> None:
    _entry_with_optimizers(hass)
    roof.async_register(hass)
    with_planes = {"source": "builtin", "planes": [dict(p) for p in PLANES]}
    with patch.object(roof, "roof_data", return_value=with_planes):
        ws = await hass_ws_client(hass)
        await ws.send_json({"id": 1, "type": "huawei_solar_plus/layout"})
        res = (await ws.receive_json())["result"]
        assert res["admin"] is True and len(res["optimizers"]) == 30
        assert res["layout"]["saved"] is False
        assert res["layout"]["strings"] == {"INV1:1": "a", "INV1:2": "b"}

        await ws.send_json(
            {
                "id": 2,
                "type": "huawei_solar_plus/layout/save",
                "buildings": [
                    {"id": "b1", "name": "Casa", "planes": ["a"]},
                    {"name": "Garaj", "planes": ["b"]},
                ],
                "strings": {"INV1:1": "a", "INV1:2": "b"},
                "extra": {"b": 2, "a": 0},
            }
        )
        res = (await ws.receive_json())["result"]
        assert [b["name"] for b in res["layout"]["buildings"]] == ["Casa", "Garaj"]
        assert res["layout"]["buildings"][1]["id"]
        assert res["layout"]["extra"] == {"b": 2} and res["layout"]["saved"] is True

        await ws.send_json(
            {
                "id": 3,
                "type": "huawei_solar_plus/layout/save",
                "buildings": [{"id": "b1", "name": "Casa", "planes": ["m1"]}],
                "marked": [
                    {
                        "id": "m1",
                        "name": "Sud",
                        "azimuth": 172.5,
                        "tilt": None,
                        "count": 12,
                        "pts": [[46.1, 24.3], [46.1, 24.31], [46.11, 24.305]],
                    }
                ],
            }
        )
        res = (await ws.receive_json())["result"]
        assert [p["id"] for p in res["roof"]["planes"]] == ["m1"]
        assert (
            res["roof"]["planes"][0]["azimuth"] == 172.5
            and res["marked"][0]["count"] == 12
        )
        assert res["layout"]["buildings"][0]["planes"] == ["m1"] and "home" in res

        # a non-admin cannot save
        hass_admin_user.groups = []
        await ws.send_json(
            {
                "id": 30,
                "type": "huawei_solar_plus/layout/save",
                "buildings": [{"name": "X", "planes": []}],
            }
        )
        msg = await ws.receive_json()
        assert not msg["success"] and msg["error"]["code"] == "unauthorized"


async def test_today_energy_from_5_minute_statistics(hass: HomeAssistant) -> None:
    from types import SimpleNamespace
    from unittest.mock import patch

    from custom_components.huawei_solar_plus import layout

    stats = {
        "sensor.o1": [{"start": 1, "mean": 600.0}, {"start": 2, "mean": 600.0}],
        "sensor.v": [{"start": 1, "mean": 400.0}],
        "sensor.i": [{"start": 1, "mean": 3.0}],
    }

    async def run(func, *args):
        return stats

    with patch(
        "homeassistant.components.recorder.get_instance",
        return_value=SimpleNamespace(async_add_executor_job=run),
    ):
        opt, pv = await layout.today_energy(
            hass,
            [{"sn": "A", "entity": "sensor.o1"}],
            [{"key": "INV:3", "v": "sensor.v", "i": "sensor.i"}],
        )
    assert opt == {"A": 0.1}  # 2 x 5 min at 600 W
    assert pv == {"INV:3": 0.1}  # 5 min at 1200 W


async def test_building_position_is_saved(
    hass: HomeAssistant, hass_ws_client, hass_admin_user
) -> None:
    """The point clicked on the map for each building is kept."""
    _entry_with_optimizers(hass)
    roof.async_register(hass)
    client = await hass_ws_client(hass)
    await client.send_json(
        {
            "id": 41,
            "type": "huawei_solar_plus/layout/save",
            "buildings": [
                {"id": "b1", "name": "Casa", "planes": [], "pos": [46.15, 24.34]},
                {"id": "b2", "name": "Garaj", "planes": []},
            ],
        }
    )
    msg = await client.receive_json()
    assert msg["success"], msg
    stored = await layout._store(hass).async_load()
    assert stored["buildings"][0]["pos"] == [46.15, 24.34]
    assert "pos" not in stored["buildings"][1]
