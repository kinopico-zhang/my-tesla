// view/settings-place-display.js — 地点显示 (2026-10-17 用户点名「高德给
// 的地址要完完整整的结构化地存起来, 然后在设置界面, 可以设置各个界面
// 显示地点的模板」; 起家住 settings-places 常用地点页, 2026-10-18 五改
// 后独立成页): 一界面一卡 (行程起终点/充电地点/常用地点), 卡 = 标题 +
// tag 列表输入区 + 2-3 条真实地名例子。
// v10 (同日「含义说清楚 + 用选择代替填空」): 部件点选代替手填, 一枚一义。
// v11 (同日「回删按最小单元」): 删除认 {变量}/" · " 整段。
// v12 (同日「做成键盘替换标准键盘 + 时时刻刻显示具体例子」): 三框
// inputmode=none + 卡内键盘 + 预览常驻。
// v13 (同日「地点显示要独立配置页面, 不要和常用地点放在一起」): 拆来
// 本页 (settings-places.js 只剩常用地点管理)。
// v14 (同日「一界面一卡; 输入框不是 textbox, 是 tag 列表的空间; 键盘上
// 的内容就是部件」): 文本框整链退役 —— 模板拆成最小单元的标签 ({变量}
// 蓝 / 间隔与手输残文灰), 点标签即删 (v11 的单元删除天然成立, 没有光
// 标), 键盘部件键接到标签列表末尾; 例子从键盘常驻预览改为一卡一区
// 2-3 条 (服务端渲染, 改动停 300ms 即换), 整条格式速选退役 (拼一条就
// 两三下), 清空键 = 回默认。
// v15 (2026-10-19 用户点名「键盘从页面底部弹出, 悬浮在界面上, 系统键
// 盘样」): 键盘不再搬进编辑卡 —— fixed 钉列底 translateY 滑入滑出
// (.on), 滚动容器 --ptpl-kbh 垫出键盘高 (保存键滚得到), 编辑卡滚到键
// 盘上方; 同日「示例不要用用户的地点」: 例子区只吃服务端内置的三个示
// 例地点, 空态分支 (等后台命名) 随之退役。
// v16 (同日用户点名「点击 inputbox 里的标签不要删除」): 标签退役删除
// 路 —— 点标签什么都不做 (纯展示), 删除统一走键盘「删除」键 (去末尾);
// 标签由 button 改 span (点了没动作的东西不该是按钮, 输入域借机翻真
// <button>, app.html 三条豁免指令随之退役)。同日「ui 重新设计要视觉
// 对齐」: 样例地名列定宽 (对照文字起笔对齐) + 保存键满行与卡同边线 +
// 键盘侧距 16 与卡对齐 (几何在 tesla-settings.css)。
// v17 (同日用户点名「间隔, 空格, 删除, 清空, 收起, 都用符号表示」):
// 末行控制键键面全换符号 (␣/⌫/∅/▼, · 本就是), 含义小字照旧 —— 一眼
// 懂的和系统键盘一样; 同日「键盘把常用地点的 panel 挡住了」: 垫高
// padding-bottom 有 .3s 过渡, 过渡期 max scroll 还被旧值夹着 (页面
// 本来不滚时直接是 0), 立刻那把 scrollTop += over 被夹剩半路, 过渡
// 完垫高涨出滚动余量却没人补滚 —— 末端卡被压住。修 = 补滚分两把:
// 立刻一把尽量露, padding-bottom 过渡完 (transitionend) 再补终位
// (编辑目标没换才补, 换卡重挂新目标)。
// v18 (同日连四改, 用户点名): 「空格按钮去掉吧」␣ 退役 (间隔有 · 一个
// 就够); 「下面的几个按钮, 都不需要文字」末行含义小字整行退役 —— 纯符
// 号键; 「除了 dot 还需要 _, - 等等」分隔符补齐 、 - _; 「删除功能只
// 保留 backspace」∅ 清空键退役 —— 删除只走 ⌫ 一条路, 退光了自然回默认
// (空串 = 默认的语义不变)。存量模板里的空格/字面照旧 (标签显得出来,
// ⌫ 退得掉)。
// v19 (同日用户报「改回默认了, 行程页没变回来」, 两层根因): ① 消费页
// (行程/充电) boot 一次不现拉 —— 模板变了还拿着旧行渲染; 存好即广播
// ptpl:save (与 maplib:swap 同款事件路), 两页打脏标记, 下次进页现拉
// (trips-list-page / charging-cards)。② 「回默认」= 退光 + 点保存, 而
// ghost 与例子实时回默认看着已生效, 没点保存也会以为存了 —— 保存改自
// 动: 改动停 300ms 即存 (与换例子同一条防抖), 收键盘/换页冲最后一把,
// 保存键退役。垫高 --ptpl-kbh 从滚动器挪到 body (fab 全局顶层批要读:
// 键盘开时默认锚抬到键盘上方, tesla-base)。
// 保存走专用端点: 主设置保存把空串当「保持现值」(密码语义), 模板的
// 空串是合法值 (= 回默认), 两家语义不同不能合一个接口。
/* global $, esc, getJSON, sendJSON, toast, bindGestures, registerView */
"use strict";

const PTPL_KEYS = [["trips", "行程起终点"], ["charging", "充电地点"],
                   ["places", "常用地点"]];
// 部件键: [键面, 含义] —— 含义即「每个都表示什么」的答案 (一行小字随
// 键走); 插入文本 = 键面原文 ({省} 整段带花括号)
const PTPL_VARS = [
  ["{名字}", "地点名"], ["{省}", "省份"], ["{市}", "城市"], ["{区}", "区县"],
  ["{镇}", "街道/镇"], ["{路}", "道路"], ["{门牌}", "门牌号"],
  ["{POI}", "附近地点"], ["{推荐}", "完整地址"]];
// 末行控制键 (v18 定稿 · / 、 / - / _ / ⌫ / ▼ 六键): 分隔符 [键面, 插入
// 文本] —— · 带 air (" · "), 其余原样; 动作 [键面, data-act] —— back
// 去末尾 / close 关键盘。全符号无文字 (v18 用户点名), 走 data-txt 同部
// 件路接末尾
const PTPL_SEPS = [["·", " · "], ["、", "、"], ["-", "-"], ["_", "_"]];
const PTPL_ACTS = [["⌫", "back"], ["▼", "close"]];

const PTPL_VAR_RE = /\{[^{}]*\}/;    // 单元判别 (是不是 {变量})
let ptplUnits = { trips: [], charging: [], places: [] };   // 每卡的最小单元串
let ptplActive = "";   // 正在编辑的卡 key ("" = 没在编辑)
let ptplTimer = 0;     // 改动停 300ms 再换例子 (防抖)
let ptplHideT = 0;     // 键盘滑下去的收尾计时 (滑完再 hidden, 重开要清)

function ptplParse(tpl) {
  // 存的模板 → 最小单元串: {变量} 一段一段抠出来, 夹着的字面 (间隔/老
  // 数据手输的残文) 各自成段 —— 标签列表画的就是它, 删除去掉的也是它
  const out = [];
  let last = 0, m;
  const re = /\{[^{}]*\}/g;
  while ((m = re.exec(tpl))) {
    if (m.index > last) out.push(tpl.slice(last, m.index));
    out.push(m[0]);
    last = m.index + m[0].length;
  }
  if (last < tpl.length) out.push(tpl.slice(last));
  return out;
}

function ptplTagLabel(u) {
  if (PTPL_VAR_RE.exec(u)) return u.slice(1, -1);   // {省} → 省
  if (u === " · ") return "·";
  if (u === " ") return "空格";
  return u;    // 老数据手输的字面: 原样亮出来 (不藏)
}

function ptplRenderField(k) {
  const units = ptplUnits[k];
  // 标签是纯展示的 span (v16: 点标签不删, 没有动作的东西不当按钮)
  $(`#ptpl-field-${k}`).innerHTML = units.length
    ? units.map(u =>
        `<span class="ptpl-tag${PTPL_VAR_RE.exec(u) ? "" : " lit"}">` +
        `${esc(ptplTagLabel(u))}</span>`).join("")
    : `<span class="ptpl-ghost">默认显示</span>`;
}

function ptplBody() {
  return JSON.stringify({
    trips: ptplUnits.trips.join(""),
    charging: ptplUnits.charging.join(""),
    places: ptplUnits.places.join(""),
  });
}

function ptplKick() {     // 改动停 300ms: 落库 + 换例子 (所有改法共用一条防抖)
  clearTimeout(ptplTimer);
  ptplTimer = setTimeout(ptplSettle, 300);
}

async function ptplSettle() {   // 自动存 (v19): 存好广播消费页, 例子跟着换
  ptplTimer = 0;
  try {
    await sendJSON("/tesla/api/place-templates", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: ptplBody(),
    });
    window.dispatchEvent(new Event("ptpl:save"));
  } catch (err) {
    toast(`地点显示保存失败: ${err.message}`);
  }
  ptplPreview();
}

function ptplChanged() {
  ptplRenderField(ptplActive);
  ptplKick();
}

let ptplPadLift = null;   // 垫高过渡完的补滚监听 (重开/换卡前先摘旧的)

function ptplMakeRoom(k) {
  // 悬浮键盘挡屏底: 滚动容器垫出键盘高 (垫在 --ptpl-kbh, 保存键滚得
  // 到), 正在编辑的卡滚到键盘上方 (系统键盘聚焦输入框的做法)。垫高有
  // .3s 过渡 (收键盘时滚动余量缩水不跳屏), 过渡期 max scroll 被旧值
  // 夹着 —— 补滚分两把: 立刻尽量露, transitionend (padding-bottom 长
  // 完) 再补终位; 键盘 DOM 在滚动容器里, 过滤只认容器自己的 padding
  const kb = $("#ptpl-kb"), scroll = $("#ptpl-scroll");
  // 垫高挂 body (v19): 滚动器 padding 与 fab 默认锚上抬 (tesla-base 的
  // body:has(#ptpl-kb.on) 规则) 都要读到 —— 挂滚动器上 fab 读不到
  document.body.style.setProperty("--ptpl-kbh", `${kb.offsetHeight}px`);
  const card = $(`#ptpl-card-${k}`);
  card.scrollIntoView({ block: "nearest" });
  const lift = () => {
    const over = card.getBoundingClientRect().bottom -
        (innerHeight - kb.offsetHeight - 12);
    if (over > 0) scroll.scrollTop += over;
  };
  lift();
  if (ptplPadLift) scroll.removeEventListener("transitionend", ptplPadLift);
  ptplPadLift = e => {
    if (e.target !== scroll || e.propertyName !== "padding-bottom") return;
    scroll.removeEventListener("transitionend", ptplPadLift);
    ptplPadLift = null;
    if (ptplActive === k) lift();     // 编辑目标没换才补 (换了有新监听)
  };
  scroll.addEventListener("transitionend", ptplPadLift);
}

function ptplActivate(k) {
  // 点卡进入编辑: 键盘从页面底部滑上来 (系统键盘样, 悬浮在内容上),
  // 垫高 + 编辑卡滚到键盘上方
  ptplActive = k;
  for (const [kk] of PTPL_KEYS)
    $(`#ptpl-card-${kk}`).classList.toggle("on", kk === k);
  const kb = $("#ptpl-kb");
  clearTimeout(ptplHideT);
  kb.hidden = false;
  requestAnimationFrame(() => { if (ptplActive) kb.classList.add("on"); });
  ptplMakeRoom(k);
}

function ptplClose() {   // 退出编辑 (收起键/点编辑卡外/换页)
  ptplActive = "";
  if (ptplTimer) { clearTimeout(ptplTimer); ptplSettle(); }   // 冲最后 300ms 内的改动
  const kb = $("#ptpl-kb");
  kb.classList.remove("on");
  ptplHideT = setTimeout(() => { kb.hidden = true; }, 320);   // 滑完再藏
  document.body.style.removeProperty("--ptpl-kbh");
  for (const [k] of PTPL_KEYS) $(`#ptpl-card-${k}`).classList.remove("on");
}

// 点编辑卡之外 = 退出编辑 (键盘自己是「卡外」, 但点它不收)。走 click
// 不走 pointerdown: 滚动手势只发 pointerdown 不发 click, 边看例子边滚
// 屏不该把键盘收了
document.addEventListener("click", e => {
  if (!ptplActive) return;
  if (e.target instanceof Element &&
      (e.target.closest(`#ptpl-card-${ptplActive}`) ||
       e.target.closest("#ptpl-kb"))) return;
  ptplClose();
});

function ptplAdd(txt) {   // 部件/间隔: 接到标签列表末尾
  const arr = ptplUnits[ptplActive];
  if (arr.join("").length + txt.length > 80) {
    toast("格式太长了 (最多 80 字)");   // 与服务端上限同数, 超了也存不进
    return;
  }
  arr.push(txt);
  ptplChanged();
}

function ptplBuildKeys() {
  // 部件键两行 (变量名 + 含义小字); 末行键纯符号单行 (v18 文字退役),
  // sym 类字大一号 (几何在 tesla-settings.css)
  const vkey = (lb, cap, attr) =>
    `<button type="button" class="ptpl-key"${attr}>` +
    `<span class="ptpl-vlb">${esc(lb)}</span>` +
    `<span class="ptpl-vcap">${esc(cap)}</span></button>`;
  const akey = (lb, attr) =>
    `<button type="button" class="ptpl-key sym"${attr}>` +
    `<span class="ptpl-vlb">${esc(lb)}</span></button>`;
  $("#ptpl-vars").innerHTML = PTPL_VARS.map(([lb, cap]) =>
    vkey(lb, cap, ` data-txt="${esc(lb)}"`)).join("");
  $("#ptpl-acts").innerHTML =
    PTPL_SEPS.map(([lb, txt]) => akey(lb, ` data-txt="${esc(txt)}"`)).join("") +
    PTPL_ACTS.map(([lb, act]) => akey(lb, ` data-act="${esc(act)}"`)).join("");
}

// 键分派 (冒泡层): 动作键 (收起/删除) → 部件/间隔 (接末尾)。v18 删除只
// 剩 back 一条路 (∅ 清空退役: 退光 = 空串 = 回默认)
$("#ptpl-kb").addEventListener("click", e => {
  if (!ptplActive) return;
  const k = e.target instanceof Element && e.target.closest(".ptpl-key");
  if (!k) return;
  const act = k.dataset.act;
  if (act === "close") { ptplClose(); return; }
  if (act === "back") { ptplUnits[ptplActive].pop(); ptplChanged(); return; }
  ptplAdd(k.dataset.txt);
});

for (const [k] of PTPL_KEYS) {
  // 点卡进入编辑 (点标签也算点卡: 标签纯展示不拦截, 冒泡进来照旧进编辑)
  $(`#ptpl-field-${k}`).addEventListener("click", () => ptplActivate(k));
}

async function loadPlaceTpls() {
  try {
    const d = await getJSON("/tesla/api/place-templates");
    for (const [k] of PTPL_KEYS) {
      ptplUnits[k] = ptplParse(d[k] || "");
      ptplRenderField(k);
    }
  } catch (err) {
    toast(`地点显示模板加载失败: ${err.message}`);
  }
  ptplPreview();     // 进页预取: 例子区不空窗
}

async function ptplPreview() {
  try {
    const d = await sendJSON("/tesla/api/place-templates/preview", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: ptplBody(),
    });
    for (const [k] of PTPL_KEYS) {
      $(`#ptpl-ex-${k}`).innerHTML = d.rows.map(r =>
          `<div class="ptpl-exline"><span class="ptpl-src">${esc(r.sample)}</span>` +
          `<span>${esc(r[k] || "(默认显示)")}</span></div>`).join("");
    }
  } catch (err) {
    toast(`例子刷新失败: ${err.message}`);
  }
}

ptplBuildKeys();
bindGestures($("#ptpl-scroll"), { drawer: true, ptr: true, onRefresh: loadPlaceTpls });
registerView("settings-place-display", {
  title: "地点显示",
  el: $("#view-settings-place-display"),
  show: () => { loadPlaceTpls(); },   // 每次进页现拉 (别处改过/清过要跟着新)
  hide: ptplClose,   // 换页收键盘 (没有输入框了, 失焦这条路不存在)
  refresh: loadPlaceTpls,
});
