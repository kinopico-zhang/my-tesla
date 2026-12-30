// view/year-review.js — 年度回顾 (3.16.0 新增, 3.17.0 逐卡配图改版):
// Wrapped 式故事流「我的这一年」。一次一卡 (scroll-snap mandatory +
// stop:always —— 一次滑动翻一页, 3.17.0 用户点名「不要滑到一半退回来」);
// 卡组数据 (/yearreview/api/review) 先行出卡, 足迹热力线稿 (/tracks)
// 后台补画; 抽屉「年度回顾」一级组的年份叶行 = 伪视图 yr-<年> (同段
// 不同年, 本文件注册), ?year= 深链翻往年 (装载期读参, 早于 boot 洗参);
// 图表全自绘: 月柱 (点柱读数) / 同比逐月双柱 / 温度·电耗散点 / top5
// 横条 / 引擎地图 —— 不进 echarts (一年开一次的卡)。
/* global $, esc, getJSON, bindGestures, registerView, shellState, YR_YEARS,
          mapLib, GRADIENT */
"use strict";

const YR_YEAR_PARAM = new URLSearchParams(location.search).get("year");
const YR_INT_RE = /^\d{4}$/;

let yrBooted = false;    // 首进才拉
let yrData = null;       // review 载荷 (渲染/点柱复用)
let yrStrokes = null;    // 足迹热力线稿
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
    <div class="yr-hero"><span class="yr-num" data-count="${Math.round(s.km)}">${yrInt(s.km)}</span><span class="yr-unit">km</span></div>
    <ul class="yr-note-list">
      <li>月均 ${yrInt(s.km / 12)} km</li>
      <li>平均每天 ${yrInt(s.km / 365)} km</li>
      <li>这一年, 车辙加起来有这么长</li>
    </ul>`, "yr-cover");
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
      <i${v ? ` style="--h:${h};--d:${i * 40}"` : ""}></i><span>${i}</span></button>`;
  }
  const bm = bym.get(bestMm);
  const lb = bm ? `${bm.month.replace("-", " 年 ")} 月 · ${yrInt(bestV)} ${unit}` : "—";
  return `<div class="yr-bars">${html}</div>
    <p class="yr-bars-lb" id="yr-lb-${id}">${lb}</p>`;
}

function yrLongest(l) {
  return yrCard(`<p class="yr-kicker">最长一程</p>
    <div class="yr-hero sm"><span class="yr-num" data-count="${Math.round(l.km)}">${yrInt(l.km)}</span><span class="yr-unit">km</span></div>
    <p class="yr-route">${esc(l.start)} → ${esc(l.end)}</p>
    <p class="yr-note">${esc(l.date)}</p>
    ${l.route.length >= 2 ? '<div class="yr-amap" data-kind="route"></div>' : ""}`);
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
    ${hasMap ? '<div class="yr-amap" data-kind="places"></div>' : ""}`);
}

function yrMonthsCard(ms) {
  return yrCard(`<p class="yr-kicker">最活跃的月份</p>
    <p class="yr-chart-cap">次数最多</p>
    ${yrBarRow(ms, m => m.trips, "次", "mt")}
    <p class="yr-chart-cap">里程最多</p>
    ${yrBarRow(ms, m => m.km, "km", "mk")}`);
}

function yrEnergy(s, months) {
  const hasKwh = months.some(m => m.kwh != null);
  return yrCard(`<p class="yr-kicker">一年能耗</p>
    <div class="yr-hero sm"><span class="yr-num"${s.kwh == null ? "" : ` data-count="${Math.round(s.kwh)}"`}>${s.kwh == null ? "—" : yrInt(s.kwh)}</span><span class="yr-unit">kWh</span></div>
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

function yrBattery(b) {
  // 曲线: x = 采样序, y 放大到 [min,max±pad] (衰降幅度小, 0 基轴看不出)
  const w = 320, h = 150, pad = 26;
  const km = b.points.map(p => p[1]);
  const lo = Math.min(...km) - 2, hi = Math.max(...km) + 2;
  const X = i => pad + i * (w - 2 * pad) / (b.points.length - 1);
  const Y = v => pad + (1 - (v - lo) / (hi - lo || 1)) * (h - 2 * pad);
  const line = b.points.map((p, i) =>
    `${X(i).toFixed(1)},${Y(p[1]).toFixed(1)}`).join(" ");
  const first = b.points[0], last = b.points[b.points.length - 1];
  return yrCard(`<p class="yr-kicker">电池健康</p>
    <div class="yr-hero sm"><span class="yr-num" data-count="${Math.round(b.end_km)}">${yrInt(b.end_km)}</span><span class="yr-unit">km 满电</span></div>
    <svg class="yr-sc" viewBox="0 0 ${w} ${h}" role="img" aria-label="年内满电续航曲线">
      <line x1="${pad}" y1="${h - pad}" x2="${w - pad}" y2="${h - pad}" class="yr-sc-axis"/>
      <text x="${pad}" y="${h - 8}" class="yr-sc-t">${first[0].slice(5)}</text>
      <text x="${w - pad}" y="${h - 8}" text-anchor="end" class="yr-sc-t">${last[0].slice(5)}</text>
      <text x="${pad - 4}" y="${Y(hi) + 4}" text-anchor="end" class="yr-sc-t">${Math.round(hi - 2)}</text>
      <text x="${pad - 4}" y="${Y(lo) + 4}" text-anchor="end" class="yr-sc-t">${Math.round(lo + 2)}</text>
      <polyline points="${line}" class="yr-bat-line"/>
      <circle cx="${X(0).toFixed(1)}" cy="${Y(first[1]).toFixed(1)}" r="3.5" class="yr-bat-dot"/>
      <circle cx="${X(b.points.length - 1).toFixed(1)}" cy="${Y(last[1]).toFixed(1)}" r="3.5" class="yr-bat-dot"/>
    </svg>
    <p class="yr-note">年初 ${yrInt(b.start_km)} km → 年末 ${yrInt(b.end_km)} km
      · 这一年衰减 ${b.drop_pct}%</p>`);
}

function yrCharging(c, cps, sc) {
  const hasMap = cps.some(p => p.lat != null && p.lng != null);
  const costDiv = c.cost != null
    ? `<div><span class="yr-num sm">¥${yrInt(c.cost)}</span><span class="yr-unit">电费</span></div>` : "";
  return yrCard(`<p class="yr-kicker">充电</p>
    <div class="yr-duo three">
      <div><span class="yr-num sm" data-count="${c.sessions}">${yrInt(c.sessions)}</span><span class="yr-unit">次</span></div>
      <div><span class="yr-num sm" data-count="${Math.round(c.kwh_added)}">${yrInt(c.kwh_added)}</span><span class="yr-unit">kWh</span></div>
      ${costDiv}
    </div>
    <p class="yr-note">平均每次 ${c.sessions ? Math.round(c.kwh_added / c.sessions) : "—"} kWh${c.cost != null ? ` · 电费按 ${c.cost_sessions} 笔有账单会话计` : ""}</p>
    ${sc ? `<p class="yr-sc-fav">⚡ 超充最爱 · ${esc(sc.name)} · ${sc.sessions} 次</p>` : ""}
    ${hasMap ? '<div class="yr-amap" data-kind="charge"></div><p class="yr-chart-cap">常去的充电点 (圆越大次数越多)</p>' : ""}`);
}

function yrFootprint(strokes, s) {
  return yrCard(`<p class="yr-kicker">这一年的足迹</p>
    <div class="yr-amap" data-kind="footprint"></div>
    <p class="yr-note">${yrInt(s.km)} km · 越红越常走, 越蓝越少去</p>`);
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
      () => yrEnergy(s, r.months),
      () => r.battery ? yrBattery(r.battery) : "",
      () => yrEfficiency(r.eff_points),
      () => r.charging.sessions
        ? yrCharging(r.charging, r.charge_points, r.supercharger) : "",
      () => yrStrokes && yrStrokes.length ? yrFootprint(yrStrokes, s) : "",
      () => yrTailCard(s.year),
    ];
    parts = cardFns.map(f => f()).join("");
  }
  const flow = $("#yr-flow");
  yrDestroyMaps();
  flow.innerHTML = parts;
  const cards = [...flow.querySelectorAll(".yr-card")];
  $("#yr-dots").innerHTML = cards.map((_, i) => `<i data-i="${i}"></i>`).join("");
  if (yrIO) yrIO.disconnect();
  yrIO = new IntersectionObserver(es => {
    es.forEach(x => {
      if (!x.isIntersecting) return;
      x.target.classList.add("on");
      x.target.querySelectorAll(".yr-num[data-count]").forEach(yrCountUp);
      const holder = x.target.querySelector(".yr-amap");
      if (holder && !holder.dataset.mapped) yrInitCardMap(holder);
    });
  }, { root: $("#yr-scroll"), threshold: 0.4 });
  cards.forEach(c => yrIO.observe(c));
}

/* ---------------- 地图卡: 真引擎 (充电地图同款 mapLib) ----------------
   每卡一个暗色高德底图容器, 卡片进视野才建 (IO .on 时); 引擎脚本与 Key
   走 mapLib.ready 全局单飞 (其他地图页共用); WGS-84 点一律 mapLib.gcj()
   转渲染坐标; 视野 setFitView 自适应, 不再自算投影 (自绘 canvas 与
   墨卡托/gcj 内联换算整链退役)。 */
const yrMaps = {};      // data-kind → AMap 实例 (重渲染时 destroy 重建)

function yrDestroyMaps() {
  Object.values(yrMaps).forEach(m => {
    try { m.map.destroy(); } catch (_e) { /* 已随 DOM 销毁则放过 */ }
  });
  Object.keys(yrMaps).forEach(k => { delete yrMaps[k]; });
}

async function yrInitCardMap(holder) {
  const kind = holder.dataset.kind;
  if (!yrMaps[kind] && (kind !== "footprint" || yrStrokes)) {
    holder.dataset.mapped = "1";
    try {
      await mapLib.ready();   // 引擎 + Key (缺 Key: e.noKey, 卡面留白文字照出)
      let map;
      if (kind === "route" && yrData.longest) {
        const route = yrData.longest.route;
        map = mapLib.createMap(holder, { zoom: 11, center: [114.05, 22.55] });
        const line = mapLib.polyline({
          path: route.map(p => mapLib.gcj(p)),
          strokeWeight: 5, strokeColor: "#3987e5",
          strokeOpacity: 0.95, lineJoin: "round" });
        const ends = [route[0], route[route.length - 1]];
        const marks = ends.map((p, i) => mapLib.circleMarker({
          center: mapLib.gcj(p), radius: 6, strokeWeight: 2,
          strokeColor: "#fff", fillColor: i ? "#e5484d" : "#1fa349",
          fillOpacity: 1 }));
        map.add([line, ...marks]);
        map.setFitView([line], false, [40, 40, 40, 40]);
        yrMaps.n_route = marks.length + 1;
      } else if (kind === "places" || kind === "charge") {
        const pts = (kind === "places" ? yrData.places : yrData.charge_points)
          .filter(p => p.lat != null && p.lng != null);
        const valKey = kind === "places" ? "trips" : "sessions";
        map = mapLib.createMap(holder, { zoom: 11, center: [114.05, 22.55] });
        const maxV = Math.max(...pts.map(p => p[valKey]), 1);
        const marks = pts.map(p => mapLib.circleMarker({
          center: mapLib.gcj([p.lng, p.lat]),
          radius: 4 + Math.round(Math.sqrt(p[valKey] / maxV) * 14),
          strokeWeight: 1.5, strokeColor: "#3987e5", strokeOpacity: 0.9,
          fillColor: "#3987e5", fillOpacity: 0.35 + 0.5 * p[valKey] / maxV }));
        map.add(marks);
        if (kind === "charge" && yrData.supercharger
            && yrData.supercharger.lat != null) {
          const sc = yrData.supercharger;
          const g = mapLib.gcj([sc.lng, sc.lat]);
          map.add(mapLib.circleMarker({
            center: g, radius: 11, strokeWeight: 2.5,
            strokeColor: "#1fa349", fillColor: "#1fa349", fillOpacity: 0.9 }));
          map.add(mapLib.marker({
            position: g,
            content: `<span class="yr-sc-pin">${esc(sc.name.slice(0, 10))}</span>`,
          }));
          yrMaps.n_super = 2;
        }
        map.setFitView(marks, false, [40, 40, 40, 40]);
        yrMaps[kind === "places" ? "n_places" : "n_charge"] = marks.length;
      } else if (kind === "footprint") {
        // 热力图 (2026-12-30 用户点名: 用颜色标记常去/不常去) —— 充电地图
        // 同款 HeatMap + 渐变: 每个轨迹点权重 1, 常走的路自然叠热
        map = mapLib.createMap(holder, { zoom: 11, center: [114.05, 22.55] });
        const heat = mapLib.heatMap(map, {
          radius: 10, opacity: [0, .78], gradient: GRADIENT });
        const flat = yrStrokes.flat();
        heat.setDataSet({ data: flat.map(p => {
          const g = mapLib.gcj(p);
          return { lng: g[0], lat: g[1], count: 1 };
        }) });
        let west = Infinity, south = Infinity, east = -Infinity, north = -Infinity;
        flat.forEach(([lng, lat]) => {
          const g = mapLib.gcj([lng, lat]);
          if (g[0] < west) west = g[0];
          if (g[0] > east) east = g[0];
          if (g[1] < south) south = g[1];
          if (g[1] > north) north = g[1];
        });
        map.setBounds(mapLib.bounds([west, south, east, north]));
        yrMaps.n_footprint = flat.length;
      }
      if (map) yrMaps[kind] = { map };
    } catch (_e) {
      /* 引擎/Key 失败: 地图卡留白, 卡片文字数据照出 (与充电地图页
         noKey 引导同思路, 年度卡不值得整卡红脸) */
    }
  }
}

/* 足迹卡增量插入 (3.18.0 续 5): tracks 后台到货只把足迹卡插到尾卡前,
   不再整页重渲染 —— 全量重建会把用户正在看的卡整个换掉 (「电耗的四季
   掉」实锤: 滚到那卡时恰逢重建) */
function yrInsertFootprint() {
  if (!yrStrokes || !yrStrokes.length) return;
  if (document.querySelector('.yr-amap[data-kind="footprint"]')) return;
  const tail = $("#yr-flow .yr-tail");
  if (!tail) return;
  tail.insertAdjacentHTML("beforebegin",
                          yrFootprint(yrStrokes, yrData.summary));
  const card = tail.previousElementSibling;
  yrIO.observe(card);
  $("#yr-dots").insertAdjacentHTML("beforeend", "<i></i>");
  yrSyncDots();
}

/* ---------------- 数字滚动 (卡入场时大数字从 0 数上来) ---------------- */
function yrCountUp(el) {
  const target = +el.dataset.count;
  if (el.dataset.done || !Number.isFinite(target) || target <= 0) return;
  el.dataset.done = "1";
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const t0 = performance.now();
  const dur = 1100;
  const fmt = v => Math.round(v).toLocaleString("zh-CN");
  const tick = now => {
    const p = Math.min(1, (now - t0) / dur);
    el.textContent = fmt(target * (1 - Math.pow(1 - p, 3)));   // ease-out
    if (p < 1) requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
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
    yrInsertFootprint();
  } catch (_e) { /* 足迹卡缺席可接受 */ }
}

function yrShow(year) {
  const changed = yrYear !== year;
  yrYear = year;
  if (!yrBooted || changed) { yrBooted = true; yrLoad(); }
}

bindGestures($("#yr-scroll"), { drawer: true, ptr: true, onRefresh: yrLoad });
registerView("yearreview", {
  title: `我的 ${yrYear != null ? yrYear : new Date().getFullYear()}`,
  el: $("#view-yearreview"),
  show: () => { if (!yrBooted) { yrBooted = true; yrLoad(); } },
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
