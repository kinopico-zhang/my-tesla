"""地图服务商注册表 + 客户端工厂 (2026-12-16 用户令「百度和高德二选一,
凭据全存库; 以后接入更多地图商, 不碰已有接口」)。

app 侧 (workers / 测试端点 / 任务页) 只问这层: active(own) 拿当前服务商,
server_key 拿服务端 key, make_client 建客户端 —— 不 import 具体厂商模块。
新增服务商 = 一个客户端文件 + 这里注册 profile (节流/日帽/名字), 既有
调用面零改动。错误面沿用 roads_amap 的 AmapQuota/AmapError (历史名,
全仓共用 taxonomy); MapRestClient 是服务端方言的注解合约 (Protocol,
AmapClient/BaiduClient 天然满足)。

profile 口径: 高德个人 QPS 无硬限 (实测 0.4s 稳), 百度个人 QPS 3
(0.35s 留余量); 日帽 = 官方免费配额留 5% 余量 (高德 1 万/5000, 百度
路线 5000/逆地理 300)。"""
from typing import Protocol

import httpx
from sqlalchemy.orm import Session

from . import roads_amap, roads_baidu, settings_map_store
from .roads_amap_wire import Regeocode

PROVIDERS = ("amap", "baidu")

_PROVIDER_NAMES = {"amap": "高德", "baidu": "百度"}
_THROTTLE = {"amap": 0.4, "baidu": 0.35}
# 日帽 (worker 自记账): (服务商, worker) → 当日调用上限
_DAY_CAPS = {("amap", "roads"): 9000, ("baidu", "roads"): 4800,
             ("amap", "places"): 3000, ("baidu", "places"): 280}


class MapRestClient(Protocol):
    """服务端地图方言合约: 拟合/命名 worker 与 roads_fit 只认这个面
    (AmapClient / BaiduClient 都满足; grasp 返回 None = 该厂商不提供,
    走 roads_fit 原始轨迹降级路)。"""

    calls: int

    def grasp(self, pts: list[tuple[float, float, float, float, float]]
              ) -> list[tuple[float, float]] | None:
        """轨迹纠偏 (None = 该厂商不提供, 走原始轨迹降级)。"""
        ...

    def route(self, a: tuple[float, float],
              b: tuple[float, float]) -> list[tuple[float, float]] | None:
        """两点间驾车规划 (None = 规划不出路)。"""
        ...

    def regeo(self, lng: float, lat: float) -> Regeocode | None:
        """逆地理 (None = 境外坐标)。"""
        ...

    def close(self) -> None:
        """释放底层连接。"""
        ...


def normalize(provider: str) -> str:
    """map_provider 现值归一: 认识的照回; 空串/不认识的回高德 (默认 ——
    2026-09-25 前退役列的空值语义延续, 脏值兜默认不炸 worker)。"""
    return provider if provider in PROVIDERS else "amap"


def provider_name(provider: str) -> str:
    """人话名 (测试端点文案用)。"""
    return _PROVIDER_NAMES[normalize(provider)]


def throttle(provider: str) -> float:
    """该服务商相邻 REST 调用的最小间隔 (worker 节流值)。"""
    return _THROTTLE[normalize(provider)]


def day_cap(provider: str, worker: str) -> int:
    """该服务商该 worker 的当日调用帽 (worker 自记账, 配额 5% 余量)。"""
    return _DAY_CAPS[(normalize(provider), worker)]


def active(own: Session) -> str:  # pylint: disable=unused-argument
    """当前激活服务商 —— 2026-12-30 用户令「还原地图设置, 只保留高德」:
    钉死 amap (map_provider 列退役为惰性, 库里的旧值不再被读)。
    own 形参保留: 调用方 (worker 每轮) 签名不变。"""
    return "amap"


def server_key(own: Session, provider: str) -> str:
    """该服务商的服务端 REST key 现值 (空 = 没配, worker 歇着)。"""
    return settings_map_store.server_key_value(own, normalize(provider))


def make_client(provider: str, ak: str,
                transport: httpx.BaseTransport | None = None,
                min_interval: float = 0.0,
                timeout: float = 20.0) -> MapRestClient:
    """按服务商建 REST 客户端 (worker 每轮调)。模块属性访问构造 ——
    测试 monkeypatch roads_amap.AmapClient / roads_baidu.BaiduClient
    的桩位保命 (工厂不缓存类引用)。"""
    if normalize(provider) == "baidu":
        return roads_baidu.BaiduClient(ak, transport=transport,
                                       min_interval=min_interval,
                                       timeout=timeout)
    return roads_amap.AmapClient(ak, transport=transport,
                                 min_interval=min_interval, timeout=timeout)
