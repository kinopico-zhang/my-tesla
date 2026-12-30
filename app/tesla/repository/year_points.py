"""年度回顾聚合的另一半 (2026-12-30 3.17.0 拆出): 充电汇总 / 温度·电耗
散点 / 充电点位 + 整卡组组装。trip 侧的汇总/最长/地点/逐月/同比在
year_review.py, 两半都从那边的本地年口径走。
散点: 每一程一个点 (横坐标气温 drives.outside_temp_avg, 纵坐标该程平均
电耗 Wh/km —— 2026-12-30 用户点名「横坐标是温度, 纵坐标是电耗」)。"""
from typing import Any, Final

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Address, Charge, ChargingProcess
from ..schemas import (YearAssassin, YearBattery, YearChargePoint,
                       YearCharging, YearExpStation, YearReview,
                       YearSuperStation, YearSummary)
from .charging import battery_health
from .common import fdate, _year_bounds
from .year_review import (_addr_label, _by_year, _longest, _months,
                          _places, _summary)

TOP_CHARGE_POINTS: Final = 12    # 充电位图取的地点数


def _charging_year(session: Session, year: int,
                   car_id: int | None = None) -> YearCharging:
    """年度充电汇总 (按本地年过滤 start_date; 费用口径 3.17.0 退役)。"""
    start, end = _year_bounds(year)
    stmt = select(ChargingProcess).where(
        ChargingProcess.start_date >= start,
        ChargingProcess.start_date < end)
    if car_id is not None:
        stmt = stmt.where(ChargingProcess.car_id == car_id)
    procs = list(session.scalars(stmt).all())
    costs = [float(p.cost) for p in procs if p.cost is not None]
    return YearCharging(
        sessions=len(procs),
        kwh_added=round(sum(float(p.charge_energy_added or 0.0)
                            for p in procs), 1),
        cost=round(sum(costs), 2) if costs else None,
        cost_sessions=len(costs))


def _charge_points(session: Session, year: int,
                   car_id: int | None = None) -> list[YearChargePoint]:
    """充电点位 (按次数降序 top): 地图圆径 ∝ 次数; 没坐标的如实 None。"""
    start, end = _year_bounds(year)
    stmt = (select(ChargingProcess.address_id,
                   ChargingProcess.charge_energy_added)
            .where(ChargingProcess.start_date >= start,
                   ChargingProcess.start_date < end))
    if car_id is not None:
        stmt = stmt.where(ChargingProcess.car_id == car_id)
    grouped: dict[int, dict[str, float]] = {}
    for aid, kwh in session.execute(stmt).all():
        if aid is None:
            continue
        g = grouped.setdefault(aid, {"n": 0.0, "kwh": 0.0})
        g["n"] += 1
        g["kwh"] += float(kwh or 0.0)
    if not grouped:
        return []
    addrs = {a.id: a for a in session.scalars(
        select(Address).where(Address.id.in_(grouped))).all()}
    top = sorted(grouped.items(), key=lambda kv: -kv[1]["n"])[:TOP_CHARGE_POINTS]
    out = []
    for aid, g in top:
        addr = addrs.get(aid)
        lat = float(addr.latitude) if addr is not None and \
            addr.latitude is not None else None
        lng = float(addr.longitude) if addr is not None and \
            addr.longitude is not None else None
        out.append(YearChargePoint(
            name=_addr_label(addr), sessions=int(g["n"]),
            kwh=round(g["kwh"], 1), lat=lat, lng=lng))
    return out


def _battery(session: Session, year: int,
             car_id: int | None = None) -> YearBattery | None:
    """电池健康年卡 (3.18.0 续 7): 满电续航日采样按本地年筛, ≥2 点成卡;
    抽稀到 ≤60 点 (曲线够看, 载荷轻)。口径与电池健康页同源。"""
    series = battery_health(session, car_id).series
    pts = [p for p in series if p.day.startswith(str(year))]
    if len(pts) < 2:
        return None
    start_km, end_km = pts[0].range_km, pts[-1].range_km
    step = max(1, len(pts) // 60)
    sampled = pts[::step]
    if sampled[-1] is not pts[-1]:
        sampled.append(pts[-1])
    return YearBattery(
        points=[[p.day, round(p.range_km, 1)] for p in sampled],
        start_km=round(start_km, 1), end_km=round(end_km, 1),
        drop_pct=(round((start_km - end_km) / start_km * 100, 2)
                  if start_km else 0.0))


def _super_stations(session: Session, year: int,
                    car_id: int | None = None) -> list[YearSuperStation]:
    """常去的特斯拉超充站 top 榜 (3.18.0 续 11: 柱状图数据, 不带地图):
    按地址数 Tesla 品牌快充的会话数, 取前 5; 没有超充会话 = 空表。"""
    start, end = _year_bounds(year)
    conds: list[Any] = [ChargingProcess.start_date >= start,
                        ChargingProcess.start_date < end,
                        ChargingProcess.address_id.is_not(None),
                        Charge.fast_charger_brand == "Tesla"]
    if car_id is not None:
        conds.append(ChargingProcess.car_id == car_id)
    stmt = (select(ChargingProcess.address_id,
                   func.count(func.distinct(ChargingProcess.id)))
            .join(Charge, Charge.charging_process_id == ChargingProcess.id)
            .where(*conds)
            .group_by(ChargingProcess.address_id)
            .order_by(func.count(func.distinct(ChargingProcess.id)).desc())
            .limit(5))
    out = []
    for aid, n in session.execute(stmt).all():
        if aid is None:
            continue
        addr = session.get(Address, int(aid))
        out.append(YearSuperStation(
            name=_addr_label(addr), sessions=int(n),
            lat=float(addr.latitude) if addr is not None
            and addr.latitude is not None else None,
            lng=float(addr.longitude) if addr is not None
            and addr.longitude is not None else None))
    return out


def _assassin(session: Session, year: int,
              car_id: int | None = None) -> YearAssassin | None:
    """充电刺客 (3.18.0 续 13): 单价最贵的一笔 (≥5 度才评); 没账单 = 无刺客。"""
    start, end = _year_bounds(year)
    conds: list[Any] = [ChargingProcess.start_date >= start,
                        ChargingProcess.start_date < end,
                        ChargingProcess.cost.is_not(None),
                        ChargingProcess.charge_energy_added >= 5.0]
    if car_id is not None:
        conds.append(ChargingProcess.car_id == car_id)
    row = session.execute(
        select(ChargingProcess)
        .where(*conds)
        .order_by((ChargingProcess.cost
                   / func.nullif(ChargingProcess.charge_energy_added, 0)).desc())
        .limit(1)).scalar_one_or_none()
    if (row is None or not row.charge_energy_added
            or row.cost is None):
        return None
    addr = session.get(Address, int(row.address_id or 0))
    return YearAssassin(
        name=_addr_label(addr),
        price=round(float(row.cost) / float(row.charge_energy_added), 2),
        kwh=round(float(row.charge_energy_added), 1),
        cost=round(float(row.cost), 2), date=fdate(row.start_date))


def _expensive_stations(session: Session, year: int,
                        car_id: int | None = None) -> list[YearExpStation]:
    """单价最贵的充电站 top5 (3.18.0 续 15): 站点均价 = Σ费用 ÷ Σ电量,
    总电量 ≥5 度门槛; 没账单 = 空表。"""
    start, end = _year_bounds(year)
    conds: list[Any] = [ChargingProcess.start_date >= start,
                        ChargingProcess.start_date < end,
                        ChargingProcess.address_id.is_not(None),
                        ChargingProcess.cost.is_not(None)]
    if car_id is not None:
        conds.append(ChargingProcess.car_id == car_id)
    stmt = (select(ChargingProcess.address_id,
                   func.sum(ChargingProcess.cost),
                   func.sum(ChargingProcess.charge_energy_added))
            .where(*conds)
            .group_by(ChargingProcess.address_id)
            .having(func.sum(ChargingProcess.charge_energy_added) >= 5.0)
            .order_by((func.sum(ChargingProcess.cost)
                       / func.sum(ChargingProcess.charge_energy_added)).desc())
            .limit(5))
    out = []
    for aid, cost, kwh in session.execute(stmt).all():
        if aid is None or not cost or not kwh:
            continue
        addr = session.get(Address, int(aid))
        out.append(YearExpStation(
            name=_addr_label(addr),
            price=round(float(cost) / float(kwh), 2),
            kwh=round(float(kwh), 1), cost=round(float(cost), 2)))
    return out


def year_review(session: Session, own: Session, year: int,
                car_id: int | None = None) -> YearReview:
    """年度回顾整卡组 (故事流一次拉全; 散点/点位/充电在这, 其余在
    year_review.py 的各 builder)。"""
    grouped = _by_year(session, car_id)
    this = grouped.get(year, [])
    charging = _charging_year(session, year, car_id)
    if not this and charging.sessions == 0:
        return YearReview(
            summary=YearSummary(year=year, km=0.0, trips=0, driving_days=0,
                                kwh=None, wh_per_km=None),
            longest=None, places=[], months=[], charging=charging,
            battery=None, superchargers=[], assassin=None,
            expensive_stations=[],
            charge_points=[], empty=True)
    km = sum(float(d.distance) for d, _, _ in this if d.distance is not None)
    months = _months(session, this)
    return YearReview(
        summary=_summary(session, year, this, km),
        longest=_longest(own, this),
        places=_places(this),
        months=months,
        charging=charging,
        battery=_battery(session, year, car_id),
        superchargers=_super_stations(session, year, car_id),
        assassin=_assassin(session, year, car_id),
        expensive_stations=_expensive_stations(session, year, car_id),
        charge_points=_charge_points(session, year, car_id),
        empty=False)
