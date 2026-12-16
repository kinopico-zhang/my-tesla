"""足迹地图 API: 汇总/清单/走过之路流/诊断 (全量轨迹缓存与清单由
tracks_cache 提供; 2026-09-29 起前端只画走过的路, 原始轨迹流端点退役)。"""
import json
from collections.abc import Iterator

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from ... import database
from .. import (map_providers, place_worker, repository, roads_worker,
                settings_map_store, settings_store, tracks_cache)
from ..roads_amap import AmapError, AmapQuota
from ..roads_fit import ROAD_FIT_V
from ..schemas import (AmapConfig, AmapKeyTest, AmapKeyTestIn, MapManifest,
                       MapSummary, RoadStreamRow, RoadsStatus)
from ...schemas import OkResponse
from ._common import date_range_or_400


mapapi = APIRouter(prefix="/tesla/map/api")

STREAM_MAX_IDS = 200   # stream 单次最多条数 (客户端 ~50 一批)


# ---------------------------------------------------------------- 足迹地图 API

@mapapi.get("/config")
def map_config(own: Session = Depends(database.get_own_db)) -> AmapConfig:
    """地图前端配置: 服务商 (2026-12-16 复活, 高德/百度二选一) + 高德
    Key/安全码 + 百度浏览器端 AK; 设置页可改 (存自有库, env 不是通道),
    每次现读, 改完刷新页面即生效。地图样式已退役 (2026-10-05「不允许
    用户选择」), 固定幻影黑住前端引擎层。"""
    key, code = settings_map_store.amap_values(own)
    js_ak, _server = settings_map_store.baidu_values(own)
    return AmapConfig(amap_key=key, security_code=code,
                      provider=map_providers.active(own),
                      baidu_js_ak=js_ak)


@mapapi.get("/summary")
def get_map_summary(
        frm: str | None = Query(None, alias="from"), to: str | None = None,
        driver_id: int | None = Query(None), car_id: int | None = Query(None),
        db: Session = Depends(database.get_db),
        own: Session = Depends(database.get_own_db)) -> MapSummary:
    """地图页汇总: 行程数 / 总里程 / 总时长 / 起止日期, 可按驾驶员/车辆过滤。"""
    return repository.map_summary(db, own, date_range_or_400(frm, to),
                                  driver_id, car_id)


@mapapi.get("/tracks/manifest")
def get_tracks_manifest(
        own: Session = Depends(database.get_own_db)) -> MapManifest:
    """全量轨迹清单 (每次打开足迹地图现拉): 每条 {id, 点数 n, 驾驶员 d,
    车 c, 日期 t}。客户端拿它对账浏览器本地库 —— 缺的/n 不符的重下,
    多余的删掉; 时间/车辆/驾驶员筛选也按清单在本地做, 不再按筛选请求。"""
    return tracks_cache.build_manifest(
        tracks_cache.load_tracks(database.session_factory()), own)


@mapapi.get("/roads/stream")
def get_roads_stream(
        ids: str,
        own: Session = Depends(database.get_own_db)) -> StreamingResponse:
    """按 ids 批回「走过之路」: NDJSON 一行一条, 只回有几何的行 (ok=证实
    / guess=推断; failed/skip 没有路可画)。故意不挂 ETag: drive_roads 是
    upsert 语义 (worker 随时补新行), ETag 的内容不变前提不成立 ——
    IndexedDB 对账 (清单 rn) 本身就是缓存层。"""
    try:
        wanted = {int(x) for x in ids.split(",") if x.strip()}
    except ValueError:
        raise HTTPException(400, "ids 格式错误") from None
    if len(wanted) > STREAM_MAX_IDS:
        raise HTTPException(400, f"一次最多 {STREAM_MAX_IDS} 条")
    rows = repository.roads_rows(own, sorted(wanted))

    def lines() -> Iterator[str]:
        for row in rows:
            yield RoadStreamRow(
                id=row.drive_id, n=row.n, km=row.km,
                pts=json.loads(row.pts or "[]"),
                g=json.loads(row.gaps or "[]")).model_dump_json() + "\n"

    return StreamingResponse(lines(), media_type="application/x-ndjson")


@mapapi.get("/roads/tick")
def roads_tick() -> OkResponse:
    """踢一脚高德后台 worker (设置页存 Web 服务 key 后调): 拟合 (道路) +
    地点命名两个都叫醒; worker 没起也不算错。"""
    roads_worker.nudge()
    place_worker.nudge()
    return OkResponse(ok=True)


@mapapi.get("/roads/status")
def roads_status(
        db: Session = Depends(database.get_db),
        own: Session = Depends(database.get_own_db)) -> RoadsStatus:
    """道路构造进度 (足迹地图「正在构造数据」蒙版轮询): done/total 与
    worker 待办同口径, 首回回填清空 (含放弃收尾) 后 initial_done 置位。
    故意不挂缓存头 —— worker 随时落新行, 前端轮询带时间戳参数破缓存。"""
    done, total = repository.roads_progress(db, own, ROAD_FIT_V)
    return RoadsStatus(done=done, total=total,
                       initial_done=settings_store.roads_initial_done_value(own))


@mapapi.post("/web-key-test")
def map_web_key_test(payload: AmapKeyTestIn | None = None,
                     own: Session = Depends(database.get_own_db)) -> AmapKeyTest:
    """设置页「测试」钮 (2026-10-06 用户点名「添加两个测试按钮」+ 同日追点
    「只有测试正常才能保存」): 测 POST 来的候选 Web 服务 Key (空 body = 测
    现值), 打一次逆地理回真伪 —— 前端测的正是框里刚填的那把, 通过才解锁
    保存, 错 Key 存不进去。配额/并发限流只发生在有效 Key 上 (无效 Key 高德
    回 10001), 报「有效但限流」不算失败; 网络不通是真伪未知, 算不过。"""
    provider = map_providers.normalize(
        payload.provider if payload and payload.provider.strip() else
        map_providers.active(own))
    key = (payload.key.strip() if payload and payload.key.strip()
           else map_providers.server_key(own, provider))
    if not key:
        return AmapKeyTest(
            ok=False,
            detail=f"还没填{map_providers.provider_name(provider)}的服务端 Key")
    client = map_providers.make_client(provider, key, timeout=8.0)   # 钮 8s
    try:
        client.regeo(114.05, 22.55)         # 深圳市民中心 (客户端内换坐标系)
    except AmapQuota as exc:
        return AmapKeyTest(
            ok=True,
            detail=f"Key 有效, 但{map_providers.provider_name(provider)}"
                   f"限流/配额: {exc}")
    except AmapError as exc:
        return AmapKeyTest(ok=False, detail=str(exc))
    except httpx.HTTPError as exc:          # 连不上/超时: Key 真伪未知
        return AmapKeyTest(ok=False, detail=f"网络调用失败: {type(exc).__name__}")
    finally:
        client.close()
    return AmapKeyTest(ok=True, detail="正常")


@mapapi.post("/diag")
async def map_diag(request: Request) -> OkResponse:
    """浏览器端诊断上报 (排查地图加载问题), 只写日志不落库 (原文照录)。"""
    raw = (await request.body()).decode("utf-8", "replace")
    print(f"MAPDIAG {raw[:800]}", flush=True)
    return OkResponse(ok=True)
