"""DeviceAPI 单元测试"""
from app.api import DeviceAPI


def test_add_device():
    api = DeviceAPI()
    dev = api.add_device("Test Phone", "192.168.1.1", 9317)
    assert dev["name"] == "Test Phone"
    assert dev["ip"] == "192.168.1.1"
    assert dev["port"] == 9317
    assert dev["status"] == "offline"
    assert dev["isActive"] is True


def test_add_multiple_devices():
    api = DeviceAPI()
    d1 = api.add_device("Phone A", "192.168.1.1", 9317)
    d2 = api.add_device("Phone B", "192.168.1.2", 9317)
    assert d1["isActive"] is True
    assert d2["isActive"] is False
    assert len(api.list_devices()) == 2


def test_remove_active_device():
    api = DeviceAPI()
    d1 = api.add_device("Phone A", "192.168.1.1", 9317)
    d2 = api.add_device("Phone B", "192.168.1.2", 9317)
    api.remove_device(d1["id"])
    remaining = api.list_devices()
    assert len(remaining) == 1
    assert remaining[0]["isActive"] is True


def test_set_active():
    api = DeviceAPI()
    d1 = api.add_device("Phone A", "192.168.1.1", 9317)
    d2 = api.add_device("Phone B", "192.168.1.2", 9317)
    api.set_active(d2["id"])
    assert api.get_device(d1["id"])["isActive"] is False
    assert api.get_device(d2["id"])["isActive"] is True


def test_get_active_device():
    api = DeviceAPI()
    api.add_device("Phone A", "192.168.1.1", 9317)
    dev = api.add_device("Phone B", "192.168.1.2", 9317)
    api.set_active(dev["id"])
    active = api.get_active_device()
    assert active["name"] == "Phone B"
