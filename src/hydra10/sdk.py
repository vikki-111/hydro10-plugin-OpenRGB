from __future__ import annotations

from collections.abc import Sequence
from typing import Callable

from openrgb import OpenRGBClient
from openrgb.utils import OpenRGBDisconnected, RGBColor

DEVICE_NAME = "Portronics Hydra 10"


class TransportError(RuntimeError):
    pass


class OpenRGBTransport:
    def __init__(
        self,
        client_factory: Callable[..., OpenRGBClient] = OpenRGBClient,
        device_name: str = DEVICE_NAME,
    ):
        self.client_factory = client_factory
        self.device_name = device_name
        self.client = None
        self.device = None

    def connect(self) -> None:
        self.close()
        try:
            self.client = self.client_factory(name="hydra10")
            devices = self.client.get_devices_by_name(self.device_name)
        except (OSError, OpenRGBDisconnected) as error:
            raise TransportError(str(error)) from error
        if not devices:
            raise TransportError(
                f"{self.device_name} not found. Start OpenRGB with --server and "
                "set Server.all_controllers=true, then load the Hydra 10 plugin."
            )
        self.device = devices[0]

    def set_colors(self, colors: Sequence[tuple[int, int, int]]) -> None:
        if len(colors) != 68:
            raise ValueError(f"expected 68 colors, got {len(colors)}")
        if self.device is None:
            raise TransportError("not connected")
        try:
            self.device.set_colors([RGBColor(*color) for color in colors], fast=True)
        except (OSError, OpenRGBDisconnected) as error:
            self.close()
            raise TransportError(str(error)) from error

    def is_connected(self) -> bool:
        return self.device is not None

    def close(self) -> None:
        if self.client is not None:
            for method_name in ("disconnect", "close"):
                method = getattr(self.client, method_name, None)
                if callable(method):
                    try:
                        method()
                    except Exception:  # noqa: BLE001 - best-effort socket cleanup
                        pass
                    break
        self.client = None
        self.device = None
