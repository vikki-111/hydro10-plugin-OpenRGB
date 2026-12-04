from tools.probe_hydra10 import find_device


class FakeHid:
    def __init__(self, devices):
        self._devices = devices

    def enumerate(self, vid, pid):
        return self._devices


def make_device(product, interface=1, usage_page=0xFF00, usage=0x0001):
    return {
        "product_string": product,
        "interface_number": interface,
        "usage_page": usage_page,
        "usage": usage,
        "path": b"1-2:1.1",
    }


def test_find_device_rejects_other_258a010c_keyboard():
    fake = FakeHid([make_device("AULA F75")])
    assert find_device(fake) is None


def test_find_device_accepts_hydra10_even_with_zero_usage_fields():
    hydra = make_device("Hydra 10", usage_page=0, usage=0)
    fake = FakeHid([make_device("AULA F75"), hydra])
    assert find_device(fake) is hydra


def test_find_device_rejects_wrong_usage_page_when_present():
    fake = FakeHid([make_device("Hydra 10", usage_page=0xFF01, usage=0x0001)])
    assert find_device(fake) is None
