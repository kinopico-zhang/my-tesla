"""年度回顾聚合 (2026-12-29 新增; 2026-12-30 3.17.0 拆两半): 这半管
总览/最长一程(带路线)/常去地点/逐月/同比 —— 行程度量与行程统计同源
(_trip_rows 取数 + _consumption 电耗 + _eff_by_car 桩端定标); 充电域
与散点/点位在 year_points (那边还要 own 库的走过之路)。
年份口径: 本地年 (库内 UTC 裸时间戳, Python 侧按本地年分组 —— 与月度
统计同款, 免 to_char 方言差异)。"""
import json
import re
from typing import Any, Final

from sqlalchemy.orm import Session

from ..models import Address
from ..schemas import (YearLongest, YearMonth, YearPlace, YearStayPlace,
                       YearSummary)
from .common import fdate, to_local, _clean_addr, _keep_pairs
from .map_roads import roads_rows
from .trips.trip_listing import _consumption, _eff_by_car
from .trips.trip_stats import _trip_rows

LONGEST_ROUTE_PER: Final = 400    # 最长一程路线线稿的点数上限
TOP_PLACES: Final = 5             # 常到访地点条数


def _addr_label(addr: Address | None, with_city: bool = False) -> str:
    """地址给年度卡看的形态: 短名优先, 没有走清洗链 (与行程列表兜底同款)。
    with_city (3.18.0 续 25, 用户点名「每个站前面加上 xx市」): 站名前拼
    城市前缀。city 列混着市/区/县/镇 (TeslaMate 地址库如实存, 海珠区/
    香洲区/曼旦村都有 —— 续 28 用户实锤「海珠区市」不可能): 只认市级
    (以市尾的如 衡阳市/广州市 原样用; 其他一律不当前缀拼, 免得闹
    「区市」笑话)。"""
    if addr is None:
        return "未知位置"
    name = addr.name or _clean_addr(addr.display_name)
    if not with_city:
        return name
    city = (addr.city or "").strip()
    if not city.endswith("市"):
        return name    # 区/县/镇/村: 不当城市拼 (宁缺毋滥)
    return f"{city}·{name}"


def _addr_short(addr: Address | None) -> str:
    """地址截短版 (3.18.0 续 33, 用户点名「xx省就不需要了, 就写到
    xx市就行了」): 长地址链 (广东省深圳市龙华区福城街道竹村) 只留
    市级 + POI 名 (深圳市·竹村); 短名有就直用。"""
    if addr is None:
        return "未知位置"
    if addr.name:
        return addr.name
    chain = _clean_addr(addr.display_name)
    # 从链里找市级 (含「市」的段) 和 POI (末段)
    parts = chain.split("市")
    if len(parts) > 1:
        city = parts[0] + "市"          # 首个市级前的省 + 市
        poi = parts[-1].strip()         # 市级后的所有内容去掉区县街道
        # poi 可能还是长 (龙华区福城街道竹村) — 只留末 2 段
        segs = [s for s in re.split(r"[区县街道镇]", poi) if s]
        if len(segs) > 2:
            poi = segs[-2] + segs[-1]
        if poi:
            return f"{city}·{poi}"
    return chain[:20]    # 兜底: 截前 20 字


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
    dates = sorted(days)
    data_days = (dates[-1] - dates[0]).days + 1 if len(dates) > 1 else len(dates)
    return YearSummary(
        year=year, km=round(km, 1), trips=len(rows),
        driving_days=len(days), data_days=data_days, kwh=total_kwh,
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


def _stays(rows: list[Any]) -> list[YearStayPlace]:
    """待得最久的地方 top5 (3.18.0 续 30, 用户点名「按停车时间来算」):
    停留 = 到达 (上一程终点) 到再次出发的间隔, 按地址短名累计; 只算
    年内相邻程 (跨年首尾不计), 下一程起点 ≠ 上一程终点 (挪去别处) 不算。"""
    dwell: dict[str, int] = {}
    coords: dict[str, tuple[float | None, float | None]] = {}
    for i in range(len(rows) - 1):
        cur, nxt = rows[i], rows[i + 1]        # rows 按出发时间升序
        if cur[0].end_date is None or cur[2] is None or nxt[1] is None:
            continue
        if _addr_label(cur[2]) != _addr_label(nxt[1]):
            continue
        gap = (nxt[0].start_date - cur[0].end_date).total_seconds() / 60
        if gap > 0:
            name = _addr_short(cur[2])
            dwell[name] = dwell.get(name, 0) + int(gap)
            if name not in coords:
                coords[name] = (
                    float(cur[2].latitude) if cur[2].latitude is not None else None,
                    float(cur[2].longitude) if cur[2].longitude is not None else None)
    top = sorted(dwell.items(), key=lambda kv: -kv[1])[:5]
    return [YearStayPlace(name=n, minutes=m,
                          lat=coords.get(n, (None, None))[0],
                          lng=coords.get(n, (None, None))[1])
            for n, m in top]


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
