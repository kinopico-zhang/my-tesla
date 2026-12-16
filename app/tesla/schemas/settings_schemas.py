"""设置域接口模型: TeslaMate/高德连接现值与保存, 驾驶员条目, 地点显示模板。"""
from pydantic import BaseModel, Field


class TeslaMateSettings(BaseModel):
    """TeslaMate 连接现值 (密码不回显, 只报是否在用)。"""

    host: str
    port: str
    user: str
    name: str
    password_set: bool


class AmapSettings(BaseModel):
    """地图设置现值: 服务商 (2026-12-16 复活, 高德/百度二选一) + 高德
    Key/安全码/Web 服务 key + 百度两枚 AK (浏览器端/服务端), 全打码回显
    (头尾各 4 位, 2026-10-06 用户点名「安全码也是显示头尾, 中间 mask
    掉」)。web_key 是服务端轨迹纠偏用的 Web 服务 key (与 JS 端 Key 分
    开)。地图样式 2026-10-05 随「不允许用户选择」退役 (固定幻影黑, 住适配层)。"""

    provider: str = "amap"
    key_masked: str
    security_code_masked: str
    web_key_masked: str
    baidu_js_ak_masked: str = ""
    baidu_server_ak_masked: str = ""


class SettingsState(BaseModel):
    """设置页状态: 各字段现值 (回落 env 后的效果)。"""

    tmdb: TeslaMateSettings
    amap: AmapSettings


class TmdbTestIn(BaseModel):
    """「测试连接」请求 (首启引导数据源步): TeslaMate 五项候选, 留空 =
    用现值 —— 与保存同一口径。"""

    tmdb_host: str = ""
    tmdb_port: str = ""
    tmdb_user: str = ""
    tmdb_password: str = ""
    tmdb_name: str = ""


class TmdbTest(BaseModel):
    """「测试连接」应答: 与 Web 服务 Key 测试 (AmapKeyTest) 同一形状 ——
    ok = 连得上, detail 是整句人话 (通过就是「正常」, 前端直接转述)。"""

    ok: bool
    detail: str


class SettingsUpdate(BaseModel):
    """保存设置: 字段留空 = 保持现值 (密码/Key 不回显, 前端重填才算改)。
    map_provider 只认 amap/baidu (别的值保存端拒)。"""

    tmdb_host: str = ""
    tmdb_port: str = ""
    tmdb_user: str = ""
    tmdb_password: str = ""
    tmdb_name: str = ""
    amap_key: str = ""
    amap_security_code: str = ""
    amap_web_key: str = ""   # Web 服务 key (服务端轨迹纠偏; 空 = 保持现值)
    baidu_js_ak: str = ""    # 百度浏览器端 AK (JS API GL; 空 = 保持现值)
    baidu_server_ak: str = ""   # 百度服务端 AK (Web 服务 REST; 空 = 保持现值)
    map_provider: str = ""   # 服务商切换 (amap/baidu; 空 = 保持现值)


class DriverInfo(BaseModel):
    """驾驶员条目。"""

    id: int
    name: str
    is_default: bool


class DriverIn(BaseModel):
    """添加驾驶员。"""

    name: str = Field(min_length=1, max_length=30)


class DriverUpdate(BaseModel):
    """改驾驶员: 改名 / 设默认 (设默认会清掉其他人的默认)。"""

    name: str | None = Field(None, min_length=1, max_length=30)
    is_default: bool | None = None


class PlaceTplState(BaseModel):
    """地点显示模板现值 (2026-10-17 用户点名「设置各个界面显示地点的模板」):
    三界面各一条; 空串 = 默认口径 (不套模板, 行程/充电按各自现拼装)。"""

    trips: str
    charging: str
    places: str


class PlaceTplUpdate(BaseModel):
    """保存地点显示模板: 全量提交 —— 空串也是合法值 (= 回默认口径), 这点
    与主设置保存 (空 = 保持现值, 密码语义) 相反, 所以走专用端点不混家。"""

    trips: str = Field(default="", max_length=80)
    charging: str = Field(default="", max_length=80)
    places: str = Field(default="", max_length=80)


class PlaceTplExample(BaseModel):
    """单条示例: 一条真实地名样例, 三界面模板各渲染一遍 (渲染单一源在
    服务端 place_naming.render_place, 前端不重抄一份)。"""

    sample: str
    trips: str
    charging: str
    places: str


class PlaceTplPreview(BaseModel):
    """模板预览 (2026-10-18 五改: 一卡一界面各带 2-3 条例子): 缓存里挑
    组件最全的 2-3 条地名当样例, 每条三界面各渲染一遍。rows 空 = 还没有
    可用样例 (命名没跑过), 前端转提示。"""

    rows: list[PlaceTplExample]
