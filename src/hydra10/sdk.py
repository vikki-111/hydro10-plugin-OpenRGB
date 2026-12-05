from __future__ import annotations

from collections.abc import Sequence
from typing import Callable

from openrgb import OpenRGBClient
from openrgb.utils import RGBColor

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
        self.client = self.client_factory(name="hydra10")
        devices = self.client.get_devices_by_name(self.device_name)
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
        self.device.set_colors([RGBColor(*color) for color in colors], fast=True)

    def is_connected(self) -> bool:
        return self.device is not None

    def close(self) -> None:
        if self.client is not None:
            disconnect = getattr(self.client, "disconnect", None)
            if callable(disconnect):
                disconnect()
        self.client = None
        self.device = None
