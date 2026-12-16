"""百度 Web 服务 REST 客户端 (regeo v3 + directionlite v1): 与 AmapClient
同一公开面 (grasp/route/regeo + calls/close + transport 注入) —— workers/
roads_fit 换服务商零改动 (注解类型是 map_providers.MapRestClient 方言)。

差异 (2026-12-16 用户 AK 实测定稿):
- grasp 恒 None: 百度没有无状态轨迹纠偏 (同类住在鹰眼轨迹服务, 有状态
  实体模型不值当上) —— roads_fit 现成降级路接管 (v3 教义「原始轨迹为
  凭」: 原始线兜底, 仅段间断档走规划)。
- regeo: coordtype=wgs84ll 零换算进 (高德要先转 GCJ-02); 出参经
  roads_baidu_wire 映射内部 Regeocode。
- route: directionlite coord_type=wgs84 入 + ret_coordtype=gcj02 出 →
  roads_gcj.gcj_to_wgs 归位 (服务端全程不碰 BD-09)。origin/destination
  是 lat,lng 序 (path 出参是 lng,lat 序, 与高德同款)。
- 节流默认 0.35s (个人 QPS 3); 错误分类沿用 AmapQuota/AmapError
  (roads_amap 的历史名, 全仓共用 taxonomy), 配额按 message 特征认
  (百度状态码没有稳定的配额位)。
ak 必须是「服务端」类型 (浏览器端 AK 调不了 Web 服务)。"""
import json

from .roads_amap import AmapError, AmapQuota
from .roads_baidu_wire import _BAIDU_DIRECTION, _BAIDU_REGEO, to_regeocode
from .roads_amap_wire import Regeocode
from .roads_client import (RestClientBase, is_abroad, parse_json,
                           polyline_gcj_to_wgs)

_REGEO_URL = "https://api.map.baidu.com/reverse_geocoding/v3/"
_ROUTE_URL = "https://api.map.baidu.com/directionlite/v1/driving"
_QUOTA_HINTS = ("限流", "配额", "频率", "超额", "日调用量")   # message 特征


def _quota(message: str) -> bool:
    """配额/限流按消息特征认 (百度状态码没有稳定配额位, 特征词兜宽)。"""
    return any(hint in message for hint in _QUOTA_HINTS)


class BaiduClient(RestClientBase):
    """regeo + 规划两端的薄封装 (构造签名见 RestClientBase; 节流默认
    0.35s —— 百度个人 QPS 3)。"""

    def grasp(self, pts: list[tuple[float, float, float, float, float]]
              ) -> list[tuple[float, float]] | None:
        """百度没有无状态纠偏 —— 恒 None (不发请求不耗配额), roads_fit
        的原始轨迹降级路接管 (见模块注释)。"""
        del pts   # 入参保持 AmapClient 同款方言 (调用方不用分家)
        out: list[tuple[float, float]] | None = None   # None = 方言信号
        return out

    def route(self, a: tuple[float, float],
              b: tuple[float, float]) -> list[tuple[float, float]] | None:
        """两点间驾车规划 (directionlite): WGS-84 进 (coord_type), gcj02 出
        (ret_coordtype) → gcj_to_wgs 归位。返回 WGS-84 折线; None = 规划
        不出路。origin/destination 是 lat,lng 序 (百度口径)。"""
        self._pace()
        resp = parse_json(_BAIDU_DIRECTION, self._client.get(
            _ROUTE_URL, params={
                "ak": self._key, "coord_type": "wgs84",
                "ret_coordtype": "gcj02",
                "origin": f"{a[1]:.6f},{a[0]:.6f}",
                "destination": f"{b[1]:.6f},{b[0]:.6f}"}).text, AmapError)
        if resp.status != 0:
            if _quota(resp.message):
                raise AmapQuota(f"direction 配额: {resp.message}")
            return None      # 规划不出路是数据不是故障 (与 Amap route 同口径)
        routes = resp.result.routes if resp.result else []
        return polyline_gcj_to_wgs(
            [step.path for route in routes for step in route.steps])

    def regeo(self, lng: float, lat: float) -> Regeocode | None:
        """逆地理 (地点命名用): WGS-84 直进 (coordtype=wgs84ll, 零换算),
        出参映射内部 Regeocode。None = 境外坐标 (调用方记 skip 不耗配额)。
        result 段原文回填 raw (完整结构化落库的保底, 与 Amap 同通道)。"""
        if is_abroad(lng, lat):
            return None
        self._pace()
        text = self._client.get(_REGEO_URL, params={
            "ak": self._key, "output": "json", "coordtype": "wgs84ll",
            "location": f"{lat:.6f},{lng:.6f}"}).text
        resp = parse_json(_BAIDU_REGEO, text, AmapError)
        if resp.status != 0:
            if _quota(resp.message):
                raise AmapQuota(f"regeo 配额: {resp.message}")
            raise AmapError(f"regeo {resp.status}: {resp.message}")
        if resp.result is None:
            return None
        geo = to_regeocode(resp)
        try:   # 坏 JSON 到不了这 (上面 parse_json 先炸), 防御 result 段怪形状
            geo.raw = json.dumps(
                json.loads(text).get("result") or {}, ensure_ascii=False)
        except ValueError:
            geo.raw = ""
        return geo
