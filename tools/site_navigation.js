/* Static links still work without JavaScript. Only the two adjacent faces slide. */
(function () {
  if (location.protocol === "file:") return;
  const root = document.documentElement;
  const panels = [...document.querySelectorAll("[data-panel]")];
  const byId = id => panels.find(p => p.id === id);
  const archiveOf = id => id === "daily" ? "daily-archive" : "research-archive";
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  const homeSides = { "daily": 1, "research": -1 };
  const frames = {};
  let current = "", transition, swipedAt = -Infinity;
  function route(id, issue, page = 0) {
    const fallback = byId(id)?.querySelector("a[data-reader-src]");
    if (!fallback) return {id};
    const choice = [...byId(archiveOf(id)).querySelectorAll("a[data-issue-date]")]
      .find(a => a.dataset.issueDate === issue);
    return {id, issue:choice?.dataset.issueDate || fallback.dataset.issueDate,
            href:choice?.href || fallback.getAttribute("data-latest") || fallback.href, page};
  }
  function fromURL() {
    const id = location.hash.slice(1);
    const query = new URLSearchParams(location.search);
    const page = query.get("page");
    return route(byId(id) ? id : "home", query.get("issue"), /^\d{1,3}$/.test(page) ? +page : 0);
  }
  function stateURL(state) {
    const url = new URL(location.href);
    url.searchParams.delete("issue");
    url.searchParams.delete("page");
    if (state.issue) {
      url.searchParams.set("issue", state.issue);
      if (state.page) url.searchParams.set("page", state.page);
    }
    url.hash = state.id;
    return url;
  }
  const status = document.getElementById("reader-status");
  let pending;
  function matches(frame, state) {
    return frame && !frame.hidden && frame.dataset.issue === state.issue &&
      +frame.dataset.page === state.page;
  }
  function prepareReader(panel, state, ready) {
    const fallback = panel.querySelector("a[data-reader-src]");
    frames[panel.id]?.remove();
    const box = fallback.closest(".frame-fallback");
    if (!fallback.hasAttribute("data-latest")) fallback.dataset.latest = fallback.href;
    const src = new URL(state.href, location.href);
    if (state.page) src.hash = "p" + state.page;
    fallback.href = src;
    box.hidden = true;
    const frame = document.createElement("iframe");
    frame.classList.add("frame-loading");
    frame.dataset.reader = panel.id;
    frame.dataset.issue = state.issue;
    frame.dataset.page = state.page;
    frame.title = fallback.textContent.trim();
    frame.addEventListener("readerpage", event => {
      const page = event.detail;
      if (panel.id !== current || frames[panel.id] !== frame || pending || !Number.isInteger(page) || page < 0) return;
      frame.dataset.page = page;
      history.replaceState(history.state, "", stateURL(route(current, frame.dataset.issue, page)));
    });

    // Keep the last readable surface on screen. The two links are an error exit,
    // never a placeholder or a focus target while the issue downloads.
    const hint = setTimeout(() => {
      status.textContent = panel.id === "daily" ? "正在打开日刊…" : "正在打开周报…";
      status.hidden = false;
    }, 250);
    // A large offline issue can take time on mobile. Keep downloading even if slow.
    const slow = setTimeout(() => {
      const link = document.createElement("a");
      link.href = fallback.href;
      link.textContent = frame.title;
      status.textContent = "加载较慢，";
      status.append(link);
    }, 8000);
    function finish(ok, cancelled = false) {
      if (pending?.frame !== frame) return;
      clearTimeout(hint);
      clearTimeout(slow);
      status.hidden = true;
      pending = null;
      if (ok) {
        frame.classList.remove("frame-loading");
      } else {
        delete frames[panel.id];
        frame.remove();
        box.hidden = cancelled;
      }
      if (!cancelled) ready();
    }
    pending = {frame, cancel: () => finish(false, true)};
    frame.addEventListener("load", () => finish(!!frame.contentDocument?.getElementById("deck")), {once:true});
    frame.addEventListener("error", () => finish(false), {once:true});
    frame.src = src;
    frames[panel.id] = frame;
    panel.prepend(frame);
  }
  function present(state, animate = true, keyboard = false) {
    const id = state.id, next = byId(id);
    if (pending?.frame === frames[id] && matches(frames[id], state)) return;
    pending?.cancel();
    if (id === current && !state.issue) return;
    if (state.issue && !matches(frames[id], state)) {
      if (!current) panels.forEach(panel => { panel.hidden = true; });
      prepareReader(next, state, () => show(next, animate, keyboard));
    } else {
      show(next, animate, keyboard);
    }
  }
  function show(next, animate, keyboard) {
    const id = next.id, prev = byId(current);
    if (transition) { transition.forEach(a => a.cancel()); transition = null; }
    const side = current === "home" ? homeSides[id] : id === "home" ? -homeSides[current] : 0;
    current = id;
    panels.forEach(panel => {
      panel.inert = panel !== next;
      panel.hidden = panel !== next;
    });
    const frame = frames[id];
    if (frame) {
      // Give arrow keys to the reader without focusing a heading on touch entry.
      if (keyboard) {
        const page = +frame.dataset.page;
        frame.contentDocument.querySelector(page ? "#p" + page + " h2" : "#p0 h1")
          ?.focus({preventScroll:true});
      } else {
        frame.contentWindow.focus();
      }
    } else if (keyboard) {
      next.querySelector("h1, .frame-fallback a")?.focus({preventScroll:true});
    } else if (prev || id !== "home") {
      next.tabIndex = -1;
      next.focus({preventScroll:true});
    }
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
  function go(id, date, keyboard = false) {
    if (!byId(id)) return;
    const state = route(id, date);
    if (pending?.frame === frames[id] && matches(frames[id], state)) return;
    if (!pending && id === current && (!state.issue || matches(frames[id], state))) return;
    if (pending) history.replaceState(null, "", stateURL(state));
    else history.pushState(null, "", stateURL(state));
    present(state, true, keyboard);
  }
  document.addEventListener("click", e => {
    if (e.detail && performance.now() - swipedAt < 180) { e.preventDefault(); return; }
    const a = e.target.closest("a[data-panel-link]");
    if (!a || e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    e.preventDefault();
    go(a.dataset.panelLink, a.dataset.issueDate, e.detail === 0);
  });
  function restore() { present(fromURL()); }
  addEventListener("popstate", restore);
  addEventListener("hashchange", restore);
  addEventListener("message", e => {
    const frame = frames[current];
    if (e.origin !== location.origin || !frame || e.source !== frame.contentWindow) return;
    if (e.data === "reader:edge" || e.data === "reader:edge:keyboard") {
      go(current === "daily" ? "home" : "research", undefined, e.data === "reader:edge:keyboard");
    }
    if (e.data === "reader:archive" || e.data === "reader:archive:keyboard") {
      go(archiveOf(current), undefined, e.data === "reader:archive:keyboard");
    }

  });
  for (const id of ["home", "research"]) {
    const panel = byId(id);
    if (!panel) continue;
    let start;
    panel.addEventListener("pointerdown", e => {
      // On the homepage, mouse drags select prose rather than turning the page.
      if (e.isPrimary && e.button === 0 && (id !== "home" || e.pointerType === "touch")) {
        start = [e.clientX, e.clientY, e.pointerId];
      }
    });
    // A fast horizontal fling can consume the next tap in the newly opened reader.
    // Cancel only a horizontal shell gesture, leaving vertical scrolling and taps alone.
    panel.addEventListener("touchmove", e => {
      if (!start || !e.cancelable || e.touches.length !== 1) return;
      const dx = Math.abs(e.touches[0].clientX - start[0]);
      const dy = Math.abs(e.touches[0].clientY - start[1]);
      if (dx >= 8 && dx >= 1.35 * dy) e.preventDefault();
    }, {passive:false});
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
    if (current.endsWith("-archive") && e.key === "Escape") next = current === "daily-archive" ? "home" : "research";
    if (next) { e.preventDefault(); go(next, undefined, true); }
  });
  root.classList.add("site-enhanced");
  present(fromURL(), false);
})();
