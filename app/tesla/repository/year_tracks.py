"""年度轨迹线稿 (足迹卡, 2026-12-29 新增): 一年全部已结束行程的轨迹点
下采样。足迹地图的完整渲染要地图引擎/瓦片, 年度卡只要形状 —— 纯 canvas
线稿, 每 drive 一笔 (strokes = [[ [lng, lat], … ], … ])。"""
from typing import Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Drive, Position
from .common import _keep_indices
from .year_review import _year_bounds

YEAR_TRACK_BUDGET: Final = 4000   # 全年总点数预算 (够画形状, 网络上也轻)
YEAR_TRACK_MIN_PER: Final = 4     # 单笔至少留的点数 (更短的整笔保留)


def year_tracks(session: Session, year: int,
                car_id: int | None = None) -> list[list[list[float]]]:
    """一年的轨迹线稿: 按 (drive, 时间) 序取点, 每 drive 一笔下采样。"""
    start, end = _year_bounds(year)
    stmt = (select(Position.drive_id, Position.longitude, Position.latitude)
            .join(Drive, Position.drive_id == Drive.id)
            .where(Drive.end_date.is_not(None),
                   Drive.start_date >= start,
                   Drive.start_date < end)
            .order_by(Position.drive_id, Position.date))
    if car_id is not None:
        stmt = stmt.where(Drive.car_id == car_id)
    strokes: dict[int, list[list[float]]] = {}
    for drive_id, lng, lat in session.execute(stmt).all():
        if drive_id is None or lng is None or lat is None:
            continue
        strokes.setdefault(drive_id, []).append([float(lng), float(lat)])
    per = max(YEAR_TRACK_MIN_PER,
              YEAR_TRACK_BUDGET // max(len(strokes), 1))
    out: list[list[list[float]]] = []
    for pts in strokes.values():
        out.append([pts[i] for i in _keep_indices(len(pts), per)])
    return out
