"""高德 REST 客户端 (足迹道路拟合 + 地点命名共用): 轨迹纠偏 grasproad v4、
驾车规划 v3、逆地理 regeo v3。

只做协议层: 坐标换算 (WGS-84 ↔ GCJ-02, roads_gcj)、tm 增量编码、错误归类
(AmapQuota 配额可歇 / AmapError 其他; 应答形状不对也归 AmapError, 验形在
roads_amap_wire)。节流/重试/配额记账都在调用方 (roads_worker /
place_worker); 节流/记账底座与共用件在 roads_client (2026-12-16 适配层
批, 与百度客户端共享)。key 必须是控制台「Web 服务」类型 (JS 端 Key 调
不了 REST 纠偏)。"""
import json

from . import roads_gcj
from .roads_amap_wire import (GraspPoint, Regeocode, _GRASP_RESPONSE,
                              _REGEO_RESPONSE, _ROUTE_RESPONSE)
from .roads_client import (RestClientBase, is_abroad, parse_json,
                           polyline_gcj_to_wgs)

_QUOTA_CODES = {"10003", "10044"}   # v3/v4 共用的配额码 (日限/并发限)


class AmapQuota(RuntimeError):
    """当日配额用尽: 调用方应歇到明天, 不算失败。"""


class AmapError(RuntimeError):
    """其他调用失败 (网络/参数/服务端错误): 调用方可稍后重试。"""


class AmapClient(RestClientBase):
    """纠偏 + 规划两个端点的薄封装 (构造签名见 RestClientBase)。"""

    def grasp(self, pts: list[tuple[float, float, float, float, float]]
              ) -> list[tuple[float, float]] | None:
        """轨迹纠偏: pts = [(lng, lat, sp, ag, ts)] (WGS-84, ts 为绝对 Unix 秒)。
        返回纠偏后 WGS-84 折线; None = 抓路失败 (点太稀/不可上路, 30001)。"""
        self._pace()
        body: list[GraspPoint] = []
        for i, (lng, lat, sp, ag, ts) in enumerate(pts):
            x, y = roads_gcj.wgs_to_gcj(lng, lat)
            tm = int(ts) if i == 0 else int(round(ts - pts[i - 1][4]))
            body.append(GraspPoint(x=round(x, 6), y=round(y, 6),
                                   sp=round(max(sp, 0.0), 1), ag=round(ag, 1),
                                   tm=tm))
        resp = parse_json(_GRASP_RESPONSE, self._client.post(
            "https://restapi.amap.com/v4/grasproad/driving",
            params={"key": self._key},
            json=[p.model_dump() for p in body]).text, AmapError)
        if resp.errcode == 0:
            out = [(p.x, p.y) for p in resp.data.points]
            return [(roads_gcj.gcj_to_wgs(x, y)) for x, y in out]
        if resp.errcode == 30001:   # 抓路失败: 点太稀/离路太远, 是数据不是故障
            return None
        if str(resp.errcode) in _QUOTA_CODES:
            raise AmapQuota(f"grasproad 配额: {resp.errcode} {resp.errmsg}")
        raise AmapError(f"grasproad {resp.errcode}: {resp.errmsg}")

    def route(self, a: tuple[float, float],
              b: tuple[float, float]) -> list[tuple[float, float]] | None:
        """两点间驾车规划 (strategy=2 距离优先): 拟合断档补路用。
        返回 WGS-84 折线 (首尾即 a/b); None = 规划不出路。"""
        self._pace()
        gx, gy = roads_gcj.wgs_to_gcj(a[0], a[1])
        hx, hy = roads_gcj.wgs_to_gcj(b[0], b[1])
        resp = parse_json(_ROUTE_RESPONSE, self._client.get(
            "https://restapi.amap.com/v3/direction/driving",
            params={"key": self._key, "strategy": 2,
                    "origin": f"{gx:.6f},{gy:.6f}",
                    "destination": f"{hx:.6f},{hy:.6f}"}).text, AmapError)
        if resp.infocode in _QUOTA_CODES:
            raise AmapQuota(f"direction 配额: {resp.info}")
        if resp.status != "1":    # v3 的 status 是字符串
            return None
        paths = resp.route.paths
        steps = paths[0].steps if paths else []
        return polyline_gcj_to_wgs([step.polyline for step in steps])

    def regeo(self, lng: float, lat: float) -> Regeocode | None:
        """逆地理 (地点命名用): WGS-84 进, extensions=all 拿 POI/道路/区划。
        返回 regeocode 模型; None = 境外坐标 (问不出中国名, 调用方记 skip
        不耗配额)。regeocode 段原文回填 geo.raw (完整结构化落库的保底,
        2026-10-17) —— 模型只提升模板要用的字段, 原文整段随行存库。"""
        if is_abroad(lng, lat):
            return None
        gx, gy = roads_gcj.wgs_to_gcj(lng, lat)
        self._pace()
        text = self._client.get(
            "https://restapi.amap.com/v3/geocode/regeo",
            params={"key": self._key, "extensions": "all",
                    "location": f"{gx:.6f},{gy:.6f}"}).text
        resp = parse_json(_REGEO_RESPONSE, text, AmapError)
        if resp.infocode in _QUOTA_CODES:
            raise AmapQuota(f"regeo 配额: {resp.info}")
        if resp.status != "1":    # v3 的 status 是字符串
            raise AmapError(f"regeo {resp.infocode}: {resp.info}")
        if resp.regeocode is None:
            return None
        try:   # 坏 JSON 到不了这 (上面 parse_json 先炸), 防御 regeocode 段
            resp.regeocode.raw = json.dumps(   # 不是对象 (null/串) 的怪形状
                json.loads(text).get("regeocode") or {},
                ensure_ascii=False)
        except ValueError:
            resp.regeocode.raw = ""
        return resp.regeocode
