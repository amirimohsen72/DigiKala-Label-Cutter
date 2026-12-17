// ویرایشگر کادرهای لیبل برای Streamlit - مختصات نسبی 0..1 (مستقل از اندازه تصویر)
(function () {
  "use strict";
  var overlay = document.getElementById("overlay");
  var stage = document.getElementById("stage");
  var img = document.getElementById("pageImg");
  var addBtn = document.getElementById("addBtn");
  var hint = document.getElementById("hint");
  var boxes = [], selectedId = "", addMode = false, drag = null;
  function send(payload) { var S = window.Streamlit; if (S && S.setComponentValue) S.setComponentValue(payload); }
  function clamp01(v) { return Math.max(0, Math.min(1, v)); }
  function rel(e) { var r = stage.getBoundingClientRect(); return { x: clamp01((e.clientX - r.left) / r.width), y: clamp01((e.clientY - r.top) / r.height) }; }
  function makeBoxEl(b) {
    var el = document.createElement("div");
    el.className = "box" + (b.confident ? "" : " uncertain") + (b.id === selectedId ? " selected" : "");
    el.dataset.id = b.id;
    el.style.left = (b.x0 * 100) + "%"; el.style.top = (b.y0 * 100) + "%";
    el.style.width = ((b.x1 - b.x0) * 100) + "%"; el.style.height = ((b.y1 - b.y0) * 100) + "%";
    var num = document.createElement("div"); num.className = "num"; num.textContent = b.label; el.appendChild(num);
    if (b.id === selectedId) ["nw","ne","sw","se","n","s","e","w"].forEach(function (h) { var hd = document.createElement("div"); hd.className = "handle " + h; hd.dataset.handle = h; el.appendChild(hd); });
    el.addEventListener("pointerdown", onBoxDown);
    return el;
  }
  function render() { overlay.innerHTML = ""; boxes.forEach(function (b) { overlay.appendChild(makeBoxEl(b)); }); }
  function find(id) { return boxes.find(function (b) { return b.id === id; }); }
  function emitBoxes() { send({ type: "boxes", boxes: boxes.map(function (b) { return { id: b.id, x0: b.x0, y0: b.y0, x1: b.x1, y1: b.y1 }; }), selectedId: selectedId }); }
  function onBoxDown(e) {
    if (addMode) return;
    e.preventDefault(); e.stopPropagation();
    var id = e.currentTarget.dataset.id, b = find(id); if (!b) return;
    var handle = (e.target && e.target.dataset) ? e.target.dataset.handle : null;
    if (id !== selectedId) { selectedId = id; render(); send({ type: "select", selectedId: selectedId }); }
    drag = { type: handle ? "resize" : "move", id: id, handle: handle || "move", start: rel(e), orig: { x0: b.x0, y0: b.y0, x1: b.x1, y1: b.y1 } };
    try { e.currentTarget.setPointerCapture(e.pointerId); } catch (err) {}
  }
  function applyDrag(e) {
    if (!drag) return;
    var cur = rel(e), dx = cur.x - drag.start.x, dy = cur.y - drag.start.y;
    if (drag.type === "create") {
      var t = overlay.querySelector(".temp-box");
      if (t) { t.style.left = (Math.min(drag.start.x, cur.x) * 100) + "%"; t.style.top = (Math.min(drag.start.y, cur.y) * 100) + "%"; t.style.width = (Math.abs(cur.x - drag.start.x) * 100) + "%"; t.style.height = (Math.abs(cur.y - drag.start.y) * 100) + "%"; }
      drag.current = cur; return;
    }
    var b = find(drag.id), o = drag.orig; if (!b) return;
    if (drag.type === "move") {
      var w = o.x1 - o.x0, h = o.y1 - o.y0;
      b.x0 = clamp01(o.x0 + dx); b.y0 = clamp01(o.y0 + dy); b.x1 = b.x0 + w; b.y1 = b.y0 + h;
      if (b.x1 > 1) { b.x1 = 1; b.x0 = 1 - w; } if (b.y1 > 1) { b.y1 = 1; b.y0 = 1 - h; }
    } else {
      var hh = drag.handle || "";
      if (hh.indexOf("w") >= 0) b.x0 = clamp01(o.x0 + dx);
      if (hh.indexOf("e") >= 0) b.x1 = clamp01(o.x1 + dx);
      if (hh.indexOf("n") >= 0) b.y0 = clamp01(o.y0 + dy);
      if (hh.indexOf("s") >= 0) b.y1 = clamp01(o.y1 + dy);
      if (b.x1 - b.x0 < 0.01) b.x1 = b.x0 + 0.01;
      if (b.y1 - b.y0 < 0.01) b.y1 = b.y0 + 0.01;
    }
    render();
  }
  function endDrag() {
    if (!drag) return;
    if (drag.type === "create") {
      var t = overlay.querySelector(".temp-box"); if (t) t.remove();
      var start = drag.start, cur = drag.current || start;
      var x0 = Math.min(start.x, cur.x), x1 = Math.max(start.x, cur.x);
      var y0 = Math.min(start.y, cur.y), y1 = Math.max(start.y, cur.y);
      drag = null;
      if (x1 - x0 > 0.02 && y1 - y0 > 0.02) send({ type: "create", x0: x0, y0: y0, x1: x1, y1: y1 });
      setAddMode(false); return;
    }
    drag = null; emitBoxes();
  }
  function setAddMode(on) {
    addMode = on; addBtn.classList.toggle("active", on);
    addBtn.textContent = on ? "در حال افزودن... روی صفحه بکشید" : "افزودن محدوده دستی";
    hint.textContent = on ? "روی قسمت خالی صفحه کلیک کنید و بکشید تا محدوده جدید ساخته شود." : "روی یک کادر کلیک کنید تا انتخاب شود؛ با کشیدن داخل کادر جابه جا می شود و با کشیدن گوشه ها و لبه ها اندازه اش عوض می شود.";
  }
  addBtn.addEventListener("click", function () { setAddMode(!addMode); });
  stage.addEventListener("pointerdown", function (e) {
    if (!addMode) return;
    var p = rel(e); drag = { type: "create", start: p, current: p };
    var t = document.createElement("div"); t.className = "temp-box";
    t.style.left = (p.x * 100) + "%"; t.style.top = (p.y * 100) + "%"; t.style.width = "0"; t.style.height = "0";
    overlay.appendChild(t);
    try { stage.setPointerCapture(e.pointerId); } catch (err) {}
  });
  stage.addEventListener("pointermove", applyDrag);
  stage.addEventListener("pointerup", endDrag);
  stage.addEventListener("pointercancel", endDrag);
  window.addEventListener("message", function (event) {
    var data = event.data; if (!data || data.type !== "streamlit:renderFrame") return;
    var args = data.args || {};
    boxes = (args.boxes || []).map(function (b) { return { id: b.id, label: b.label, confident: !!b.confident, x0: +b.x0 || 0, y0: +b.y0 || 0, x1: +b.x1 || 0, y1: +b.y1 || 0 }; });
    selectedId = args.selected_id || "";
    if (args.image_data_url && img.getAttribute("src") !== args.image_data_url) img.setAttribute("src", args.image_data_url);
    requestAnimationFrame(function () { var S = window.Streamlit; if (S && S.setFrameHeight) S.setFrameHeight(stage.offsetHeight + 46); });
    render();
  });
  window.addEventListener("load", function () { var S = window.Streamlit; if (S) { if (S.setComponentReady) S.setComponentReady(); if (S.setFrameHeight) S.setFrameHeight(stage.offsetHeight + 46); } });
})();
