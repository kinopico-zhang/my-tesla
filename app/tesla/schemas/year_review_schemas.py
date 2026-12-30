"""年度回顾页的接口模型 (2026-12-29 新增; 2026-12-30 3.17.0 逐卡配图改版:
月柱 / 双系列同比 / 温度·电耗散点 / 常去地点位 / 充电点位 / 最长一程
路线线稿; 省钱与减排两张卡随用户点名退役, 费用口径一并退役)。"""
from typing import Any

from pydantic import BaseModel


class YearSummary(BaseModel):
    """年度总览 (封面大数字 + 出行强度卡共用)。"""

    year: int
    km: float                    # 年度里程合计 (km)
    trips: int                   # 行程次数
    driving_days: int            # 开过车的本地日数 (去重)
    kwh: float | None            # 年度电耗合计 (额定续航差 × 桩端定标)
    wh_per_km: int | None        # 年均电耗 (ΣkWh / Σkm × 1000)
    data_days: int               # 数据天数 (首末行程日期跨度; 月均/日均分母)


class YearLongest(BaseModel):
    """最长单程: 距离 + 起终点 + 日期 + 路线线稿 (走过之路几何)。"""

    km: float
    start: str
    end: str
    date: str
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


class YearBattery(BaseModel):
    """电池健康 (3.18.0 续 7): 年内满电续航日采样曲线 + 起止与衰降。
    满电续航口径与电池健康页同源 (只采充到 100% 的过程)。"""

    points: list[list[Any]]      # [[YYYY-MM-DD, km], …] 抽稀到 ≤60 点
    start_km: float              # 年初 (首个采样日)
    end_km: float                # 年末 (最后采样日)
    drop_pct: float              # 这一年衰减百分比 (正 = 衰降)


class YearChargePoint(BaseModel):
    """充电地点 (按次数降序 top): 充电位图用 (圆径 ∝ 次数)。"""

    name: str
    lat: float | None
    lng: float | None
    sessions: int
    kwh: float


class YearCharging(BaseModel):
    """年度充电汇总: 次数 + 电量 + 真实账单 (花费口径 3.18.0 续 6 回充;
    省钱/减排对照卡仍退役)。"""

    sessions: int
    kwh_added: float             # Σ充电电量 (charge_energy_added)
    cost: float | None           # 有账单会话的电费合计 (一笔都没有 = None)
    cost_sessions: int           # 带金额的会话数 (note 标注口径用)


class YearSuperStation(BaseModel):
    """常去的特斯拉超充站 (3.18.0 续 8 起, 续 11 改 top 榜): Tesla 品牌
    快充会话数最多的前几个充电地点 (超充判定与充电记录同口径)。"""

    name: str
    sessions: int
    lat: float | None
    lng: float | None


class YearAssassin(BaseModel):
    """充电刺客 (3.18.0 续 13): 单价最贵的一笔充电 (≥5 度才评 —— 小电量
    笔的摊销单价虚高, 不算数)。"""

    name: str
    price: float                 # ¥/kWh
    kwh: float
    cost: float
    date: str


class YearExpStation(BaseModel):
    """单价最贵的充电站 top 榜 (3.18.0 续 15): 站点均价 = Σ费用 ÷ Σ电量,
    总电量 ≥5 度门槛 (小桩均价虚高不算数)。"""

    name: str
    price: float                 # ¥/kWh (站点均价)
    kwh: float
    cost: float


class YearChargeStation(BaseModel):
    """到访过的充电站 (3.18.0 续 22 充电足迹页): 去过就记, 不带次数/电量
    (用户点名「只要去过就点个点」)。"""

    name: str
    lat: float | None
    lng: float | None


class YearStayPlace(BaseModel):
    """待得最久的地方 top5 (3.18.0 续 30): 停留时长 = 到达 (上一程终点)
    到再次出发的间隔, 按停车时间累计; 同名地址并账 (与常去地点同口径)。"""

    name: str
    minutes: int               # 累计停留分钟
    lat: float | None          # 地址 GPS (WGS-84), 地图卡用
    lng: float | None


class YearReview(BaseModel):
    """年度回顾整卡组 (故事流一次拉全)。"""

    summary: YearSummary
    longest: YearLongest | None
    places: list[YearPlace]
    stays: list[YearStayPlace]
    months: list[YearMonth]
    charging: YearCharging
    battery: YearBattery | None
    superchargers: list[YearSuperStation]
    assassin: YearAssassin | None
    expensive_stations: list[YearExpStation]
    charge_points: list[YearChargePoint]
    charge_stations: list[YearChargeStation]
    empty: bool                  # 该年行程与充电都为零 → 前端空态卡
