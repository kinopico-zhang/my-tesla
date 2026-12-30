"""年度回顾聚合 (2026-12-29 新增; 2026-12-30 3.17.0 拆两半): 这半管
总览/最长一程(带路线)/常去地点/逐月/同比 —— 行程度量与行程统计同源
(_trip_rows 取数 + _consumption 电耗 + _eff_by_car 桩端定标); 充电域
与散点/点位在 year_points (那边还要 own 库的走过之路)。
年份口径: 本地年 (库内 UTC 裸时间戳, Python 侧按本地年分组 —— 与月度
统计同款, 免 to_char 方言差异)。"""
import json
from datetime import date
from typing import Any, Final

from sqlalchemy.orm import Session

from ..models import Address
from ..schemas import (YearCompare, YearEdgeTrip, YearLongest, YearMonth,
                       YearPlace, YearSummary)
from .common import fdate, to_local, _clean_addr, _keep_pairs
from .map_roads import roads_rows
from .trips.trip_listing import _consumption, _eff_by_car
from .trips.trip_stats import _trip_rows

LONGEST_ROUTE_PER: Final = 400    # 最长一程路线线稿的点数上限
TOP_PLACES: Final = 5             # 常到访地点条数


def _addr_label(addr: Address | None) -> str:
    """地址给年度卡看的形态: 短名优先, 没有走清洗链 (与行程列表兜底同款)。"""
    if addr is None:
        return "未知位置"
    return addr.name or _clean_addr(addr.display_name)


def _by_year(session: Session,
             car_id: int | None = None) -> dict[int, list[Any]]:
    """全部已结束行程按本地年分组 (对比要上一年, 一次全分好)。"""
    grouped: dict[int, list[Any]] = {}
    for row in _trip_rows(session, car_id):
        grouped.setdefault(to_local(row[0].start_date).year, []).append(row)
    return grouped


def _summary(session: Session, year: int, rows: list[Any],
             km: float) -> YearSummary:
    """年度总览: 次数/里程/开车天数/电耗 (口径与行程统计汇总同源)。"""
    effs = _eff_by_car(session, {d.car_id for d, _, _ in rows})
    kwhs = [k for d, _, _ in rows
            if (k := _consumption(d, effs.get(d.car_id))[0]) is not None]
    total_kwh = round(sum(kwhs), 1) if kwhs else None
    days = {to_local(d.start_date).date() for d, _, _ in rows}
    return YearSummary(
        year=year, km=round(km, 1), trips=len(rows),
        driving_days=len(days), kwh=total_kwh,
        wh_per_km=(round(total_kwh / km * 1000)
                   if total_kwh is not None and km else None))


def _longest(own: Session, rows: list[Any]) -> YearLongest | None:
    """最长单程 + 路线线稿: 几何取走过之路 (DriveRoad.pts, 一程一行
    点查毫秒级; 没拟合/没行 = 空线, 文字照出)。"""
    row = max((r for r in rows if r[0].distance is not None),
              key=lambda r: float(r[0].distance), default=None)
    if row is None:
        return None
    d, s, e = row
    pairs: list[list[float]] = []
    for road in roads_rows(own, [int(d.id)]):
        pairs = _keep_pairs(json.loads(road.pts) if road.pts else [],
                            LONGEST_ROUTE_PER)
    return YearLongest(km=round(float(d.distance), 1), start=_addr_label(s),
                       end=_addr_label(e), date=fdate(d.start_date),
                       route=pairs)


def _edge_trip(own: Session, row: Any | None,
               use_arrival: bool) -> YearEdgeTrip | None:
    """极值行程卡 (最晚到达 / 最早出发, 3.19.0): 标题时刻取到达或出发,
    路线线稿与最长一程同口径 (走过之路, 没拟合 = 空线文字照出)。"""
    if row is None:
        return None
    d, s, e = row
    pairs: list[list[float]] = []
    for road in roads_rows(own, [int(d.id)]):
        pairs = _keep_pairs(json.loads(road.pts) if road.pts else [],
                            LONGEST_ROUTE_PER)
    moment = to_local(d.end_date if use_arrival else d.start_date)
    return YearEdgeTrip(km=round(float(d.distance or 0.0), 1),
                        start=_addr_label(s), end=_addr_label(e),
                        date=fdate(d.start_date),
                        time=moment.strftime("%H:%M") if moment else "—",
                        route=pairs)


def _latest_row(rows: list[Any]) -> Any | None:
    """到得最晚的一程 (按本地当日到达时刻取最大)。"""
    def key(row: Any) -> int:
        d = row[0].end_date
        lt = to_local(d) if d else None
        return lt.hour * 60 + lt.minute if lt else -1
    return max(rows, key=key, default=None)


def _earliest_row(rows: list[Any]) -> Any | None:
    """出发最早的一程 (按本地当日出发时刻取最小)。"""
    def key(row: Any) -> int:
        lt = to_local(row[0].start_date)
        return lt.hour * 60 + lt.minute
    return min(rows, key=key, default=None)


def _places(rows: list[Any]) -> list[YearPlace]:
    """常到访地点 top5 (终点次数; 隐藏/别名口径与 v1 同: 不在此过滤)。"""
    ends: dict[int, Any] = {}
    for _, _, e in rows:
        if e is not None:
            ends[e.id] = e
    counted: dict[int, int] = {}
    for _, _, e in rows:
        if e is not None:
            counted[e.id] = counted.get(e.id, 0) + 1
    top = sorted(counted.items(), key=lambda kv: -kv[1])[:TOP_PLACES]
    out: list[YearPlace] = []
    for aid, n in top:
        addr = ends[aid]
        lat = float(addr.latitude) if addr.latitude is not None else None
        lng = float(addr.longitude) if addr.longitude is not None else None
        out.append(YearPlace(name=_addr_label(addr), trips=n,
                             lat=lat, lng=lng))
    return out


def _months(session: Session, rows: list[Any]) -> list[YearMonth]:
    """按本地月份的里程/次数/电耗 (次数柱 + 里程柱 + 能耗柱共用)。"""
    effs = _eff_by_car(session, {d.car_id for d, _, _ in rows})
    by_month: dict[str, list[Any]] = {}
    for d, _, _ in rows:
        by_month.setdefault(to_local(d.start_date).strftime("%Y-%m"),
                            []).append(d)
    months = []
    for month, group in sorted(by_month.items()):
        kwhs = [k for d in group
                if (k := _consumption(d, effs.get(d.car_id))[0]) is not None]
        km = sum(float(d.distance) for d in group if d.distance is not None)
        months.append(YearMonth(
            month=month, km=round(km, 1), trips=len(group),
            kwh=round(sum(kwhs), 1) if kwhs else None,
            wh_per_km=round(sum(kwhs) / km * 1000) if kwhs and km else None))
    return months


def _compare(year: int, this: list[Any], prev: list[Any],
             months: list[Any], prev_months: list[Any]) -> YearCompare | None:
    """与上一年全年直比 (用户拍板: 直比 + 醒目标注); 上一年无数据 = None。"""
    if not prev:
        return None
    first = min(to_local(d.start_date) for d, _, _ in prev).date()
    partial = first > date(year - 1, 1, 2)
    km_prev = sum(float(d.distance) for d, _, _ in prev
                  if d.distance is not None)
    return YearCompare(
        km=round(sum(m.km for m in months), 1), km_prev=round(km_prev, 1),
        trips=len(this), trips_prev=len(prev),
        prev_from=fdate(min(d.start_date for d, _, _ in prev))
        if partial else None, partial=partial, prev_months=prev_months)
