"""REST 客户端骨架 (高德/百度共用): 节流/自记账底座 + gcj02 折线解析 +
境外短路 —— 2026-12-16 适配层批从两个客户端各提一遍的重复块 (R0801)。

错误 taxonomy (AmapQuota/AmapError) 仍住 roads_amap (历史名, 全仓共用),
这里不 import 它 —— 骨架层不报业务错, 只管节流与形状无关的共用件。"""
import time
from typing import TypeVar

import httpx
from pydantic import TypeAdapter, ValidationError

from . import roads_gcj

_T = TypeVar("_T")
_DEFAULT_TIMEOUT = 20.0


def parse_json(adapter: TypeAdapter[_T], text: str,
                error: type[Exception]) -> _T:
    """应答文本 → 模型; 坏 JSON / 形状不对归调用方给的错误类 (可重试)。"""
    try:
        return adapter.validate_json(text)
    except ValidationError as exc:
        raise error(f"应答形状不对: {str(exc)[:200]}") from exc


def polyline_gcj_to_wgs(paths: list[str]) -> list[tuple[float, float]] | None:
    """"lng,lat;lng,lat;..." 折线串 (gcj02 出参, 高德/百度同款分号格式)
    拼平 → WGS-84 点列; 少于 2 点算没路 (None)。"""
    flat: list[tuple[float, float]] = []
    for path in paths:
        for seg in path.split(";"):
            if not seg:
                continue
            lng_s, _, lat_s = seg.partition(",")
            flat.append((float(lng_s), float(lat_s)))
    if len(flat) < 2:
        return None
    return [roads_gcj.gcj_to_wgs(x, y) for x, y in flat]


def is_abroad(lng: float, lat: float) -> bool:
    """境外坐标 (WGS-84 入参): regeo 前置短路 —— 问不出中国名, 免配额
    免请求, 调用方记 skip。"""
    gx, gy = roads_gcj.wgs_to_gcj(lng, lat)
    return roads_gcj.out_of_china(gx, gy)


class RestClientBase:
    """节流 + 自记账的薄底座 (无状态, worker 每轮换 key 重建)。

    min_interval 是相邻 REST 调用的最小间隔 (worker 传节流值, 测试 0);
    timeout 供设置页测试钮缩短等待; calls 记本实例调用次数 (worker 日
    配额自记账); transport 注入 httpx.MockTransport 供测试。"""

    def __init__(self, key: str, transport: httpx.BaseTransport | None = None,
                 min_interval: float = 0.0, timeout: float = _DEFAULT_TIMEOUT):
        self._key = key
        self._client = httpx.Client(timeout=timeout, transport=transport)
        self._interval = min_interval
        self._next_ok = 0.0
        self.calls = 0

    def _pace(self) -> None:
        """调用间隔节流 + 计数 (REST 调用进门都走这)。"""
        now = time.monotonic()
        if now < self._next_ok:
            time.sleep(self._next_ok - now)
            now = time.monotonic()
        self._next_ok = now + self._interval
        self.calls += 1

    def close(self) -> None:
        """释放底层连接 (worker 每轮重建时调用)。"""
        self._client.close()
