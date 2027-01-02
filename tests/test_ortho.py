"""ANCPI orthophoto kept by Home Assistant."""

from __future__ import annotations

from datetime import timedelta

from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import async_fire_time_changed

from custom_components.huawei_solar_plus import ortho

JPEG = b"\xff\xd8" + b"\0" * 30000


async def test_orthophoto_is_downloaded_kept_and_served(
    hass: HomeAssistant, hass_ws_client, hass_client, aioclient_mock, tmp_path
) -> None:
    await async_setup_component(hass, "http", {})
    hass.config.config_dir = str(tmp_path)
    (tmp_path / ".storage").mkdir()
    aioclient_mock.get(ortho.ANCPI, status=502)
    ortho.async_register(hass)
    ws = await hass_ws_client(hass)

    await ws.send_json(
        {
            "id": 1,
            "type": "huawei_solar_plus/ortho",
            "latitude": 44.4268,
            "longitude": 26.1025,
        }
    )
    r = (await ws.receive_json())["result"]
    assert r["available"] is True and r["ready"] is False
    await hass.async_block_till_done()
    job = hass.data["huawei_solar_plus"]["ortho"]["jobs"]["44.4268_26.1025"]
    assert job.tries == 1 and job.error == "HTTP 502"

    # the server answers at the next try, which starts by itself after RETRY_FIRST
    aioclient_mock.clear_requests()
    aioclient_mock.get(ortho.ANCPI, content=JPEG)
    assert job.cancel is not None
    async_fire_time_changed(
        hass, dt_util.utcnow() + timedelta(seconds=ortho.RETRY_FIRST + 1)
    )
    await hass.async_block_till_done()
    assert job.tries == 2

    await ws.send_json(
        {
            "id": 2,
            "type": "huawei_solar_plus/ortho",
            "latitude": 44.4268,
            "longitude": 26.1025,
        }
    )
    r = (await ws.receive_json())["result"]
    assert r["ready"] is True and "authSig=" in r["url"] and len(r["box"]) == 4
    client = await hass_client()
    resp = await client.get(r["url"])
    assert resp.status == 200 and (await resp.read()) == JPEG


async def test_outside_romania_nothing_is_asked(
    hass: HomeAssistant, hass_ws_client, aioclient_mock
) -> None:
    await async_setup_component(hass, "http", {})
    ortho.async_register(hass)
    ws = await hass_ws_client(hass)
    await ws.send_json(
        {
            "id": 1,
            "type": "huawei_solar_plus/ortho",
            "latitude": 52.5,
            "longitude": 13.4,
        }
    )
    assert (await ws.receive_json())["result"] == {"available": False}
    assert aioclient_mock.call_count == 0
