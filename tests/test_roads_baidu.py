"""百度 Web 服务客户端测试 (2026-12-16 适配层批): regeo 映射内部
Regeocode (字段/距离字符串/原文回填), directionlite 参数面 (wgs84 入 +
gcj02 出 + lat,lng 序), 配额按 message 特征, 境外短路不耗配额, grasp
恒 None。MockTransport 注桩 —— 与高德客户端测试同款配方; 应答形状照
2026-12-16 用户 AK 实测原样。"""
import httpx

from app.tesla import roads_amap, roads_baidu
from app.tesla.roads_amap_wire import Regeocode

_REGEO_OK = {
    "status": 0, "message": "ok",
    "result": {
        "formatted_address": "广东省深圳市福田区莲花街道深南金田立交桥",
        "addressComponent": {"province": "广东省", "city": "深圳市",
                             "district": "福田区", "town": "莲花街道",
                             "adcode": "440304", "street": "深南金田立交桥",
                             "street_number": ""},
        "pois": [{"name": "安联大厦", "distance": "233"}],
        "roads": []}}

_ROUTE_OK = {
    "status": 0, "message": "ok",
    "result": {"routes": [{"steps": [
        {"path": "114.0372,22.6166;114.0378,22.6160;114.0390,22.6155"}]}]}}


def _client(payload, seen=None):
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        return httpx.Response(200, json=payload)
    return roads_baidu.BaiduClient("test-baidu-ak",
                                   transport=httpx.MockTransport(handler),
                                   min_interval=0.0)


def test_regeo_maps_into_internal_shape():
    """regeo: coordtype=wgs84ll 零换算 + location 是 lat,lng 序; 出参映射
    内部 Regeocode (town→township, street/门牌号分开, 距离字符串收编),
    result 段原文回填 raw (完整结构化落库的保底通道)。"""
    seen: list[httpx.Request] = []
    geo = _client(_REGEO_OK, seen).regeo(114.0579, 22.5431)
    url = str(seen[0].url)
    assert "reverse_geocoding/v3/" in url
    assert "coordtype=wgs84ll" in url and "output=json" in url
    assert "location=22.543100%2C114.057900" in url   # lat,lng 序
    assert "ak=test-baidu-ak" in url
    assert isinstance(geo, Regeocode)
    assert geo.address.province == "广东省"
    assert geo.address.city == "深圳市"
    assert geo.address.district == "福田区"
    assert geo.address.township == "莲花街道"       # 百度叫 town
    assert geo.address.adcode == "440304"
    assert geo.address.street_number.street == "深南金田立交桥"
    assert geo.pois[0].name == "安联大厦"
    assert geo.pois[0].distance == 233.0            # "233" 字符串收编成数
    assert "莲花街道" in geo.raw                     # result 段原文回填


def test_regeo_quota_by_message_and_error_status():
    """配额/限流按 message 特征认 (百度状态码没有稳定配额位); 其他非零
    status 归 AmapError (可重试)。"""
    try:
        _client({"status": 30, "message": "当前配额已用尽"}).regeo(114.05, 22.55)
        raise AssertionError("该报 AmapQuota")
    except roads_amap.AmapQuota:
        pass
    try:
        _client({"status": 200, "message": "APP不存在或已被禁用"}).regeo(
            114.05, 22.55)
        raise AssertionError("该报 AmapError")
    except roads_amap.AmapError as exc:
        assert "200" in str(exc)


def test_regeo_abroad_shortcircuits_without_request():
    """境外坐标零请求零配额 (与高德客户端同口径, 调用方记 skip)。"""
    seen: list[httpx.Request] = []
    assert _client(_REGEO_OK, seen).regeo(2.3522, 48.8566) is None   # 巴黎
    assert not seen


def test_route_wgs_in_gcj_out_and_back():
    """directionlite: coord_type=wgs84 入 + ret_coordtype=gcj02 出 (注意
    无 ll 后缀); origin/destination 是 lat,lng 序; 出参 gcj_to_wgs 归位
    —— 服务端全程不碰 BD-09。无路线 (status≠0) 回 None 不是故障。"""
    seen: list[httpx.Request] = []
    pts = _client(_ROUTE_OK, seen).route((114.0319, 22.6193), (114.0579, 22.5431))
    url = str(seen[0].url)
    assert "directionlite/v1/driving" in url
    assert "coord_type=wgs84" in url and "ret_coordtype=gcj02" in url
    assert "origin=22.619300%2C114.031900" in url    # lat,lng 序
    assert "destination=22.543100%2C114.057900" in url
    assert len(pts) == 3
    assert abs(pts[0][0] - 114.0319) < 0.001         # gcj02 已归位 WGS
    assert abs(pts[0][1] - 22.6193) < 0.001
    assert _client({"status": 1, "message": "无路线"}).route(
        (114.0319, 22.6193), (114.0579, 22.5431)) is None


def test_grasp_is_none_without_request():
    """百度没有无状态纠偏: grasp 恒 None (不发请求不耗配额) —— roads_fit
    的原始轨迹降级路接管 (v3 教义「原始轨迹为凭」)。"""
    seen: list[httpx.Request] = []
    assert _client(_ROUTE_OK, seen).grasp(
        [(114.0319, 22.6193, 30.0, 90.0, 1700000000)]) is None
    assert not seen
