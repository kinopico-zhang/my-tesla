// view/year-review.js — 年度回顾 (3.16.0 新增, 3.17.0 逐卡配图改版):
// Wrapped 式故事流「我的这一年」。一次一卡 (scroll-snap mandatory +
// stop:always —— 一次滑动翻一页, 3.17.0 用户点名「不要滑到一半退回来」);
// 卡组数据 (/yearreview/api/review) 先行出卡, 足迹热力线稿 (/tracks)
// 后台补画; 抽屉「年度回顾」一级组的年份叶行 = 伪视图 yr-<年> (同段
// 不同年, 本文件注册), ?year= 深链翻往年 (装载期读参, 早于 boot 洗参);
// 图表全自绘: 月柱 (点柱读数) / 同比逐月双柱 / 温度·电耗散点 / top5
// 横条 / 路线·地点·充电位 canvas —— 不进 echarts (一年开一次的卡)。
/* global $, esc, getJSON, bindGestures, registerView, shellState, YR_YEARS */
"use strict";

const YR_YEAR_PARAM = new URLSearchParams(location.search).get("year");
const YR_INT_RE = /^\d{4}$/;

let yrBooted = false;    // 首进才拉
let yrData = null;       // review 载荷 (渲染/点柱复用)
let yrStrokes = null;    // 足迹热力线稿
let yrDrawn = false;     // 足迹 canvas 画过没有 (视图可见才有宽)
let yrIO = null;         // 卡片入场观察器 (重渲染时换新)
// 深链年份: 装载期读 ?year= (boot 洗参前), 非四位数字不当数;
// 抽屉年份叶行走 yrShow() 现改
let yrYear = YR_INT_RE.test(YR_YEAR_PARAM || "") ? +YR_YEAR_PARAM : null;

const yrInt = v => Math.round(v).toLocaleString("zh-CN");

function yrParams() {
  const p = new URLSearchParams();
  if (yrYear != null) p.set("year", String(yrYear));
  if (shellState.carId != null) p.set("car_id", String(shellState.carId));
  return p.toString();
}

/* ---------------- 卡片骨架 ---------------- */
function yrCard(inner, cls) {
  return `<section class="yr-card${cls ? " " + cls : ""}">${inner}</section>`;
}

function yrCover(s) {
  return yrCard(`<p class="yr-kicker">我的 ${esc(s.year)}</p>
    <div class="yr-hero"><span class="yr-num">${yrInt(s.km)}</span><span class="yr-unit">km</span></div>
    <p class="yr-note">月均 ${yrInt(s.km / 12)} km · 平均每天 ${yrInt(s.km / 365)} km
      · 这一年, 车辙加起来有这么长</p>`, "yr-cover");
}

/* 月柱: 12 槽, 有月出柱, 值点选读数 (触屏无 hover, 点柱即读数) */
function yrBarRow(months, get, unit, id) {
  const bym = new Map(months.map(m => [m.month.slice(5), m]));
  const vals = months.map(get).filter(v => v != null);
  const max = Math.max(...vals, 1);
  let bestMm = null, bestV = -1;
  months.forEach(m => { const v = get(m); if (v != null && v > bestV) { bestV = v; bestMm = m.month.slice(5); } });
  let html = "";
  for (let i = 1; i <= 12; i++) {
    const mm = String(i).padStart(2, "0");
    const m = bym.get(mm);
    const v = m ? get(m) : null;
    const h = v ? Math.max(6, Math.round(v / max * 100)) : 0;
    html += `<button type="button" class="yr-bar${m ? "" : " gap"}${mm === bestMm ? " on" : ""}" data-mm="${mm}"
      data-chart="${id}"${v ? "" : " disabled"} aria-label="${i} 月">
      <i${v ? ` style="--h:${h}"` : ""}></i><span>${i}</span></button>`;
  }
  const bm = bym.get(bestMm);
  const lb = bm ? `${bm.month.replace("-", " 年 ")} 月 · ${yrInt(bestV)} ${unit}` : "—";
  return `<div class="yr-bars">${html}</div>
    <p class="yr-bars-lb" id="yr-lb-${id}">${lb}</p>`;
}

function yrLongest(l) {
  return yrCard(`<p class="yr-kicker">最长一程</p>
    <div class="yr-hero sm"><span class="yr-num">${yrInt(l.km)}</span><span class="yr-unit">km</span></div>
    <p class="yr-route">${esc(l.start)} → ${esc(l.end)}</p>
    <p class="yr-note">${esc(l.date)}</p>
    ${l.route.length >= 2 ? '<canvas id="yr-route" class="yr-map" data-pts="route"></canvas>' : ""}`);
}

function yrPlaces(ps) {
  const max = Math.max(...ps.map(p => p.trips), 1);
  const hasMap = ps.some(p => p.lat != null && p.lng != null);
  return yrCard(`<p class="yr-kicker">去得最多的地方</p>
    <div class="yr-hbars">${ps.map((p, i) => `
      <div class="yr-hbar"><span class="yr-hbar-n">${i + 1}</span>
        <span class="yr-hbar-name">${esc(p.name)}</span>
        <i style="--w:${Math.max(8, Math.round(p.trips / max * 100))}"></i>
        <span class="yr-hbar-v">${yrInt(p.trips)} 回</span></div>`).join("")}
    </div>
    ${hasMap ? '<canvas id="yr-places" class="yr-map" data-pts="places"></canvas>' : ""}`);
}

function yrMonthsCard(ms) {
  return yrCard(`<p class="yr-kicker">最活跃的月份</p>
    <p class="yr-chart-cap">次数最多</p>
    ${yrBarRow(ms, m => m.trips, "次", "mt")}
    <p class="yr-chart-cap">里程最多</p>
    ${yrBarRow(ms, m => m.km, "km", "mk")}`);
}

function yrCompare(c) {
  const a = c.months || yrData.months;
  const bym = new Map(a.map(m => [m.month.slice(5), m]));
  const bpm = new Map(c.prev_months.map(m => [m.month.slice(5), m]));
  const max = Math.max(...a.map(m => m.km), ...c.prev_months.map(m => m.km), 1);
  let cols = "";
  for (let i = 1; i <= 12; i++) {
    const mm = String(i).padStart(2, "0");
    const t = bym.get(mm), p = bpm.get(mm);
    const th = t ? Math.max(4, Math.round(t.km / max * 100)) : 0;
    const ph = p ? Math.max(4, Math.round(p.km / max * 100)) : 0;
    cols += `<div class="yr-dg"><div class="col">`
      + (th ? `<i class="a" style="--h:${th}"></i>` : `<i class="stub"></i>`)
      + (ph ? `<i class="b" style="--h:${ph}"></i>` : `<i class="stub"></i>`)
      + `</div><span>${i}</span></div>`;
  }
  const delta = c.km_prev > 0
    ? `比上一年${c.km >= c.km_prev ? "多" : "少"} ${yrInt(Math.abs(c.km - c.km_prev))} km`
    : "上一年没有行程";
  return yrCard(`<p class="yr-kicker">这一年 vs 上一年</p>
    <div class="yr-legend"><i class="a"></i>${esc(c.trips)} 次 · ${yrInt(c.km)} km
      <i class="b"></i>${esc(c.trips_prev)} 次 · ${yrInt(c.km_prev)} km</div>
    <div class="yr-dual">${cols}</div>
    <p class="yr-note">${delta}${c.partial && c.prev_from
      ? `<span class="yr-flag">※ 上一年数据自 ${esc(c.prev_from.replace(/-/g, "/"))} 起, 全年直比偏小</span>` : ""}</p>`);
}

function yrEnergy(s, months) {
  const hasKwh = months.some(m => m.kwh != null);
  return yrCard(`<p class="yr-kicker">一年能耗</p>
    <div class="yr-hero sm"><span class="yr-num">${s.kwh == null ? "—" : yrInt(s.kwh)}</span><span class="yr-unit">kWh</span></div>
    <p class="yr-note">${s.wh_per_km == null ? "电量口径未定标, 只报次数不报电耗"
      : `年均 ${s.wh_per_km} Wh/km`}</p>
    ${hasKwh ? `<p class="yr-chart-cap">逐月电耗</p>${yrBarRow(months, m => m.kwh, "kWh", "kwh")}` : ""}`);
}

/* 温度·电耗散点: 每一程一点, 横轴平均气温, 纵轴该程 Wh/km (3.17.0
   用户点名「横坐标是温度, 纵坐标是电耗」) */
function yrEfficiency(pts) {
  if (pts.length < 3) return "";
  const w = 320, h = 150, pad = 26;
  const ts = pts.map(p => p.t), ws = pts.map(p => p.w);
  const tLo = Math.min(...ts) - 2, tHi = Math.max(...ts) + 2;
  const wLo = Math.min(...ws) - 8, wHi = Math.max(...ws) + 8;
  const X = t => pad + (t - tLo) / (tHi - tLo) * (w - 2 * pad);
  const Y = v => pad + (1 - (v - wLo) / (wHi - wLo)) * (h - 2 * pad);
  const dots = pts.map(p =>
    `<circle cx="${X(p.t).toFixed(1)}" cy="${Y(p.w).toFixed(1)}" r="3"/>`).join("");
  return yrCard(`<p class="yr-kicker">电耗的四季</p>
    <svg class="yr-sc" viewBox="0 0 ${w} ${h}" role="img" aria-label="平均气温与平均电耗散点">
      <line x1="${pad}" y1="${h - pad}" x2="${w - pad}" y2="${h - pad}" class="yr-sc-axis"/>
      <text x="${pad}" y="${h - 8}" class="yr-sc-t">${Math.round(tLo)}°C</text>
      <text x="${w - pad}" y="${h - 8}" text-anchor="end" class="yr-sc-t">${Math.round(tHi)}°C</text>
      <text x="${pad - 4}" y="${Y(Math.min(...ws)) + 4}" text-anchor="end" class="yr-sc-t">${Math.min(...ws)}</text>
      <text x="${pad - 4}" y="${Y(Math.max(...ws)) + 4}" text-anchor="end" class="yr-sc-t">${Math.max(...ws)}</text>
      <g class="yr-sc-dots">${dots}</g>
    </svg>
    <p class="yr-note">${pts.length} 程有气温与电耗记录 · 冬冷电耗高, 夏热空调也耗, 两头翘中间低</p>`);
}

function yrCharging(c, cps) {
  const hasMap = cps.some(p => p.lat != null && p.lng != null);
  return yrCard(`<p class="yr-kicker">充电</p>
    <div class="yr-duo">
      <div><span class="yr-num sm">${yrInt(c.sessions)}</span><span class="yr-unit">次</span></div>
      <div><span class="yr-num sm">${yrInt(c.kwh_added)}</span><span class="yr-unit">kWh</span></div>
    </div>
    <p class="yr-note">平均每次 ${c.sessions ? Math.round(c.kwh_added / c.sessions) : "—"} kWh</p>
    ${hasMap ? '<canvas id="yr-chmap" class="yr-map" data-pts="charge"></canvas><p class="yr-chart-cap">常去的充电点 (圆越大次数越多)</p>' : ""}`);
}

function yrFootprint(strokes, s) {
  return yrCard(`<p class="yr-kicker">这一年的足迹</p>
    <canvas id="yr-canvas" class="yr-map yr-fp" aria-label="全年轨迹热力线稿"></canvas>
    <p class="yr-note">${yrInt(strokes.length)} 段车辙 · ${yrInt(s.km)} km · 常走的路更亮</p>`);
}

function yrTailCard(year) {
  return yrCard(`<p class="yr-kicker">我的 ${esc(year)}</p>
    <p class="yr-place">就到这里</p>
    <p class="yr-note">${esc(year + 1)} 年见</p>`, "yr-tail");
}

function yrEmpty(year) {
  return yrCard(`<p class="yr-kicker">我的 ${esc(year)}</p>
    <p class="yr-place">这一年还没有行程和充电</p>
    <p class="yr-note">数据从下一段旅程开始</p>`, "yr-empty");
}

/* ---------------- 渲染与画布 ---------------- */
function yrRender() {
  const r = yrData;
  const s = r.summary;
  $("#yr-title").textContent = `我的 ${s.year}`;
  let parts = "";
  if (r.empty) {
    parts = yrEmpty(s.year);
  } else {
    const cardFns = [
      () => yrCover(s),
      () => r.longest ? yrLongest(r.longest) : "",
      () => r.places.length ? yrPlaces(r.places) : "",
      () => r.months.length ? yrMonthsCard(r.months) : "",
      () => r.compare ? yrCompare(r.compare) : "",
      () => yrEnergy(s, r.months),
      () => yrEfficiency(r.eff_points),
      () => r.charging.sessions ? yrCharging(r.charging, r.charge_points) : "",
      () => yrStrokes && yrStrokes.length ? yrFootprint(yrStrokes, s) : "",
      () => yrTailCard(s.year),
    ];
    parts = cardFns.map(f => f()).join("");
  }
  const flow = $("#yr-flow");
  flow.innerHTML = parts;
  const cards = [...flow.querySelectorAll(".yr-card")];
  $("#yr-dots").innerHTML = cards.map((_, i) => `<i data-i="${i}"></i>`).join("");
  if (yrIO) yrIO.disconnect();
  yrIO = new IntersectionObserver(es => {
    es.forEach(x => { if (x.isIntersecting) x.target.classList.add("on"); });
  }, { root: $("#yr-scroll"), threshold: 0.4 });
  cards.forEach(c => yrIO.observe(c));
  yrDrawn = false;
  yrDrawAll();
}

/* ---------------- 画布: 暗色轮廓底 (3.18.0 同日改版) ----------------
   400×300 逻辑尺寸 (CSS 拉伸); 深色底 + 极淡经纬网格给一点地图感 ——
   用户令「只勾勒一个轮廓, 不要那么多信息, 暗风格」(高德瓦片底图上线
   半日即拆: 信息太杂颜色不对, mapbg 端点随之退役)。几何用包围盒等比
   投影, 北在上 (首发版墨卡托投影 y 轴符号写反 = 足迹上下颠倒实锤,
   本版回归 3.17 的正向投影)。 */
const YR_MAP_W = 400, YR_MAP_H = 300;

function yrProject(points, pad) {
  let west = Infinity, south = Infinity, east = -Infinity, north = -Infinity;
  points.forEach(([lng, lat]) => {
    if (lng < west) west = lng;
    if (lng > east) east = lng;
    if (lat < south) south = lat;
    if (lat > north) north = lat;
  });
  const sx = (east - west) || 1, sy = (north - south) || 1;
  const k = Math.min((YR_MAP_W - 2 * pad) / sx, (YR_MAP_H - 2 * pad) / sy);
  const ox = pad + ((YR_MAP_W - 2 * pad) - sx * k) / 2;
  const oy = pad + ((YR_MAP_H - 2 * pad) - sy * k) / 2;
  return ([lng, lat]) => [ox + (lng - west) * k, oy + (north - lat) * k];
}

/* 暗底 + 极淡经纬网格 (唯一的地图像素, 无瓦片无道路无标注) */
function yrMapCtx(cv) {
  cv.width = YR_MAP_W;
  cv.height = YR_MAP_H;
  const ctx = cv.getContext("2d");
  ctx.fillStyle = "#101216";
  ctx.fillRect(0, 0, YR_MAP_W, YR_MAP_H);
  ctx.strokeStyle = "rgba(255,255,255,.055)";
  ctx.lineWidth = 1;
  ctx.beginPath();
  for (let x = 40; x < YR_MAP_W; x += 40) {
    ctx.moveTo(x + .5, 0);
    ctx.lineTo(x + .5, YR_MAP_H);
  }
  for (let y = 50; y < YR_MAP_H; y += 50) {
    ctx.moveTo(0, y + .5);
    ctx.lineTo(YR_MAP_W, y + .5);
  }
  ctx.stroke();
  return ctx;
}

/* 最长一程路线: 单笔折线 + 起终点圆点 */
function yrDrawRoute() {
  const cv = $("#yr-route");
  if (!cv || !yrData || !yrData.longest) return;
  const route = yrData.longest.route;
  if (route.length < 2) return;
  const ctx = yrMapCtx(cv);
  const P = yrProject(route, 20);
  const color = getComputedStyle(cv).color;
  ctx.lineWidth = 3;
  ctx.lineJoin = "round";
  ctx.lineCap = "round";
  ctx.strokeStyle = color;
  ctx.beginPath();
  route.forEach(([lng, lat], i) => {
    const pt = P([lng, lat]);
    if (i) ctx.lineTo(pt[0], pt[1]); else ctx.moveTo(pt[0], pt[1]);
  });
  ctx.stroke();
  const first = P(route[0]);
  const last = P(route[route.length - 1]);
  ctx.fillStyle = color;
  [first, last].forEach(pt => {
    ctx.beginPath();
    ctx.arc(pt[0], pt[1], 5, 0, Math.PI * 2);
    ctx.fill();
  });
}

/* 透明离屏层: 几何在层上累积 (发光/半透明), 整层盖回底板 —— 直画在
   不透明黑底上会被底色吃掉暗掉 (首发实锤「地图只有方格」) */
function yrLayer() {
  const layer = document.createElement("canvas");
  layer.width = YR_MAP_W;
  layer.height = YR_MAP_H;
  return [layer, layer.getContext("2d")];
}

/* 地点位图 (常去地点 / 充电点): 圆径 ∝ sqrt(量), 首名直标 */
function yrDrawDots(cvId, points, valKey, fmt) {
  const cv = $(cvId);
  if (!cv || !points.length) return;
  const pts = points.filter(p => p.lat != null && p.lng != null)
    .map(p => [p.lng, p.lat]);
  if (pts.length < 2) return;
  const ctx = yrMapCtx(cv);
  const P = yrProject(pts, 24);
  const color = getComputedStyle(cv).color;
  const [layer, lctx] = yrLayer();
  const maxV = Math.max(...points.map(p => p[valKey]), 1);
  points.filter(p => p.lat != null && p.lng != null).forEach(p => {
    const pt = P([p.lng, p.lat]);
    const r = 3 + Math.sqrt(p[valKey] / maxV) * 11;
    lctx.globalAlpha = 0.55 + 0.45 * p[valKey] / maxV;
    lctx.fillStyle = color;
    lctx.beginPath();
    lctx.arc(pt[0], pt[1], r, 0, Math.PI * 2);
    lctx.fill();
  });
  ctx.drawImage(layer, 0, 0);
  const top = points[0];
  const tp = P([top.lng, top.lat]);
  ctx.font = "12px -apple-system, sans-serif";
  ctx.textAlign = "center";
  ctx.fillStyle = color;
  ctx.fillText(top.name.slice(0, 12), tp[0], tp[1] - 16);
  ctx.fillText(fmt(top), tp[0], tp[1] + 24);
}

/* 足迹热力线稿: 透明层上叠加发光 (常走的路重叠更亮), 整层盖回底板 */
function yrDrawFootprint() {
  const cv = $("#yr-canvas");
  if (!cv || yrDrawn || !yrStrokes) return;
  const ctx = yrMapCtx(cv);
  const P = yrProject(yrStrokes.flat(), 14);
  const color = getComputedStyle(cv).color;
  const [layer, lctx] = yrLayer();
  lctx.lineWidth = 1.2;
  lctx.lineJoin = "round";
  lctx.lineCap = "round";
  lctx.globalCompositeOperation = "lighter";
  lctx.strokeStyle = color;
  lctx.globalAlpha = 0.5;
  yrStrokes.forEach(stroke => {
    lctx.beginPath();
    stroke.forEach(([lng, lat], i) => {
      const pt = P([lng, lat]);
      if (i) lctx.lineTo(pt[0], pt[1]); else lctx.moveTo(pt[0], pt[1]);
    });
    lctx.stroke();
  });
  ctx.drawImage(layer, 0, 0);
  yrDrawn = true;
}

function yrDrawAll() {
  yrDrawRoute();
  yrDrawDots("#yr-places", yrData && yrData.places || [], "trips",
             p => `${p.trips} 回`);
  yrDrawDots("#yr-chmap", yrData && yrData.charge_points || [], "sessions",
             p => `${p.sessions} 次`);
  yrDrawFootprint();
}

/* ---------------- 滚动与点选 ---------------- */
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

$("#yr-flow").addEventListener("click", e => {
  const bar = e.target instanceof Element ? e.target.closest(".yr-bar") : null;
  if (!bar || !yrData || bar.disabled) return;
  const get = bar.dataset.chart === "mt" ? m => m.trips
    : bar.dataset.chart === "mk" ? m => m.km
    : bar.dataset.chart === "kwh" ? m => m.kwh : m => m.trips;
  const unit = bar.dataset.chart === "mk" ? "km"
    : bar.dataset.chart === "kwh" ? "kWh" : "次";
  const m = yrData.months.find(x => x.month.endsWith(bar.dataset.mm));
  if (!m) return;
  const v = get(m);
  if (v == null) return;
  const lb = $(`#yr-lb-${bar.dataset.chart}`);
  if (lb) lb.textContent = `${m.month.replace("-", " 年 ")} 月 · ${yrInt(v)} ${unit}`;
  const row = bar.parentElement;
  row.querySelectorAll(".yr-bar.on").forEach(b => b.classList.remove("on"));
  bar.classList.add("on");
});

$("#yr-scroll").addEventListener("scroll", yrSyncDots, { passive: true });
$("#yr-retry").addEventListener("click", () => yrLoad());

async function yrLoad() {
  $("#yr-loading").hidden = false;
  $("#yr-error").hidden = true;
  try {
    yrData = await getJSON("/tesla/yearreview/api/review?" + yrParams());
    yrRender();
    yrSyncDots();
  } catch (err) {
    $("#yr-error-text").textContent = `加载失败: ${err.message}`;
    $("#yr-error").hidden = false;
    return;
  } finally {
    $("#yr-loading").hidden = true;
  }
  try {
    yrStrokes = await getJSON("/tesla/yearreview/api/tracks?" + yrParams());
    yrRender();
    yrSyncDots();
  } catch (_e) { /* 足迹卡缺席可接受 */ }
}

function yrShow(year) {
  const changed = yrYear !== year;
  yrYear = year;
  if (!yrBooted || changed) { yrBooted = true; yrLoad(); }
  else yrDrawAll();
}

bindGestures($("#yr-scroll"), { drawer: true, ptr: true, onRefresh: yrLoad });
registerView("yearreview", {
  title: `我的 ${yrYear != null ? yrYear : new Date().getFullYear()}`,
  el: $("#view-yearreview"),
  show: () => { if (!yrBooted) { yrBooted = true; yrLoad(); } else yrDrawAll(); },
  refresh: yrLoad,
});
/* 抽屉「年度回顾」组的年份叶行 = 伪视图: 同一段落, show 换年重拉
   (navigate 的同 el 过渡天然成立), lastView 恢复也按年恢复 */
YR_YEARS.forEach(y => {
  registerView("yr-" + y, {
    title: `我的 ${y}`,
    el: $("#view-yearreview"),
    show: () => yrShow(y),
    refresh: yrLoad,
  });
});
