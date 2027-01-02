"""Which huawei-solar library this Home Assistant process has loaded.

The original Huawei Solar integration pins an older huawei-solar (e.g. 3.2.4). While it runs,
its version is the one in memory: Python keeps one copy of a package per process, even after
pip installs ours. The config flow must still load then (it takes the original entry over and
disables it); the integration itself waits for the restart that loads the new library.
"""

from __future__ import annotations

import huawei_solar
import huawei_solar.modbus_client as _client

LIB_OK = hasattr(huawei_solar, "SmartLoadDevice") and hasattr(
    huawei_solar, "FileNotReadyError"
)

if LIB_OK:
    from huawei_solar import FileNotReadyError, SmartLoadDevice
    from huawei_solar.modbus_client import FILE_BUSY_EXCEPTION_CODES, MAX_U32
else:  # pragma: no cover - only with the original integration's older library loaded

    class SmartLoadDevice:  # type: ignore[no-redef]
        """Stand-in: the older library has no SmartLoad device."""

    class FileNotReadyError(Exception):  # type: ignore[no-redef]
        """Stand-in for the newer library's file error."""

    FILE_BUSY_EXCEPTION_CODES = getattr(_client, "FILE_BUSY_EXCEPTION_CODES", ())
    MAX_U32 = getattr(_client, "MAX_U32", 0xFFFFFFFF)

LOADED_VERSION = getattr(huawei_solar, "__version__", None)

__all__ = [
    "FILE_BUSY_EXCEPTION_CODES",
    "LIB_OK",
    "LOADED_VERSION",
    "MAX_U32",
    "FileNotReadyError",
    "SmartLoadDevice",
]
