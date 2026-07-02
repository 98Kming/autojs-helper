"""DeviceStore SQLite 持久化测试"""
import pytest
from app.store import DeviceStore
from app.api import DeviceInfo


class TestDeviceStore:
    """对 DeviceStore 的 SQLite CRUD 进行测试"""

    @pytest.fixture
    def store(self):
        """在临时数据库中创建 DeviceStore"""
        import tempfile
        import os
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        s = DeviceStore(path)
        yield s
        s.close()
        os.unlink(path)

    def test_load_empty(self, store):
        """全新数据库加载返回空"""
        assert store.load_all() == {}

    def test_insert_and_load(self, store):
        """insert 后 load_all 能恢复设备"""
        dev = _make_device("dev_001", "Pixel", "192.168.1.1", 9319, "online")
        store.insert(dev)
        devices = store.load_all()
        assert len(devices) == 1
        d = devices["dev_001"]
        assert d.name == "Pixel"
        assert d.ip == "192.168.1.1"
        assert d.port == 9319
        assert d.status == "online"
        assert d.id == "dev_001"

    def test_insert_multiple(self, store):
        """插入多个设备后 load_all 返回全部"""
        store.insert(_make_device("d1", "A", "1.1.1.1", 9319, "offline"))
        store.insert(_make_device("d2", "B", "2.2.2.2", 9319, "online"))
        assert len(store.load_all()) == 2

    def test_delete(self, store):
        """delete 后 load_all 不再包含该设备"""
        store.insert(_make_device("d1", "A", "1.1.1.1", 9319, "online"))
        store.delete("d1")
        assert store.load_all() == {}

    def test_delete_nonexistent(self, store):
        """删除不存在的设备不抛异常"""
        store.delete("nonexistent")

    def test_update_status(self, store):
        """update_status 更新设备状态"""
        store.insert(_make_device("d1", "A", "1.1.1.1", 9319, "online"))
        store.update_status("d1", "offline")
        devices = store.load_all()
        assert devices["d1"].status == "offline"

    def test_get_online_ids(self, store):
        """get_online_ids 只返回 status='online' 的设备"""
        store.insert(_make_device("d1", "A", "1.1.1.1", 9319, "online"))
        store.insert(_make_device("d2", "B", "2.2.2.2", 9319, "offline"))
        store.insert(_make_device("d3", "C", "3.3.3.3", 9319, "online"))
        ids = store.get_online_ids()
        assert set(ids) == {"d1", "d3"}

    def test_get_online_ids_empty(self, store):
        """没有在线设备时返回空列表"""
        store.insert(_make_device("d1", "A", "1.1.1.1", 9319, "offline"))
        assert store.get_online_ids() == []

    def test_load_all_fields(self, store):
        """load_all 返回的 DeviceInfo 包含所有持久化字段，运行时字段为默认值"""
        store.insert(_make_device("dev_001", "Pixel", "192.168.1.100", 8030, "offline"))
        devices = store.load_all()
        d = devices["dev_001"]
        assert d.id == "dev_001"
        assert d.name == "Pixel"
        assert d.ip == "192.168.1.100"
        assert d.port == 8030
        assert d.status == "offline"
        assert d.selected is False
        # 运行时字段应为默认值
        assert d.latency is None
        assert d.resolution is None
        assert d.autojs_version is None
        assert d.online_duration is None
        assert d.reconnect_retry == 0
        assert d.reconnect_max == 10
        assert d.auto_reconnect is True

    def test_reopen_persists(self):
        """关闭再打开数据库，数据还在"""
        import tempfile
        import os
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        try:
            s1 = DeviceStore(path)
            s1.insert(_make_device("d1", "A", "1.1.1.1", 9319, "online"))
            s1.close()

            s2 = DeviceStore(path)
            devices = s2.load_all()
            assert len(devices) == 1
            assert devices["d1"].name == "A"
            s2.close()
        finally:
            os.unlink(path)

    def test_insert_overwrites_by_id(self, store):
        """重复插入相同 id 的设备应覆盖（REPLACE 语义）"""
        store.insert(_make_device("d1", "Old", "1.1.1.1", 9319, "offline"))
        store.insert(_make_device("d1", "New", "2.2.2.2", 9319, "online"))
        devices = store.load_all()
        assert len(devices) == 1
        assert devices["d1"].name == "New"
        assert devices["d1"].ip == "2.2.2.2"

    def test_insert_overwrites_selected(self, store):
        """重复插入相同 id 应覆盖 selected 字段"""
        d = DeviceInfo(id="d1", name="A", ip="1.1.1.1", port=9319, status="offline", selected=True)
        store.insert(d)
        assert store.load_all()["d1"].selected is True
        d.selected = False
        store.insert(d)
        assert store.load_all()["d1"].selected is False

    def test_corrupt_db_survives(self):
        """损坏的数据库文件 load_all 返回空，不抛异常"""
        import tempfile
        import os
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        try:
            # 写入非 SQLite 内容
            with open(path, "wb") as f:
                f.write(b"not a valid sqlite database")
            s = DeviceStore(path)
            assert s.load_all() == {}
            s.close()
        finally:
            os.unlink(path)


def _make_device(dev_id, name, ip, port, status):
    """构造一个 DeviceInfo 用于测试"""
    return DeviceInfo(id=dev_id, name=name, ip=ip, port=port, status=status)
