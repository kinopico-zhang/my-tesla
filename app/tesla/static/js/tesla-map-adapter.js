// tesla-map-adapter.js — 地图引擎层: 服务商注册表见服务端 map_providers
// (2026-12-17 用户令「设置页支持地图供应商切换」—— 服务端已双厂商, 引擎
// 侧百度方言随下一批落地, 本文件的渲染路仍是高德直通; 百度浏览器端 AK
// 的候选探针 probeBaiduKey 先行住这, 引擎知识不出这个文件的纪律不变)。
// 四个地图视图 (足迹/充电地图/实时/轨迹弹层) 统一经 mapLib 建图建层,
// 直通原生 AMap 对象;
// 坐标口径也归这管: 高德渲染要 GCJ-02, 视图统一喂 WGS-84 点、经
// mapLib.gcj() 转渲染坐标。高德驾车规划 (断档补路 + 高速费估价) 同在这层;
// 设置页「测试」钮的候选 Key 探针 (独立 iframe 装引擎, 逆地理验真伪) 也
// 收在这层 —— AMap 知识不出这个文件。
// WebGL 保留缓冲补丁 (导出视频要 drawImage 地图画布, 上下文属性建时即定)
// 挪到这: 页面加载即装, 任何视图先后起地图都赶在画布上下文创建之前。
/* global GCJ02, getJSON */
/* exported mapLib */
"use strict";

const mapLib = (() => {
  // 高德样式固定幻影黑: 底色纯黑配深色 App。2026-10-05 用户点名「地图样式
  // 选择去掉, 不允许用户选择」, 配置端点不再下发 style (可换样式的整链退役)
  const styleV = "amap://styles/dark";
  let readyP = null;                        // 单飞: 配置 + 引擎脚本只装一次

  function injectScript(src, doc) {   // doc 缺省本页 (探针传 iframe 的)
    return new Promise((resolve, reject) => {
      const d = doc || document;
      const s = d.createElement("script");
      s.src = src;
      s.onload = () => resolve();
      s.onerror = () => reject(new Error("地图脚本加载失败, 请检查网络"));
      d.head.appendChild(s);
    });
  }

  /* ---------- 引擎启动: 拉配置 → 装高德脚本 ---------- */
  function ready() {
    if (readyP) return readyP;
    readyP = (async () => {
      // 加时间戳穿透浏览器缓存 (旧响应可能缓存了 amap_key: null)
      const cfg = await getJSON("/tesla/map/api/config?_=" + Date.now());
      if (!cfg.amap_key) {
        const e = new Error("未配置高德地图 Key (设置 → 地图设置)");
        e.noKey = true;
        throw e;
      }
      if (cfg.security_code) window._AMapSecurityConfig = { securityJsCode: cfg.security_code };
      // 引擎已装过就不重装 (免刷新换样式/安全码的前提; Key 换了仍要整页刷新才换得净)
      if (window.AMap) return;
      // HeatMap 插件随主脚本带上 (充电地图要用; 其他视图多载一个插件无感)
      await injectScript("https://webapi.amap.com/maps?v=2.0&plugin=AMap.HeatMap&key="
        + encodeURIComponent(cfg.amap_key));
    })();
    readyP.catch(() => { readyP = null; });   // 失败可重试
    return readyP;
  }
  function reset() { readyP = null; }         // 设置页换 Key/安全码后调, 下次 ready 重读配置

  /* ---------- WebGL 保留绘图缓冲: 导出视频要 drawImage 地图画布拿内容,
     高德默认建的上下文没开 preserveDrawingBuffer —— 合成器取走画面后缓冲
     即清空, drawImage 只能拿到黑帧 (dbg90 实测)。上下文属性建时即定, 页面
     加载就装 (任何地图实例创建之前)。 ---------- */
  (function patchGLKeepBuffer() {
    const orig = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = function (type, attrs) {
      if (type === "webgl" || type === "webgl2" || type === "experimental-webgl")
        attrs = Object.assign({ antialias: true }, attrs, { preserveDrawingBuffer: true });
      return orig.call(this, type, attrs);
    };
  })();

  /* ================= 高德直通工厂 (视图不碰原生对象, 换实现只动这) ====== */

  function createMap(el, opts) {
    // opts.style: 单张图换样式 (不传走全局 styleV) —— 足迹地图的灰阶底图
    // 用它钉死, 不动设置页的全局样式 (别的图照旧跟着设置走)
    return new AMap.Map(el, { mapStyle: opts.style || styleV,
                              zoom: opts.zoom, center: opts.center });
  }
  const polyline = o => new AMap.Polyline(o);
  const circleMarker = o => new AMap.CircleMarker(o);
  const marker = o => new AMap.Marker(o);
  const pixel = (x, y) => new AMap.Pixel(x, y);
  const bounds = b => new AMap.Bounds([b[0], b[1]], [b[2], b[3]]);   // [x0,y0,x1,y1] → Bounds (回放镜头跟框 setBounds 用)
  const heatMap = (m, o) => new AMap.HeatMap(m, o);

  /* 渲染坐标: 高德要 GCJ-02 (视图侧统一喂 WGS-84) */
  const gcj = p => GCJ02.wgs84ToGcj02(p[0], p[1]);

  /* 高德驾车规划 (断档补路 + 高速费估价); 不可用/失败 → null, 调用方降级
     (断档虚线直连占位, 高速费 chip 藏掉不误导) */
  function drivingSearch(aGcj, bGcj, wps) {
    return new Promise(resolve => {
      if (!window.AMap) return resolve(null);
      AMap.plugin("AMap.Driving", () => {
        try {
          const policy = AMap.DrivingPolicy && AMap.DrivingPolicy.LEAST_DISTANCE != null
            ? AMap.DrivingPolicy.LEAST_DISTANCE : 2;
          const dr = new AMap.Driving({ policy });
          const cb = (status, result) => {
            if (status !== "complete" || !result.routes || !result.routes.length)
              return resolve(null);
            const r = result.routes[0];
            const route = [];
            for (const st of r.steps) for (const p of st.path) route.push([p.lng, p.lat]);
            if (route.length < 2) return resolve(null);
            const roads = {};   // 同名收费路段合并 (按路名)
            for (const st of r.steps)
              if (st.tolls > 0 && st.toll_road)
                roads[st.toll_road] = (roads[st.toll_road] || 0) + st.tolls;
            resolve({
              route,
              tolls: r.tolls || 0,
              toll_km: Math.round((r.tolls_distance || 0) / 100) / 10,
              distance: r.distance || 0,
              roads: Object.keys(roads).map(rd => ({ road: rd, tolls: roads[rd] })),
            });
          };
          if (wps && wps.length) dr.search(aGcj, bGcj, wps, cb);
          else dr.search(aGcj, bGcj, cb);
        } catch { resolve(null); }
      });
    });
  }

  /* 设置页「测试」钮的百度候选 AK 探针 (2026-12-17 适配层批; 2026-12-18
     v16 生产实锤修复): 百度 v1.0 装载器 (api?v=1.0) 的二段 —— 真引擎
     getscript (911KB) —— 是 document.write 注入的, 只在「解析中的文档」里
     合法。旧路 (v15): about:blank iframe + 异步 append 装载器 → 文档已关
     闭 + 异步外部脚本, document.write 按 HTML 规范被浏览器静默吞掉,
     BMapGL 永远起不来 —— 任何 AK、任何浏览器都必报「引擎没起来 (AK 不
     对?)」, 与 AK 真伪无关 (高德 2.0 装载器不走 document.write, 同款
     iframe 探针在高德侧无此坑)。修法: 换 srcdoc, 装载器当文档内同步脚本
     跑, document.write 落回解析器, 二段合法注入 (与官方 <script> 贴头
     用法同构)。批3 主引擎装载同坑, 到时候也走 srcdoc 路。
     引擎起来后建一张小图等 load —— load 是瓦片/config 网络请求驱动的
     (不是 rAF 画帧), 离屏一般也能到; 到了 = 百度运行时验过 AK (getscript
     对乱 AK 也照发 911KB, 真伪只在运行时请求上)。8 秒没 load 但引擎在:
     报「引擎已装载, 出图未确认」按通过放行 (iOS 离屏掐网络回调的兜底,
     真伪以真机地图渲染为准); 引擎 20 秒没起来: 拒 (装载链断了)。45 秒
     总闸。 */
  function probeBaiduKey(ak) {
    return new Promise((resolve, reject) => {
      const fr = document.createElement("iframe");
      // srcdoc 单引号包 HTML, 里面用双引号; ak encodeURIComponent 过。
      // 首段 onerror 抑制器: 帧是即抛即弃的探针, 百度引擎的遥测回调
      // (logCbk*) 在帧被拆后会空引用炸 uncaught —— 帧内吞掉, 不污染
      // 宿主页的「零 JS 错」口径 (探针自己的失败走 try/catch + 超时, 不
      // 指望 uncaught)
      fr.srcdoc = '<script>window.onerror = () => true;</script>'
        + '<script src="https://api.map.baidu.com/api?v=1.0&type=webgl&ak='
        + encodeURIComponent(ak) + '"></script>';
      fr.style.cssText = "position:fixed;left:-9999px;top:0;width:220px;height:220px;border:0;";
      let kill = 0, poll = 0, engineKill = 0;
      const fin = (fn, arg) => {
        clearTimeout(kill); clearTimeout(engineKill); clearInterval(poll);
        /* 拆帧分两步: 百度的遥测是循环打点 (jsapi_log 的 logCbk JSONP +
           引擎滞后初始化), verdict 出完还在路上 —— 帧一拆, 晚到的回调撞
           空引用炸 uncaught。先立即导航进「墓地」空文档 (带 onerror 抑制
           器: 用户控制台不再报; 导航顺带作废旧文档挂起的回调), 1.5s 后
           再拆元素。CDP 级的第三方异常探针侧无法全消, 属引擎内部
           噪音不算页面错误 */
        fr.srcdoc = '<script>window.onerror = () => true;</script>';
        setTimeout(() => fr.remove(), 1500);
        fn(arg);
      };
      kill = setTimeout(() => fin(reject, new Error("测试超时")), 45000);
      let booted = false;
      const boot = async () => {
        if (booted) return;
        const win = fr.contentWindow;
        if (!win || !win.BMapGL) return;   // 二段还在路上, 等下一轮 poll/onload
        booted = true;
        try {
          const doc = win.document;
          const div = doc.createElement("div");
          div.style.cssText = "width:200px;height:200px";
          doc.body.appendChild(div);
          const map = new win.BMapGL.Map(div);
          map.centerAndZoom(new win.BMapGL.Point(114.05, 22.55), 13);
          const verdict = await new Promise(res => {
            let done = false;
            map.addEventListener("load", () => { done = true; res("正常"); });
            setTimeout(() => { if (!done) res(null); }, 8000);
          });
          if (verdict) { fin(resolve, verdict); return; }
          fin(resolve, "引擎已装载, 出图未确认 (离屏可能被掐; AK 真伪以地图渲染为准)");
        } catch (err) {
          fin(reject, err);
        }
      };
      // 装载链闸: 20 秒没见 BMapGL = 二段没落地 (网络不通/百度改了装载器)
      engineKill = setTimeout(() => {
        if (!booted) fin(reject, new Error("引擎没起来 (网络不通或接口有变?)"));
      }, 20000);
      fr.onload = boot;
      poll = setInterval(boot, 50);   // WebKit: onload 不保证, 轮询双保险
      document.body.appendChild(fr);
    });
  }

  /* 设置页「测试」钮的候选 Key 探针 (2026-10-06 二修): 独立 iframe 里装指定
     Key/安全码的引擎, 打一发逆地理验真伪 —— 引擎脚本对格式合法的坏 Key
     照样下发, 图也照样渲染 (complete 照样触发), 真伪只在服务接口上验,
     error 时回调 result 就是高德错误码 (INVALID_USER_KEY /
     INVALID_USER_SCODE / USERKEY_PLAT_NOMATCH), 直译给人看, 不用猜。
     引擎装在 iframe 自己的 window, 与本页已装的引擎互不沾, 候选不用先
     保存也不用刷新。同日手机端两连修: ① 裸 iframe 的 onload 在 WebKit
     不保证触发 (桌面 Chrome 一直好使) —— 显式 src + 文档就绪轮询双保险,
     谁先到谁起; ② 出图一步整段退役 —— iOS 对离屏 iframe 掐渲染 (rAF/
     瓦片不跑), complete 永远等不来, 而出图本就不验 Key (上面的判据),
     白等 12 秒还误报「没出图」。配额/限流只发生在有效 Key 上, 算「Key
     有效」(与服务端 Web 服务测试同口径); 45 秒总闸兜一切卡死。 */
  function probeKey(key, code) {
    return new Promise((resolve, reject) => {
      const fr = document.createElement("iframe");
      fr.src = "about:blank";   // WebKit: 裸 iframe 不保证 onload, 显式 src 才稳
      fr.style.cssText = "position:fixed;left:-9999px;top:0;width:220px;height:220px;border:0;";
      let kill = 0, poll = 0;   // 先占位再补真值 (fin 要引用, 声明序别让 lint 挑刺)
      const fin = (fn, arg) => { clearTimeout(kill); clearInterval(poll); fr.remove(); fn(arg); };
      kill = setTimeout(() => fin(reject, new Error("测试超时")), 45000);
      let booted = false;       // onload 与轮询谁先到谁起, 只起一次
      const boot = async () => {
        if (booted) return;
        booted = true;
        try {
          const win = fr.contentWindow, doc = win.document;
          if (code) win._AMapSecurityConfig = { securityJsCode: code };
          await injectScript("https://webapi.amap.com/maps?v=2.0&key="
            + encodeURIComponent(key), doc);
          // 坏 Key (格式非法): 脚本下得来但引擎不建 —— 引擎脚本会把错误码
          // 写进 body, 有就带给人看; 别让裸 TypeError 见人
          if (!win.AMap) {
            const why = (doc.body ? doc.body.textContent : "").trim().slice(0, 120);
            throw new Error(why ? `引擎没起来 — 高德说: ${why}`
                                : "引擎没起来 (Key 不对?)");
          }
          // 逆地理验真伪 (Geocoder 是插件, 先装后用)
          await new Promise(res => win.AMap.plugin("AMap.Geocoder", res));
          const verdict = await new Promise((res, rej) => {
            new win.AMap.Geocoder().getAddress([114.05, 22.55], (status, result) => {
              if (status === "complete" && result && result.info === "OK") res("正常");
              else if (typeof result === "string" && /LIMIT|EXCEED/i.test(result)) {
                res(`Key 有效, 但高德限流/配额: ${result}`);
              } else if (result === "INVALID_USER_KEY") {
                rej(new Error("Key 不对 (高德: INVALID_USER_KEY)"));
              } else if (result === "INVALID_USER_SCODE") {
                rej(new Error("安全码不配这把 Key (高德: INVALID_USER_SCODE)"));
              } else if (result === "USERKEY_PLAT_NOMATCH") {
                // 用户实测翻车主因: Web服务 Key 填进了 Web端卡 (类型不匹配)
                rej(new Error("Key 类型不对, 要「Web端 (JS API)」类型的 Key"
                  + " (高德: USERKEY_PLAT_NOMATCH)"));
              } else {
                rej(new Error(`高德报: ${typeof result === "string"
                  ? result : `status=${status}`}`));
              }
            });
            setTimeout(() => rej(new Error("逆地理 15 秒没回")), 15000);
          });
          fin(resolve, verdict);
        } catch (err) {
          fin(reject, err);
        }
      };
      fr.onload = boot;
      poll = setInterval(() => {   // onload 保险: 文档一就绪就起, 不干等事件
        const d = fr.contentDocument;
        if (d && d.body) { clearInterval(poll); boot(); }
      }, 50);
      document.body.appendChild(fr);
    });
  }

  function version() { return (window.AMap && AMap.version) || "?"; }

  const api = {
    ready, reset,
    style: () => styleV,
    version,
    createMap, polyline, circleMarker, marker, pixel, bounds, heatMap,
    gcj, drivingSearch,
    probeKey, probeBaiduKey,
  };
  return api;
})();
