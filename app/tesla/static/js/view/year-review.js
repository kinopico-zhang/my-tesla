// view/year-review.js — 年度回顾 (3.16.0 新增, 3.17.0 逐卡配图改版):
// Wrapped 式故事流「我的这一年」。一次一卡 (scroll-snap mandatory +
// stop:always —— 一次滑动翻一页, 3.17.0 用户点名「不要滑到一半退回来」);
// 卡组数据 (/yearreview/api/review) 先行出卡, 足迹热力线稿 (/tracks)
// 后台补画; 抽屉「年度回顾」一级组的年份叶行 = 伪视图 yr-<年> (同段
// 不同年, 本文件注册), ?year= 深链翻往年 (装载期读参, 早于 boot 洗参);
// 图表全自绘: 月柱 (点柱读数) / 同比逐月双柱 / 温度·电耗散点 / top5
// 横条 / 引擎地图 —— 不进 echarts (一年开一次的卡)。
/* global $, esc, getJSON, bindGestures, registerView, shellState, YR_YEARS,
          mapLib, RoadsGrid */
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

function yrCharging(c, cps) {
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
    ${hasMap ? '<div class="yr-amap" data-kind="charge"></div><p class="yr-chart-cap">常去的充电点 (圆越大次数越多)</p>' : ""}`);
}

function yrChargeFootprint(c, sts) {
  const hasMap = sts.some(s => s.lat != null && s.lng != null);
  return yrCard(`<p class="yr-kicker">2026 充电足迹</p>
    <div class="yr-duo three">
      <div><span class="yr-num sm" data-count="${sts.length}">${yrInt(sts.length)}</span><span class="yr-unit">个站</span></div>
      <div><span class="yr-num sm" data-count="${Math.round(c.kwh_added)}">${yrInt(c.kwh_added)}</span><span class="yr-unit">kWh</span></div>
      <div><span class="yr-num sm" data-count="${Math.round(c.cost || 0)}" data-prefix="¥">¥${yrInt(c.cost || 0)}</span><span class="yr-unit">电费</span></div>
    </div>
    ${hasMap ? '<div class="yr-amap" data-kind="chstations"></div>' : ""}`);
}

function yrSuperStations(scs) {
  const max = Math.max(...scs.map(s => s.sessions), 1);
  return yrCard(`<p class="yr-kicker">常去的特斯拉超充站</p>
    <div class="yr-hbars">${scs.map((s, i) => `
      <div class="yr-hbar"><span class="yr-hbar-n">${i + 1}</span>
        <span class="yr-hbar-name">${esc(s.name)}</span>
        <i style="--w:${Math.max(8, Math.round(s.sessions / max * 100))}"></i>
        <span class="yr-hbar-v">${yrInt(s.sessions)} 次</span></div>`).join("")}
    </div>
    <p class="yr-note">⚡ 超充按特斯拉品牌快充会话计</p>`);
}

function yrAssassin(a, exps) {
  const maxP = Math.max(...exps.map(e => e.price), a.price, 0.01);
  return yrCard(`<p class="yr-kicker">充电刺客</p>
    <div class="yr-hero sm"><span class="yr-num">¥${a.price.toFixed(2)}</span><span class="yr-unit">/kWh</span></div>
    <p class="yr-place">🗡 ${esc(a.name)}</p>
    <p class="yr-note">那笔 ¥${a.cost.toFixed(2)} 充了 ${a.kwh} kWh · ${esc(a.date)}</p>
    ${exps.length ? `<p class="yr-chart-cap">单价最贵的充电站</p>
    <div class="yr-hbars">${exps.map((e, i) => `
      <div class="yr-hbar"><span class="yr-hbar-n">${i + 1}</span>
        <span class="yr-hbar-name">${esc(e.name)}</span>
        <i style="--w:${Math.max(8, Math.round(e.price / maxP * 100))}"></i>
        <span class="yr-hbar-v">¥${e.price.toFixed(2)}</span></div>`).join("")}
    </div>
    <p class="yr-note">站均单价 = 总电费 ÷ 总电量</p>` : ""}`, "yr-killer-card");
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
      () => r.charging.sessions ? yrCharging(r.charging, r.charge_points) : "",
      () => r.charging.sessions ? yrChargeFootprint(r.charging, r.charge_stations) : "",
      () => r.superchargers.length ? yrSuperStations(r.superchargers) : "",
      () => r.assassin ? yrAssassin(r.assassin, r.expensive_stations) : "",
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
        map.setFitView(marks, false, [40, 40, 40, 40]);
        yrMaps[kind === "places" ? "n_places" : "n_charge"] = marks.length;
      } else if (kind === "footprint") {
        // 足迹地图同款渲染 (3.18.0 续 10, 用户点名「按照足迹地图的渲染
        // 逻辑」): RoadsGrid 栅格计数 (每程路径格序列累加走过次数) → 对数
        // 色阶。年度卡一屏是低倍口径, 走足迹页的低倍降级 —— 每程单条折线
        // 按所过格子的最高次数档上色 (暗蓝→青→金→红), 常走的路红且 zIndex
        // 压上层; 次数语义与足迹页完全同源。
        map = mapLib.createMap(holder, { zoom: 11, center: [114.05, 22.55] });
        const stat = new Map();
        const flats = yrStrokes.map(s => {
          const flat = [];
          s.forEach(p => { flat.push(p[0], p[1]); });
          RoadsGrid.cellsForFlat(flat).forEach(
            k => stat.set(k, (stat.get(k) || 0) + 1));
          return flat;
        });
        let max = 1;                    // 百万格不许展开 (炸栈实锤), 循环取
        stat.forEach(v => { if (v > max) max = v; });
        // 三档 (3.18.0 续 20: 定格瞬间精度消失实锤 — setBounds 落定在默认
        // 档就被淡到 0.32): 默认档 (11~14) 只微调不淡化, 真缩小 (<11) 才
        // 淡化防糊, 贴近 (≥14) 全精度; 初始按全精度画, 落定只降一档不跳眼
        const tierOpts = z => (z < 11
          ? { strokeWeight: 2, strokeOpacity: 0.45 }
          : z < 14 ? { strokeWeight: 2.2, strokeOpacity: 0.5 }
          : { strokeWeight: 3, strokeOpacity: 0.55 });
        const lines = flats.map(flat => {
          let hi = 0;
          for (let i = 0; i < flat.length; i += 2) {
            const c = stat.get(RoadsGrid.cellKey(flat[i], flat[i + 1])) || 0;
            if (c > hi) hi = c;
          }
          // 全点画 (3.18.0 续 16: 用户报精度不够 — 源头预算已放全量,
          // 展示不再抽稀; 低倍糊的问题走缩放降级调样式, 不砍点)
          const path = [];
          for (let i = 0; i < flat.length - 2; i += 2) {
            path.push(mapLib.gcj([flat[i], flat[i + 1]]));
          }
          path.push(mapLib.gcj([flat[flat.length - 2], flat[flat.length - 1]]));
          return mapLib.polyline(Object.assign({
            path, strokeColor: RoadsGrid.stepColor(RoadsGrid.stepOf(hi, max)),
            zIndex: 60 + RoadsGrid.stepOf(hi, max) }, tierOpts(14)));
        });
        map.add(lines);
        map.on("zoomend", () => {
          const o = tierOpts(map.getZoom());
          lines.forEach(l => l.setOptions(o));
        });
        // 点亮动画 (3.18.0 续 27, 用户点名「一条一条路被点亮」): 全部线
        // 先藏起, 按时间序 (strokes 本就按行程开始时间排) 逐批 show ——
        // 走过的路一段一段被点亮, 亮完再拉全览
        lines.forEach(l => l.hide());
        let li = 0;
        const per = Math.max(4, Math.ceil(lines.length / 150));   // ~2.4s 扫完
        const reveal = () => {
          for (let k = 0; k < per && li < lines.length; k++, li++) {
            lines[li].show();
          }
          if (li < lines.length) requestAnimationFrame(reveal);
        };
        requestAnimationFrame(reveal);
        // 视野 (3.18.0 续 26, 用户点名「最后一帧应该是全览」): 起手落
        // 质心 zoom 11 (开场城市精度), 随后动画拉出到全年包围框定格 —
        // 开场看得清路, 收尾看得到全年版图, 中间是平滑镜头
        let sx = 0, sy = 0, n = 0;
        let west = Infinity, south = Infinity, east = -Infinity, north = -Infinity;
        yrStrokes.forEach(s => s.forEach(([lng, lat]) => {
          sx += lng; sy += lat; n += 1;
          if (lng < west) west = lng;
          if (lng > east) east = lng;
          if (lat < south) south = lat;
          if (lat > north) north = lat;
        }));
        if (n) {
          map.setZoomAndCenter(11, mapLib.gcj([sx / n, sy / n]));
          setTimeout(() => {
            map.setBounds(mapLib.bounds([west, south, east, north]));
          }, 3200);   // 等点亮扫完 (约 2.4s) 再拉全览
        }
        yrMaps.n_footprint = lines.length;
      } else if (kind === "chstations" && yrData.charge_stations) {
        // 充电足迹 (3.18.0 续 22): 去过就点个点 — 均一小蓝点, 不分次数。
        // 视野 (续 24 同足迹病根): setFitView 框外地站拉到低倍 = 空底图
        // 没路网; 落站点质心 + zoom 11 城市级, 想看外地站自己缩小
        map = mapLib.createMap(holder, { zoom: 11, center: [114.05, 22.55] });
        const pts = yrData.charge_stations
          .filter(s => s.lat != null && s.lng != null);
        let sx = 0, sy = 0;
        const marks = pts.map(s => {
          sx += s.lng; sy += s.lat;
          return mapLib.circleMarker({
            center: mapLib.gcj([s.lng, s.lat]),
            radius: 4.5, strokeWeight: 1.5, strokeColor: "#3987e5",
            strokeOpacity: 0.9, fillColor: "#3987e5", fillOpacity: 0.6 });
        });
        map.add(marks);
        if (pts.length) {
          map.setZoomAndCenter(11, mapLib.gcj([sx / pts.length, sy / pts.length]));
        }
        yrMaps.n_chstations = marks.length;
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
  const pre = el.dataset.prefix || "";    // 金额 ¥ 前缀 (3.18.0 续 23)
  const fmt = v => pre + Math.round(v).toLocaleString("zh-CN");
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
    const sc = $("#yr-scroll");
    const top = sc.scrollTop;
    let cur = 0;
    cards.forEach((c, i) => { if (c.offsetTop <= top + 80) cur = i; });
    // 贴底钳制: 尾卡比屏短, 滚到极限也带不到顶 — 滚到底直接亮最后一档
    if (top + sc.clientHeight >= sc.scrollHeight - 2) cur = cards.length - 1;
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
