import pytest

from hydra10.sdk import DEVICE_NAME, OpenRGBTransport, TransportError


class FakeDevice:
    def __init__(self):
        self.frames = []

    def set_colors(self, colors, fast=False):
        self.frames.append((list(colors), fast))


class FakeClient:
    def __init__(self, devices=None):
        self.devices = devices or []
        self.closed = False

    def get_devices_by_name(self, name):
        return self.devices

    def close(self):
        self.closed = True


def test_connect_selects_hydra_and_sends_68_colors():
    device = FakeDevice()
    transport = OpenRGBTransport(client_factory=lambda name: FakeClient([device]))
    transport.connect()
    colors = [(index, 0, 0) for index in range(68)]
    transport.set_colors(colors)
    assert device.frames
    sent, fast = device.frames[-1]
    assert len(sent) == 68
    assert sent[0].red == 0
    assert fast is True


def test_connect_raises_when_device_missing():
    transport = OpenRGBTransport(client_factory=lambda name: FakeClient([]))
    with pytest.raises(TransportError, match=DEVICE_NAME):
        transport.connect()


def test_set_colors_rejects_wrong_length():
    device = FakeDevice()
    transport = OpenRGBTransport(client_factory=lambda name: FakeClient([device]))
    transport.connect()
    with pytest.raises(ValueError):
        transport.set_colors([(0, 0, 0)])


def test_connect_wraps_connection_errors():
    class BrokenClient:
        def __init__(self, name):
            pass

        def get_devices_by_name(self, name):
            raise OSError("refused")

    transport = OpenRGBTransport(client_factory=BrokenClient)
    with pytest.raises(TransportError, match="refused"):
        transport.connect()


def test_set_colors_wraps_disconnect():
    from openrgb.utils import OpenRGBDisconnected

    class BrokenDevice(FakeDevice):
        def set_colors(self, colors, fast=False):
            raise OpenRGBDisconnected("gone")

    device = BrokenDevice()
    transport = OpenRGBTransport(client_factory=lambda name: FakeClient([device]))
    transport.connect()
    with pytest.raises(TransportError, match="gone"):
        transport.set_colors([(0, 0, 0)] * 68)
    assert not transport.is_connected()


def test_close_falls_back_to_client_close():
    device = FakeDevice()
    client = FakeClient([device])
    transport = OpenRGBTransport(client_factory=lambda name: client)
    transport.connect()
    transport.close()
    assert client.closed
