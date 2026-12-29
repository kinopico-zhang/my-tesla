// view/year-review.js — 年度回顾 (3.16.0): Wrapped 式故事流「我的这一年」。
// 一次一卡 (scroll-snap proximity 纵向推进); 卡组数据 (/yearreview/api/
// review) 先行出卡, 足迹线稿 (/tracks, 服务端画「走过之路」几何) 后台
// 补进 (装饰性卡, 慢就慢来、失败整卡缺席不红脸); ?year= 深链翻往年
// (脚本装载期读参, 早于 boot 洗参); 空年份单张空态卡; 费用/省钱卡由
// 服务端 show_cost 门槛把关; 月柱与效率曲线纯 CSS/SVG (一年一次的卡,
// 不进 echarts 按需注入那套); 卡片入场走 IntersectionObserver 点亮。
/* global $, esc, getJSON, bindGestures, registerView, shellState */
"use strict";

const YR_YEAR_PARAM = new URLSearchParams(location.search).get("year");
const YR_INT_RE = /^\d{4}$/;

let yrBooted = false;    // 首进才拉
let yrData = null;       // review 载荷 (渲染/点柱复用)
let yrStrokes = null;    // 轨迹线稿
let yrDrawn = false;     // canvas 画过没有 (hidden 段 0×0, 可见才画)
let yrIO = null;         // 卡片入场观察器 (重渲染时换新)
// 深链年份: 装载期读 ?year= (boot 洗参前), 非四位数字不当数
const yrYear = YR_INT_RE.test(YR_YEAR_PARAM || "") ? +YR_YEAR_PARAM : null;

const yrInt = v => Math.round(v).toLocaleString("zh-CN");

function yrParams() {
  const p = new URLSearchParams();
  if (yrYear != null) p.set("year", String(yrYear));
  if (shellState.carId != null) p.set("car_id", String(shellState.carId));
  return p.toString();
}

/* ---------------- 卡片 (一段一个builder, 缺数据的卡整张不渲染) ---------------- */
function yrCard(inner, cls) {
  return `<section class="yr-card${cls ? " " + cls : ""}">${inner}</section>`;
}

function yrCover(s) {
  return yrCard(`<p class="yr-kicker">我的 ${esc(s.year)}</p>
    <div class="yr-hero"><span class="yr-num">${yrInt(s.km)}</span><span class="yr-unit">km</span></div>
    <p class="yr-note">这一年, 车辙加起来有这么长</p>`, "yr-cover");
}

function yrKm(s) {
  const monthly = s.km / 12;
  return yrCard(`<p class="yr-kicker">总里程</p>
    <div class="yr-hero sm"><span class="yr-num">${yrInt(s.km)}</span><span class="yr-unit">km</span></div>
    <p class="yr-note">月均 ${yrInt(monthly)} km · 平均每天 ${yrInt(s.km / 365)} km</p>`);
}

function yrIntensity(s) {
  return yrCard(`<p class="yr-kicker">出行强度</p>
    <div class="yr-duo">
      <div><span class="yr-num sm">${yrInt(s.trips)}</span><span class="yr-unit">次行程</span></div>
      <div><span class="yr-num sm">${yrInt(s.driving_days)}</span><span class="yr-unit">天在开车</span></div>
    </div>
    <p class="yr-note">一年 ${yrInt(365 - s.driving_days)} 天, 车在歇着</p>`);
}

function yrLongest(l) {
  return yrCard(`<p class="yr-kicker">最长一程</p>
    <div class="yr-hero sm"><span class="yr-num">${yrInt(l.km)}</span><span class="yr-unit">km</span></div>
    <p class="yr-route">${esc(l.start)} → ${esc(l.end)}</p>
    <p class="yr-note">${esc(l.date)}</p>`);
}

function yrTop(t) {
  return yrCard(`<p class="yr-kicker">去得最多的地方</p>
    <p class="yr-place">${esc(t.name)}</p>
    <p class="yr-note">这一年到了 ${yrInt(t.trips)} 回</p>`);
}

function yrMonths(ms) {
  const bym = new Map(ms.map(m => [m.month.slice(5), m]));
  const max = Math.max(...ms.map(m => m.km), 1);
  const activeMm = ms.reduce((a, b) => (b.km > a.km ? b : a)).month.slice(5);
  let bars = "";
  for (let i = 1; i <= 12; i++) {
    const mm = String(i).padStart(2, "0");
    const m = bym.get(mm);
    const h = m ? Math.max(6, Math.round(m.km / max * 100)) : 0;
    bars += `<button type="button" class="yr-bar${m ? "" : " gap"}${m && mm === activeMm ? " on" : ""}" data-mm="${mm}"
      ${m ? "" : "disabled"} aria-label="${i} 月">
      <i${m ? ` style="--h:${h}"` : ""}></i><span>${i}</span></button>`;
  }
  const active = bym.get(activeMm);
  return yrCard(`<p class="yr-kicker">最活跃的月份</p>
    <div class="yr-bars">${bars}</div>
    <p class="yr-bars-lb" id="yr-bar-lb">${active.month.replace("-", " 年 ")} 月 · ${yrInt(active.km)} km</p>`);
}

function yrCompare(c) {
  const max = Math.max(c.km, c.km_prev, 1);
  const delta = c.km_prev > 0
    ? `比上一年${c.km >= c.km_prev ? "多" : "少"} ${yrInt(Math.abs(c.km - c.km_prev))} km`
    : "上一年没有行程";
  return yrCard(`<p class="yr-kicker">这一年 vs 上一年</p>
    <div class="yr-cmp">
      <div class="yr-cmp-row"><span class="yr-cmp-y">${esc(c.trips)} 次</span>
        <i style="--w:${Math.round(c.km / max * 100)}"></i>
        <span class="yr-cmp-k">${yrInt(c.km)} km</span></div>
      <div class="yr-cmp-row prev"><span class="yr-cmp-y">${esc(c.trips_prev)} 次</span>
        <i style="--w:${Math.round(c.km_prev / max * 100)}"></i>
        <span class="yr-cmp-k">${yrInt(c.km_prev)} km</span></div>
    </div>
    <p class="yr-note">${delta}${c.partial && c.prev_from
      ? `<span class="yr-flag">※ 上一年数据自 ${esc(c.prev_from.replace(/-/g, "/"))} 起, 全年直比偏小</span>` : ""}</p>`);
}

function yrEnergy(s) {
  return yrCard(`<p class="yr-kicker">一年能耗</p>
    <div class="yr-hero sm"><span class="yr-num">${s.kwh == null ? "—" : yrInt(s.kwh)}</span><span class="yr-unit">kWh</span></div>
    <p class="yr-note">${s.wh_per_km == null ? "电量口径未定标, 只报次数不报电耗"
      : `年均 ${s.wh_per_km} Wh/km`}</p>`);
}

function yrEfficiency(ms) {
  const pts = ms.filter(m => m.wh_per_km != null);
  if (pts.length < 2) return "";           // 点不够画线, 整卡不渲染
  const w = 300, h = 110, pad = 10;
  const vals = pts.map(p => p.wh_per_km);
  const lo = Math.min(...vals), hi = Math.max(...vals);
  const span = (hi - lo) || 1;
  const xy = pts.map((p, i) => [
    pad + i * (w - 2 * pad) / (pts.length - 1),
    pad + (1 - (p.wh_per_km - lo) / span) * (h - 2 * pad)]);
  const line = xy.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
  let top = 0;                             // 极值点直标 (选择性, 不点点都标)
  vals.forEach((v, i) => { if (v > vals[top]) top = i; });
  const dots = xy.map(([x, y]) =>
    `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="3.5"/>`).join("");
  return yrCard(`<p class="yr-kicker">电耗的四季</p>
    <svg class="yr-eff" viewBox="0 0 ${w} ${h}" role="img" aria-label="逐月平均电耗曲线">
      <line x1="${pad}" y1="${h - pad}" x2="${w - pad}" y2="${h - pad}" class="yr-eff-axis"/>
      <polyline points="${line}"/><g class="yr-eff-dots">${dots}</g>
      <text x="${xy[top][0].toFixed(1)}" y="${(xy[top][1] - 8).toFixed(1)}" text-anchor="middle" class="yr-eff-lb">${vals[top]} Wh/km</text>
    </svg>
    <p class="yr-note">${pts.length} 个月有电耗记录 · 冬夏温差如实呈现</p>`);
}

function yrCharging(c) {
  return yrCard(`<p class="yr-kicker">充电</p>
    <div class="yr-duo">
      <div><span class="yr-num sm">${yrInt(c.sessions)}</span><span class="yr-unit">次</span></div>
      <div><span class="yr-num sm">${yrInt(c.kwh_added)}</span><span class="yr-unit">kWh</span></div>
    </div>
    <p class="yr-note">平均每次 ${c.sessions ? Math.round(c.kwh_added / c.sessions) : "—"} kWh</p>`);
}

function yrMoney(sv, c) {
  if (!c.show_cost) return "";             // 费用门槛没过: 整卡不渲染 (用户口径)
  return yrCard(`<p class="yr-kicker">省下的</p>
    <div class="yr-hero sm"><span class="yr-num">¥${yrInt(sv.saved)}</span></div>
    <p class="yr-note">电费 ¥${yrInt(c.cost)} (按 ${c.cost_sessions} 笔有账单会话)
      · 同里程油车约 ¥${yrInt(sv.fuel_cost)}</p>`);
}

function yrCo2(sv) {
  return yrCard(`<p class="yr-kicker">少排的</p>
    <div class="yr-hero sm"><span class="yr-num">${yrInt(sv.co2_kg / 1000)}</span><span class="yr-unit">吨 CO2</span></div>
    <p class="yr-note">约合 ${yrInt(sv.co2_kg / 20)} 棵树忙一年的固碳量</p>`);
}

function yrFootprint(strokes, s) {
  return yrCard(`<p class="yr-kicker">这一年的足迹</p>
    <canvas id="yr-canvas" class="yr-canvas" aria-label="全年轨迹线稿"></canvas>
    <p class="yr-note">${yrInt(strokes.length)} 段车辙 · ${yrInt(s.km)} km</p>`);
}

function yrEmpty(year) {
  return yrCard(`<p class="yr-kicker">我的 ${esc(year)}</p>
    <p class="yr-place">这一年还没有行程和充电</p>
    <p class="yr-note">数据从下一段旅程开始</p>`, "yr-empty");
}

function yrTailCard(year) {
  return yrCard(`<p class="yr-kicker">我的 ${esc(year)}</p>
    <p class="yr-place">就到这里</p>
    <p class="yr-note">${esc(year + 1)} 年见</p>`, "yr-tail");
}

/* ---------------- 渲染与交互 ---------------- */
function yrRender() {
  const r = yrData;
  $("#yr-title").textContent = `我的 ${r.summary.year}`;
  const s = r.summary;
  const parts = [
    r.empty ? yrEmpty(s.year) : [
      yrCover(s),
      yrKm(s),
      yrIntensity(s),
      r.longest ? yrLongest(r.longest) : "",
      r.top_place ? yrTop(r.top_place) : "",
      r.months.length ? yrMonths(r.months) : "",
      r.compare ? yrCompare(r.compare) : "",
      yrEnergy(s),
      yrEfficiency(r.months),
      r.charging.sessions ? yrCharging(r.charging) : "",
      r.savings && r.savings.saved != null ? yrMoney(r.savings, r.charging) : "",
      r.savings ? yrCo2(r.savings) : "",
      yrStrokes && yrStrokes.length ? yrFootprint(yrStrokes, s) : "",
      yrTailCard(s.year),
    ].join(""),
  ].join("");
  const flow = $("#yr-flow");
  flow.innerHTML = parts;
  // 进度点: 有几张卡点几个
  const cards = [...flow.querySelectorAll(".yr-card")];
  $("#yr-dots").innerHTML = cards.map((_, i) => `<i data-i="${i}"></i>`).join("");
  // 入场: 进视野才亮 (阈值 0.4, 与列表 rise 同节奏感)
  if (yrIO) yrIO.disconnect();
  yrIO = new IntersectionObserver(es => {
    es.forEach(x => { if (x.isIntersecting) x.target.classList.add("on"); });
  }, { root: $("#yr-scroll"), threshold: 0.4 });
  cards.forEach(c => yrIO.observe(c));
  yrDrawn = false;
  yrMaybeDraw();
}

/* 足迹线稿: 纯 canvas (无瓦片无引擎), 经纬度按包围盒等比投影 —— 形状对
   数据真, 基准面不声明 (不叠底图)。view 可见才画 (hidden 段 0×0)。 */
function yrMaybeDraw() {
  const cv = $("#yr-canvas");
  if (!cv || yrDrawn || !yrStrokes || !cv.clientWidth) return;
  const dpr = window.devicePixelRatio || 1;
  const w = cv.clientWidth, h = Math.round(w * 0.72);
  cv.width = w * dpr;
  cv.height = h * dpr;
  const ctx = cv.getContext("2d");
  ctx.scale(dpr, dpr);
  let west = Infinity, south = Infinity, east = -Infinity, north = -Infinity;
  yrStrokes.flat().forEach(([lng, lat]) => {
    if (lng < west) west = lng;
    if (lng > east) east = lng;
    if (lat < south) south = lat;
    if (lat > north) north = lat;
  });
  const pad = 14;
  const sx = (east - west) || 1, sy = (north - south) || 1;
  const kx = (w - 2 * pad) / sx, ky = (h - 2 * pad) / sy;
  const k = Math.min(kx, ky);                       // 等比, 不拉扁
  const ox = pad + ((w - 2 * pad) - sx * k) / 2;
  const oy = pad + ((h - 2 * pad) - sy * k) / 2;
  ctx.lineWidth = 1.5;
  ctx.lineJoin = "round";
  ctx.lineCap = "round";
  ctx.strokeStyle = getComputedStyle(cv).color;
  yrStrokes.forEach(stroke => {
    ctx.beginPath();
    stroke.forEach(([lng, lat], i) => {
      const x = ox + (lng - west) * k;
      const y = oy + (north - lat) * k;             // 纬度北大, y 翻转
      if (i) ctx.lineTo(x, y); else ctx.moveTo(x, y);
    });
    ctx.stroke();
  });
  yrDrawn = true;
}

/* 进度点跟滚 (rAF 节流): 当前卡 = 最先探出滚动口顶缘的卡 */
let yrDotTick = false;
function yrSyncDots() {
  if (yrDotTick) return;
  yrDotTick = true;
  requestAnimationFrame(() => {
    yrDotTick = false;
    const dots = [...$("#yr-dots").children];
    const cards = [...$("#yr-flow").children];
    if (!dots.length) return;
    const top = $("#yr-scroll").scrollTop;
    let cur = 0;
    cards.forEach((c, i) => { if (c.offsetTop <= top + 80) cur = i; });
    dots.forEach((d, i) => d.classList.toggle("on", i === cur));
  });
}

/* 月柱点选: 点谁亮谁, 标签跟着报数 (触屏没有 hover, 点选即读数) */
$("#yr-flow").addEventListener("click", e => {
  const bar = e.target instanceof Element ? e.target.closest(".yr-bar") : null;
  if (!bar || !yrData) return;
  const m = yrData.months.find(x => x.month.endsWith(bar.dataset.mm));
  if (!m) return;
  $("#yr-bar-lb").textContent =
    `${m.month.replace("-", " 年 ")} 月 · ${yrInt(m.km)} km`;
  bar.parentElement.querySelectorAll(".yr-bar.on").forEach(b => b.classList.remove("on"));
  bar.classList.add("on");
});

$("#yr-scroll").addEventListener("scroll", yrSyncDots, { passive: true });
$("#yr-retry").addEventListener("click", () => yrLoad());

async function yrLoad() {
  $("#yr-loading").hidden = false;
  $("#yr-error").hidden = true;
  try {
    yrData = await getJSON("/tesla/yearreview/api/review?" + yrParams());
    yrRender();                    // 卡组先上, 不等轨迹
    yrSyncDots();
  } catch (err) {
    $("#yr-error-text").textContent = `加载失败: ${err.message}`;
    $("#yr-error").hidden = false;
    return;
  } finally {
    $("#yr-loading").hidden = true;
  }
  // 轨迹线稿后台补画 (装饰性卡): 慢就慢慢来, 失败就整卡不出现, 不红脸
  try {
    yrStrokes = await getJSON("/tesla/yearreview/api/tracks?" + yrParams());
    yrRender();
    yrSyncDots();
  } catch (_e) { /* 足迹卡缺席可接受 */ }
}

bindGestures($("#yr-scroll"), { drawer: true, ptr: true, onRefresh: yrLoad });
registerView("yearreview", {
  title: `我的 ${yrYear != null ? yrYear : new Date().getFullYear()}`,
  el: $("#view-yearreview"),
  show: () => {
    if (!yrBooted) { yrBooted = true; yrLoad(); }
    else yrMaybeDraw();               // 数据早到, 首次可见才画 canvas
  },
  refresh: yrLoad,
});
