// view/charging-cost.js — 充电记录视图 (壳版 6/6): 费用编辑 —— 卡片胶囊与
// 详情格都能补录 (iOS alert 风格弹窗), 保存后卡片/详情就地更新。
// 壳版差异: 元素/导出名加 chg- 前缀。
// 2026-10-19 (用户点名「点添加费用, 光标直接在输入框里 + 键盘自动弹」):
// 聚焦从 rAF+setTimeout(80) 改同步 —— 隔一拍再 focus, 车机/iOS 只当脚本
// 自发聚焦, 光标不落软键盘更不弹 (编组/驾驶员改名弹层本就是同步路)。
/* global $, money, chgItemsById, chgMasonry, chgRenderCard, detailCache,
          chgSheetOpen, chgCurrentDetailId, chgAlertBd, chgAlInput, chgSheetBody */
/* exported editCost, chgCloseAlert */
"use strict";
/* ============================ 费用编辑 ============================ */
let editing = null, saving = false;

function editCost(it) {
  if (!it) return;
  editing = it;
  $("#chg-al-msg").textContent = `${it.date} · ${it.location}`;
  $("#chg-al-err").textContent = "";
  $("#chg-al-clear").hidden = it.cost == null;
  chgAlertBd.hidden = false;
  chgAlInput.value = it.cost != null ? it.cost : "";
  // 聚焦必须与点击同一次同步调用 (手势链内), 弹窗动画 (230ms 淡入) 不
  // 等它 —— opacity:0 的元素照样接得住焦点
  chgAlInput.focus();
  chgAlInput.select();
  requestAnimationFrame(() => { chgAlertBd.classList.add("on"); });
}

function chgCloseAlert() {
  chgAlertBd.classList.remove("on");
  setTimeout(() => { chgAlertBd.hidden = true; }, 230);
  editing = null; saving = false;
}

async function saveCost() {
  if (!editing || saving) return;
  const raw = chgAlInput.value.trim().replace(/[¥￥,，\s]/g, "");
  let cost = null;
  if (raw !== "") {
    cost = parseFloat(raw);
    if (!isFinite(cost) || cost < 0 || cost > 100000) {
      $("#chg-al-err").textContent = "请输入 0 ~ 100000 之间的金额";
      chgAlInput.classList.remove("shake");
      void chgAlInput.offsetWidth;
      chgAlInput.classList.add("shake");
      return;
    }
  }
  saving = true;
  try {
    const r = await fetch(`/tesla/charging/api/sessions/${editing.id}/cost`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ cost }),
    });
    if (r.status === 401) { location.replace("/login"); return; }
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.status);
    const d = await r.json();
    applyCostUpdate(editing.id, d.cost, d.price_per_kwh);
    chgCloseAlert();
  } catch (e) {
    $("#chg-al-err").textContent = "保存失败: " + e.message;
    saving = false;
  }
}

function applyCostUpdate(id, cost, ppk) {
  const it = chgItemsById.get(id);
  if (it) {
    it.cost = cost; it.price_per_kwh = ppk;
    const old = chgMasonry.querySelector(`.card-s[data-id="${id}"]`);
    if (old) old.replaceWith(chgRenderCard(it));
  }
  const det = detailCache.get(id);
  if (det) { det.cost = cost; det.price_per_kwh = ppk; }
  if (chgSheetOpen && chgCurrentDetailId === id) {
    const cv = $("#st-cost-val"), pv = $("#st-price-val");   // 详情弹层运行时生成的格
    if (cv) {
      cv.textContent = cost != null ? money(cost) : "未记费用";
      cv.classList.toggle("red", cost == null);
    }
    if (pv) pv.textContent = ppk != null ? "¥" + ppk.toFixed(3) : "—";
  }
}

$("#chg-al-cancel").addEventListener("click", chgCloseAlert);
$("#chg-al-save").addEventListener("click", saveCost);
$("#chg-al-clear").addEventListener("click", () => { chgAlInput.value = ""; saveCost(); });
chgAlertBd.addEventListener("click", e => { if (e.target === chgAlertBd) chgCloseAlert(); });
chgAlInput.addEventListener("keydown", e => {
  if (e.key === "Escape") return;   // Esc 放行 (2026-10-02 全弹窗「从哪来回哪
                                    // 去」补漏): 开层即自动聚焦, 这里一
                                    // stopPropagation 它就永远到不了 document
                                    // 级 Esc 链, 这层就 Esc 不掉了
  e.stopPropagation();              // 其余键 (Enter 存/输入中) 不外漏
  if (e.key === "Enter") saveCost();
});

chgSheetBody.addEventListener("click", e => {
  if (e.target.closest("#st-cost-tile") && chgCurrentDetailId != null)
    editCost(detailCache.get(chgCurrentDetailId));
});
