"""ANCPI orthophoto of the home area, downloaded once by Home Assistant and kept on disk.

The ANCPI server (the Romanian cadastre) is slow and often answers 502/503, so asking it from the
browser every time the map opens mostly shows nothing. Home Assistant asks it in the background,
retries until it answers, keeps the picture in ``.storage`` and the roof card draws it from there.
"""

from __future__ import annotations

import json
import logging
import math
from datetime import timedelta
from pathlib import Path
from typing import Any

import aiohttp
import voluptuous as vol
from aiohttp import web
from homeassistant.components import websocket_api
from homeassistant.components.http import HomeAssistantView
from homeassistant.components.http.auth import async_sign_path
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_call_later

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

ANCPI = "https://geoportal.ancpi.ro/server/rest/services/ortofoto_mozaic_vt_2024/MapServer/export"
HALF_M = 180.0  # metres around the centre (the picture covers 360 m x 360 m)
SIZE = 2048  # pixels: ~0.18 m per pixel, sharper than any map tile here
TIMEOUT = 90
RETRY_FIRST = 120  # seconds until the next try after a failure, then RETRY_LATER
RETRY_LATER = 600
MAX_TRIES = 40
URL = "/api/huawei_solar_plus/ortho/{name}"
_R = 6378137.0
_DATA = "ortho"


def in_romania(lat: float, lon: float) -> bool:
    return 43.6 < lat < 48.3 and 20.2 < lon < 29.8


def box_3857(lat: float, lon: float) -> list[float]:
    """Web Mercator box around the point; HALF_M are ground metres (scaled for latitude)."""
    x = math.radians(lon) * _R
    y = math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * _R
    h = HALF_M / math.cos(math.radians(lat))
    return [round(x - h, 2), round(y - h, 2), round(x + h, 2), round(y + h, 2)]


def _name(lat: float, lon: float) -> str:
    return f"{lat:.4f}_{lon:.4f}".replace("-", "m")


def _dir(hass: HomeAssistant) -> Path:
    return Path(hass.config.path(".storage"))


def _paths(hass: HomeAssistant, name: str) -> tuple[Path, Path]:
    base = _dir(hass) / f"huawei_solar_plus_ortho_{name}"
    return base.with_suffix(".jpg"), base.with_suffix(".json")


class OrthoView(HomeAssistantView):
    """Serves a kept picture (signed link from the websocket command)."""

    url = URL
    name = "api:huawei_solar_plus:ortho"
    requires_auth = True

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass

    async def get(self, request: web.Request, name: str) -> web.StreamResponse:
        if not all(c.isdigit() or c in "._m" for c in name):
            raise web.HTTPNotFound
        jpg, _ = _paths(self.hass, name)
        if not await self.hass.async_add_executor_job(jpg.is_file):
            raise web.HTTPNotFound
        return web.FileResponse(
            jpg, headers={"Cache-Control": "private, max-age=86400"}
        )


class _Job:
    def __init__(self) -> None:
        self.tries = 0
        self.running = False
        self.failed = False
        self.error = ""
        self.cancel: Any = None


async def _fetch(hass: HomeAssistant, lat: float, lon: float) -> bool:
    name = _name(lat, lon)
    jpg, meta = _paths(hass, name)
    box = box_3857(lat, lon)
    params = {
        "bbox": ",".join(str(v) for v in box),
        "bboxSR": "3857",
        "imageSR": "3857",
        "size": f"{SIZE},{SIZE}",
        "format": "jpg",
        "f": "image",
    }
    job: _Job = hass.data[DOMAIN][_DATA]["jobs"][name]
    try:
        async with async_get_clientsession(hass).get(
            ANCPI, params=params, timeout=aiohttp.ClientTimeout(total=TIMEOUT)
        ) as resp:
            body = await resp.read()
            if (
                resp.status != 200
                or not body.startswith(b"\xff\xd8")
                or len(body) < 20000
            ):
                job.error = f"HTTP {resp.status}"
                return False
    except (aiohttp.ClientError, TimeoutError) as err:
        job.error = str(err) or type(err).__name__
        return False

    def write() -> None:
        tmp = jpg.with_suffix(".tmp")
        tmp.write_bytes(body)
        tmp.replace(jpg)
        meta.write_text(json.dumps({"box": box, "lat": lat, "lon": lon}))

    await hass.async_add_executor_job(write)
    _LOGGER.info("ANCPI orthophoto kept for %s (%d kB)", name, len(body) // 1024)
    return True


@callback
def _start(hass: HomeAssistant, lat: float, lon: float) -> _Job:
    jobs: dict[str, _Job] = hass.data[DOMAIN][_DATA]["jobs"]
    name = _name(lat, lon)
    job = jobs.setdefault(name, _Job())
    if job.running or job.cancel or job.failed:
        return job

    async def run(_now: Any = None) -> None:
        job.cancel = None
        job.running = True
        job.tries += 1
        try:
            ok = await _fetch(hass, lat, lon)
        finally:
            job.running = False
        if ok:
            return
        if job.tries >= MAX_TRIES:
            job.failed = True
            return
        wait = RETRY_FIRST if job.tries < 5 else RETRY_LATER
        # a coroutine function: Home Assistant runs it in the event loop (a lambda ran in a thread)
        job.cancel = async_call_later(hass, wait, run)

    hass.async_create_task(run())
    return job


@websocket_api.websocket_command(
    {
        vol.Required("type"): "huawei_solar_plus/ortho",
        vol.Required("latitude"): vol.All(
            vol.Coerce(float), vol.Range(min=-85, max=85)
        ),
        vol.Required("longitude"): vol.All(
            vol.Coerce(float), vol.Range(min=-180, max=180)
        ),
    }
)
@websocket_api.async_response
async def ws_ortho(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    lat, lon = round(msg["latitude"], 4), round(msg["longitude"], 4)
    if not in_romania(lat, lon):
        connection.send_result(msg["id"], {"available": False})
        return
    name = _name(lat, lon)
    jpg, meta = _paths(hass, name)

    def read() -> dict[str, Any] | None:
        if jpg.is_file() and meta.is_file():
            return json.loads(meta.read_text())
        return None

    kept = await hass.async_add_executor_job(read)
    if kept:
        path = async_sign_path(hass, URL.format(name=name), timedelta(hours=24))
        connection.send_result(
            msg["id"],
            {"available": True, "ready": True, "url": path, "box": kept["box"]},
        )
        return
    job = _start(hass, lat, lon)
    connection.send_result(
        msg["id"],
        {
            "available": True,
            "ready": False,
            "tries": job.tries,
            "failed": job.failed,
            "error": job.error,
        },
    )


@callback
def async_register(hass: HomeAssistant) -> None:
    data = hass.data.setdefault(DOMAIN, {})
    if data.get(_DATA):
        return
    data[_DATA] = {"jobs": {}}
    websocket_api.async_register_command(hass, ws_ortho)
    hass.http.register_view(OrthoView(hass))
