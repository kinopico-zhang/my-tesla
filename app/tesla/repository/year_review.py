"""年度回顾聚合 (2026-12-29 新增): 一年的行程/充电一勺烩。

行程度量与行程统计同源 (_trip_rows 取数 + _consumption 电耗 +
_eff_by_car 桩端定标); 充电直接扫 ChargingProcess (列表页的地址/名字
装配这里用不上)。年份口径: 本地年 (库内 UTC 裸时间戳, Python 侧按本地
年分组 —— 与月度统计同款, 免 to_char 方言差异)。
省钱/减排用通用油车基准, 常量单源在这 (改口径只动这里)。"""
from datetime import date, datetime
from datetime import timezone as dt_timezone
from typing import Any, Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from ... import config
from ..models import Address, ChargingProcess
from ..schemas import (YearCharging, YearCompare, YearLongest, YearMonth,
                       YearReview, YearSavings, YearSummary, YearTopPlace)
from .common import fdate, to_local, _clean_addr
from .trips.trip_listing import _consumption, _eff_by_car
from .trips.trip_stats import _trip_rows

FUEL_L_PER_100KM: Final = 8.0    # 对照油车: 同级 B 级车百公里油耗 (L)
FUEL_YUAN_PER_L: Final = 7.5     # 92 号汽油均价 (元/L)
CO2_KG_PER_L: Final = 2.3        # 汽油燃烧排放 (kg CO2/L)
COST_COVERAGE_MIN: Final = 0.9   # 费用卡门槛: 有金额会话占比下限


def _year_bounds(year: int) -> tuple[datetime, datetime]:
    """本地年 [1-1, 次年 1-1) → 库内 UTC 裸时间戳边界 (同 DateRange 换算)。"""
    def utc(y: int) -> datetime:
        return datetime(y, 1, 1).replace(tzinfo=config.LOCAL_TZ).astimezone(
            dt_timezone.utc).replace(tzinfo=None)
    return utc(year), utc(year + 1)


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


def _charging_year(session: Session, year: int,
                   car_id: int | None = None) -> YearCharging:
    """年度充电汇总 + 费用门槛 (按本地年过滤 start_date)。"""
    start, end = _year_bounds(year)
    stmt = select(ChargingProcess).where(
        ChargingProcess.start_date >= start,
        ChargingProcess.start_date < end)
    if car_id is not None:
        stmt = stmt.where(ChargingProcess.car_id == car_id)
    procs = list(session.scalars(stmt).all())
    costs = [float(p.cost) for p in procs if p.cost is not None]
    sessions = len(procs)
    coverage = len(costs) / sessions if sessions else 0.0
    return YearCharging(
        sessions=sessions,
        kwh_added=round(sum(float(p.charge_energy_added or 0.0)
                            for p in procs), 1),
        cost=round(sum(costs), 2) if costs else None,
        cost_sessions=len(costs), cost_coverage=round(coverage, 3),
        show_cost=bool(costs) and coverage >= COST_COVERAGE_MIN)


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


def _longest(rows: list[Any]) -> YearLongest | None:
    """最长单程 (距离 + 起终点 + 日期; 无里程行 = None)。"""
    row = max((r for r in rows if r[0].distance is not None),
              key=lambda r: float(r[0].distance), default=None)
    if row is None:
        return None
    d, s, e = row
    return YearLongest(km=round(float(d.distance), 1), start=_addr_label(s),
                       end=_addr_label(e), date=fdate(d.start_date))


def _top_place(rows: list[Any]) -> YearTopPlace | None:
    """年度最常到访的终点 (常用地点的隐藏/别名不在此过滤, v1 口径)。"""
    ends: dict[str, int] = {}
    for _, _, e in rows:
        if e is not None:
            ends[_addr_label(e)] = ends.get(_addr_label(e), 0) + 1
    top = max(ends.items(), key=lambda kv: kv[1]) if ends else None
    return YearTopPlace(name=top[0], trips=top[1]) if top is not None else None


def _months(session: Session, rows: list[Any]) -> list[YearMonth]:
    """按本地月份的里程/电耗 (最活跃月柱状与电耗冬夏曲线一份数两用)。"""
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
            month=month, km=round(km, 1),
            wh_per_km=round(sum(kwhs) / km * 1000) if kwhs and km else None))
    return months


def _compare(year: int, this: list[Any], prev: list[Any],
             km: float) -> YearCompare | None:
    """与上一年全年直比 (用户拍板: 直比 + 醒目标注, 不做同窗); 上一年无
    数据 = None。"""
    if not prev:
        return None
    first = min(to_local(d.start_date) for d, _, _ in prev).date()
    partial = first > date(year - 1, 1, 2)
    km_prev = sum(float(d.distance) for d, _, _ in prev
                  if d.distance is not None)
    return YearCompare(
        km=round(km, 1), km_prev=round(km_prev, 1), trips=len(this),
        trips_prev=len(prev),
        prev_from=fdate(min(d.start_date for d, _, _ in prev))
        if partial else None, partial=partial)


def _savings(km: float, charging: YearCharging) -> YearSavings | None:
    """省钱/减排 (通用油车基准); 电费走真实账单, 不达标 → saved=None
    (前端整卡隐藏, 2026-12-29 用户口径「缺少金额的就不展示费用」)。"""
    if km <= 0:
        return None
    liters = km / 100 * FUEL_L_PER_100KM
    saved = (round(liters * FUEL_YUAN_PER_L - charging.cost, 1)
             if charging.show_cost and charging.cost is not None else None)
    return YearSavings(fuel_cost=round(liters * FUEL_YUAN_PER_L, 1),
                       saved=saved, co2_kg=round(liters * CO2_KG_PER_L, 1))


def year_review(session: Session, year: int,
                car_id: int | None = None) -> YearReview:
    """年度回顾整卡组 (14 张故事卡的数一次齐)。"""
    grouped = _by_year(session, car_id)
    this = grouped.get(year, [])
    charging = _charging_year(session, year, car_id)
    if not this and charging.sessions == 0:
        return YearReview(
            summary=YearSummary(year=year, km=0.0, trips=0, driving_days=0,
                                kwh=None, wh_per_km=None),
            longest=None, top_place=None, months=[], charging=charging,
            compare=None, savings=None, empty=True)
    km = sum(float(d.distance) for d, _, _ in this if d.distance is not None)
    return YearReview(
        summary=_summary(session, year, this, km),
        longest=_longest(this), top_place=_top_place(this),
        months=_months(session, this), charging=charging,
        compare=_compare(year, this, grouped.get(year - 1, []), km),
        savings=_savings(km, charging), empty=False)
