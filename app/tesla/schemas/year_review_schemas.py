"""年度回顾页的接口模型 (2026-12-29 新增, 用户点名「年度回顾功能」):
一年的行程/充电聚合。省钱/减排按通用油车基准, 常量在 repository 侧单源。"""
from pydantic import BaseModel


class YearSummary(BaseModel):
    """年度总览 (封面大数字 / 总里程 / 出行强度三卡的数)。"""

    year: int
    km: float                    # 年度里程合计 (km)
    trips: int                   # 行程次数
    driving_days: int            # 开过车的本地日数 (去重)
    kwh: float | None            # 年度电耗合计 (额定续航差 × 桢端定标)
    wh_per_km: int | None        # 年均电耗 (ΣkWh / Σkm × 1000)


class YearLongest(BaseModel):
    """最长单程 (距离 + 起终点 + 日期)。"""

    km: float
    start: str
    end: str
    date: str


class YearTopPlace(BaseModel):
    """年度最常到访的终点 (按到达次数; 常用地点的隐藏/别名不在此过滤,
    统计页删掉的地点年度卡照常出现 —— 2026-12-29 v1 口径)。"""

    name: str
    trips: int


class YearMonth(BaseModel):
    """按月里程/电耗 (最活跃月柱状与电耗冬夏曲线一份数两用)。"""

    month: str                   # 本地月份 YYYY-MM
    km: float
    wh_per_km: int | None        # 该月有可用电耗才非 None


class YearCharging(BaseModel):
    """年度充电汇总 + 费用卡门槛。"""

    sessions: int
    kwh_added: float             # Σ充电电量 (charge_energy_added)
    cost: float | None           # 有金额会话的费用合计 (一笔都没有 = None)
    cost_sessions: int           # 带金额的会话数
    cost_coverage: float         # 覆盖率 0~1 (无会话 = 0)
    show_cost: bool              # 覆盖率达标 (≥ COST_COVERAGE_MIN)


class YearCompare(BaseModel):
    """与上一年全年直比 (2026-12-29 用户拍板: 直比 + 醒目标注, 不做同窗)。"""

    km: float
    km_prev: float
    trips: int
    trips_prev: int
    prev_from: str | None        # 上一年首行程日期 (不完整时给前端标注)
    partial: bool                # 上一年数据不自年初起 (缺前段)


class YearSavings(BaseModel):
    """省钱/减排 (通用油车基准): 电费走真实账单, 账单不达标时 saved=None
    (前端整卡隐藏, 2026-12-29 用户口径「缺少金额的就不展示费用」)。"""

    fuel_cost: float             # 同里程油车油费 (元)
    saved: float | None          # 油费 − 电费 (元)
    co2_kg: float                # 相比油车减排 (kg)


class YearReview(BaseModel):
    """年度回顾整卡组 (故事流一次拉全)。"""

    summary: YearSummary
    longest: YearLongest | None
    top_place: YearTopPlace | None
    months: list[YearMonth]
    charging: YearCharging
    compare: YearCompare | None
    savings: YearSavings | None
    empty: bool                  # 该年行程与充电都为零 → 前端空态卡
