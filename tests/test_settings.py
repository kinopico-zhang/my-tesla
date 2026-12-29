"""设置页 API: TeslaMate 连接/高德 Key 存自有库 + 驾驶员管理 + 两把 Key
的「测试」钮端点 (Web 服务 Key 打一次逆地理回真伪)。

引擎重建在测试里 monkeypatch 成记录器 (真重建会把注入的测试引擎换掉);
验证查询走当前工厂 —— 注入引擎是 SQLite, SELECT 1 必通。
"""
import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from app import database
from app.tesla import roads_amap, settings_store
from app.tesla.models import AppSetting
from tests.tesla_static_files import served_page


@pytest.fixture()
def rebuild_recorder(monkeypatch):
    """记录 rebuild_engine 调用但不真换引擎 (保住测试注入的 SQLite)。"""
    calls: list[str] = []
    monkeypatch.setattr(database, "rebuild_engine", calls.append)
    return calls


def test_settings_get_defaults_from_env(auth, owndb, monkeypatch):
    """未保存过: TeslaMate 现值回落 env; 高德 Key 只认设置页 (没配就是空)。"""
    row = owndb.get(AppSetting, 1)
    row.amap_key = ""     # conftest 种的引导完成口径撤掉, 回到「没配」
    owndb.commit()
    monkeypatch.setenv("TMDB_HOST", "10.0.0.8")
    monkeypatch.setenv("TMDB_USER", "tmuser")
    d = auth.get("/tesla/api/settings").json()
    assert d["tmdb"] == {"host": "10.0.0.8", "port": "5432", "user": "tmuser",
                         "name": "teslamate", "password_set": False}
    # 高德 Key 只认设置页存库 (2026-10-08 收敛, 不再走 env): 没配就是空串;
    # 安全码也是头尾掩码回显 (2026-10-06, 未设空串, 不再是「在用」布尔)
    assert d["amap"]["key_masked"] == ""
    assert d["amap"]["security_code_masked"] == ""


def test_settings_save_amap_and_map_config_reflects(auth):
    """高德 Key 存自有库, map config 端点即时反映 (改完即生效, 无需重启)。"""
    r = auth.post("/tesla/api/settings",
                  json={"amap_key": "abcd1234efgh5678", "amap_security_code": "9182ac3b"})
    assert r.status_code == 200
    assert r.json()["amap"]["key_masked"] == "abcd****5678"
    assert r.json()["amap"]["security_code_masked"] == "****"   # 8 位不过头尾窗, 全掩
    assert auth.get("/tesla/map/api/config").json() == {
        "amap_key": "abcd1234efgh5678", "security_code": "9182ac3b",
        "provider": "amap", "baidu_js_ak": None}
    # 留空 = 保持现值
    auth.post("/tesla/api/settings", json={"amap_key": "", "amap_security_code": ""})
    assert auth.get("/tesla/map/api/config").json()["amap_key"] == "abcd1234efgh5678"


def test_provider_switch_never_locks_app_behind_wizard(auth, owndb):
    """切换服务商不锁应用 (2026-12-17 实锤修复): 已配好高德的安装在设置页
    点了百度、百度钥匙没填 —— 向导门 (wizard_missing) 不许因此把 /tesla
    锁进向导 (向导无跳过)。任一家钥匙配齐即算配过; 两家都空才算没配。"""
    # 起手: 高德配齐 (conftest 种的口径), provider 切到百度, 百度钥匙空
    r = auth.post("/tesla/api/settings", json={"map_provider": "baidu"})
    assert r.status_code == 200 and r.json()["amap"]["provider"] == "baidu"
    assert auth.get("/tesla").status_code == 200    # 不 302 去 /setup
    st = auth.get("/api/setup-status").json()
    assert "amap" not in st["missing"], st
    # 反向: 两家都没配 (首启) → 向导把门
    row = owndb.query(AppSetting).get(1)
    row.amap_key, row.amap_web_key = "", ""
    owndb.commit()
    assert "amap" in auth.get("/api/setup-status").json()["missing"]
    # 百度配齐也算配过 (首启走百度路)
    row.baidu_js_ak, row.baidu_server_ak = "bjs-12345678", "bsv-87654321"
    owndb.commit()
    assert "amap" not in auth.get("/api/setup-status").json()["missing"]


def test_settings_map_provider_field_live(auth, monkeypatch):
    """服务商字段复活 (2026-12-16 适配层批, 用户令「百度和高德二选一, 凭据
    全存库」): 状态带 provider + 百度两枚掩码; env 的 MAP_PROVIDER/AMAP_STYLE
    仍不是通道 (有也不生效); map_provider 只认 amap/baidu —— 脏值 400 不
    落库; amap_style 仍是无效字段 (样式退役口径不变)。"""
    monkeypatch.setenv("MAP_PROVIDER", "osm")   # env 仍不是通道 (有也不生效)
    monkeypatch.setenv("AMAP_STYLE", "amap://styles/light")
    state = auth.get("/tesla/api/settings").json()["amap"]
    assert set(state) == {"provider", "key_masked", "security_code_masked",
                          "web_key_masked", "baidu_js_ak_masked",
                          "baidu_server_ak_masked"}
    assert state["provider"] == "amap"   # env 的 osm 不生效
    cfg = auth.get("/tesla/map/api/config").json()
    assert set(cfg) == {"amap_key", "security_code", "provider",
                        "baidu_js_ak"}
    assert cfg["provider"] == "amap" and cfg["baidu_js_ak"] is None
    # 脏值: 400 不落库 (Key 保存不误伤)
    r = auth.post("/tesla/api/settings", json={"map_provider": "osm"})
    assert r.status_code == 400 and "服务商" in r.json()["detail"]
    assert auth.get("/tesla/api/settings").json()["amap"]["provider"] == "amap"
    # 合法切换: baidu 落库 + 掩码回显 (amap_style 仍无效, 样式口径不变)
    r2 = auth.post("/tesla/api/settings",
                   json={"map_provider": "baidu",
                         "baidu_js_ak": "bjs-12345678",
                         "baidu_server_ak": "bsv-87654321",
                         "amap_style": "amap://styles/grey"})
    assert r2.status_code == 200
    state2 = r2.json()["amap"]
    assert state2["provider"] == "baidu"
    assert state2["baidu_js_ak_masked"] == "bjs-****5678"
    assert state2["baidu_server_ak_masked"] == "bsv-****4321"
    assert "style" not in state2


def test_settings_save_tmdb_rebuilds_only_on_change(  # pylint: disable=redefined-outer-name
        auth, rebuild_recorder, monkeypatch):
    """TeslaMate 连接: 保存落库; URL 变了才换引擎, 原值重存不换 (幂等)。"""
    monkeypatch.setenv("TMDB_HOST", "10.0.0.1")   # 固定 host, 别走 docker 定位
    body = {"tmdb_host": "10.0.0.1", "tmdb_user": "u", "tmdb_password": "p",
            "tmdb_port": "5433", "tmdb_name": "n"}
    d = auth.post("/tesla/api/settings", json=body).json()["tmdb"]
    assert (d["host"], d["port"], d["user"], d["name"], d["password_set"]) == \
        ("10.0.0.1", "5433", "u", "n", True)
    assert rebuild_recorder == ["postgresql+psycopg://u:p@10.0.0.1:5433/n"]
    # 原值再存: URL 没变, 不换引擎
    auth.post("/tesla/api/settings", json=body)
    assert len(rebuild_recorder) == 1


def test_settings_tmdb_rollback_when_verify_fails(  # pylint: disable=redefined-outer-name
        auth, rebuild_recorder, monkeypatch):
    """新连接实测失败: 设置行回滚 + 引擎换回旧 URL + 400 (服务不断)。"""
    monkeypatch.setenv("TMDB_HOST", "10.0.0.1")
    auth.post("/tesla/api/settings",
              json={"tmdb_host": "10.0.0.1", "tmdb_user": "u", "tmdb_password": "p"})
    rebuild_recorder.clear()
    # 验证查询指向连不上的库 (目录不存在, SQLite 直接 OperationalError)
    bad = sessionmaker(create_engine("sqlite:////nonexistent-dir/x.db"))
    monkeypatch.setattr(database, "session_factory", lambda: bad)

    r = auth.post("/tesla/api/settings", json={"tmdb_host": "10.0.0.2"})
    assert r.status_code == 400 and "连不上" in r.json()["detail"]
    assert rebuild_recorder == [
        "postgresql+psycopg://u:p@10.0.0.2:5432/teslamate",   # 先换新
        "postgresql+psycopg://u:p@10.0.0.1:5432/teslamate"]    # 失败换回
    d = auth.get("/tesla/api/settings").json()["tmdb"]
    assert d["host"] == "10.0.0.1"   # 设置行已回滚


def test_settings_test_endpoint_verdicts(  # pylint: disable=redefined-outer-name
        auth, owndb, rebuild_recorder, monkeypatch):
    """首启引导「测试连接」(/settings/test, 2026-10-12 数据源步测试闸):
    候选实测不落库不换引擎 —— 空字段回落现值 (与保存同一口径), 通/不通
    都给整句人话; 库里的设置行与应用引擎全程不动。"""
    pings: list[str] = []
    boom = False

    def fake_ping(url):
        pings.append(url)
        if boom:
            raise SQLAlchemyError("连接超时")

    monkeypatch.setattr(settings_store, "_ping_db", fake_ping)
    r = auth.post("/tesla/api/settings/test",
                  json={"tmdb_host": "10.9.8.7", "tmdb_port": "6543"})
    assert r.status_code == 200
    assert r.json() == {"ok": True, "detail": "正常"}
    assert pings and "10.9.8.7" in pings[-1] and ":6543/" in pings[-1]
    # 空字段回落现值: 只给 host, 其余用设置行/env 拼连接串
    r = auth.post("/tesla/api/settings/test", json={"tmdb_host": "10.1.2.3"})
    assert r.json()["ok"] is True
    assert "10.1.2.3" in pings[-1] and "10.9.8.7" not in pings[-1]
    # 不通: 报错整句带给人看
    boom = True
    r = auth.post("/tesla/api/settings/test", json={"tmdb_host": "x"})
    assert r.json() == {"ok": False, "detail": "连接超时"}
    # 全程没落库没换引擎
    assert owndb.get(AppSetting, 1).tmdb_host == ""
    assert rebuild_recorder == []


def test_engine_url_unconfigured_falls_back_to_sentinel(  # pylint: disable=redefined-outer-name
        auth, owndb, rebuild_recorder, monkeypatch):
    """真首启 (设置行/env/docker 全空) 拼连接串不炸: 落 .invalid 占位主机
    (2026-10-09 前直接 RuntimeError, 跨机首启 lifespan 起不来, 向导页
    服务不到用户 —— conftest 一直种着 TMDB_HOST 把病盖住了)。占位只进
    URL 不进门: 引导缺口照实报; 存好真地址一次热换即生效。"""
    row = owndb.get(AppSetting, 1)
    for field in ("tmdb_host", "tmdb_port", "tmdb_user",
                  "tmdb_password", "tmdb_name"):
        setattr(row, field, "")
    owndb.commit()
    for var in ("TMDB_HOST", "TMDB_PORT", "TMDB_USER",
                "TMDB_PASS", "TMDB_NAME"):
        monkeypatch.delenv(var, raising=False)

    def no_docker() -> str:
        raise RuntimeError("无法定位数据库容器 teslamate_cn_database_1")
    monkeypatch.setattr(database.teslamate_engine,
                        "resolve_db_host", no_docker)

    url = settings_store.engine_url(owndb)
    assert url.endswith("@teslamate-unset.invalid:5432/teslamate")
    # 门不看占位: 数据源没配就是没配, 引导第二步还在
    assert settings_store.wizard_missing(owndb) == ["teslamate"]
    # 从占位状态存真地址: 占位旧值 ≠ 新值, 走一次热换即到位
    d = auth.post("/tesla/api/settings", json={
        "tmdb_host": "10.0.0.9", "tmdb_user": "u", "tmdb_password": "p",
        "tmdb_port": "5433", "tmdb_name": "n"}).json()["tmdb"]
    assert (d["host"], d["port"], d["name"]) == ("10.0.0.9", "5433", "n")
    assert rebuild_recorder == ["postgresql+psycopg://u:p@10.0.0.9:5433/n"]


def test_drivers_crud_and_single_default(auth):
    """驾驶员: 添加/列表/改名/删除; 设默认互斥 (全库至多一个)。"""
    d1 = auth.post("/tesla/api/drivers", json={"name": "爸爸"}).json()
    d2 = auth.post("/tesla/api/drivers", json={"name": " 妈妈 "}).json()
    assert d2["name"] == "妈妈"                       # 名字 strip
    assert [x["name"] for x in auth.get("/tesla/api/drivers").json()] == ["爸爸", "妈妈"]

    assert auth.patch(f"/tesla/api/drivers/{d2['id']}",
                      json={"is_default": True}).json()["is_default"] is True
    flags = [x["is_default"] for x in auth.get("/tesla/api/drivers").json()]
    assert flags == [False, True]                     # 设新的清掉旧的

    assert auth.patch(f"/tesla/api/drivers/{d1['id']}",
                      json={"name": "老王"}).json()["name"] == "老王"
    assert auth.patch("/tesla/api/drivers/99",
                      json={"name": "x"}).status_code == 404

    assert auth.delete(f"/tesla/api/drivers/{d2['id']}").json() == {"ok": True}
    assert auth.get("/tesla/api/drivers").json() == [
        {"id": d1["id"], "name": "老王", "is_default": False}]
    assert auth.delete(f"/tesla/api/drivers/{d2['id']}").status_code == 404

    assert auth.post("/tesla/api/drivers", json={"name": "  "}).status_code == 400
    assert auth.post("/tesla/api/drivers", json={"name": "x" * 31}).status_code == 422


def test_web_key_test_verdicts(auth, owndb, monkeypatch):
    """「测试」钮端点 (2026-10-06 用户点名「添加两个测试按钮」+ 同日追点
    「测试正常只显示正常就行了, 只有测试正常才能保存」): 测 POST 来的候选
    Web 服务 Key (空 = 测现值) —— 打一次逆地理回真伪, 通过 detail 就是
    toast 文案「正常」; 无效 Key (10001) / 网络不通算不过; 配额限流
    (10003 只发生在有效 Key 上) 报「有效但限流」。候选原样到高德 (mock
    客户端收到的就是它, strip 过)。"""
    seen: list[str] = []
    real_amap = roads_amap.AmapClient   # 桩换掉模块名后, 真类要提前留档

    def fake_client(payload):
        def make(key, transport=None, min_interval=0.0, timeout=8.0):
            del min_interval, timeout     # 桩不节流不等待
            seen.append(key)
            return real_amap(
                key, transport=httpx.MockTransport(
                    lambda request: httpx.Response(200, json=payload)))
        return make

    monkeypatch.delenv("AMAP_WEB_KEY", raising=False)   # env 已不是通道, 双保险
    owndb.get(AppSetting, 1).amap_web_key = ""  # conftest 的已初始化口径种着
    owndb.commit()                              # web key, 清掉才测得出「还没填」
    assert auth.post("/tesla/map/api/web-key-test").json() == \
        {"ok": False, "detail": "还没填高德的服务端 Key"}

    # 现值只认设置页存库 (2026-10-08 收敛): 保存后「测试」测它
    auth.post("/tesla/api/settings", json={"amap_web_key": "webkey-123"})
    monkeypatch.setattr("app.tesla.roads_amap.AmapClient",
                        fake_client({"status": "1", "info": "OK",
                                     "infocode": "10000",
                                     "regeocode": {"pois": [], "roads": [],
                                                   "addressComponent":
                                                   {"district": "福田区"}}}))
    assert auth.post("/tesla/map/api/web-key-test").json() == \
        {"ok": True, "detail": "正常"}
    # 候选优先: 框里给了就测框里的 (原样到高德); 空 key / 空白 = 测现值
    auth.post("/tesla/map/api/web-key-test", json={"key": " candidate-xyz "})
    assert seen == ["webkey-123", "candidate-xyz"]
    auth.post("/tesla/map/api/web-key-test", json={"key": "  "})
    assert seen[-1] == "webkey-123"

    monkeypatch.setattr("app.tesla.roads_amap.AmapClient",
                        fake_client({"status": "0", "info": "INVALID_USER_KEY",
                                     "infocode": "10001"}))
    r = auth.post("/tesla/map/api/web-key-test").json()
    assert r["ok"] is False and "10001" in r["detail"]

    monkeypatch.setattr("app.tesla.roads_amap.AmapClient",
                        fake_client({"status": "0", "info": "DAILY_QUERY_OVER_LIMIT",
                                     "infocode": "10003"}))
    r = auth.post("/tesla/map/api/web-key-test").json()
    assert r["ok"] is True and "限流" in r["detail"]

    def boom(request):
        raise httpx.ConnectError("no route")
    monkeypatch.setattr("app.tesla.roads_amap.AmapClient",
                        lambda key, transport=None, min_interval=0.0,
                        timeout=8.0: real_amap(
                            key, transport=httpx.MockTransport(boom)))
    r = auth.post("/tesla/map/api/web-key-test").json()
    assert r["ok"] is False and "网络" in r["detail"]


def test_settings_views_and_entries(auth):
    """设置拆视图挂全 (账号设置/数据来源/地图设置/驾驶员, 表单原样搬壳;
    账号 2026-09-27 从数据来源页拆出独立页, 用户点名排设置组前两页);
    3.0 的入口是抽屉设置组 (test_shell_wiring 钉住); 账号 2026-10-05 二改:
    账号名行内编辑 + 修改密码 + 登出分三张卡 (弹层退役, test_shell_views 钉住)。"""
    html = served_page(auth, "/tesla")
    for frag in ['id="view-settings-account"', '<h2>账号设置</h2>',
                 'id="view-settings-db"', 'id="view-settings-map"',
                 'id="view-settings-drivers"',
                 'id="tm-host"', 'id="tm-save"', "保存并连接", 'id="amap-key"',
                 'id="drv-list"', "/tesla/api/settings", "/tesla/api/drivers",
                 'id="toast"', "设为默认",
                 # 取参指引/「Key 的获取方式」折叠块 2026-10-10 撤 (用户点名
                 # 「设置界面上的说明去掉」, 指导集中 README) —— 负钉在 gone
                 # 清单里, 不许回潮
                 # 驾驶员页 10-04 左滑三钮 (v5): 常显钮退役, 改名是行内编辑
                 'class="swipe-edit set-def">设为默认', 'class="swipe-edit ren">改名',
                 'class="drv-input"', "window.confirm(`删除驾驶员",
                 'bindSwipeDelete($("#drv-list")']:
        assert frag in html, f"设置视图缺少片段 {frag}"
    # TeslaMate 卡布局 (2026-10-07 用户点名「端口和ip放在一行, 数据库名,
    # 账号密码分别占一行」): 主机+端口同住唯一一行 .row2, 数据库名/用户/
    # 密码三框各整行 (不在 row2 里)
    db_card = html[html.index('id="view-settings-db"'):html.index('id="tm-save"')]
    assert db_card.count('class="row2"') == 1
    r0 = db_card.index('<div class="row2">')
    row2 = db_card[r0:db_card.index("</div>", r0)]   # 从 row2 开标签起找它的闭合
    assert 'id="tm-host"' in row2 and 'id="tm-port"' in row2, "主机和端口该在同一行"
    for alone in ('id="tm-name"', 'id="tm-user"', 'id="tm-pass"'):
        assert alone not in row2, f"{alone} 该自己占一行"
    # 测试/保存统一行 (2026-12-18 用户令「测试, 保存统一放在下面」): 四张
    # Key 卡的卡内按钮行整组退役, 全页一对钉在钥匙卡下面 (测试次钮在前、
    # 保存主钮在后 —— 先测后存; 2026-10-06 的「添加测试按钮」「测试正常
    # 才能保存」口径不变, 只是收拢成一对)
    for frag in ('class="btn-row map-actions"',
                 'class="plain" id="map-test">测试</button>',
                 'class="primary" id="map-save">保存</button>'):
        assert frag in html, f"地图设置缺统一测试/保存行 {frag}"
    sm = auth.get("/tesla/static/js/view/settings-map.js").text
    for frag in ('$("#map-test").addEventListener',
                 '$("#map-save").addEventListener',
                 "mapLib.probeKey(",              # 高德 Web端候选: 走适配层探针
                                                     # (独立 iframe 建小图, 探针本体钉在 test_map_adapter)
                 "mapLib.probeBaiduKey(",         # 百度浏览器端 AK 同一支探针
                 'sendJSON("/tesla/map/api/web-key-test"',   # 服务端候选 POST 给服务端
                 '{ key: $("#amap-web-key").value.trim() }',   # 高德 Web服务候选打包
                 "保存消费掉通行",               # 通行一次性: 存完回灰再存要重测
                 '$("#map-save").disabled',      # 保存闸: 两把全过才解锁
                 'addEventListener("input"'):     # 输入一变作废重测
        assert frag in sm, f"地图设置脚本缺 {frag}"
    # 安全码掩码回显住 placeholder (2026-10-06 用户点名「安全码也是头尾」);
    # 折叠块的 markdown 条目与渲染器 2026-10-10 随说明撤下 (获取方式集中
    # README), 渲染器下岗不许回潮
    for frag in ('security_code_masked || "未设置"',
                 'web_key_masked || "未设置"', "setMapGate("):
        assert frag in sm, f"掩码回显缺 {frag}"
    assert "HOWTO_JS" not in sm and "mdItems" not in sm
    # 通行一次性 (2026-10-06 用户点名「修改后, 保存按钮灰色, 要测试通过
    # 才能保存」): 存完回灰再存要重测; 「留空保持」文案同日退役
    assert "保存消费掉通行" in sm
    assert "留空保持" not in sm
    # v12 的「测已保存值/未保存先拦」旧路退役 (与保存闸死循环, 不许回潮)
    assert "先保存再测" not in sm
    css = auth.get("/tesla/static/css/tesla-settings.css").text
    for frag in (".btn-row {", ".plain {"):
        assert frag in css, f"设置样式缺 {frag}"
    assert ".howto" not in css            # 折叠块样式随说明一起退役
    # 服务商切换复活 (2026-12-17 用户令「设置页支持地图供应商切换」);
    # 2026-12-18 用户令「切换改成下拉菜单」: 分段药丸 (prov-opt) 在设置页
    # 退役 (向导还在用, 样式留在 css), <select> 点选即存 (口径不变),
    # 百度两卡入册 —— 正钉在前; 地图样式选择/长说明仍退役 (样式固定幻影
    # 黑住适配层), 旧版 v1 服务商「下拉」骨架 (map-provider) 仍不许回魂
    for frag in ('id="prov-select"', '<option value="amap">高德</option>',
                 '<option value="baidu">百度</option>',
                 'id="baidu-js-ak"', 'id="baidu-server-ak"',
                 'JSON.stringify({ map_provider: prov })',
                 "probeBaiduKey"):
        assert frag in html, f"服务商切换片段缺失: {frag}"
    assert ".prov-opt.on {" in css   # 向导的 radio 行样式仍在 (设置页不用了)
    assert ".po-check {" in css
    for gone in ('id="map-provider"', "syncProviderRows",
                 # 四卡各自的 [保存][测试] 行 2026-12-18 随统一底行退役
                 # (id 前缀 amap-/amap-web-/baidu-js-/baidu-srv- 别回潮)
                 'id="amap-save"', 'id="amap-test"',
                 'id="amap-web-save"', 'id="amap-web-test"',
                 'id="baidu-js-save"', 'id="baidu-js-test"',
                 'id="baidu-srv-save"', 'id="baidu-srv-test"',
                 'id="amap-rows"', '<option value="osm">',
                 'id="amap-style"', "amap_style:", "styles/darkblue",
                 'id="amap-style-custom"', 'id="amap-now"', 'id="amap-web-now"',
                 "首次打开过一两秒才出现", "留空 = 保持现值",
                 "留空保持现值",   # 「留空保持」文案 2026-10-06 用户点名退役
                 '<details class="howto">', 'id="amap-howto"',
                 'id="amap-web-howto"', "参数怎么拿",
                 "docker compose exec"):   # 说明折叠块 2026-10-10 撤
        assert gone not in html, f"退役的片段回潮: {gone}"
    assert "无地名" not in html   # 深色样式有地名, 旧说法不许回潮
