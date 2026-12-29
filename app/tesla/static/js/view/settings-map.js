// view/settings-map.js — 地图设置视图 (P6, 拆自旧设置页的高德卡): 服务商
// 下拉 + 两张钥匙卡 + 底部一对「测试/保存」。「地图显示」卡管浏览器渲染
// (高德: Web端 JS API Key + 安全码 / 百度: 浏览器端 AK), 「足迹道路拟合」
// 卡管服务端 key (worker 每轮现读, 保存即踢)。2026-09-25 用户点名「地图
// 只保留高德」, 服务商切换整组退役 → 2026-12-17 复活 (v21); 2026-10-05
// 地图样式选择整链退役 (用户点名「不允许用户选择」, 固定幻影黑住适配层),
// 掩码住 placeholder (留空仍 = 保持现值)。旧版底座 ($/esc/toast/api) 在
// settings-connections.js, 壳版由 tesla-common 接管; TeslaMate 卡拆去
// view/settings-db.js。
// v12 (2026-10-06 用户点名「地图设置界面, 添加两个测试按钮」): 每卡一枚
// 「测试」。
// v13 (同日追点「测试正常只显示正常就行了, 只有测试正常才能保存」): 测试
// 改测「框里的候选」—— 不用先保存也不用刷新页面; 输入一变作废重测, 测试
// 通过才解锁保存。
// v15/v16 (同日两修, 详见适配层): 探针判据改逆地理真伪, 通过时带回结论
// 整句 (正常 / Key 有效但限流), 这里只转述。
// v17 (同日三连点): 掩码三框 + 存完回灰 (通行一次性, 保存就消费掉)。
// v19 (2026-10-10 用户点名「设置界面上的说明去掉」): 获取方式折叠块整链
// 退役, 集中到 README。
// v21 (2026-12-17 用户令「地图设置页面支持地图供应商切换」): 顶部服务商
// 选择 + 两家的卡跟着显隐; 足迹地图闸的判据跟着服务商走 (当前家的服务端
// Key 已设才开闸)。
// v22 (2026-12-18 用户令「服务商切换改成下拉菜单, 测试/保存统一放在
//    下面」): 分段药丸换 <select> (点选即存口径不变, 存败把下拉显示回滚
//    成库里现值); 两家四卡的卡内 [保存][测试] 按钮行整组退役, 换全页共用
//    一对钉在钥匙卡下面:「测试」一次测当前家两把候选 (空框回落现值),
//    全过才解锁「保存」;「保存」一发 POST 全家字段 (留空 = 保持), 副作用
//    分家照旧 (高德显示件动了重装引擎, 服务端 key 动了踢 worker)。换家
//    作废已过的测试通行 (钥匙面已换, 要重测); 测试飞行中改输入, 那轮结果
//    作废 (向导同款 edits 记账)。同日配套: 适配层 v16 修百度探针装载
//    (此前百度「测试」任何 AK 都必报「引擎没起来」—— 装载器二段
//    document.write 被异步注入的关闭文档吞掉, 详见 tesla-map-adapter.js)。
/* global $, toast, getJSON, sendJSON, mapLib, bindGestures, registerView,
          setMapGate */
"use strict";

/* 库里现值的服务商 (mapSetLoad 每次现读; 下拉存败回滚显示也用它) */
let provLive = "amap";

async function mapSetLoad() {
  const s = await getJSON("/tesla/api/settings");
  // 服务商下拉 (v22): 现值点亮 + 两家的卡跟着显隐
  const prov = s.amap.provider === "baidu" ? "baidu" : "amap";
  provLive = prov;
  $("#prov-select").value = prov;
  $("#amap-cards").hidden = prov !== "amap";
  $("#baidu-cards").hidden = prov !== "baidu";
  // 已填的值在框里显头尾掩码 (2026-10-05 用户点名「中间几位用 * 掩掉」;
  // 同日追点「安全码也是显示头尾」): 住 placeholder —— 留空提交仍是
  // 「保持现值」, 掩码串不会被打包存成新值。掩码就是全部文案,
  // 留空=保持的说明文案已删 (2026-10-06 用户点名)
  $("#amap-key").placeholder = s.amap.key_masked || "未设置";
  $("#amap-code").placeholder = s.amap.security_code_masked || "未设置";
  $("#amap-web-key").placeholder = s.amap.web_key_masked || "未设置";
  $("#baidu-js-ak").placeholder = s.amap.baidu_js_ak_masked || "未设置";
  $("#baidu-server-ak").placeholder = s.amap.baidu_server_ak_masked || "未设置";
  // 足迹地图闸顺带同步 (v21 判据跟服务商): 当前家的服务端 Key 存上即时
  // 开菜单 (抽屉 initMapGate 管开机那次, 这里管「刚存完/刚切换」这次)
  setMapGate(!!(prov === "baidu" ? s.amap.baidu_server_ak_masked
                                 : s.amap.web_key_masked));
}

/* ---------- 底部统一的测试闸 + 保存 (v22): 全页一对 —— 测的是当前家两把
   「框里的候选」(空框回落现值, 与保存同一口径), 两把全过才解锁保存;
   输入一变/换家/存完都作废通行 (要重测); 测试飞行中改输入, 那轮结果
   作废 (edits 记账, 向导同款)。声明得走在 setProvider 前面 (换家要作废
   通行) */
let testOk = false;
let edits = 0;
const gate = () => { $("#map-save").disabled = !testOk; };
for (const id of ["amap-key", "amap-code", "amap-web-key",
                  "baidu-js-ak", "baidu-server-ak"])
  $("#" + id).addEventListener("input", () => { edits += 1; testOk = false; gate(); });
gate();               // 进页先锁: 测过才许存

/* ---------- 服务商切换 (v21 点选即存, v22 换下拉): 选完存库 + 踢 worker;
   两家的卡由 mapSetLoad 重铺。切换本身不设测试闸 (钥匙的闸归底部统一
   那对管), 但换家作废已过的测试通行 —— 钥匙面已换, 旧通行不作数 */
const setProvider = async (prov) => {
  try {
    await sendJSON("/tesla/api/settings", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ map_provider: prov }),
    });
    // 换家即换 worker 用的 key: 踢一下立刻按新家开跑 (不用等空转轮)
    try { await getJSON("/tesla/map/api/roads/tick"); } catch { /* worker 没起不算失败 */ }
    toast(prov === "baidu" ? "已切换到百度" : "已切换到高德");
    testOk = false; edits += 1;          // 换家: 通行作废
    gate();
    await mapSetLoad();   // 闸/卡片跟着新家重铺 (缺服务端 Key 时足迹闸锁住)
  } catch (err) {
    $("#prov-select").value = provLive;   // 存败: 下拉显示回滚成库里现值
    toast(`切换失败: ${err.message}`);
  }
};
$("#prov-select").addEventListener("change", () => {
  const want = $("#prov-select").value === "baidu" ? "baidu" : "amap";
  if (want !== provLive) setProvider(want);
});

/* 两把钥匙各测各的, 都回 {ok, text} (text = 结论整句: 正常 / Key 有效但
   限流 / 失败原因); 一把的失败不断另一把的测 (结论里两把都如实报) */
const probeDisplay = async () => {
  if (provLive === "baidu") {
    // 百度: 浏览器端 AK 走适配层 BMapGL 探针 (候选: 框里有值用框里的,
    // 空框回落现值 —— config 端点明文拿)
    let ak = $("#baidu-js-ak").value.trim();
    if (!ak) {
      const cfg = await getJSON("/tesla/map/api/config?_=" + Date.now());
      ak = cfg.baidu_js_ak || "";
    }
    if (!ak) return { ok: false, text: "还没填 AK" };
    try {
      return { ok: true, text: await mapLib.probeBaiduKey(ak) };
    } catch (err) {
      return { ok: false, text: err.message };
    }
  }
  // 高德: Key+安全码走适配层 iframe 探针 (空框回落现值, config 端点明文
  // 拿, 引擎装载走的就是它)
  let key = $("#amap-key").value.trim(), code = $("#amap-code").value;
  if (!key || !code) {
    const cfg = await getJSON("/tesla/map/api/config?_=" + Date.now());
    key = key || cfg.amap_key || "";
    code = code || cfg.security_code || "";
  }
  if (!key) return { ok: false, text: "还没填 Key" };
  try {
    return { ok: true, text: await mapLib.probeKey(key, code) };
  } catch (err) {
    return { ok: false, text: err.message };
  }
};

// 足迹拟合那把: 服务端 key 候选 POST 给服务端打一次逆地理 (空框回落现值
// 也是服务端兜); 结论整句服务端给。注意端点失败回的是 HTTP 200 +
// {ok: false} —— sendJSON 只看 HTTP 状态不抛, ok 旗必须在这里体检
const probeFitting = async () => {
  const body = provLive === "baidu"
    ? { provider: "baidu", key: $("#baidu-server-ak").value.trim() }
    : { key: $("#amap-web-key").value.trim() };
  try {
    const r = await sendJSON("/tesla/map/api/web-key-test", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    return { ok: !!r.ok, text: r.detail };
  } catch (err) {
    return { ok: false, text: err.message };
  }
};

$("#map-test").addEventListener("click", async () => {
  const btn = $("#map-test");
  const label = btn.textContent;       // 飞行中换「测试中…」(向导同款, 不像假死)
  btn.disabled = true;                 // 飞行锁: 测进行中不许再点
  btn.textContent = "测试中…";
  testOk = false; gate();              // 重测从锁起跑
  const mark = edits;                  // 飞行中有新改动, 这轮结果作废
  try {
    const display = await probeDisplay();
    const fitting = await probeFitting();
    if (edits !== mark) return;        // 作废: 静默收场, 闸保持锁
    if (display.ok && fitting.ok) {
      testOk = true; gate();
      // 全过只报结论 (2026-10-06 用户令「测试正常只显示正常就行了」):
      // 两把都是「正常」就只说「正常」, 有别的结论 (限流/出图未确认)
      // 才分把转述
      toast(display.text === "正常" && fitting.text === "正常"
            ? "正常"
            : `显示: ${display.text}; 拟合: ${fitting.text}`);
    } else {
      toast(`测试未通过 — 显示: ${display.text}; 拟合: ${fitting.text}`);
    }
  } catch (err) {
    toast(`测试失败: ${err.message}`);
  } finally {
    btn.disabled = false;
    btn.textContent = label;
  }
});

$("#map-save").addEventListener("click", async () => {
  const btn = $("#map-save");
  const amap = provLive === "amap";
  // 候选先抓在手上 (后面要清框, 副作用判定也用它); 留空提交 = 保持现值
  const key = $("#amap-key").value.trim(), code = $("#amap-code").value,
        webKey = $("#amap-web-key").value.trim();
  const bdJs = $("#baidu-js-ak").value.trim(), bdSrv = $("#baidu-server-ak").value.trim();
  btn.disabled = true;
  try {
    await sendJSON("/tesla/api/settings", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(amap
        ? { amap_key: key, amap_security_code: code, amap_web_key: webKey }
        : { baidu_js_ak: bdJs, baidu_server_ak: bdSrv }),
    });
    const msgs = [];
    if (amap) {
      if (key || code) {
        /* 免刷新生效 (你问的「为什么改地图要刷新页面」): 配置只在引擎启动时
           读一次, 而足迹/充电地图/轨迹弹层的地图实例是常驻的, 带着旧引擎 ——
           以前只能整页刷新。现在 reset 重读配置 + ready() 预热新引擎, swap
           事件让常驻实例自毁, 下次进各视图自动重建 (实时页本来就每次重建) */
        mapLib.reset();
        try { await mapLib.ready(); } catch { /* 预热失败: 进地图页时各视图的错误兜底接管 */ }
        dispatchEvent(new CustomEvent("maplib:swap"));
        msgs.push(key ? "高德 Key 换了刷新一次页面才生效 (Key 绑在地图引擎上)"
                      : "打开地图即生效");
      }
      if (webKey) {
        /* Web 服务 key 是 worker 每轮现读的, 踢一下立即开跑 (不用等 60s 空转轮) */
        try { await getJSON("/tesla/map/api/roads/tick"); } catch { /* worker 没起不算保存失败 */ }
        msgs.push("历史路线开始后台构造 (足迹地图会显示构造进度)");
      }
      $("#amap-key").value = ""; $("#amap-code").value = ""; $("#amap-web-key").value = "";
    } else {
      if (bdJs) msgs.push("百度地图引擎下一批上线, 当前渲染仍走高德");
      if (bdSrv) {
        try { await getJSON("/tesla/map/api/roads/tick"); } catch { /* worker 没起不算保存失败 */ }
        msgs.push("历史路线开始后台构造 (足迹地图会显示构造进度)");
      }
      $("#baidu-js-ak").value = ""; $("#baidu-server-ak").value = "";
    }
    await mapSetLoad();
    testOk = false;                     // 保存消费掉通行: 存完回灰, 再存要重测
    toast(msgs.length ? `已保存; ${msgs.join("; ")}` : "已保存");
  } catch (err) {
    toast(`保存失败: ${err.message}`);
  } finally {
    btn.disabled = !testOk;             // 保存闸: 存败候选没变 (通行还开着)
  }
});

bindGestures($("#mapset-scroll"), { drawer: true, ptr: true, onRefresh: mapSetLoad });
registerView("settings-map", {
  title: "地图设置",
  el: $("#view-settings-map"),
  show: mapSetLoad,   // 每次进来都拉现值 (样式可能被数据来源视图那边的保存带上)
  refresh: mapSetLoad,
});
