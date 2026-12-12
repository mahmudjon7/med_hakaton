// Qabul AI: sahifadagi kiritish maydonlarini o'qish va to'ldirish (har freymga kiritiladi).
// Hech qachon tugma bosmaydi va forma yubormaydi — faqat qiymat yozadi. «Saqlash»ni shifokor bosadi.
(() => {
  if (window.__qabul) return;
  // Bir xil manbadagi ichki freymlar (masalan, matn muharriri iframe'i) ota freymdan o'qiladi — takrorlanmasin
  let sameOriginChild = false;
  try { sameOriginChild = window !== window.top && !!window.frameElement; } catch (e) { sameOriginChild = false; }

  const SKIP = new Set(["hidden", "password", "checkbox", "radio", "file", "submit", "button", "reset", "image", "range", "color"]);
  const HEAD_RE = /^\s*([^\s:][^:\n]{1,39}:)/;
  let fields = [];

  const txt = (el) => ((el && (el.innerText || el.textContent)) || "").replace(/\s+/g, " ").trim();

  function visible(el) {
    const r = el.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) return false;
    const cs = el.ownerDocument.defaultView.getComputedStyle(el);
    return cs.visibility !== "hidden" && cs.display !== "none";
  }

  function labelOf(el) {
    const doc = el.ownerDocument;
    const aria = el.getAttribute("aria-label");
    if (aria && aria.trim() && !/^rich text area/i.test(aria)) return aria.trim();
    const lb = el.getAttribute("aria-labelledby");
    if (lb) {
      const t = lb.split(/\s+/).map((id) => txt(doc.getElementById(id))).join(" ").trim();
      if (t) return t;
    }
    if (el.id) {
      const l = doc.querySelector('label[for="' + CSS.escape(el.id) + '"]');
      if (l && txt(l)) return txt(l).slice(0, 120);
    }
    const wrap = el.closest("label");
    if (wrap && txt(wrap)) return txt(wrap).slice(0, 120);
    let p = el.parentElement;
    for (let i = 0; p && i < 6; i++, p = p.parentElement) {
      const l = p.querySelector(":scope > label, :scope > .ant-form-item-label, :scope > .el-form-item__label, " +
        ":scope > .form-label, :scope > .v-label, :scope > legend, :scope > [class*='label']");
      if (l && !l.contains(el) && txt(l)) return txt(l).slice(0, 120);
      const s = p.previousElementSibling;
      if (s && !s.querySelector("input,textarea,select,[contenteditable]")) {
        const t = txt(s);
        if (t && t.length < 80) return t;
      }
    }
    // iframe ichidagi muharrir: iframe'ning yorlig'i
    const fe = doc.defaultView.frameElement;
    if (fe && el === doc.body) return labelOf(fe) || "";
    return (el.getAttribute("placeholder") || el.getAttribute("name") || "").trim();
  }

  function sectionsOf(root) {
    const out = [];
    const seen = new Set();
    root.querySelectorAll("p, div, li, td, h1, h2, h3, h4, h5, h6").forEach((b) => {
      if (b.querySelector("p, div, li, td")) return;            // eng ichki blok
      const m = HEAD_RE.exec(b.textContent || "");
      if (!m) return;
      const head = m[1].trim();
      if (seen.has(head)) return;
      seen.add(head);
      out.push({ head, block: b, rest: (b.textContent || "").slice((b.textContent || "").indexOf(head) + head.length).trim() });
    });
    return out;
  }

  function collect(doc, list) {
    doc.querySelectorAll("input, textarea, select, [contenteditable=''], [contenteditable='true'], body[contenteditable]").forEach((el) => {
      if (el.isContentEditable && el.parentElement && el.parentElement.isContentEditable) return;
      if (el.tagName === "INPUT" && SKIP.has((el.type || "text").toLowerCase())) return;
      if (el.disabled || (el.readOnly && el.getAttribute("role") !== "combobox")) return;
      if (el !== doc.body && !visible(el)) return;
      const label = labelOf(el);
      if (el.tagName === "SELECT") {
        list.push({ el, kind: "select", label, options: [...el.options].map((o) => o.text.trim()).filter(Boolean), value: el.selectedOptions[0] ? el.selectedOptions[0].text : "" });
      } else if (el.isContentEditable) {
        const secs = sectionsOf(el);
        if (secs.length >= 2) secs.forEach((s) => list.push({ el, kind: "section", label: s.head.replace(/:\s*$/, ""), section: s.head, block: s.block, value: s.rest }));
        else list.push({ el, kind: "multiline", label, value: txt(el) });
      } else {
        list.push({ el, kind: el.tagName === "TEXTAREA" ? "multiline" : (el.getAttribute("role") === "combobox" ? "search" : "text"), label, value: el.value || "" });
      }
    });
    doc.querySelectorAll("iframe, frame").forEach((fr) => {
      try { if (fr.contentDocument && visible(fr)) collect(fr.contentDocument, list); } catch (e) { /* boshqa domen — o'z skripti bor */ }
    });
  }

  function flash(el) {
    const old = el.style.outline;
    el.style.outline = "2px solid #1a7f37";
    el.style.outlineOffset = "1px";
    setTimeout(() => { el.style.outline = old; }, 1600);
  }

  function setNative(el, value) {
    const win = el.ownerDocument.defaultView;
    const proto = el.tagName === "TEXTAREA" ? win.HTMLTextAreaElement.prototype : win.HTMLInputElement.prototype;
    const setter = Object.getOwnPropertyDescriptor(proto, "value").set;
    setter.call(el, value);                                           // React/Vue holatiga ham yetib boradi
    el.dispatchEvent(new win.Event("input", { bubbles: true }));
    el.dispatchEvent(new win.Event("change", { bubbles: true }));
  }

  function fillSection(f, value) {
    const doc = f.el.ownerDocument, win = doc.defaultView, b = f.block;
    if (!b.isConnected) return "bo'lim topilmadi";
    const full = b.textContent || "";
    const at = full.indexOf(f.section);
    if (at < 0) return "bo'lim topilmadi";
    let pos = at + f.section.length;
    const walker = doc.createTreeWalker(b, NodeFilter.SHOW_TEXT);
    let node, startNode = null, startOff = 0;
    while ((node = walker.nextNode())) {
      if (pos <= node.length) { startNode = node; startOff = pos; break; }
      pos -= node.length;
    }
    const range = doc.createRange();
    if (startNode) range.setStart(startNode, startOff); else range.setStart(b, b.childNodes.length);
    range.setEnd(b, b.childNodes.length);
    f.el.focus();
    const sel = win.getSelection();
    sel.removeAllRanges();
    sel.addRange(range);
    const text = " " + value.replace(/\s*\n\s*/g, " ").trim();
    let ok = false;
    try { ok = doc.execCommand("insertText", false, text); } catch (e) { ok = false; }
    if (!ok) { range.deleteContents(); range.insertNode(doc.createTextNode(text)); f.el.dispatchEvent(new win.Event("input", { bubbles: true })); }
    flash(b);
    return "ok";
  }

  function fillOne(f, value) {
    const el = f.el;
    if (!el.isConnected) return "maydon yo'qoldi — qayta toping";
    try { el.scrollIntoView({ block: "center" }); } catch (e) {}
    if (f.kind === "section") return fillSection(f, value);
    if (f.kind === "select") {
      const low = value.trim().toLowerCase();
      const opt = [...el.options].find((o) => o.text.trim().toLowerCase() === low) ||
        [...el.options].find((o) => low.length > 2 && o.text.trim().toLowerCase().startsWith(low));
      if (!opt) return "variant topilmadi";
      el.value = opt.value;
      el.dispatchEvent(new Event("input", { bubbles: true }));
      el.dispatchEvent(new Event("change", { bubbles: true }));
      flash(el);
      return "ok";
    }
    if (el.isContentEditable) {
      const doc = el.ownerDocument;
      el.focus();
      const range = doc.createRange();
      range.selectNodeContents(el);
      range.collapse(false);                                          // bo'lmasa oxiriga qo'shiladi
      const sel = doc.defaultView.getSelection();
      sel.removeAllRanges();
      sel.addRange(range);
      const has = txt(el).length > 0;
      if (!doc.execCommand("insertText", false, (has ? "\n" : "") + value)) el.append((has ? "\n" : "") + value);
      flash(el);
      return "ok";
    }
    el.focus();
    setNative(el, value);
    if (f.kind !== "search") el.blur();                               // qidiruvli ro'yxat ochiq qolsin — shifokor tanlaydi
    flash(el);
    return "ok";
  }

  window.__qabul = {
    scan() {
      if (sameOriginChild) return { fields: [] };
      fields = [];
      collect(document, fields);
      return {
        title: document.title,
        fields: fields.map((f, i) => ({ index: i + 1, label: f.label || "", kind: f.kind, options: f.options || [], value: (f.value || "").slice(0, 300), section: f.section || null })),
      };
    },
    fill(items) {
      return items.map((it) => {
        const f = fields[it.index - 1];
        if (!f) return { index: it.index, result: "topilmadi" };
        try { return { index: it.index, result: fillOne(f, it.value) }; }
        catch (e) { return { index: it.index, result: "xato: " + e.message }; }
      });
    },
  };
})();
