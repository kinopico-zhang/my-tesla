"""年度轨迹线稿 (足迹卡, 2026-12-29 新增; 同日改画「走过之路」): 一年的
车辙用后台拟合好的路网折线 (DriveRoad.pts, DP 压缩 WGS-84 平铺 JSON),
自有库一程一行 IN 查毫秒级。原始 positions 千万行且无 drive_id 索引,
v6 起全仓不物化坐标 —— 首发版按原始点位 JOIN 全年行程, 1196 段 × 无索引
全表扫, 请求挂死实锤 (3.16.0 续修)。没拟合的行程 (worker 未回填 /
failed / skip) 不画, 与足迹地图同口径。
2026-12-31 续 35 改形: 每程 {pts: 平铺, g: 推断层区间} — 与足迹页
/roads/stream 行同形, 前端照抄足迹页配方 (证实段热力单线 + 推断层灰
虚线, 次数计数只从证实段来); 服务端不再抽稀 (原 30 万预算全年用不到,
显示抽稀在前端 thinFlat 按缩放做)。"""
import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Drive
from .common import _year_bounds
from .map_roads import roads_rows


def year_tracks(session: Session, own: Session, year: int,
                car_id: int | None = None) -> list[dict[str, Any]]:
    """一年的轨迹线稿: 每程 {pts: 走过之路平铺 [lng,lat,...],
    g: 推断层顶点闭区间 [[a,b],...]} (与 /roads/stream 同口径)。"""
    start, end = _year_bounds(year)
    stmt = select(Drive.id).where(
        Drive.end_date.is_not(None),
        Drive.start_date >= start, Drive.start_date < end)
    if car_id is not None:
        stmt = stmt.where(Drive.car_id == car_id)
    ids = [int(i) for i in session.scalars(stmt)]
    if not ids:
        return []
    strokes: list[dict[str, Any]] = []
    for row in roads_rows(own, ids):
        pts = json.loads(row.pts) if row.pts else []
        if len(pts) >= 4:                     # 不足两点的整笔不画 (同足迹页)
            strokes.append({"pts": pts,
                            "g": json.loads(row.gaps or "[]")})
    return strokes
