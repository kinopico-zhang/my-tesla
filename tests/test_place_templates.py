"""地点显示模板测试 (2026-10-17 用户点名「高德给的地址要完完整整的结构化地
存起来, 然后在设置界面, 可以设置各个界面显示地点的模板」): 组件提取/模板
渲染/显示层口径的单元账 + 模板设置接口 (存/预览, 空串 = 回默认的独立语义)
+ 三张消费面 (行程起终点/充电地点/常用地点) 与设置页前端接线。
regeo 协议与 worker 轮次在 test_place_names; 别名并组细账在 test_place_alias。"""
from datetime import datetime

from app.tesla.models import Address, Geofence
from app.tesla.place_naming import (PlaceFields, place_fields, place_tpl_map,
                                    render_place, shown_place_name)
from app.tesla.repository.place_names import (PlaceInfo, place_name_row,
                                              save_place_name)
from app.tesla.roads_amap_wire import Regeocode
from tests.seed_factories import seed_addresses, seed_charging, seed_drive
from tests.tesla_static_files import served_page

TAPI = "/tesla/api/place-templates"
LOCS = "/tesla/trips/api/stats/locations"


# ---------------------------------------------------------------- 组件提取
def _geo():
    return Regeocode.model_validate({
        "pois": [{"name": "万象城", "distance": 200},
                 {"name": "远处商场", "distance": 500}],
        "roads": [{"name": "深南大道", "distance": 80}],
        "addressComponent": {"province": "广东省", "city": "深圳市",
                             "district": "南山区", "township": "粤海街道",
                             "streetNumber": {"street": "深南大道",
                                              "number": "88号"},
                             "adcode": "440305"},
        "formatted_address": "广东省深圳市南山区万象城"})


def test_place_fields_extracts_components():
    """v3 组件随行: 镇/门牌街/门牌号/最近道路/最近 POI/区划码/推荐串逐项
    提出 (POI/道路与取名策略同门, 就近一条)。"""
    assert place_fields(_geo()) == PlaceFields(
        township="粤海街道", street="深南大道", number="88号",
        road="深南大道", poi="万象城", adcode="440305",
        rec="广东省深圳市南山区万象城", raw="")


def test_place_fields_gates_and_none():
    """距离门与取名同门: POI >300m / 道路 >100m 不算「就在这」(门外空串,
    模板渲染出空不冒充); 境外/失败 (None) 全空。"""
    geo = Regeocode.model_validate({
        "pois": [{"name": "远处商场", "distance": 500}],
        "roads": [{"name": "远路", "distance": 400}]})
    f = place_fields(geo)
    assert f.poi == "" and f.road == ""
    assert place_fields(None) == PlaceFields()


def test_place_fields_truncates_to_columns():
    """截长对齐落库列 (place_name_row 同款, 双保险)。"""
    geo = Regeocode.model_validate({
        "addressComponent": {"township": "镇" * 40,
                             "streetNumber": {"street": "街" * 99,
                                              "number": "号" * 40},
                             "adcode": "1" * 20},
        "formatted_address": "推" * 200})
    f = place_fields(geo)
    assert (len(f.township), len(f.street), len(f.number),
            len(f.adcode), len(f.rec)) == (24, 48, 24, 12, 120)


def test_place_name_row_packs_fields():
    """v3 组件打包在 fields (逐个拆传会超参数上限): fields 缺省 = 组件全空
    (v1/v2 老路径手搓行不炸), 超长双保险截。"""
    row = place_name_row(
        7, "ok", 3, "万象天地", province="广东省", city="深圳市",
        district="南山区",
        fields=PlaceFields(township="粤海街道", street="深南大道",
                           number="88号", road="深南大道", poi="万象城",
                           adcode="440305", rec="推荐串", raw='{"pois":[]}'))
    assert (row.township, row.street, row.number, row.road, row.poi,
            row.adcode, row.rec, row.raw) == (
        "粤海街道", "深南大道", "88号", "深南大道", "万象城", "440305",
        "推荐串", '{"pois":[]}')
    old = place_name_row(8, "ok", 2, "旧名", province="广东省")
    assert old.township == "" and old.raw == "" and old.v == 2
    fat = place_name_row(9, "ok", 3, "x",
                         fields=PlaceFields(poi="p" * 80, raw="r" * 70000))
    assert len(fat.poi) == 60 and len(fat.raw) == 65535


# ---------------------------------------------------------------- 模板渲染
_INFO = PlaceInfo(name="万象天地", province="广东省", city="深圳市",
                  district="南山区", township="粤海街道", street="深南大道",
                  number="88号", poi="万象城", rec="广东省深圳市南山区万象城")


def test_render_place_substitutes_vars():
    assert render_place("{市}{区} · {POI}", _INFO) == "深圳市南山区 · 万象城"
    assert render_place("{省} {市} {区}", _INFO) == "广东省 深圳市 南山区"
    assert render_place("{名字}({门牌})", _INFO) == "万象天地(88号)"
    # {路} = 门牌街 || 最近道路 (同概念两个来源, 模板只记一条)
    assert render_place("{路}", _INFO) == "深南大道"
    assert render_place("{路}", _INFO._replace(street="", road="坂田大道")) \
        == "坂田大道"


def test_render_place_municipality_merges_province_into_city():
    """直辖市: 高德 city 层缺位 (city=[] 验形收编成空串), {市} 并省层, {省}
    渲染空 —— 省市算一个部件 (「北京市北京市」难看, 充电城市口径同款);
    省市都空的老行走同一条路。"""
    bj = PlaceInfo("国家大剧院", "北京市", "", "东城区", poi="人民大会堂")
    assert render_place("{省}{市}{区}", bj) == "北京市东城区"
    assert render_place("{市} · {POI}", bj) == "北京市 · 人民大会堂"
    assert render_place("{省}", bj) == ""    # 单取 {省} 渲染空 (回退默认)


def test_render_place_cleans_glue_and_keeps_unknown():
    """空组件不留悬空分隔: 首尾扫掉, 中间连排并回一段; 空白折成一个空格;
    不认识的变量原样保留 (写错看得见)。"""
    bare = PlaceInfo("旧名", "", "", "南山区")    # v1 老行: 组件全缺
    assert render_place("{区} · {镇} · {POI}", bare) == "南山区"
    assert render_place("{省} · 、{市}", _INFO._replace(province="")) == "深圳市"
    assert render_place("{区}\n  {POI}", _INFO) == "南山区 万象城"
    assert render_place("{foo}", _INFO) == "{foo}"


def test_render_place_empty_paths():
    """没模板 / 没缓存行 / 组件全缺渲染空 → "" (调用方走默认拼装)。"""
    assert render_place("", _INFO) == ""
    assert render_place("{区}", None) == ""
    assert render_place("{镇}·{POI}", PlaceInfo("旧名", "", "", "")) == ""


def test_place_tpl_map_first_seen():
    """高德名 → 组件行: 同名多址取先见 (同一展示名下的地址组件近乎相同)。"""
    m = place_tpl_map({1: PlaceInfo("甲", "", "", "一"),
                       2: PlaceInfo("甲", "", "", "二"),
                       3: PlaceInfo("", "", "", "")})
    assert set(m) == {"甲"} and m["甲"].district == "一"


def test_shown_place_name_display_only():
    """常用地点组名只动显示层: 没模板 / 别名没缓存行 → 原样 (用户起的名
    永远赢); 渲染空回原名; 隐藏查渲染名 (删除动作送来的是屏幕行名)。"""
    info = PlaceInfo("万象天地", "", "", "南山区", poi="万象城")
    assert shown_place_name("万象天地", info, "", set()) == "万象天地"
    assert shown_place_name("我的地库", None, "{区}", set()) == "我的地库"
    assert shown_place_name("万象天地", info, "{区} · {POI}", set()) \
        == "南山区 · 万象城"
    assert shown_place_name("万象天地", info, "{区} · {POI}",
                            {"南山区 · 万象城"}) is None    # 整组隐
    assert shown_place_name("万象天地", PlaceInfo("旧名", "", "", ""), "{镇}",
                            set()) == "万象天地"    # 老行组件缺: 渲染空回原名


# ---------------------------------------------------------------- 接口
def test_place_templates_roundtrip_and_empty_means_default(auth, owndb):
    """专用端点的立身之本 (主设置保存把空串当「保持现值」的密码语义, 模板
    的空串是合法值 = 回默认, 两家合不得一个接口): 全量提交, 现读现生效,
    首尾空白剥掉。"""
    assert auth.get(TAPI).json() == {"trips": "", "charging": "", "places": ""}
    r = auth.post(TAPI, json={"trips": "{区} · {POI}", "charging": "{POI}",
                              "places": "  {镇}{路}  "})
    assert r.json() == {"trips": "{区} · {POI}", "charging": "{POI}",
                        "places": "{镇}{路}"}
    assert auth.get(TAPI).json() == r.json()
    # 空提交把已存的盖掉 (= 回默认), 不是「保持现值」
    auth.post(TAPI, json={"trips": "", "charging": "", "places": ""})
    assert auth.get(TAPI).json() == {"trips": "", "charging": "", "places": ""}


def test_place_templates_rejects_overlong(auth, owndb):
    """模板上限 80 字 (schema 拦, 手搓请求也进不来)。"""
    r = auth.post(TAPI, json={"trips": "长" * 81, "charging": "", "places": ""})
    assert r.status_code == 422
    assert auth.get(TAPI).json()["trips"] == ""      # 没存进去


def test_place_templates_preview_builtin_samples(auth):
    """预览例子 = 三个内置示例地点 (2026-10-19 用户点名「示例随机搞几个
    有代表性的地点, 不要用用户的地点来示例」): 不读用户地名缓存 —— 一条
    全组件 / 一条直辖市 (city 空, {市} 并省层不重复) / 一条缺组件 (门牌/
    POI/推荐空, 示范缺件留空)。渲染单一源在服务端, 前端只搬运不重抄。"""
    d = auth.post(TAPI + "/preview",
                  json={"trips": "{省}{市}{区}", "charging": "{POI}",
                        "places": "{路}"}).json()
    assert [r["sample"] for r in d["rows"]] == \
        ["湖滨充电站", "梧桐小院", "湖畔营地"]
    assert d["rows"][0] == {"sample": "湖滨充电站",
                            "trips": "浙江省杭州市西湖区",
                            "charging": "湖滨步行街", "places": "保俶路"}
    assert d["rows"][1]["trips"] == "上海市黄浦区"   # 直辖市: {省} 空, {市} 并省层
    assert d["rows"][2]["charging"] == ""            # 缺组件: 渲染空 (前端回默认)
    assert d["rows"][2]["places"] == "珞狮南路"      # {路} 兜到最近道路


# ---------------------------------------------------------------- 三张消费面
def _save_full(owndb, addr_id=1):
    """地址 1 的组件齐全缓存行 (三张消费面共用)。"""
    save_place_name(owndb, place_name_row(
        addr_id, "ok", 3, "万象天地", province="广东省", city="深圳市",
        district="南山区",
        fields=PlaceFields(township="粤海街道", street="深南大道",
                           number="88号", poi="万象城")))


def test_trips_list_renders_place_template(auth, db, owndb):
    """行程起终点: 模板整行进 from_place/to_place (空 = None, 前端走本地
    拼装); 没缓存行的那头照旧 None。"""
    seed_addresses(db)          # 1=深圳南山(起), 2=东莞长安(终)
    seed_drive(db, id=1)
    _save_full(owndb)
    it = auth.get("/tesla/trips/api/sessions").json()["items"][0]
    assert it["from_place"] is None and it["to_place"] is None   # 没模板不套
    auth.post(TAPI, json={"trips": "{区} · {POI}", "charging": "", "places": ""})
    it = auth.get("/tesla/trips/api/sessions").json()["items"][0]
    assert it["from_place"] == "南山区 · 万象城"
    assert it["to_place"] is None          # 终点没缓存行: 渲染空回退默认


def test_charging_place_template_and_geofence_wins(auth, db, owndb):
    """充电地点: 模板整行进 place; 围栏名 (家/公司) 是用户手定的, 有它就
    不套; 详情与列表同口径。"""
    seed_addresses(db)
    db.add(Geofence(id=1, name="家"))
    seed_charging(db, id=1)                                   # 09-07, 无围栏
    seed_charging(db, id=2, geofence_id=1,
                  start_date=datetime(2026, 9, 8, 10, 0),
                  end_date=datetime(2026, 9, 8, 12, 0))
    _save_full(owndb)
    auth.post(TAPI, json={"trips": "", "charging": "{区} · {POI}", "places": ""})
    by_id = {i["id"]: i
             for i in auth.get("/tesla/charging/api/sessions").json()["items"]}
    assert by_id[1]["place"] == "南山区 · 万象城"
    assert by_id[2]["place"] is None and by_id[2]["location"] == "家"
    assert auth.get("/tesla/charging/api/sessions/1").json()["place"] \
        == "南山区 · 万象城"          # 详情同口径


def test_locations_template_display_only(auth, db, owndb):
    """常用地点: 组名套模板只动显示层 —— raws/details (改名/管理键) 照旧
    raw 名; 别名 (用户起的名) 不套; 删除按屏幕行名 (渲染名) 隐整组。"""
    db.add(Address(id=1, name="华为立体车库",
                   display_name="广东省深圳市龙岗区",
                   latitude=22.61, longitude=114.06))
    seed_drive(db, id=1, start_address_id=1, end_address_id=None)
    seed_drive(db, id=2, start_address_id=1, end_address_id=None,
               start_date=datetime(2026, 9, 11, 2, 0),
               end_date=datetime(2026, 9, 11, 3, 0))
    _save_full(owndb)
    auth.post(TAPI, json={"trips": "", "charging": "", "places": "{区} · {POI}"})
    assert auth.get(LOCS).json() == [
        {"name": "南山区 · 万象城", "trips": 2, "lat": 22.61, "lng": 114.06,
         "raws": ["万象天地"], "orig": None,
         "spots": [{"lat": 22.61, "lng": 114.06}],
         "details": [{"name": "万象天地", "trips": 2,
                      "lat": 22.61, "lng": 114.06}]}]
    # 别名赢过模板: 用户起的名不在缓存里, 天然不套 (raws 照旧是改名键)
    auth.post("/tesla/trips/api/stats/place-alias",
              json={"places": ["万象天地"], "alias": "我的地库"})
    locs = auth.get(LOCS).json()
    assert locs[0]["name"] == "我的地库" and locs[0]["raws"] == ["万象天地"]
    auth.post("/tesla/trips/api/stats/place-alias",
              json={"places": ["万象天地"], "alias": ""})     # 还原
    # 删除送的是屏幕行名 (渲染名): 命中隐整组
    auth.post("/tesla/trips/api/stats/place-hide",
              json={"places": ["南山区 · 万象城"], "hidden": True})
    assert auth.get(LOCS).json() == []


# ---------------------------------------------------------------- 设置页接线
def test_place_template_card_wiring(auth):
    """设置页「地点显示」独立页 (2026-10-18 五改, 后两改用户点名「独立配
    置页面, 不要和常用地点放在一起」+「一界面一卡, 输入框是 tag 列表的
    空间, 键盘上的内容就是部件」): 一界面一卡 (标题 + tag 列表输入区 +
    2-3 条例子), 文本框整链退役 —— 模板拆成最小单元标签, 键盘部件键接
    末尾; 2026-10-19 键盘改系统键盘样底部悬浮 (fixed 列底滑入滑出, 滚
    动容器垫键盘高), 例子只吃内置示例地点; 保存走专用端点, 改动停
    300ms 防抖换例子 (进页预取), 三张列表卡优先吃服务端渲染行。同日删
    两段说明文字 (标题下操作 hint + 末段规则); 同日用户点名「点击
    inputbox 里的标签不要删除」: 标签退役删除路 (span 纯展示, 删除只走
    键盘「删除」键), 输入域翻真 <button> (div+role 扮演与三条豁免指令
    退役); 同日「ui 重新设计要视觉对齐」: 样例列定宽 + 保存键满行 +
    键盘侧距 16 与卡同竖线; 同日 v17 批 (用户点名「标题和输入框太近」
    +「间隔, 空格, 删除, 清空, 收起, 都用符号表示」+「键盘把常用地点
    的 panel 挡住了」): 末行控制键键面全符号 (含义小字照旧), 标题下
    12px 气口, 垫高过渡期补滚分两把 (transitionend 补终位 —— 末端卡
    不被键盘压住); 同日 v18 批 (用户点名「空格按钮去掉」「下面的几个
    按钮都不需要文字」「除了 dot 还需要 _, - 等等」「删除功能只保留
    backspace」): ␣/∅ 退役, 含义小字整行退役 (纯符号键), 分隔符补齐
    、 - _ —— 末行定稿 · 、 - _ ⌫ ▼ 六键 6 列, 退光 = 回默认; 同日
    v19 批 (用户报「改回默认了, 行程页没变回来」, 两层根因): 保存改
    自动 —— 改动停 300ms 即落库 (收键盘/换页冲最后一把), 保存键整链
    退役; 存好广播 ptpl:save, 行程/充电页打脏标记下次进页现拉; 垫高
    --ptpl-kbh 挪到 body (fab 默认锚抬升要读, tesla-base); 同日 v20 批
    (用户点名「inputbox 太窄了, 要跟 panel 一样宽」+「高度调低一点」):
    button 外层是原子行内盒, display:flex 只改内层不拉伸 —— 输入域
    width:100% 显式拉满卡内容区, 高 60→52 内衬 10→8。"""
    page = served_page(auth, "/tesla")
    for frag in ('data-view="settings-place-display"', 'id="ptpl-scroll"',
                 "<h2>地点显示</h2>",
                 'id="ptpl-card-trips"', 'id="ptpl-card-charging"',
                 'id="ptpl-card-places"',
                 'id="ptpl-field-trips"', 'id="ptpl-field-charging"',
                 'id="ptpl-field-places"',
                 'id="ptpl-ex-trips"', 'id="ptpl-ex-charging"',
                 'id="ptpl-ex-places"',
                 'id="ptpl-kb"', 'id="ptpl-vars"', 'id="ptpl-acts"',
                 '<button type="button" class="ptpl-field" id="ptpl-field-trips"',
                 "settings-place-display.js?v=6"):
        assert frag in page, f"地点显示页缺少 {frag}"
    # 独立页住常用地点之后 (设置组里); 三张卡都在这个视图段里
    assert page.index('data-view="settings-places"') < \
        page.index('data-view="settings-place-display"') < \
        page.index('id="ptpl-card-trips"') < \
        page.index('data-view="settings-tasks"')
    for gone in ('id="ptpl-preview"', 'id="ptpl-presets"', 'id="ptpl-seps"',
                 'inputmode="none"', 'id="ptpl-trips"',   # 文本框/速选/常驻预览退役
                 'class="ptpl-vars"', "点一下要改的卡片",   # 10-19 两段说明文字退役
                 "没数据的部件自动留空",
                 "$(`#ptpl-card-${k}`).appendChild(kb)",   # 10-19 键盘改底部悬浮, 搬家退役
                 "还没有地名样例",                          # 例子只吃内置示例, 空态退役
                 "ptplUnits[k].splice(Number(tag.dataset.i), 1)",   # 10-19 点标签退役删除路
                 'role="button" aria-label="编辑行程',      # 输入域翻真 button, div 扮演退役
                 ".ptpl-tag:active",                        # 标签纯展示, 按下回响随删
                 '["空格", "间隔", " "]',                    # v17 末行键面换符号, 文字脸退役
                 '"删除", "去末尾"', '"清空", "回默认"',
                 '"收起", "关键盘"',
                 '"␣", "间隔", " "',                        # v18 ␣ 空格键退役
                 '"∅", "回默认", "clear"',                   # v18 ∅ 清空键退役 (删除只留 ⌫)
                 '"⌫", "去末尾", "back"', '"▼", "关键盘", "close"',   # v18 含义小字退役, 三元组变二元
                 'id="ptpl-save"',                          # v19 保存改自动, 保存键整链退役
                 "地点显示已保存",                          # v19 保存成功 toast 随保存键退役
                 "$(\"#ptpl-save\")"):
        assert gone not in page, f"键盘化中间态残党 {gone}"
    for frag in ('getJSON("/tesla/api/place-templates")',
                 '"/tesla/api/place-templates/preview"',
                 "setTimeout(ptplSettle, 300)",   # v19 防抖一把两用: 落库 + 换例子
                 "PTPL_VARS", "PTPL_SEPS", "PTPL_ACTS",
                 "ptplParse", "ptplActivate", "ptplClose", "ptplChanged",
                 "ptplSettle",                      # v19 自动存 (存好广播消费页)
                 'dispatchEvent(new Event("ptpl:save"))',
                 "trTplStale", "chgTplStale",       # 消费页脏标记 (行程/充电)
                 'addEventListener("ptpl:save"',
                 "地点显示保存失败",                # v19 自动存只在失败时出声
                 '<span class="ptpl-tag',          # 10-19 标签 span 纯展示
                 '[["·", " · "], ["、", "、"], ["-", "-"], ["_", "_"]]',   # v18 分隔符四件 (dot 外补 、 - _)
                 '"⌫", "back"', '"▼", "close"',   # v18 末行纯符号二元组 (含义小字退役)
                 'scroll.addEventListener("transitionend", ptplPadLift)',  # v17 补滚第二把
                 'if (ptplActive === k) lift()',   # (垫高过渡完补终位, 目标没换才补)
                 'kb.classList.add("on")',      # 10-19 键盘底部滑入
                 'document.body.style.setProperty("--ptpl-kbh"',   # v19 垫高挂 body (fab 抬升要读)
                 'document.body.style.removeProperty("--ptpl-kbh"',
                 'e.target.closest("#ptpl-kb")',   # 点键盘自己不收
                 "hide: ptplClose",                        # 换页收键盘
                 "d.rows.map",                            # 例子区吃 rows
                 "min-width: 5em",             # 10-19 样例列定宽: 对照文字起笔齐平
                 ".ptpl-card h2 { margin-bottom: 12px; }",   # v17 标题与输入域 12px 气口
                 "#ptpl-acts { grid-template-columns: repeat(6, 1fr); }",  # v18 末行六键 6 列
                 ".ptpl-key.sym { padding: 11px 2px; }",    # v18 单行键竖衬 (触摸高)
                 ".ptpl-key.sym .ptpl-vlb { font-size: 19px; font-weight: 500; }",   # v17 符号键脸
                 "width: 100%; min-height: 52px; padding: 8px 10px;",   # v20 拉满卡内容区 + 高 52
                 "padding: 10px 16px calc(10px + env(safe-area-inset-bottom, 0px))",  # 键盘侧距 16
                 "it.from_place || shortPlace(it.from_region",     # 行程卡
                 "it.from_place || gtrShortPlace(it.from_region",  # 分组明细卡
                 "if (it.place) return [it.place];"):              # 充电卡
        assert frag in page, f"地点显示接线缺少 {frag}"
    # 抽屉入口: 设置组里独立行 + 图标
    drw = auth.get("/tesla/static/js/tesla-drawer.js").text
    assert '{ key: "settings-place-display", lb: "地点显示" }' in drw
    assert '"settings-place-display": "<polyline' in drw
