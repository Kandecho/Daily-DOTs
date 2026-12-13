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
  function addReader(panel, state) {
    const fallback = panel.querySelector("a[data-reader-src]");
    if (!fallback) return;
    const previous = frames[panel.id];
    if (previous?.dataset.issue === state.issue && +previous.dataset.page === state.page &&
        !previous.hidden) return;
    previous?.remove();
    const box = fallback.closest(".frame-fallback");
    if (!fallback.hasAttribute("data-latest")) fallback.dataset.latest = fallback.href;
    fallback.href = state.href;
    box.hidden = false;
    const frame = document.createElement("iframe");
    frame.classList.add("frame-loading");
    frame.dataset.reader = panel.id;
    frame.dataset.issue = state.issue;
    frame.dataset.page = state.page;
    frame.title = fallback.textContent.trim();
    frame.addEventListener("readerpage", event => {
      const page = event.detail;
      if (panel.id !== current || frames[panel.id] !== frame || !Number.isInteger(page) || page < 0) return;
      frame.dataset.page = page;
      history.replaceState(history.state, "", stateURL(route(current, frame.dataset.issue, page)));
    });
    frame.addEventListener("load", () => {
      if (frames[panel.id] !== frame) return;
      if (!frame.contentDocument?.getElementById("deck")) {
        frame.hidden = true;
        box.hidden = false;
        return;
      }
      const focusInside = box.contains(document.activeElement);
      frame.classList.remove("frame-loading");
      box.hidden = true;
      if (panel.id === current && focusInside) {
        frame.contentDocument.querySelector(state.page ? "#p" + state.page + " h2" : "#p0 h1")
          ?.focus({preventScroll:true});
      }
    });
    const src = new URL(state.href, location.href);
    if (state.page) src.hash = "p" + state.page;
    fallback.href = src;
    frame.src = src;
    frames[panel.id] = frame;
    panel.prepend(frame);
  }
  function present(state, animate = true, keyboard = false) {
    const id = state.id;
    if (id === current && !state.issue) return;
    if (transition) { transition.forEach(a => a.cancel()); transition = null; }
    const next = byId(id), prev = byId(current);
    const side = current === "home" ? homeSides[id] : id === "home" ? -homeSides[current] : 0;
    current = id;
    addReader(next, state);
    panels.forEach(panel => {
      panel.inert = panel !== next;
      panel.hidden = panel !== next;
    });
    const focus = frames[id] && !frames[id].hidden && !frames[id].classList.contains("frame-loading") ? frames[id] :
      next.querySelector("h1, .frame-fallback a");
    if (id !== "home" || keyboard) {
      focus?.focus({preventScroll:true});
    } else if (prev) {
      // Hiding a focused iframe does not return keyboard input to the shell.
      // Focus the surface on return without putting a ring around the masthead.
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
    if (id === current && state.issue === frames[id]?.dataset.issue && !+frames[id]?.dataset.page) return;
    history.pushState(null, "", stateURL(state));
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
    if (e.data === "reader:archive") go(archiveOf(current));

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
