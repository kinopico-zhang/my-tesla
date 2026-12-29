"""年度回顾 API 测试 (2026-12-29 新增): 年聚合口径 / 费用门槛 / 同比
partial 标注 / 空态 / 默认年 / 轨迹线稿下采样。口径数字对照 seed_factory
默认行可直接算。"""
from datetime import datetime, timezone

import pytest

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


def _seed_2026(db):
    """2026: 三笔行程 (两天, 最长 100km, 全落 1→2 地址) + 定标充电。"""
    seed_car(db)
    seed_addresses(db)
    seed_drive(db, id=11, start_date=datetime(2026, 3, 1, 1, 0),
               end_date=datetime(2026, 3, 1, 2, 0), distance=42.5,
               start_rated_range_km=330.0, end_rated_range_km=287.5)
    seed_drive(db, id=12, start_date=datetime(2026, 7, 2, 1, 0),
               end_date=datetime(2026, 7, 2, 2, 30), distance=100.0)
    seed_drive(db, id=13, start_date=datetime(2026, 7, 2, 12, 0),
               end_date=datetime(2026, 7, 2, 12, 20), distance=7.5)
    seed_charging(db, start_date=datetime(2026, 6, 1, 10, 0), cost=30.0)
    seed_charging(db, id=2, start_date=datetime(2026, 8, 1, 10, 0), cost=None)


def test_year_review_cards(db, auth):
    """整卡组口径: 汇总/最长/高频终点/月度/充电门槛/同比 partial/省钱。"""
    _seed_2026(db)
    seed_drive(db, id=21, start_date=datetime(2025, 4, 1, 1, 0),
               end_date=datetime(2025, 4, 1, 1, 30), distance=10.0)  # 上一年
    r = auth.get(f"{REVIEW}?year=2026").json()
    s = r["summary"]
    assert s["year"] == 2026 and s["km"] == 150.0 and s["trips"] == 3
    assert s["driving_days"] == 2               # 3-1 与 7-2 两天
    assert s["kwh"] is not None and s["wh_per_km"] is not None   # 定标可算
    assert r["empty"] is False
    # 最长单程: 100km, 起终点短名, 本地日期
    assert r["longest"] == {"km": 100.0, "start": "华为立体车库",
                            "end": "长安镇", "date": "2026-07-02"}
    # 高频终点: 三笔全落地址 2
    assert r["top_place"] == {"name": "长安镇", "trips": 3}
    # 月度: 3 月 42.5 / 7 月 107.5
    assert [(m["month"], m["km"]) for m in r["months"]] == \
        [("2026-03", 42.5), ("2026-07", 107.5)]
    # 充电: 2 会话 1 笔有金额 → 覆盖 0.5 不过门槛, 费用值照给但不亮卡
    c = r["charging"]
    assert c["sessions"] == 2 and c["cost_sessions"] == 1
    assert c["cost"] == 30.0 and c["cost_coverage"] == 0.5
    assert c["show_cost"] is False
    # 省钱: 电费不达标 → saved=None, 但油费/减排按里程照算
    sv = r["savings"]
    assert sv["fuel_cost"] == 90.0 and sv["co2_kg"] == 27.6
    assert sv["saved"] is None
    # 同比: 2025 只有 4 月起 → partial + prev_from
    cp = r["compare"]
    assert cp["km"] == 150.0 and cp["km_prev"] == 10.0
    assert cp["trips_prev"] == 1 and cp["partial"] is True
    assert cp["prev_from"] == "2025-04-01"


def test_year_review_cost_threshold(db, auth):
    """费用门槛达标: 覆盖 100% → show_cost + saved = 油费 − 真实账单。"""
    seed_car(db)
    seed_drive(db, id=31, start_date=datetime(2024, 5, 1, 1, 0),
               end_date=datetime(2024, 5, 1, 2, 0), distance=40.0)
    seed_charging(db, start_date=datetime(2024, 5, 2, 10, 0), cost=12.0)
    r = auth.get(f"{REVIEW}?year=2024").json()
    c = r["charging"]
    assert c["sessions"] == 1 and c["cost_sessions"] == 1
    assert c["cost_coverage"] == 1.0 and c["show_cost"] is True
    # 40km → 油费 24.0, 省 12.0
    assert r["savings"]["saved"] == 12.0
    # 上一年 (2023) 无数据 → 不给同比
    assert r["compare"] is None


def test_year_review_empty_year(db, auth):
    """空年份: 空态标记 + 汇总零 + 卡全 None。"""
    seed_car(db)
    seed_addresses(db)
    seed_drive(db)                      # 默认 2026-09-10
    r = auth.get(f"{REVIEW}?year=2019").json()
    assert r["empty"] is True
    assert r["summary"]["km"] == 0 and r["summary"]["trips"] == 0
    assert r["longest"] is None and r["months"] == []
    assert r["compare"] is None and r["savings"] is None


def test_year_review_default_year(db, auth):
    """year 缺省 = 本地当年 (空数据也回当年号, 不猜别的)。"""
    seed_car(db)
    r = auth.get(REVIEW).json()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    assert r["summary"]["year"] == to_local(now).year


def test_year_tracks_from_roads(db, owndb, auth):
    """轨迹线稿画「走过之路」(DriveRoad.pts 几何, 2026-12-29 续批改道):
    没拟合的行程不画; 原始 positions 千万级无 drive_id 索引, 线稿不走它。"""
    import json

    from app.tesla.models import DriveRoad
    seed_car(db)
    seed_addresses(db)
    seed_drive(db, start_date=datetime(2026, 9, 10, 0, 32),
               end_date=datetime(2026, 9, 10, 1, 44))          # 有路网行
    seed_drive(db, id=14, start_date=datetime(2026, 10, 1, 2, 0),
               end_date=datetime(2026, 10, 1, 2, 30))          # 没路网行
    owndb.add(DriveRoad(
        drive_id=1, status="ok", v=3, n=10, km=5.0,
        pts=json.dumps([114.0, 22.5, 114.01, 22.51, 114.02, 22.52,
                        114.03, 22.53, 114.04, 22.54])))
    owndb.commit()
    ts = auth.get(f"{TRACKS}?year=2026").json()
    assert len(ts) == 1                          # 没拟合的那程不画
    stroke = ts[0]
    assert stroke[0] == [114.0, 22.5]            # 首点保真
    assert stroke[-1] == [114.04, 22.54]         # 末点保真
    # 空年份 → 空数组
    assert auth.get(f"{TRACKS}?year=2019").json() == []
