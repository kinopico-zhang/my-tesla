"""年度回顾 API 测试 (2026-12-29 新增; 2026-12-30 3.17.0 改版跟调):
年聚合口径 / 逐月次数 / 同比双柱数据 / 最长一程路线 / 常去地点 /
温度·电耗散点 / 充电点位 / 空态 / 默认年 / 轨迹线稿 (走过之路口径,
2026-12-29 续批改道)。费用/省钱口径 3.17.0 随卡退役, 不再断言。"""
from datetime import datetime, timezone

import pytest

from app.tesla.models import Address, DriveRoad
from app.tesla.repository import to_local
from app.tesla.routers import year_review as yr_router
from tests.seed_factories import (seed_addresses, seed_car, seed_charging,
                                  seed_drive)

REVIEW = "/tesla/yearreview/api/review"
TRACKS = "/tesla/yearreview/api/tracks"


@pytest.fixture(autouse=True)
def _clear_cache():
    """路由按 (year, car_id) 进程内缓存, 跨用例会串台 (tmp 库一年一键), 清掉。"""
    yr_router._review_cache.clear()
    yr_router._tracks_cache.clear()


def _seed_2026(db, owndb):
    """2026: 三笔行程 (两天, 最长 100km, 1→2 地址) + 定标充电 + 路网行。"""
    import json
    seed_car(db)
    seed_addresses(db)
    db.add(Address(id=3, name="天玑公馆", city="深圳市",
                   display_name="广东省深圳市南山区",
                   latitude=22.53, longitude=113.93))
    db.commit()
    seed_drive(db, id=11, start_date=datetime(2026, 3, 1, 1, 0),
               end_date=datetime(2026, 3, 1, 2, 0), distance=42.5,
               start_rated_range_km=330.0, end_rated_range_km=287.5)
    seed_drive(db, id=12, start_date=datetime(2026, 7, 2, 1, 0),
               end_date=datetime(2026, 7, 2, 2, 30), distance=100.0,
               start_address_id=2, end_address_id=3)
    seed_drive(db, id=13, start_date=datetime(2026, 7, 2, 12, 0),
               end_date=datetime(2026, 7, 2, 12, 20), distance=7.5,
)
    seed_charging(db, start_date=datetime(2026, 6, 1, 10, 0), cost=30.0)
    seed_charging(db, id=2, start_date=datetime(2026, 8, 1, 10, 0), cost=None)
    # 超充采样 (brand=Tesla): 两个充电过程各一条 → 超充最爱 = 地址 1 ×2
    from tests.seed_factories import seed_charge
    seed_charge(db, 1, date=datetime(2026, 6, 1, 11, 0))
    seed_charge(db, 2, date=datetime(2026, 8, 1, 11, 0))
    owndb.add(DriveRoad(
        drive_id=12, status="ok", v=3, n=10, km=100.0,
        pts=json.dumps([114.0, 22.5, 114.5, 22.6, 115.0, 22.7])))
    owndb.commit()


def test_year_review_cards(db, owndb, auth):
    """整卡组口径: 汇总/逐月 (次数+里程)/最长 (含路线)/地点/散点/同比。"""
    _seed_2026(db, owndb)
    seed_drive(db, id=21, start_date=datetime(2025, 4, 1, 1, 0),
               end_date=datetime(2025, 4, 1, 1, 30), distance=10.0)  # 上一年
    r = auth.get(f"{REVIEW}?year=2026").json()
    s = r["summary"]
    assert s["year"] == 2026 and s["km"] == 150.0 and s["trips"] == 3
    assert s["driving_days"] == 2               # 3-1 与 7-2 两天
    assert s["data_days"] == 124               # 3-1 到 7-2 跨度
    assert s["kwh"] is not None and s["wh_per_km"] is not None   # 定标可算
    assert r["empty"] is False
    assert r["charging"] == {"sessions": 2, "kwh_added": 90.0,
                             "cost": 30.0, "cost_sessions": 1}
    # 最长单程: 100km + 路线线稿 (走过之路几何, 首末保真)
    lo = r["longest"]
    assert (lo["km"], lo["start"], lo["end"], lo["date"]) == \
        (100.0, "长安镇", "天玑公馆", "2026-07-02")
    assert lo["route"][0] == [114.0, 22.5] and lo["route"][-1] == [115.0, 22.7]
    # 超充 Top 榜: 种子默认 Charge 采样 brand=Tesla, 地址 1 两会话
    assert r["superchargers"] == [{"name": "深圳市·华为立体车库", "sessions": 2,
                                   "lat": None, "lng": None}]
    # 充电刺客: 两笔有账单 (30 元 / 45 度 与 id2 无账单) → 0.67 元/kWh
    a = r["assassin"]
    assert (a["name"], a["price"], a["kwh"], a["cost"]) == \
        ("深圳市·华为立体车库", 0.67, 45.0, 30.0)
    assert a["date"] == "2026-06-01"
    # 贵站榜: 地址 1 唯一有账单站 (30 元 / 45 度 = 0.67 均价)
    assert r["expensive_stations"] == [{"name": "深圳市·华为立体车库", "price": 0.67,
                                        "kwh": 45.0, "cost": 30.0}]
    # 待得最久 (3.18.0 续 30): 11 终=2, 12 起=2 → 同址间隔 (3/1 02:00 →
    # 7/2 01:00 UTC = 7178 分); 12 终=3 vs 13 起=2 → 不算; 13 后无程 → 尾不算
    assert r["stays"] == [{"name": "长安镇", "minutes": 177060,
                          "lat": None, "lng": None}]
    # 常到访地点: 地址 2 (长安镇) ×2 居首, 带/不带坐标都如实
    assert r["places"][0] == {"name": "长安镇", "trips": 2,
                              "lat": None, "lng": None}
    assert [p["name"] for p in r["places"]] == ["长安镇", "天玑公馆"]
    assert r["places"][1]["lat"] == 22.53 and r["places"][1]["lng"] == 113.93
    # 逐月: 3 月 42.5 (1 次) / 7 月 107.5 (2 次)
    assert [(m["month"], m["km"], m["trips"]) for m in r["months"]] == \
        [("2026-03", 42.5, 1), ("2026-07", 107.5, 2)]
    assert "eff_points" not in r        # 电耗四季卡 3.18.0 续 9 撤
    # 充电足迹站: 年内充过电的不同地点 (只论去过, 地址 1 一处)
    assert r["charge_stations"] == [{"name": "华为立体车库",
                                     "lat": None, "lng": None}]
    # 充电点位: 两次充电都在地址 1 (无坐标 → None)
    assert r["charge_points"] == [{"name": "华为立体车库", "lat": None,
                                   "lng": None, "sessions": 2, "kwh": 90.0}]
    assert "compare" not in r            # 同比卡 3.18.0 续撤
    assert "savings" not in r            # 省钱/减排 3.17.0 退役


def test_year_review_empty_year(db, auth):
    """空年份: 空态标记 + 汇总零 + 卡全空。"""
    seed_car(db)
    seed_addresses(db)
    seed_drive(db)                      # 默认 2026-09-10
    r = auth.get(f"{REVIEW}?year=2019").json()
    assert r["empty"] is True
    assert r["summary"]["km"] == 0 and r["summary"]["trips"] == 0
    assert r["longest"] is None and r["months"] == []
    assert r["places"] == []
    assert r["charge_points"] == [] and r["charge_stations"] == []
    assert r["battery"] is None and r["superchargers"] == []
    assert r["assassin"] is None and r["expensive_stations"] == []


def test_year_review_default_year(db, auth):
    """year 缺省 = 本地当年 (空数据也回当年号, 不猜别的)。"""
    seed_car(db)
    r = auth.get(REVIEW).json()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    assert r["summary"]["year"] == to_local(now).year


def test_year_battery_curve(db, auth):
    """电池健康年卡 (3.18.0 续 7): 满充过程的日采样按年筛, 起止/衰降对数;
    种默认行不满充 (end 80) 不进曲线。"""
    from tests.seed_factories import seed_charge
    seed_car(db)
    seed_drive(db, start_date=datetime(2026, 3, 1, 1, 0),
               end_date=datetime(2026, 3, 1, 2, 0), distance=10.0)
    p1 = seed_charging(db, start_date=datetime(2026, 2, 1, 10, 0),
                       end_date=datetime(2026, 2, 1, 18, 0), end_battery_level=100)
    seed_charge(db, p1.id, battery_level=100,
                rated_battery_range_km=430.0,
                date=datetime(2026, 2, 1, 16, 0))
    p2 = seed_charging(db, id=9, start_date=datetime(2026, 11, 5, 9, 0),
                       end_date=datetime(2026, 11, 5, 17, 0), end_battery_level=100)
    seed_charge(db, p2.id, battery_level=100,
                rated_battery_range_km=421.4,
                date=datetime(2026, 11, 5, 15, 0))
    r = auth.get(f"{REVIEW}?year=2026").json()
    b = r["battery"]
    assert b["start_km"] == 430.0 and b["end_km"] == 421.4
    assert b["drop_pct"] == 2.0
    assert [p[0] for p in b["points"]] == ["2026-02-01", "2026-11-05"]


def test_year_tracks_from_roads(db, owndb, auth):
    """轨迹线稿画「走过之路」(DriveRoad.pts 几何, 2026-12-29 续批改道;
    2026-12-31 续 35 改形 {pts 平铺, g 推断层} 与足迹页 /roads/stream
    同口径): 没拟合的行程不画; 原始 positions 千万级无 drive_id 索引,
    线稿不走它。"""
    import json
    seed_car(db)
    seed_addresses(db)
    seed_drive(db, start_date=datetime(2026, 9, 10, 0, 32),
               end_date=datetime(2026, 9, 10, 1, 44))          # 有路网行
    seed_drive(db, id=14, start_date=datetime(2026, 10, 1, 2, 0),
               end_date=datetime(2026, 10, 1, 2, 30))          # 没路网行
    owndb.add(DriveRoad(
        drive_id=1, status="ok", v=3, n=10, km=5.0,
        pts=json.dumps([114.0, 22.5, 114.01, 22.51, 114.02, 22.52,
                        114.03, 22.53, 114.04, 22.54]),
        gaps="[[1, 2]]"))       # 中段一格推断: 前端画灰虚线不进计数
    owndb.commit()
    ts = auth.get(f"{TRACKS}?year=2026").json()
    assert len(ts) == 1                          # 没拟合的那程不画
    stroke = ts[0]
    assert stroke["pts"][:2] == [114.0, 22.5]    # 首点保真 (平铺)
    assert stroke["pts"][-2:] == [114.04, 22.54]  # 末点保真
    assert stroke["g"] == [[1, 2]]               # 推断层区间原样透传
    assert auth.get(f"{TRACKS}?year=2019").json() == []


def test_year_bar_grid_layout(auth):
    """月柱饱和回归钉 (2026-12-30): 旧列向 flex 里 <i> 的百分比高对整个
    按钮解析, 高柱被 flex-shrink 钳到 112-20px —— ≥82% 的月份柱渲染同高,
    峰顶视觉恒平 (用户实锤「柱状图没有波动」); 改 grid 柱区 (1fr 柱 +
    标签行) 让百分比对柱区解析, 满柱各自到顶。"""
    css = auth.get("/tesla/static/css/tesla-year.css").text
    assert "grid-template-rows: 1fr auto" in css
    bar_i = css.split(".yr-bar i")[1]
    assert "grid-row: 1" in bar_i and "align-self: end" in bar_i
