"""DeviceAPI 单元测试"""
from app.api import DeviceAPI


def test_add_device():
    api = DeviceAPI()
    dev = api.add_device("Test Phone", "192.168.1.1", 9317)
    assert dev["name"] == "Test Phone"
    assert dev["ip"] == "192.168.1.1"
    assert dev["port"] == 9317
    assert dev["status"] == "offline"


def test_add_multiple_devices():
    api = DeviceAPI()
    api.add_device("Phone A", "192.168.1.1", 9317)
    api.add_device("Phone B", "192.168.1.2", 9317)
    assert len(api.list_devices()) == 2


def test_remove_device():
    api = DeviceAPI()
    d1 = api.add_device("Phone A", "192.168.1.1", 9317)
    api.add_device("Phone B", "192.168.1.2", 9317)
    api.remove_device(d1["id"])
    remaining = api.list_devices()
    assert len(remaining) == 1
    assert remaining[0]["name"] == "Phone B"


def test_get_device():
    api = DeviceAPI()
    dev = api.add_device("Phone A", "192.168.1.1", 9317)
    fetched = api.get_device(dev["id"])
    assert fetched["name"] == "Phone A"


# ---- 边界用例 ----

def test_remove_nonexistent_device():
    """删除不存在的设备不应该报错"""
    api = DeviceAPI()
    api.add_device("Phone A", "192.168.1.1", 9317)
    api.remove_device("nonexistent_id")
    assert len(api.list_devices()) == 1


def test_get_device_nonexistent():
    """查询不存在的设备返回 None"""
    api = DeviceAPI()
    api.add_device("Phone A", "192.168.1.1", 9317)
    assert api.get_device("nonexistent_id") is None


def test_remove_last_device():
    """删除最后一台设备后列表为空"""
    api = DeviceAPI()
    dev = api.add_device("Phone A", "192.168.1.1", 9317)
    api.remove_device(dev["id"])
    assert len(api.list_devices()) == 0


def test_list_devices_empty():
    """空设备列表"""
    api = DeviceAPI()
    assert api.list_devices() == []
