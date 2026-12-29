"""年度轨迹线稿 (足迹卡, 2026-12-29 新增; 同日改画「走过之路」): 一年的
车辙用后台拟合好的路网折线 (DriveRoad.pts, DP 压缩 WGS-84 平铺 JSON),
自有库一程一行 IN 查毫秒级。原始 positions 千万行且无 drive_id 索引,
v6 起全仓不物化坐标 —— 首发版按原始点位 JOIN 全年行程, 1196 段 × 无索引
全表扫, 请求挂死实锤 (3.16.0 续修)。没拟合的行程 (worker 未回填 /
failed / skip) 不画, 与足迹地图同口径。"""
import json
from typing import Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Drive
from .common import _keep_indices
from .map_roads import roads_rows
from .year_review import _year_bounds

YEAR_TRACK_BUDGET: Final = 4000   # 全年总点数预算 (够画形状, 载荷也轻)
YEAR_TRACK_MIN_PER: Final = 4     # 单笔至少留的点数 (更短的整笔保留)


def year_tracks(session: Session, own: Session, year: int,
                car_id: int | None = None) -> list[list[list[float]]]:
    """一年的轨迹线稿: 每程一笔 (走过之路几何), [[ [lng, lat], …], …]。"""
    start, end = _year_bounds(year)
    stmt = select(Drive.id).where(
        Drive.end_date.is_not(None),
        Drive.start_date >= start, Drive.start_date < end)
    if car_id is not None:
        stmt = stmt.where(Drive.car_id == car_id)
    ids = [int(i) for i in session.scalars(stmt)]
    if not ids:
        return []
    rows = roads_rows(own, ids)
    per = max(YEAR_TRACK_MIN_PER,
              YEAR_TRACK_BUDGET // max(len(rows), 1))
    strokes: list[list[list[float]]] = []
    for row in rows:
        flat = json.loads(row.pts) if row.pts else []
        pairs = [[flat[i], flat[i + 1]]
                 for i in range(0, len(flat) - 1, 2)]
        if len(pairs) < 2:
            continue
        keep = _keep_indices(len(pairs), per)
        strokes.append([pairs[i] for i in keep])
    return strokes
