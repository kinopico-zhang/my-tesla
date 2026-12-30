"""年度回顾页的接口模型 (2026-12-29 新增; 2026-12-30 3.17.0 逐卡配图改版:
月柱 / 双系列同比 / 温度·电耗散点 / 常去地点位 / 充电点位 / 最长一程
路线线稿; 省钱与减排两张卡随用户点名退役, 费用口径一并退役)。"""
from pydantic import BaseModel


class YearSummary(BaseModel):
    """年度总览 (封面大数字 + 出行强度卡共用)。"""

    year: int
    km: float                    # 年度里程合计 (km)
    trips: int                   # 行程次数
    driving_days: int            # 开过车的本地日数 (去重)
    kwh: float | None            # 年度电耗合计 (额定续航差 × 桩端定标)
    wh_per_km: int | None        # 年均电耗 (ΣkWh / Σkm × 1000)


class YearLongest(BaseModel):
    """最长单程: 距离 + 起终点 + 日期 + 路线线稿 (走过之路几何)。"""

    km: float
    start: str
    end: str
    date: str
    route: list[list[float]]     # [[lng, lat], …] 下采样路网折线


class YearEdgeTrip(BaseModel):
    """最晚到达 / 最早出发的一程 (3.19.0): 标题时刻 + 起终点 + 路线线稿。"""

    km: float
    start: str
    end: str
    date: str
    time: str                    # 标题时刻 (到达或出发, 本地 HH:MM)
    route: list[list[float]]     # [[lng, lat], …] 下采样路网折线


class YearPlace(BaseModel):
    """常到访地点 (按到达次数降序 top5): 横条图 + 地点位图共用一份数。"""

    name: str
    trips: int
    lat: float | None            # 地址 GPS (WGS-84), 没坐标如实 None
    lng: float | None


class YearMonth(BaseModel):
    """按月里程/次数/电耗 (次数柱 + 里程柱 + 能耗柱 + 同比双柱共用)。"""

    month: str                   # 本地月份 YYYY-MM
    km: float
    trips: int
    kwh: float | None            # 该月没定标/无可用行程 = None
    wh_per_km: int | None


class YearCompare(BaseModel):
    """与上一年全年直比 (2026-12-29 用户拍板: 直比 + 醒目标注, 不做同窗)。"""

    km: float
    km_prev: float
    trips: int
    trips_prev: int
    prev_from: str | None        # 上一年首行程日期 (不完整时给前端标注)
    partial: bool                # 上一年数据不自年初起 (缺前段)
    prev_months: list[YearMonth]  # 上一年逐月 (同比双柱的对照柱)


class YearEffPoint(BaseModel):
    """电耗散点的一个点: t=平均气温 (°C), w=该程平均电耗 (Wh/km),
    m=月份 (1-12, 前端按季节着深浅)。"""

    t: float
    w: int
    m: int


class YearChargePoint(BaseModel):
    """充电地点 (按次数降序 top): 充电位图用 (圆径 ∝ 次数)。"""

    name: str
    lat: float | None
    lng: float | None
    sessions: int
    kwh: float


class YearCharging(BaseModel):
    """年度充电汇总 (次数 + 电量; 费用/省钱口径 3.17.0 随卡退役)。"""

    sessions: int
    kwh_added: float             # Σ充电电量 (charge_energy_added)


class YearReview(BaseModel):
    """年度回顾整卡组 (故事流一次拉全)。"""

    summary: YearSummary
    longest: YearLongest | None
    latest: YearEdgeTrip | None    # 最晚到达的一程 (3.19.0)
    earliest: YearEdgeTrip | None  # 最早出发的一程 (3.19.0)
    places: list[YearPlace]
    months: list[YearMonth]
    charging: YearCharging
    compare: YearCompare | None
    eff_points: list[YearEffPoint]
    charge_points: list[YearChargePoint]
    empty: bool                  # 该年行程与充电都为零 → 前端空态卡
