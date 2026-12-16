"""足迹地图: 轨迹元数据 (增量) 与清单组装

本模块只管 map 域的查询与组装; 通用时间/参数工具在 common.py。
渲染用几何走 drive_roads (走过之路); 这里只供清单要的元数据 ——
2026-11-17 起原始坐标不再服务端物化 (清单之外无消费者, 详见
query_track_metas 注释)。
"""
from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from ..models import Drive, Position
from .charging import _range_conditions
from .trips import _driver_condition
from .common import DateRange, fdate
from ..schemas import MapSummary, MapTrackMeta


def map_summary(session: Session, own: Session, date_range: DateRange | None,
                driver_id: int | None = None,
                car_id: int | None = None) -> MapSummary:
    """地图页汇总: 行程数 / 总里程 / 总时长 / 起止日期; 驾驶员/车辆同轨迹口径。"""
    conds: list[ColumnElement[bool]] = [Drive.distance.is_not(None)]
    conds += _range_conditions(Drive.start_date, date_range)
    if driver_id is not None:
        conds.append(_driver_condition(own, driver_id))
    if car_id is not None:
        conds.append(Drive.car_id == car_id)
    count, distance, duration, first, last = session.execute(
        select(func.count(), func.coalesce(func.sum(Drive.distance), 0.0),
               func.coalesce(func.sum(Drive.duration_min), 0),
               func.min(Drive.start_date), func.max(Drive.start_date))
        .where(*conds)).one()
    return MapSummary(
        drives=int(count), distance_km=round(float(distance or 0.0), 1),
        duration_min=int(duration or 0),
        first_date=fdate(first) if first else None,
        last_date=fdate(last) if last else None)


def drive_max_id(session: Session) -> int:
    """drives 表当前最大有效行程 id (全量轨迹缓存的增量水位)。"""
    return int(session.scalar(
        select(func.max(Drive.id)).where(Drive.distance.is_not(None))) or 0)


def query_track_metas(session: Session, after_id: int) -> list[MapTrackMeta]:
    """轨迹元数据增量查询: id > after_id 的有效行程 (distance 非空) 的
    id / 车 / 日期 / 里程 / 时长 / 点数, 按行程开始时间升序。

    v6 起缓存与内存只驻元数据 (清单端点是唯一消费者, 原始坐标点自
    轨迹流端点退役后无消费者): 点数 COUNT 直取, 不再物化千万级坐标 ——
    老的全量物化在小内存机器上是 945MB 的驻留负担。少于 2 个点的段
    丢弃 (与全量时代同口径)。"""
    stmt = (select(Drive.id, Drive.car_id, Drive.start_date, Drive.distance,
                   Drive.duration_min, func.count(Position.id))
            .join(Position, Position.drive_id == Drive.id)
            .where(Drive.distance.is_not(None), Drive.id > after_id)
            .group_by(Drive.id)
            .order_by(Drive.start_date))
    rows = session.execute(stmt).all()
    return [MapTrackMeta(id=drive_id, car_id=car_id, date=fdate(start_date),
                         km=round(float(distance), 1) if distance else 0.0,
                         min=duration_min, n=int(points))
            for drive_id, car_id, start_date, distance, duration_min, points
            in rows if points >= 2]
