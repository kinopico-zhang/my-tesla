"""运行时设置 (自有库): 设置页可改; TeslaMate 未设字段回落 env, 地图
凭据域 (高德三件 + 百度两件 + 服务商开关) 拆去 settings_map_store
(2026-12-16 适配层批, 200 行帽), 这里留 TeslaMate 连接与杂项。
驾驶员 CRUD 在 drivers_store (拆模块)。

TeslaMate 连接改动会换引擎重连 (database.rebuild_engine) 并实测 SELECT 1,
连不上整体回滚 (设置与引擎都退回旧值); Key 即时生效 (map config
端点每次现读)。密码/Key 只存不回显: GET 打码, 前端留空 = 保持现值。
"""
import os

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .. import database
from .schemas import (SettingsState, SettingsUpdate, TeslaMateSettings,
                      TmdbTestIn)
from .settings_map_store import (MAP_FIELDS, _row, map_state,
                                  map_step_missing, save_map_fields)

_FIELDS = ("tmdb_host", "tmdb_port", "tmdb_user", "tmdb_password", "tmdb_name")


class EngineError(RuntimeError):
    """新 TeslaMate 连接验证失败 (调用方转 400; 已整体回滚, 服务未中断)。"""


# 地图服务商开关与凭据: settings_map_store (2026-12-16 适配层批)。
# 地图样式 (2026-10-05 用户点名「地图样式选择去掉, 不允许用户选择」整链
# 退役): DB 的 amap_style 列同样保留但不再读写, 样式固定幻影黑 (dark) ——
# 底色纯黑 (#111) 与 App 深灰 UI 最协调, 常量住前端适配层
# (tesla-map-adapter.js)。


def effective_tmdb(own: Session) -> database.DbConnectValues:
    """TeslaMate 连接各字段现值: 设置行 > env (host 再回落 docker 容器定位)。

    docker 定位失败不炸 GET (host 留空展示), URL 拼接时才真正报错。"""
    row = _row(own)
    host = row.tmdb_host or os.environ.get("TMDB_HOST", "")
    if not host:
        try:
            host = database.resolve_db_host()
        except RuntimeError:
            host = ""
    return database.DbConnectValues(
        host=host,
        port=row.tmdb_port or os.environ.get("TMDB_PORT", "5432"),
        user=row.tmdb_user or os.environ.get("TMDB_USER", "teslamate"),
        password=row.tmdb_password or os.environ.get("TMDB_PASS", ""),
        name=row.tmdb_name or os.environ.get("TMDB_NAME", "teslamate"))


def engine_url(own: Session) -> str:
    """TeslaMate 连接串 (设置行 > env): 启动建引擎用。"""
    return database.build_db_url(effective_tmdb(own))


def _ping_db(url: str) -> None:
    """候选连接串实测 SELECT 1: 用完即弃的临时引擎, 不碰应用的引擎。"""
    eng = create_engine(url, connect_args={"connect_timeout": 5})
    try:
        with eng.connect() as conn:
            conn.execute(text("SELECT 1"))
    finally:
        eng.dispose()


def test_tmdb(own: Session, body: TmdbTestIn) -> tuple[bool, str]:
    """实测候选 TeslaMate 连接 (首启引导数据源步「测试连接」): 空字段回落
    现值 —— 与保存同一口径; 只试不落库, 应用引擎不动。"""
    cur = effective_tmdb(own)
    url = database.build_db_url(database.DbConnectValues(
        host=body.tmdb_host or cur.host,
        port=body.tmdb_port or cur.port,
        user=body.tmdb_user or cur.user,
        password=body.tmdb_password or cur.password,
        name=body.tmdb_name or cur.name))
    try:
        _ping_db(url)
    except (SQLAlchemyError, ValueError) as exc:
        return False, str(getattr(exc, "orig", None) or exc)[:200]
    return True, "正常"


def roads_initial_done_value(own: Session) -> bool:
    """历史道路首轮回填是否已完成 (含放弃收尾): worker 清空待办时置旗。
    足迹地图的「正在构造数据」蒙版靠它掀盖 —— 只盖首回大批量回填,
    之后增量新行程走水位补, 不再蒙。"""
    return bool(_row(own).roads_initial_done)


def mark_roads_initial_done(own: Session) -> None:
    """置首回完成旗 (幂等: 已置不重写, 避免 worker 每轮空转都写库)。"""
    row = _row(own)
    if not row.roads_initial_done:
        row.roads_initial_done = True
        own.commit()


def reset_roads_initial_done(own: Session) -> None:
    """撤首回完成旗 (后台任务页重新拟合): 足迹地图蒙版重新盖上从头走。"""
    row = _row(own)
    if row.roads_initial_done:
        row.roads_initial_done = False
        own.commit()


def wizard_missing(own: Session) -> list[str]:
    """首启引导 (三步版) 还差的配置步: "teslamate" / "amap"。

    判据与设置页同源: 连接看现值拼不拼得出明确指向 (设置行 > env > docker
    容器定位, 哪来的都算配过 —— 能连上就是配过); 地图步判据住
    settings_map_store.map_step_missing (当前服务商两把 Key 齐; 批 4 前
    表单只有高德字段, 判据先锁高德口径保证向导总能配齐过关)。引导页与
    应用页的门都问它: 全配齐之前 /tesla 一律 302 回 /setup (2026-10-09
    用户点名「向导不允许跳过, 必须都配置了才能进入 app」)。"""
    missing: list[str] = []
    if not effective_tmdb(own).host:
        missing.append("teslamate")
    if map_step_missing(own):
        missing.append("amap")
    return missing


def settings_state(own: Session) -> SettingsState:
    """设置页状态: 各字段现值 (TeslaMate 回落 env), 秘密只报打码
    (地图域打码形状住 settings_map_store.map_state)。"""
    eff = effective_tmdb(own)
    return SettingsState(
        tmdb=TeslaMateSettings(
            host=eff.host, port=eff.port, user=eff.user,
            name=eff.name, password_set=bool(eff.password)),
        amap=map_state(own))


def save_settings(own: Session, body: SettingsUpdate) -> tuple[SettingsState, bool]:
    """保存设置 (留空字段不动)。

    TeslaMate 连接串变了 → 换引擎并实测 SELECT 1; 连不上抛 EngineError,
    设置行与引擎都回滚到旧值 (服务不断)。返回 (新状态, 是否换了引擎)。"""
    row = _row(own)
    old_url = database.build_db_url(effective_tmdb(own))
    old_values = {f: getattr(row, f) for f in _FIELDS}
    old_values.update({f: getattr(row, f) for f in MAP_FIELDS})
    save_map_fields(own, body)   # 地图域先落 (provider 脏值在动引擎前拒)
    row = _row(own)
    for field in _FIELDS:
        value = getattr(body, field).strip()
        if value:
            setattr(row, field, value)
    own.commit()
    new_url = database.build_db_url(effective_tmdb(own))
    if new_url == old_url:
        return settings_state(own), False
    database.rebuild_engine(new_url)
    try:
        with database.session_factory()() as session:   # pylint: disable=not-callable
            session.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        for field, value in old_values.items():
            setattr(row, field, value)
        own.commit()
        database.rebuild_engine(old_url)
        detail = str(getattr(exc, "orig", None) or exc)[:200]
        raise EngineError(f"新连接连不上: {detail}") from exc
    return settings_state(own), True
