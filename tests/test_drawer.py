"""3.3.0 侧滑抽屉菜单测试 (定稿, 用户点名「还是改成侧滑抽屉式的菜单吧,
不要底部常驻了菜单了」): 底部常驻页签 (tab-dock) 整链退役, 左抽屉纯导航
—— 车辆选择 3.3.0 定稿住抽屉顶 (点 pill 全局 setCar), 时间筛选整个下线
(所有视图全时段), 账号卡住设置页; 二级页直挂菜单入口, 二级之间的横滑
切换取消 (sub-pager/sub-tabs 随件退役)。

重点是对账: NAV_GROUPS (tesla-drawer.js) 与 app.html 的视图顺序是两处
手工同步的事实源, 靠肉眼必丢页 —— 对账钉住, 丢页/错序立即红。树状窄版
改款 (窄一点/树状/图标/iOS 风格) 的结构钉住 test_drawer_tree; tab-dock
时代的反向钉 (不许回潮) 住 test_shell_wiring/test_asset_versions。
"""
import re

from tests.tesla_static_files import page_js, served_page

SHELL = "/tesla"
DRAWER_JS = "js/tesla-drawer.js"


def _js(auth, name):
    return auth.get(f"/tesla/static/{name}").text


def _nav_groups(js):
    """NAV_GROUPS 抠成 [组名, [页键]] 列表 (保持声明序)。年度组的年份
    叶行是动态拼键 (YR_YEARS.map, 键 = "yr-" + 年) —— 按同一公式展开。"""
    from datetime import datetime
    i = js.index("const NAV_GROUPS")
    block = js[i:js.index("];", i)]
    groups = []
    for m in re.finditer(r'lb: "([^"]+)", items: \[([^\]]*)\]', block):
        body = m.group(2)
        if "YR_YEARS.map" in body:
            keys = [f"yr-{y}"
                    for y in range(datetime.now().year, 2024, -1)]
        else:
            keys = re.findall(r'key: "([\w-]+)"', body)
        groups.append((m.group(1), keys))
    return groups


# ---------------------------------------------------------------- 骨架
def test_drawer_anatomy(auth):
    """左抽屉: 蒙版 + 本体 (内容宽 min(180px, 88vw) —— 两轮收窄, 刚够排
    下最长标签), 纯导航 —— 只有 #drw-nav 一个孩子。菜单圆键 2026-09-27
    退役, 2026-10-12 以独立悬浮键 #menu-fab 复活 (Safari 左缘右划是系统
    后退手势, 边缘呼出在 Safari 用不了); 旧名 menu-key 是进 #bar-row 的
    旧机制, 不许回潮 (新键不动任何现有控件布局)。刷新按钮不回潮 (每个
    视图都能下拉刷新, 是冗余入口)。"""
    page = served_page(auth, SHELL)
    for token in ('id="drawer-mask"', '<aside id="drawer"',
                  'class="drw-nav" id="drw-nav"', 'id="bar-row"'):
        assert token in page, f"抽屉骨架缺 {token}"
    assert 'id="menu-key"' not in page and "#menu-key {" not in page   # 旧圆键不回潮
    assert page.index('id="fb-pop"') < page.index('id="drawer-mask"')   # 层序
    i = page.index("\n#drawer {")   # 行首锚: 避开 base.css 的 layer-anim 选择器
    block = page[i:page.index("}", i)]
    for frag in ("width: min(180px, 88vw)", "transform: translateX(-100%)",
                 "rgba(22,22,24,.88)", "blur(24px) saturate(180%)",
                 "var(--ease-ios)"):
        assert frag in block, f"抽屉本体缺 {frag}"
    assert "#drawer.on { transform: translateX(0); }" in page
    assert "#drawer.dragging { transition: none; }" in page   # 拖拽期不过渡
    assert 'id="refresh-btn"' not in page and "refresh-spin" not in page


def test_nav_groups_match_dom(auth):
    """NAV_GROUPS ↔ DOM 对账: 组数/组序/组内页序一一对应 (js 的 items
    vs app.html main 里 section 的先后); 顺序按用户原话 状态/行程/充电,
    2026-12-30 年度回顾升一级组插充电后 (3.17.0), 设置殿后。年度组的
    年份叶行 (yr-<年>) 是同段落不同年的参数行 —— 不对应独立 section,
    DOM 位置对账到 yearreview 那一段。"""
    from datetime import datetime
    groups = _nav_groups(_js(auth, DRAWER_JS))
    assert [lb for lb, _ in groups] == ["状态", "行程", "充电", "年度回顾", "设置"]
    yr_years = [f"yr-{y}" for y in range(datetime.now().year, 2024, -1)]
    assert dict(groups) == {
        "状态": ["live"],
        "行程": ["trips", "tripstats", "groups", "map"],   # 行程统计 2026-09-27
        "充电": ["charging", "stats", "battery", "chargemap"],   # 电池健康度 2026-09-27
        "年度回顾": yr_years,          # 2026-12-30 升一级组 (3.17.0): 年份参数行
        "设置": ["settings-account", "settings-db", "settings-map",
                 # 账号 09-27 拆页居首; 常用地点 09-30 (改名管理入口);
                 # 地点显示 10-18 拆独立页; 后台任务 10-15 (回填进度/重启面板)
                 "settings-drivers", "settings-places",
                 "settings-place-display", "settings-tasks",
                 "changelog"]}
    # 18 个真实视图里 yearreview 本尊没有导航行 (年份参数行代之, 2026
    # 起每年一行), 其余 17 个一一对应
    assert sum(len(p) for _, p in groups) == 17 + len(yr_years)
    html = served_page(auth, SHELL)
    keys = [k for _, pages in groups for k in pages]
    # 年份参数行对账到 yearreview 段; 其余行必须一一对应独立段
    pos = [html.index(f'data-view="{"yearreview" if k.startswith("yr-") else k}"')
           for k in keys]
    assert pos == sorted(pos), "视图顺序与 NAV_GROUPS 不符"
    # 3.10.0 分组明细「详细行程」住进行程弹层当第四页 (跟行驶轨迹/行驶数
    # 据/行驶统计并列), 不再是二级页 —— data-view 计数回到真实视图数
    assert html.count('data-view="') == 18               # 对账没丢页没多页


# ---------------------------------------------------------------- 开合与拖拽
def test_drawer_open_close_wiring(auth):
    """开合两路: 点蒙版收 / Esc 收 (剥层链中环, 关了就
    stopImmediatePropagation 拦住往下传); 开 = 全局悬浮菜单键 #menu-fab
    (2026-10-12 复活: Safari 左缘右划是系统后退, 边缘呼出在 Safari 用不
    了) + 任意页右划 (地图页左缘条)。开抽屉顺带收筛选弹层。"""
    js = _js(auth, DRAWER_JS)
    for frag in ('$("#drawer-mask").addEventListener("click", closeDrawer)',
                 'if (e.key !== "Escape" || !drawerShown) return;',
                 "e.stopImmediatePropagation();", "closeFbPop();"):
        assert frag in js, f"开合接线缺 {frag}"
    # 2026-10-19 键可拖动换位: click 是轻点路, 拖完那一拍是手势尾声要吞
    assert '$("#menu-fab").addEventListener("click", () => {' in js
    assert "if (fabDragged) { fabDragged = false; return; }" in js
    assert "openDrawer();" in js
    assert '$("#menu-key")' not in js, "旧圆键接线不许回潮 (新键是 #menu-fab)"
    # Esc 链挂载顺序: 详情链 (视图脚本加载期) → 抽屉 → 筛选弹层 —— 一层
    # Esc 只关一层, bootDrawer 必须先于 bindFilterBar 挂
    boot = _js(auth, "js/tesla-app-boot.js")
    assert boot.index("bootDrawer();") < boot.index("bindFilterBar();")
    assert "→ 抽屉 → 筛选弹层" in boot


def test_menu_fab_floating(auth):
    """全局悬浮菜单键 (2026-10-12): 独立悬浮 —— 不进 #bar-row, fixed 左下角
    (同日用户点名放左边); 菜单开着藏键 (蒙版半透明, 不藏会透出来)。底距
    恒定不走 --bar-clear (同晚用户点名「位置忽上忽下, 不是全局固定」):
    no-bar 视图曾把 --bar-clear 砍到安全区, 地图双页又曾让位抬 130 ——
    三档高度。现在恒取「屏底条那档」(bar-h+32+安全区 = 条视图原值分毫
    不动, 其余视图一律同高); 地图双页让位块退役, 图例/回放日期改挪画布
    右上 (钉在 map/chargemap 各自测试)。
    2026-10-19 用户点名「拖动设置菜单按钮, 可以移动位置」: 默认锚分毫
    不动, 拖过的位记 localStorage 钉回 (左/top 顶掉默认 left/bottom,
    列内收口); 从键上起手的触摸归键, 「从键上右划照旧开抽屉」退役。
    同日用户点名「要全局顶层, 不能被其他组件遮挡」: 层序翻 --z-fab
    (全场最高, 充电弹层/回放/alert/toast 全在下面); 地点显示键盘开着
    时默认锚抬到键盘上方 (--ptpl-kbh 挂 body, fab 跟着滑), 拖过位的键
    inline 顶着不受抬升。"""
    page = served_page(auth, SHELL)
    assert page.count('id="menu-fab"') == 1                    # 全壳唯一
    assert '<button type="button" id="menu-fab" aria-label="打开菜单">' in page
    assert page.index('id="menu-fab"') < page.index('<div id="bar-row">')  # 条外
    i = page.index("#menu-fab {")
    block = page[i:page.index("}", i)]
    for frag in ("position: fixed", "left: 14px",
                 "bottom: calc(var(--bar-h) + 32px + env(safe-area-inset-bottom))",
                 "z-index: var(--z-fab)", "width: var(--bar-h)",
                 "transition: bottom .3s var(--ease-ios)"):   # 键盘开合随垫高滑
        assert frag in block, f"悬浮键几何缺 {frag}"
    # 恒定锚不许回潮: 按视图抬键 (地图双页 130) 与 --bar-clear 口径退役
    assert "main:has(#view-map:not([hidden])) ~ #menu-fab" not in page
    assert "main:has(#view-chargemap:not([hidden])) ~ #menu-fab" not in page
    assert "bottom: calc(var(--bar-clear) + 130px);" not in page
    # 菜单开着: 藏键 (抽屉挂 on 即 display:none —— 蒙版半透明, 不藏会透出)
    assert "body:has(#drawer.on) #menu-fab { display: none; }" in page
    assert "body.layer-anim #menu-fab," in page                # 磨砂幽灵收编
    # 2026-10-19 用户点名「要全局顶层」: 键盘开时默认锚抬到键盘上方 (垫高
    # 挂 body 的 --ptpl-kbh, fab 滑上去不闪跳; 拖过位的键 inline 顶掉
    # bottom, 不吃这条)
    assert "body:has(#ptpl-kb.on) #menu-fab {" in page
    assert "bottom: calc(var(--ptpl-kbh, 0px) + 16px);" in page
    # 2026-10-19 用户点名「拖动设置菜单按钮, 可以移动位置」: 按住拖到哪钉
    # 到哪, 松手记 localStorage (tesla.fabPos), 轻点照旧开抽屉 (拖完那拍
    # click 吞掉); 起手全给键 (touch-action none), 左缘右划呼出让位
    assert "touch-action: none;" in block, "拖动换位要掐系统手势 (touch-action)"
    assert "#menu-fab.drag { transform: translateZ(0) scale(1.06); }" in page
    for frag in ('const FAB_STORE = "tesla.fabPos";',
                 "function fabApply(", "function bindFabDrag()", "fabRestore();",
                 "fab.setPointerCapture(pid)",        # 指针捕获: bindDrawerDrag 同款路线
                 "Math.abs(dx) < GESTURE_SLOP && Math.abs(dy) < GESTURE_SLOP"):
        assert frag in page, f"悬浮键拖动接线缺 {frag}"
    # 不掺和屏底条几何: no-chips/no-bar 机制原样 (钉在 test_global_chips_retired)
    assert 'document.body.classList.toggle("no-bar", noChips);' in page_js(auth, SHELL)


def test_drawer_drag_wiring(auth):
    """拖拽跟手: 视图右划开 (手势仲裁 drawer 支线转来, 快速右甩 flick 也
    算开); 抽屉身上左划收 (指针捕获, 竖滚放弃, 系统打断弹回开着); 蒙版
    浓度跟手。抽屉也是 fixed + 磨砂 + transform 的层: 7556 第五道保险
    (视口折腾后的微变换收净) 复用 bindSheetSettle。"""
    js = _js(auth, DRAWER_JS)
    ges = _js(auth, "js/tesla-gesture.js")
    for frag in ('mode = "drawer"', "drawerDragMove(dx);", "drawerDragEnd();"):
        assert frag in ges, f"手势仲裁缺 {frag}"
    for frag in ("const flick = dragVx > 0.5;", "d.setPointerCapture(pid);",
                 "if (dx < -w / 3 || (vx < -0.5 && dx < -20)) closeDrawer();",
                 "mask.style.opacity = String(0.5 * (x / w));"):
        assert frag in js, f"抽屉拖拽缺 {frag}"
    assert 'bindSheetSettle($("#drawer"), "on");' in js


def test_gesture_surfaces_and_edges(auth):
    """视图手势面: 各视图滚动器/手势面都接 drawer: true (17 处绑定); 地图
    类画布手势全给引擎 —— 右划开抽屉入口折到画布左缘 40px 窄条 (10-01
    用户报左缘手指常落卡外; #lv-gutter 10-04 / #cm-gutter 10-05 补缝条)。"""
    js = page_js(auth, SHELL)
    assert js.count("{ drawer: true, ptr: true,") == 20  # 第四页 gtr-scroll 走 drawer: false (分页器内);
                                                         # 后台任务页 task-scroll 同款绑定 (10-15);
                                                         # 地点显示页 ptpl-scroll 同款 (10-18);
                                                         # 年度回顾 yr-scroll 同款 (12-29)
    for edge in ("cm-edge", "cm-gutter", "fp-edge", "fp-gutter", "lv-edge"):
        assert f'bindGestures($("#{edge}"), {{ drawer: true }});' in js, \
            f"{edge} 边条绑定缺"
    page = served_page(auth, SHELL)
    for token in ('class="drawer-edge" id="lv-edge"', 'id="fp-edge"',
                  'id="cm-edge"', 'id="cm-gutter"'):
        assert token in page, f"边条骨架缺 {token}"
    block = page[page.index(".drawer-edge {"):page.index("}", page.index(".drawer-edge {"))]
    for frag in ("position: absolute", "left: 0", "width: 40px", "touch-action: none",
                 "z-index: 40"):
        assert frag in block, f"边条规则缺 {frag}"


def test_footprint_map_gate(auth):
    """足迹地图闸 (2026-10-06 用户点名「足迹道路拟合的 key 没填, 那么足迹
    地图将不可用, 菜单灰色」): 没配 Web 服务 Key 就没有道路拟合数据, 整页
    没意义 —— 菜单叶行灰掉不可点 (pointer-events 掐掉), navigate 拦旁路
    (上次停留视图恢复), 地图设置存上 Key 即时开闸 (mapSetLoad 同步现值,
    不用刷新); 默认放行, 设置拉取失败不误锁。"""
    js = _js(auth, DRAWER_JS)
    for frag in ("function setMapGate(", "function mapGateOpen()",
                 "async function initMapGate()", 'drw-leaf[data-nav="map"]',
                 'classList.toggle("off"', "web_key_masked", "initMapGate();"):
        assert frag in js, f"足迹地图闸缺 {frag}"
    nav = _js(auth, "js/tesla-navigation.js")
    assert 'if (key === "map" && !mapGateOpen()) return;' in nav, \
        "navigate 没拦足迹地图旁路"
    css = _js(auth, "css/tesla-drawer.css")
    assert ".drw-leaf.off { opacity: .4; pointer-events: none; }" in css, \
        "闸灰行样式缺"


def test_drawer_edge_unified(auth):
    """左缘右划统一呼出 (2026-10-07 用户点名「所有页面都要有统一的呼出设
    置菜单的逻辑: 左边缘任意位置右划」): 壳级 bindDrawerEdge 在 document
    捕获段挂一遍 —— 任何视图的任何表面 (页头/筛选条/没绑手势的角落) 起手
    ≤40px 右拖 → 抽屉, 不再靠每个视图自己记得绑。四处让位: .drawer-edge
    (地图页边条/缝条自己的 bindGestures 认, 双喂会掐死甩动测速) / 弹层
    (.sheet/#placed-sheet 有自己的层级) / 抽屉已开 / 悬浮菜单键 (2026-10-19
    起键可拖动换位, 键上起手归拖键)。手势仲裁同步让出左缘带: 滚动器
    drawer 支线只认起手 >40px 的。"""
    js = _js(auth, DRAWER_JS)
    for frag in ("const DRAWER_EDGE = 40;", "function bindDrawerEdge()",
                 # 只管列左缘带: drawerEdgeX 减掉大屏居中的列偏移 (手机恒 0)
                 "drawerEdgeX(t.clientX) > DRAWER_EDGE",
                 "const drawerEdgeX = x => {",
                 'input[type="range"], .drawer-edge, ',   # 滑块/边条/弹层让位
                 '"#drawer, #drawer-mask, .sheet, #placed-sheet, "',
                 '"#menu-fab")) return;',   # 10-19 键上起手归拖键, 右划不开抽屉
                 "e.preventDefault();",            # 认下后掐原生滚动
                 "drawerDragMove(dx);", "{ capture: true, passive: false }",
                 "bindDrawerEdge();"):             # bootDrawer 挂上
        assert frag in js, f"左缘统一呼出缺 {frag}"
    ges = _js(auth, "js/tesla-gesture.js")
    # 滚动器 drawer 支线让出左缘带 (列内口径); .drawer-edge 例外 (边条/缝条
    # 自己认)
    assert "drawerEdgeX(sx) > DRAWER_EDGE" in ges, \
        "手势仲裁没让出左缘带"
    assert 'el.classList.contains("drawer-edge")' in ges
    for name in ("DRAWER_EDGE", "drawerEdgeX"):
        assert name in ges.split("/* global")[1].split("*/")[0], \
            f"{name} 没进手势仲裁的全局声明"


# ---------------------------------------------------------------- 导航通路
def test_navigation_plain_hidden(auth):
    """navigate 唯一通路: 页面各自 hidden 切换 (3.3.0 草稿的 tab-group 组
    路由已撤); 冷启首跳把默认亮着的状态页藏净 (P2 叠影教训)。"""
    nav = _js(auth, "js/tesla-navigation.js")
    for frag in ("prev.el.hidden = true;", "next.el.hidden = false;",
                 'document.querySelectorAll("main > .view").forEach(v => { v.hidden = true; });',
                 "冷启首跳", "syncDrawerNav(key);"):
        assert frag in nav, f"navigation 缺 {frag}"
    for gone in ("TABS", "hideGroup", "showGroup", "pagerEl", ".scrollTo("):
        assert gone not in nav, f"组路由残留: {gone}"
    html = served_page(auth, SHELL)
    assert html.count('<section class="view"') == 18    # 18 抽屉页 (年度回顾 12-29 加入)
    assert 'class="view" id="view-live" data-view="live">' in html   # 唯一亮着
    assert len(re.findall(r'<section class="view"[^>]* hidden>', html)) == 17


def test_boot_default_live(auth):
    """冷启缺省落「状态」页 (3.3.0 前是充电记录); tab-dock 接线不留残影。"""
    js = _js(auth, "js/tesla-app-boot.js")
    assert ': (VIEWS[lastView] ? lastView : "live")' in js
    assert "bootDrawer();" in js
    assert "bindTabDock" not in page_js(auth, SHELL)


def test_selecting_hides_bottom_stack(auth):
    """多选态藏屏底悬浮条 (#bar-row, 圆键退役后只剩筛选条) —— selbar 占
    屏底槽 (悬浮菜单键 #menu-fab 在条上方一档, 不与 selbar 重叠, 不用
    藏); 磨砂幽灵对策 (layer-anim) 三选择器 (悬浮键/筛选条/抽屉)。"""
    page = served_page(auth, SHELL)
    assert "body.selecting #bar-row { display: none; }" in page
    for sel in ("#menu-fab,", "#filter-bar,", "#drawer {"):
        assert f"body.layer-anim {sel}" in page


# ---------------------------------------------------------------- 全局 chips
def test_global_chips_retired(auth):
    """全局 chips 双双退役: 车辆选择定稿住抽屉顶 (点 pill 全局 setCar, 车辆
    卡钉在 test_drawer_tree), 时间筛选整个下线 (用户令「时间筛选去掉, 所有
    的视图都是所有时间」) —— #shell-stash/时间菜单/日历/参数拼装整链拆掉,
    筛选条只剩各视图自己的 chips; 菜单圆键 2026-09-27 退役后, 没注册
    chips 的视图整条 #bar-row 收起, 底部让位 --bar-clear 跟着收
    (body.no-bar, 几何在 tesla-base)。"""
    page = served_page(auth, SHELL)
    js = page_js(auth, SHELL)
    for gone in ('id="shell-stash"', 'id="time-menu"', "GLOBAL_CHIP_VIEWS",
                 "timeLabel", "timeRangeParams", "onTimeChange",
                 'id: "car"', "currentCarLabel", "function stashBack()"):
        assert gone not in page, f"全局 chips 残留 {gone}"
    assert auth.get("/tesla/static/js/tesla-time-range.js").status_code == 404
    assert '$("#bar-row").classList.toggle("no-chips", noChips);' in js
    assert "#bar-row.no-chips { display: none; }" in page
    assert 'document.body.classList.toggle("no-bar", noChips);' in js
    assert "body.no-bar { --bar-clear: calc(env(safe-area-inset-bottom) + 10px); }" in page
    assert 'setCar(b.dataset.car === "" ? null : +b.dataset.car);' in js


# ---------------------------------------------------------------- 账号卡
def test_account_card(auth):
    """账号三卡 (3.3.0 从抽屉底部搬来, 2026-09-27 拆成账号设置独立页 —— 设置组
    首位, 数据来源第二), id 沿用抽屉时代命名; 2026-10-05 二改 (用户点名): 账号
    名行内编辑 + 修改密码 + 登出分三张卡, 说明行退役; 抽屉本体纯导航 —— 账号
    不在抽屉里 (车辆选择定稿住抽屉顶, 时间筛选已下线)。"""
    page = served_page(auth, SHELL)
    for token in ('id="acct-card"', 'id="acct-name"', 'id="acct-badge"',
                  'id="me-name-input"', 'id="me-name-cancel"',
                  'id="pass-card"', 'id="me-pass-save"', 'id="logout"',
                  "acct-out", '<h2>账号设置</h2>', 'id="acct-scroll"'):
        assert token in page, f"账号卡缺 {token}"
    acct = page.index('data-view="settings-account"')
    db = page.index('data-view="settings-db"')
    assert acct < page.index('id="acct-card"') < db   # 三卡住自己的独立页 (设置组首位)
    assert 'id="acct-card"' not in page[db:page.index('id="view-settings-map"')]   # 数据来源页不再有
    drw = page[page.index('<aside id="drawer"'):page.index("</aside>")]
    for gone in ("acct", "time-menu", "logout"):
        assert gone not in drw, f"抽屉里混进了 {gone}"
