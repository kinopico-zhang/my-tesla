"""地图服务商注册表/工厂测试 (2026-12-16 适配层批): 归一 (空/脏值回
高德默认), active/server_key 现读 DB (切换零重启的判据来源), 节流/日帽
profile, make_client 按服务商分发 (模块属性构造 —— monkeypatch 桩位
保命)。"""
from app.tesla import map_providers, roads_amap, roads_baidu
from app.tesla.models import AppSetting


def test_normalize_defaults_to_amap():
    """归一: 空串/不认识的值回高德 (默认 —— 退役列空值的语义延续)。"""
    assert map_providers.normalize("") == "amap"
    assert map_providers.normalize("amap") == "amap"
    assert map_providers.normalize("baidu") == "baidu"
    assert map_providers.normalize("osm") == "amap"
    assert map_providers.provider_name("baidu") == "百度"


def test_active_and_server_key_read_db(owndb):
    """active 钉死高德 (2026-12-30 用户令「还原地图设置, 只保留高德」:
    库里服务商列退役为惰性, 写了 baidu 也不再被读);
    server_key 各家 key 现读照旧 (高德读 amap_web_key)。"""
    row = owndb.get(AppSetting, 1)
    assert map_providers.active(owndb) == "amap"     # 空列 = 高德
    assert map_providers.server_key(owndb, "amap") == "test-web-key"
    assert map_providers.server_key(owndb, "baidu") == ""   # 没配
    row.map_provider, row.baidu_server_ak = "baidu", "bsv-123"
    owndb.commit()
    assert map_providers.active(owndb) == "amap"     # 钉死: 列值不再生效
    assert map_providers.server_key(owndb, "baidu") == "bsv-123"
    assert map_providers.server_key(owndb, "amap") == "test-web-key"


def test_profiles_throttle_and_day_caps():
    """节流/日帽 profile: 百度 QPS 3 → 0.35s, 逆地理 300/日留余量 280;
    高德沿用 worker 原口径 (0.4s, 9000/3000)。"""
    assert map_providers.throttle("amap") == 0.4
    assert map_providers.throttle("baidu") == 0.35
    assert map_providers.day_cap("amap", "roads") == 9000
    assert map_providers.day_cap("baidu", "roads") == 4800
    assert map_providers.day_cap("amap", "places") == 3000
    assert map_providers.day_cap("baidu", "places") == 280


def test_make_client_dispatches_by_provider(monkeypatch):
    """工厂分发: amap → roads_amap.AmapClient, baidu → roads_baidu.
    BaiduClient; 模块属性构造 (不缓存类引用) —— monkeypatch 两个模块名
    的桩位各自保命 (worker 测试的既有配方)。"""
    made: list[tuple[str, str]] = []

    class _A:
        def __init__(self, ak, transport=None, min_interval=0.0, timeout=0.0):
            del transport, timeout
            made.append(("amap", ak))
            self.calls = 0

    class _B:
        def __init__(self, ak, transport=None, min_interval=0.0, timeout=0.0):
            del transport, timeout
            made.append(("baidu", ak))
            self.calls = 0

    monkeypatch.setattr(roads_amap, "AmapClient", _A)
    monkeypatch.setattr(roads_baidu, "BaiduClient", _B)
    c = map_providers.make_client("amap", "k1")
    assert made == [("amap", "k1")] and c.calls == 0
    map_providers.make_client("baidu", "k2", timeout=8.0)
    assert made == [("amap", "k1"), ("baidu", "k2")]
    map_providers.make_client("osm", "k3")           # 脏值兜高德
    assert made[-1] == ("amap", "k3")


def test_baidu_client_satisfies_rest_dialect():
    """MapRestClient 方言合约: 两家客户端天然满足 (grasp/route/regeo/
    close/calls) —— mypy 的结构化判据, 测试侧再钉一眼。"""
    c = roads_baidu.BaiduClient("test-baidu-ak", min_interval=0.0)
    try:
        assert callable(c.grasp) and callable(c.route)
        assert callable(c.regeo) and callable(c.close)
        assert isinstance(c.calls, int)
    finally:
        c.close()
