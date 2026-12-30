"""My Tesla 的接口模型门面 (全部 pydantic, 不裸传 dict)。字段与既有前端逐字段对齐, JSON 形状不变。

按域分家: 充电 / 足迹地图 / 当前驾驶 / 行程 / 设置; 这里聚合对外名面
(调用方统一 from ..schemas import …, 不感知内部分层)。

`from` 是 Python 关键字, 行程条目的字段名用 from_ + alias="from"
(FastAPI 响应默认按别名序列化)。
"""
from .battery_schemas import BatteryHealth, BatteryHealthPoint
from .charging_schemas import (
    CarInfo,
    ChargeCurve,
    ChargeDims,
    ChargeMapLocation,
    ChargingSession,
    ChargingSessionDetail,
    ChargingSessionsPage,
    ChargingSummary,
    CityStat,
    CostUpdateRequest,
    CostUpdateResult,
    DistrictStat,
    LocationStat,
    MonthlyStat,
)
from .live_schemas import LiveStatus
from .map_schemas import (
    AmapConfig,
    AmapKeyTest,
    AmapKeyTestIn,
    MapManifest,
    MapManifestTrack,
    MapSummary,
    MapTrackMeta,
    RoadStreamRow,
    RoadsStatus,
)
from .settings_schemas import (
    AmapSettings,
    DriverIn,
    DriverInfo,
    DriverUpdate,
    PlaceTplExample,
    PlaceTplPreview,
    PlaceTplState,
    PlaceTplUpdate,
    SettingsState,
    SettingsUpdate,
    TeslaMateSettings,
    TmdbTest,
    TmdbTestIn,
)
from .tasks_schemas import TaskInfo
from .trip_group_schemas import (
    GroupChangesIn,
    GroupMemberUpdate,
    GroupTripRow,
    GroupTripsPage,
    TripGroupIn,
    TripGroupInfo,
    TripGroupRename,
)
from .trip_schemas import (
    DriverMark,
    GapFillRequest,
    GapFillResponse,
    MergedTrack,
    RegionNode,
    TollRoad,
    TrackHist,
    TripItem,
    TripRegions,
    TripTollIn,
    TripTrack,
    TripsPage,
)
from .trip_stats_schemas import (
    PlaceAliasUpdate,
    PlaceHideUpdate,
    TripDims,
    TripDriverStat,
    TripLocRaw,
    TripLocSpot,
    TripLocStat,
    TripMonthlyStat,
    TripStatsSummary,
)
from .year_review_schemas import (
    YearChargePoint,
    YearAssassin,
    YearBattery,
    YearChargeStation,
    YearCharging,
    YearExpStation,
    YearLongest,
    YearMonth,
    YearPlace,
    YearReview,
    YearSuperStation,
    YearStayPlace,
    YearSummary,
)

__all__ = [
    "AmapConfig", "AmapKeyTest", "AmapKeyTestIn", "AmapSettings",
    "BatteryHealth", "BatteryHealthPoint",
    "CarInfo", "ChargeCurve", "ChargeDims",
    "ChargeMapLocation", "ChargingSession", "ChargingSessionDetail",
    "ChargingSessionsPage", "ChargingSummary", "CityStat", "CostUpdateRequest",
    "CostUpdateResult", "DistrictStat", "DriverIn", "DriverInfo", "DriverMark",
    "DriverUpdate",
    "GapFillRequest", "GapFillResponse", "GroupChangesIn", "GroupMemberUpdate",
    "GroupTripRow",
    "GroupTripsPage", "LiveStatus", "LocationStat",
    "MapManifest", "MapManifestTrack",
    "MapSummary", "MapTrackMeta", "MergedTrack", "MonthlyStat", "PlaceAliasUpdate",
    "PlaceHideUpdate", "PlaceTplExample", "PlaceTplPreview", "PlaceTplState",
    "PlaceTplUpdate",
    "RegionNode", "RoadStreamRow", "RoadsStatus",
    "SettingsState", "SettingsUpdate", "TaskInfo", "TeslaMateSettings",
    "TmdbTest",
    "TmdbTestIn", "TollRoad",
    "TrackHist", "TripDims", "TripGroupIn", "TripGroupInfo",
    "TripGroupRename",
    "TripItem", "TripDriverStat", "TripLocRaw", "TripLocSpot", "TripLocStat",
    "TripMonthlyStat",
    "TripRegions", "TripStatsSummary",
    "TripTollIn", "TripTrack", "TripsPage",
    "YearAssassin", "YearBattery", "YearChargePoint", "YearChargeStation",
    "YearCharging",
    "YearExpStation",
    "YearLongest", "YearMonth", "YearPlace", "YearReview",
    "YearStayPlace",
    "YearSuperStation",
    "YearSummary",
]
