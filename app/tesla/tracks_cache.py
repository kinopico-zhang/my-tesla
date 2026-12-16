"""全量轨迹缓存 (v6 元数据版): 清单端点是唯一消费者, 只用每条轨迹的
id / 车 / 日期 / 里程 / 时长 / 点数 —— 内存与磁盘都只驻这六项
(~2000 条 × 6 字段 ≈ 150KB, 增量逻辑不变: drive id 单调递增, 已完成
行程不变更, 无需失效; 轨迹元数据格式变更时版本号 +1 旧缓存作废)。

v5 及以前是「全量坐标 pts 驻内存 + 243MB JSONL 落盘」: 千万级 Python
float 对象实测 945MB RSS, 是 8GB NAS 上 swap 卡死事故的大头 (2026-11-17
探针分阶段量化实锤) —— 而坐标点自 2026-09-29 轨迹流端点退役后服务端
再无消费者。清单 v (客户端 IndexedDB 契约) 不动: MANIFEST_VERSION 钉 5。

磁盘缓存换册: 单个 JSON 对象 {v, max_id, tracks: [元数据…]}, 临时文件
+ 原子替换; 旧 v5 大文件 (JSONL 一行一轨迹带 pts) head 版本不符, 首次
重建即被原子替换掉, 不需要手工清理。"""
import json
import os
import threading
from pathlib import Path

from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from .. import config
from . import repository, roads_fit
from .models import TripDriver
from .schemas import MapManifest, MapManifestTrack, MapTrackMeta

CACHE_VERSION = 6      # 磁盘缓存格式版本 (v6: 元数据单册 JSON)
MANIFEST_VERSION = 5   # 清单 v: 客户端 IndexedDB 对账契约, 不随缓存格式动


class _CacheState(BaseModel):
    """内存缓存水位: 已覆盖到的最大 drive id 与全量轨迹元数据。"""

    max_id: int
    tracks: list[MapTrackMeta]


class _Cache:
    """模块级缓存持有者 (避免 global 语句; 测试用 reset 清空)。"""

    state: _CacheState | None = None


_cache = _Cache()
_lock = threading.Lock()


def reset() -> None:
    """清空内存缓存 (测试隔离用)。"""
    _cache.state = None


def cache_file() -> str:
    """磁盘缓存路径 (测试用 MAP_CACHE_FILE 重定向)。"""
    return os.environ.get("MAP_CACHE_FILE") or str(
        config.PROJECT_DIR / "data" / "tracks_cache.json")


def load_tracks(factory: sessionmaker[Session]) -> list[MapTrackMeta]:
    """取全量轨迹元数据: 内存新鲜直接返回; 落后则增量追加; 进程首访走
    磁盘缓存。"""
    with _lock:
        with factory() as session:
            max_id = repository.drive_max_id(session)
            state = _cache.state
            if state is not None and state.max_id >= max_id:
                return state.tracks
            if state is not None:
                after, merged = state.max_id, state.tracks
            else:
                after, merged = _read_disk_cache()
            new = (repository.query_track_metas(session, after)
                   if after < max_id else [])
        merged = sorted(merged + new, key=lambda track: track.date)
        _cache.state = _CacheState(max_id=max_id, tracks=merged)
        if new:  # 有新数据才落盘
            _write_disk_cache(max_id, merged)
        return merged


def build_manifest(tracks: list[MapTrackMeta], own: Session) -> MapManifest:
    """全量轨迹清单: 每条一行 {id, n, d, c, t, s, rn, m}。

    驾驶员标注在自有库且随标/清变动 —— 不进缓存, 清单每次现算; 道路
    拟合态 (s/rn) 同口径现算 (worker 随时在写新行), rd/rt 拼出进度。
    客户端拿清单对账本地 IndexedDB (缺的/n 不符的重下, 多余的删掉)
    并在本地按 t/c/d 做筛选, 轨迹本体不再按筛选请求。"""
    drivers: dict[int, int] = {}
    for drive_id, driver_id in own.execute(
            select(TripDriver.drive_id, TripDriver.driver_id)).all():
        drivers[drive_id] = driver_id
    roads = repository.roads_lite(own)
    rows: list[MapManifestTrack] = []
    done = 0
    for t in tracks:
        lite = roads.get(t.id)
        if lite is None or lite.v != roads_fit.ROAD_FIT_V:
            status, rn = "", 0     # 旧算法版本的行不算数
        else:
            status, rn = lite.status, lite.n
            done += 1
        s = 1 if status == "ok" else (3 if status == "guess"
                                      else (2 if status else 0))
        rows.append(MapManifestTrack(id=t.id, n=t.n,
                                     d=drivers.get(t.id), c=t.car_id, t=t.date,
                                     s=s, rn=rn if s in (1, 3) else 0, m=t.min))
    return MapManifest(v=MANIFEST_VERSION, tracks=rows, rv=roads_fit.ROAD_FIT_V,
                       rd=done, rt=len(tracks))


def warm(factory: sessionmaker[Session]) -> bool:
    """启动时后台预热 (失败返回 False 由 background 带重试; 首次访问
    也会重试)。"""
    try:
        load_tracks(factory)
        return True
    except (SQLAlchemyError, OSError):
        return False


def _read_disk_cache() -> tuple[int, list[MapTrackMeta]]:
    """读磁盘缓存 (单册 JSON, 见模块头); 版本不符 / 损坏一律当作没有
    (全量重建)。"""
    try:
        with open(cache_file(), encoding="utf-8") as handle:
            obj = json.load(handle)
        if obj["v"] != CACHE_VERSION:
            return -1, []
        tracks = [MapTrackMeta.model_validate(row) for row in obj["tracks"]]
        return int(obj["max_id"]), tracks
    except (OSError, ValueError, TypeError, KeyError, ValidationError):
        return -1, []


def _write_disk_cache(max_id: int, tracks: list[MapTrackMeta]) -> None:
    """落盘 (临时文件 + 原子替换); 失败不影响本次响应。"""
    try:
        path = Path(cache_file())
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = Path(str(path) + ".tmp")
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump({"v": CACHE_VERSION, "max_id": max_id,
                       "tracks": [t.model_dump() for t in tracks]}, handle,
                      ensure_ascii=False)
        os.replace(tmp, path)
    except OSError:
        pass
