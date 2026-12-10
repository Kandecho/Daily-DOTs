/* Static links still work without JavaScript. Only the two adjacent faces slide. */
(function () {
  if (location.protocol === "file:") return;
  const root = document.documentElement;
  const panels = [...document.querySelectorAll("[data-panel]")];
  const byId = id => panels.find(p => p.id === id);
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  const homeSides = { "daily": 1, "research": -1 };
  const frames = {};
  let current = "", transition, swipedAt = -Infinity;

  function addReader(panel) {
    const fallback = panel.querySelector("a[data-reader-src]");
    if (!fallback || frames[panel.id]) return;
    const frame = document.createElement("iframe");
    frame.dataset.reader = panel.id;
    frame.title = fallback.textContent.trim();
    frame.addEventListener("load", () => {
      if (frame.contentDocument?.getElementById("deck")) {
        fallback.hidden = true;
      } else {
        fallback.hidden = false;
      }
    });
    frame.src = fallback.href;
    panel.prepend(frame);
    frames[panel.id] = frame;
  }
  function fromHash() {
    const id = location.hash.slice(1);
    return byId(id) ? id : "home";
  }
  function present(id, animate = true) {
    if (id === current) return;
    if (transition) { transition.forEach(a => a.cancel()); transition = null; }
    const next = byId(id), prev = byId(current);
    const side = current === "home" ? homeSides[id] : id === "home" ? -homeSides[current] : 0;
    current = id;
    addReader(next);
    panels.forEach(panel => {
      panel.inert = panel !== next;
      panel.hidden = panel !== next;
    });
    if (frames[id]) frames[id].focus({preventScroll:true});
    else next.querySelector("h1")?.focus({preventScroll:true});
    if (!prev || !side || !animate || reduced.matches || !next.animate) return;
    prev.hidden = false;
    const slide = (el, a, b) => el.animate(
      ["translateX(" + a + "%)", "translateX(" + b + "%)"].map(transform => ({transform})),
      {duration:280, easing:"cubic-bezier(.22,.65,.28,1)", fill:"both"});
    const step = transition = [slide(prev, 0, -side*100), slide(next, side*100, 0)];
    step[1].finished.then(() => {
      if (step !== transition) return;
      prev.hidden = true;
      transition = null;
      step.forEach(a => a.cancel());
    }, () => {});
  }
  function go(id) {
    if (!byId(id) || id === current) return;
    history.pushState(null, "", "#" + id);
    present(id);
  }
  document.addEventListener("click", e => {
    if (e.detail && performance.now() - swipedAt < 180) { e.preventDefault(); return; }
    const a = e.target.closest("a[data-panel-link]");
    if (!a || e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    go(a.dataset.panelLink);
  });
  addEventListener("popstate", () => present(fromHash()));
  addEventListener("hashchange", () => present(fromHash()));
  addEventListener("message", e => {
    if (e.origin !== location.origin || !frames[current] || e.source !== frames[current].contentWindow) return;
    if (e.data === "reader:edge") go(current === "daily" ? "home" : "research");
    if (e.data === "reader:archive") go(current === "daily" ? "daily-archive" : "research-archive");
    if (e.data === "reader:home") go("home");
  });
  for (const id of ["home", "research"]) {
    const panel = byId(id);
    if (!panel) continue;
    let start;
    panel.addEventListener("pointerdown", e => {
      if (e.isPrimary && e.button === 0) start = [e.clientX, e.clientY, e.pointerId];
    });
    panel.addEventListener("pointercancel", () => { start = null; });
    panel.addEventListener("pointerup", e => {
      if (!start || start[2] !== e.pointerId) return;
      const dx = e.clientX - start[0], dy = e.clientY - start[1];
      start = null;
      if (Math.abs(dx) < 44 || Math.abs(dx) < 1.35 * Math.abs(dy)) return;
      swipedAt = performance.now();
      go(id === "home" ? (dx < 0 ? "daily" : "research") : dx < 0 ? "home" : "research");
    });
  }
  addEventListener("keydown", e => {
    if (e.altKey || e.metaKey || e.ctrlKey || e.shiftKey) return;
    let next;
    if (current === "home") next = {ArrowLeft:"research", ArrowRight:"daily"}[e.key];
    if (current === "research") next = {ArrowRight:"home", Escape:"home"}[e.key];
    if (current.endsWith("-archive") && e.key === "Escape") next = current === "daily-archive" ? "daily" : "weekly";
    if (next) { e.preventDefault(); go(next); }
  });
  root.classList.add("site-enhanced");
  present(fromHash(), false);
})();
