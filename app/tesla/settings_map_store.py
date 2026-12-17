"""地图凭据域 (拆自 settings_store, 200 行帽): 高德三件 (JS Key/安全码/
Web 服务 key) + 百度两件 (浏览器端/服务端 AK) + 服务商开关 map_provider。

都只认设置页存库 (env 不是通道, 测试钉死); 秘密只回打码 (头尾各 4 位),
前端留空 = 保持现值。provider 空串/不认识的值都归高德 (默认 —— 2026-09-25
前退役列空值的语义延续); 2026-12-16 复活 (用户令「百度和高德二选一, 凭据
全存库; 以后接更多服务商走适配层」)。

百度 SN: 用户 AK 创建时未启用校验 (实测乱填 sn 照样过), 所以不存 sk;
以后若换开 SN 的 AK, 加一列即融 (留位)。"""
from sqlalchemy.orm import Session

from .models import AppSetting
from .schemas import AmapSettings, SettingsUpdate

# 地图域字段集 (save 留空 = 保持; _masked 回显) —— settings_store 的
# TeslaMate 引擎失败回滚会连地图域一起退, 所以是公开名
MAP_FIELDS = ("amap_key", "amap_security_code", "amap_web_key",
              "baidu_js_ak", "baidu_server_ak")
_PROVIDERS = ("amap", "baidu")


def _row(own: Session) -> AppSetting:
    """取设置行 (没有就建, 恒单行 id=1)。"""
    row = own.get(AppSetting, 1)
    if row is None:
        row = AppSetting(id=1)
        own.add(row)
        own.commit()
    return row


def _masked(value: str) -> str:
    """半遮回显 (ab12****yz89): 识别够了, 完整值不外泄。"""
    if not value:
        return ""
    return f"{value[:4]}****{value[-4:]}" if len(value) > 8 else "****"


def amap_values(own: Session) -> tuple[str | None, str | None]:
    """高德 JS 端 Key/安全码现值: map config 端点每次现读, 改完即生效。"""
    row = _row(own)
    return (row.amap_key or None, row.amap_security_code or None)


def amap_web_key_value(own: Session) -> str:
    """高德 Web 服务 key 现值 (服务端轨迹纠偏/地名命名用)。"""
    return _row(own).amap_web_key or ""


def map_provider_value(own: Session) -> str:
    """服务商开关现值 (原样, 归一在 map_providers.normalize)。"""
    return _row(own).map_provider or ""


def baidu_values(own: Session) -> tuple[str | None, str | None]:
    """百度两枚 AK 现值: (浏览器端 JS API GL, 服务端 Web 服务)。"""
    row = _row(own)
    return (row.baidu_js_ak or None, row.baidu_server_ak or None)


def server_key_value(own: Session, provider: str) -> str:
    """该服务商的服务端 key (workers/测试钮用; 空 = 没配)。"""
    row = _row(own)
    if provider == "baidu":
        return row.baidu_server_ak or ""
    return row.amap_web_key or ""


def map_state(own: Session) -> AmapSettings:
    """设置页地图域状态 (秘密只报打码; provider 归一后的值)。"""
    row = _row(own)
    provider = row.map_provider if row.map_provider in _PROVIDERS else "amap"
    return AmapSettings(
        provider=provider,
        key_masked=_masked(row.amap_key),
        security_code_masked=_masked(row.amap_security_code),
        web_key_masked=_masked(row.amap_web_key),
        baidu_js_ak_masked=_masked(row.baidu_js_ak),
        baidu_server_ak_masked=_masked(row.baidu_server_ak))


def save_map_fields(own: Session, body: SettingsUpdate) -> None:
    """保存地图域字段 (留空 = 保持; 值照存不校验真伪 —— 测试钮把真伪关)。
    map_provider 只认 amap/baidu, 别的值拒收 (ValueError → 400)。"""
    row = _row(own)
    if body.map_provider:
        if body.map_provider not in _PROVIDERS:
            raise ValueError(f"不认识的服务商: {body.map_provider}")
        row.map_provider = body.map_provider
    for field in MAP_FIELDS:
        value = getattr(body, field).strip()
        if value:
            setattr(row, field, value)
    own.commit()


def map_step_missing(own: Session) -> bool:
    """向导「地图」步还差配置吗: 任一家钥匙配齐 (高德 JS+Web 服务 / 百度
    浏览器端+服务端) 即算配过 —— 已配好的安装切换服务商 (新家钥匙还没填)
    不许锁应用, 钥匙在设置页随时补; 两家都没配齐才算没配 (首启引导把门)。
    (2026-12-17 实锤一例: 设置页点了百度没填 AK, 整个应用被向导门锁死
    —— 向导无跳过, 用户进不去自己的账。)"""
    row = _row(own)
    amap_done = bool(row.amap_key and row.amap_web_key)
    baidu_done = bool(row.baidu_js_ak and row.baidu_server_ak)
    return not (amap_done or baidu_done)
