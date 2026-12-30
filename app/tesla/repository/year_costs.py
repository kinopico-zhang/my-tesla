"""年度回顾的费用域 (2026-12-30 3.18.0 续 17 拆自 year_points, 200 行帽):
充电刺客 (单价最贵的一笔) 与贵站榜 (站均单价 top5)。
口径: ≥5 度门槛 — 小电量笔的摊销单价虚高不算数 (用户点名)。"""
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Address, ChargingProcess
from ..schemas import YearAssassin, YearExpStation
from .common import fdate, _year_bounds
from .year_review import _addr_label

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
        name=_addr_label(addr, True),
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
            name=_addr_label(addr, True),
            price=round(float(cost) / float(kwh), 2),
            kwh=round(float(kwh), 1), cost=round(float(cost), 2)))
    return out
