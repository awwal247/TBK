(() => {
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const when = iso => { const d = new Date(iso); return isNaN(d) ? "" : d.toLocaleDateString([], { day: "numeric", month: "short" }) + ", " + d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }); };
  const day = iso => { const d = new Date(iso); return isNaN(d) ? "–" : d.toLocaleDateString([], { day: "numeric", month: "short", year: "numeric" }); };

  // ---------- heatmap view toggle
  $$("[data-view]").forEach(b => b.addEventListener("click", () => {
    $$("[data-view]").forEach(x => { const on = x === b; x.classList.toggle("on", on); x.setAttribute("aria-selected", on); });
    $$("[data-view-panel]").forEach(p => { p.hidden = p.dataset.viewPanel !== b.dataset.view; });
  }));

  // ---------- filters: apply on change, close on outside click / Escape
  const filters = $(".filters");
  if (filters) {
    $$("select, input[type=checkbox]", filters).forEach(s => s.addEventListener("change", () => s.form.submit()));
    document.addEventListener("click", e => { if (filters.open && !filters.contains(e.target)) filters.open = false; });
    filters.addEventListener("keydown", e => { if (e.key === "Escape") { filters.open = false; $("summary", filters).focus(); } });
  }

  // ---------- student drawer
  const drawer = $("#drawer"), scrim = $("#scrim"), body = $("#dr-body"), foot = $("#dr-foot"), title = $("#dr-title");
  let lastFocus = null, req = 0;
  const skeleton = `<div class="sk-stack"><div class="sk w60"></div><div class="sk w40"></div><div class="sk tall"></div><div class="sk tall"></div><div class="sk tall"></div></div>`;

  function openDrawer(id, trigger) {
    lastFocus = trigger || document.activeElement;
    try {
      drawer.hidden = false;
      void drawer.offsetWidth;                 // apply the hidden state first so the slide-in always runs
      drawer.classList.add("open");
      scrim.hidden = false; void scrim.offsetWidth; scrim.classList.add("open");
      document.body.classList.add("no-scroll");
      $("#dr-close").focus({ preventScroll: true });
      load(id);
      // Safety net: if the panel is not actually on screen (old browser, odd layout), show the
      // full student page instead, which has the same Remove button. The screen never just dims.
      setTimeout(() => {
        const r = drawer.getBoundingClientRect(), vw = innerWidth, vh = innerHeight;
        const visible = !drawer.hidden && r.width > 40 && r.height > 40 && r.left < vw - 40 && r.top < vh - 40;
        if (drawer.classList.contains("open") && !visible) location.href = `/report/student/${id}`;
      }, 900);
    } catch (e) {
      location.href = `/report/student/${id}`;
    }
  }
  function closeDrawer() {
    drawer.classList.remove("open"); scrim.classList.remove("open");
    document.body.classList.remove("no-scroll");
    setTimeout(() => { if (!drawer.classList.contains("open")) { drawer.hidden = true; scrim.hidden = true; } }, 450);
    if (lastFocus && lastFocus.focus) lastFocus.focus({ preventScroll: true });
  }

  async function load(id) {
    const my = ++req;
    title.textContent = "Loading…"; body.innerHTML = skeleton; foot.innerHTML = "";
    try {
      const r = await fetch(`/api/report/student/${id}`, { headers: { Accept: "application/json" } });
      if (!r.ok) throw new Error(r.status);
      const d = await r.json();
      if (my === req) render(d);
    } catch (e) {
      if (my !== req) return;
      title.textContent = "Student";
      body.innerHTML = `<div class="empty"><h3>Couldn't load this student</h3><p>Check your connection and try again.</p><button class="btn btn-quiet btn-sm" id="dr-retry" type="button">Try again</button></div>`;
      $("#dr-retry").onclick = () => load(id);
    }
  }

  function render(d) {
    title.textContent = d.username;
    const rows = d.subjects.map(s => `<tr><th scope="row">${esc(s.label)}</th><td>${s.count ? esc(s.best) : "–"}</td><td>${s.count ? esc(s.avg) : "–"}</td><td>${s.count ? esc(s.acc) + "%" : "–"}</td><td>${esc(s.count)}</td></tr>`).join("");
    const recent = d.recent.length
      ? `<ol class="mini">${d.recent.map(a => `<li><a href="${esc(a.url)}"><span><b>${esc(a.subject)}</b><small>${esc(when(a.at))}</small></span><span class="sc"><b>${esc(a.score)}</b><small>${esc(a.accuracy)}%</small></span></a></li>`).join("")}</ol>`
      : `<p class="muted">No tests yet.</p>`;
    const weak = d.weak.length ? `<h3>Needs practice</h3><p>${d.weak.map(t => `<span class="pill">×${esc(t)}</span>`).join("")}</p>` : "";
    body.innerHTML = `
      <dl class="kv tight"><div><dt>Username</dt><dd>${esc(d.username)}</dd></div><div><dt>Email</dt><dd>${esc(d.email)}</dd></div>
        <div><dt>Grade</dt><dd>${esc(d.grade)}</dd></div><div><dt>Joined</dt><dd>${esc(day(d.joined))}</dd></div>
        <div><dt>Tests</dt><dd>${esc(d.attempts)}</dd></div><div><dt>Last active</dt><dd>${d.last ? esc(day(d.last)) : "–"}${d.inactive ? ` <span class="idle">${d.never ? "Never played" : esc("Inactive " + d.idle_days + " days")}</span>` : ""}</dd></div></dl>
      <h3>Summary</h3>
      <table class="plain"><thead><tr><th scope="col">Subject</th><th scope="col">Best</th><th scope="col">Avg</th><th scope="col">Acc.</th><th scope="col">Tests</th></tr></thead><tbody>${rows}</tbody></table>
      ${weak}<h3>Recent tests</h3>${recent}`;
    const text = `This permanently deletes the account ${d.username} (${d.email})${d.attempts ? ` with ${d.attempts} test${d.attempts === 1 ? "" : "s"} and all answers` : ""}. This can't be undone.`;
    foot.innerHTML = `<a class="btn btn-sm" href="${esc(d.urls.full)}">Open full report</a><a class="btn btn-quiet btn-sm" href="${esc(d.urls.pdf)}">PDF</a>
      <form method="post" action="${esc(d.urls.delete)}" data-confirm data-title="${esc("Remove " + d.username + "?")}" data-text="${esc(text)}" data-label="Remove account">
        <input type="hidden" name="csrf_token" value="${esc(document.querySelector('meta[name=csrf-token]')?.content || "")}"><input type="hidden" name="confirm" value=""><button class="btn btn-danger-quiet btn-sm" type="submit"><svg class="i" aria-hidden="true"><use href="#i-trash"/></svg>Remove</button></form>`;
  }

  scrim.addEventListener("click", closeDrawer);
  $("#dr-close").addEventListener("click", closeDrawer);
  document.addEventListener("keydown", e => {
    if (drawer.hidden) return;
    if (e.key === "Escape") { closeDrawer(); return; }
    if (e.key === "Tab") {   // keep focus inside the panel
      const f = $$("a[href],button:not([disabled])", drawer).filter(x => x.offsetParent !== null);
      if (!f.length) return;
      const first = f[0], last = f[f.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    }
  });
  document.addEventListener("click", e => {
    const t = e.target.closest("[data-student]");
    if (!t) return;
    closeList();
    openDrawer(t.dataset.student, t);
  });

  // ---------- admin search (server-side, scoped to this class)
  const q = $("#q"), list = $("#q-results"), clr = $("#q-clear"), spin = $("#q-spin");
  if (!q) return;
  let timer, sreq = 0;
  function openList(html) { list.innerHTML = html; list.hidden = false; q.setAttribute("aria-expanded", "true"); }
  function closeList() { list.hidden = true; q.setAttribute("aria-expanded", "false"); }
  async function search(v) {
    const my = ++sreq;
    spin.hidden = false;
    openList(`<div class="sk-stack pad"><div class="sk w60"></div><div class="sk w40"></div></div>`);
    try {
      const r = await fetch(`/api/report/students?q=${encodeURIComponent(v)}`, { headers: { Accept: "application/json" } });
      if (!r.ok) throw new Error(r.status);
      const d = await r.json();
      if (my !== sreq) return;
      spin.hidden = true;
      if (!d.results.length) { openList(`<p class="q-empty"><b>No students found</b> for “${esc(v)}”. Check the spelling or try an email address.</p>`); return; }
      openList(d.results.map(s => `<button type="button" class="q-item" data-student="${esc(s.id)}"><b>${esc(s.username)}</b><small>${esc(s.email)} · ${esc(s.attempts)} test${s.attempts === 1 ? "" : "s"}</small></button>`).join("")
        + (d.total > d.results.length ? `<p class="q-more">Showing ${d.results.length} of ${d.total}. Keep typing to narrow it down.</p>` : ""));
    } catch (e) {
      if (my !== sreq) return;
      spin.hidden = true;
      openList(`<p class="q-empty"><b>Search failed.</b> Try again in a moment.</p>`);
    }
  }
  q.addEventListener("input", () => {
    clearTimeout(timer);
    const v = q.value.trim();
    clr.hidden = !q.value;
    if (!v) { sreq++; spin.hidden = true; closeList(); return; }
    timer = setTimeout(() => search(v), 220);
  });
  q.addEventListener("keydown", e => {
    if (e.key === "Escape") { q.value = ""; clr.hidden = true; closeList(); }
    if (e.key === "Enter") { const f = $(".q-item", list); if (f) { e.preventDefault(); f.click(); } }
  });
  clr.addEventListener("click", () => { q.value = ""; clr.hidden = true; sreq++; spin.hidden = true; closeList(); q.focus(); });
  document.addEventListener("click", e => { if (!e.target.closest(".search")) closeList(); });
})();
