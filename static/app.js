(() => {
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];

  // Time-of-day greeting (uses the student's own clock)
  const g = $("[data-greeting]");
  if (g) {
    const h = new Date().getHours();
    const word = h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening";
    g.textContent = g.dataset.name ? `${word}, ${g.dataset.name}` : word;
  }

  // Show stored UTC times in the viewer's local time
  $$("time[data-local]").forEach(t => {
    const d = new Date(t.getAttribute("datetime"));
    if (isNaN(d)) return;
    const day = d.toLocaleDateString([], { day: "numeric", month: "short" });
    t.textContent = t.dataset.local === "day" ? day
      : `${day}, ${d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}`;
  });

  // Fade-and-rise for major sections
  if ("IntersectionObserver" in window) {
    const io = new IntersectionObserver(es => es.forEach(e => {
      if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); }
    }), { threshold: 0.06, rootMargin: "0px 0px -30px 0px" });
    $$(".reveal").forEach(el => io.observe(el));
  } else $$(".reveal").forEach(el => el.classList.add("in"));

  // Toasts (flash messages arrive as a hidden list)
  const host = $("#toasts");
  window.toast = (msg, kind = "error", ms = 5500) => {
    if (!host) return;
    const el = document.createElement("div");
    el.className = `toast ${kind}`;
    el.setAttribute("role", kind === "error" ? "alert" : "status");
    el.innerHTML = `<svg class="i" aria-hidden="true"><use href="#i-${kind === "success" ? "check" : "alert"}"/></svg><p></p><button type="button" aria-label="Dismiss"><svg class="i" aria-hidden="true"><use href="#i-x"/></svg></button>`;
    $("p", el).textContent = msg;
    const close = () => { el.classList.add("out"); setTimeout(() => el.remove(), 300); };
    $("button", el).onclick = close;
    host.appendChild(el);
    setTimeout(close, ms);
  };
  $$("#flashes li").forEach(li => window.toast(li.textContent, li.dataset.kind));
  const fl = $("#flashes"); if (fl) fl.hidden = true;

  // Result page: filter the answer review
  $$("[data-review]").forEach(root => {
    $$("[data-show]", root).forEach(b => b.addEventListener("click", () => {
      $$("[data-show]", root).forEach(x => { const on = x === b; x.classList.toggle("on", on); x.setAttribute("aria-pressed", on); });
      root.classList.toggle("only-wrong", b.dataset.show === "wrong");
    }));
  });

  // Light / dark theme (the initial value is set in <head> to avoid a flash)
  const root = document.documentElement, tb = $("#themeBtn");
  const syncTheme = () => {
    const t = root.dataset.theme, next = t === "dark" ? "light" : "dark";
    if (tb) { tb.setAttribute("aria-label", `Switch to ${next} theme`); tb.title = `Switch to ${next} theme`; }
    const m = $("meta[name=theme-color]"); if (m) m.content = t === "dark" ? "#101419" : "#F3F1EC";
  };
  if (tb) tb.addEventListener("click", () => {
    root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
    try { localStorage.setItem("theme", root.dataset.theme); } catch (e) {}
    syncTheme();
  });
  syncTheme();

  // Dyslexia-friendly font (the saved choice is applied in <head>, before first paint)
  const dys = $("#dysToggle");
  if (dys) {
    dys.checked = root.dataset.font === "dys";
    dys.addEventListener("change", () => {
      if (dys.checked) root.dataset.font = "dys"; else delete root.dataset.font;
      try { localStorage.setItem("dys", dys.checked ? "1" : "0"); } catch (e) {}
    });
  }

  // Loading feedback: a thin bar while the next page loads (the server can take a moment after idle),
  // and submit buttons show a spinner and ignore double taps.
  const bar = $("#navbar");
  let barTimer;
  const startBar = () => {
    if (!bar) return;
    bar.classList.add("go");
    clearTimeout(barTimer); barTimer = setTimeout(() => bar.classList.remove("go"), 12000);   // never gets stuck (e.g. a file download)
  };
  window.addEventListener("pageshow", () => {   // also runs when the browser restores a page with Back
    if (bar) bar.classList.remove("go");
    $$(".btn.is-busy").forEach(b => { b.classList.remove("is-busy"); b.disabled = false; });
  });
  document.addEventListener("click", e => {
    const a = e.target.closest ? e.target.closest("a[href]") : null;
    if (!a || e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    if ((a.target && a.target !== "_self") || a.hasAttribute("download") || a.origin !== location.origin) return;
    if (/\.(pdf|csv)$/i.test(a.pathname)) return;                                                // downloads leave the page open
    if (a.pathname === location.pathname && a.search === location.search && a.hash) return;      // in-page anchors
    startBar();
  });
  document.addEventListener("submit", e => {
    if (e.defaultPrevented || (e.target.closest && e.target.closest("form[data-confirm]"))) return;   // confirmation forms are handled by the dialog
    startBar();
    const b = e.submitter || e.target.querySelector("button[type=submit]");
    if (b && b.classList.contains("btn")) setTimeout(() => { b.classList.add("is-busy"); b.disabled = true; }, 0);
  });

  // Show / hide password buttons
  $$("input[type=password]").forEach(inp => {
    const wrap = document.createElement("div"); wrap.className = "pw";
    inp.parentNode.insertBefore(wrap, inp); wrap.appendChild(inp);
    const b = document.createElement("button");
    b.type = "button"; b.className = "pw-toggle"; b.setAttribute("aria-pressed", "false"); b.setAttribute("aria-label", "Show password");
    b.innerHTML = '<svg class="i" aria-hidden="true"><use href="#i-eye"/></svg>';
    b.addEventListener("click", () => {
      const show = inp.type === "password";
      inp.type = show ? "text" : "password";
      b.setAttribute("aria-pressed", show); b.setAttribute("aria-label", show ? "Hide password" : "Show password");
      b.firstChild.firstChild.setAttribute("href", show ? "#i-eye-off" : "#i-eye");
    });
    wrap.appendChild(b);
  });

  // Confirmation before destructive actions: forms marked data-confirm only submit after "yes".
  // The server also requires confirm=yes, so without JavaScript nothing is deleted.
  const dlg = $("#confirmDlg");
  document.addEventListener("submit", e => {
    const f = e.target.closest ? e.target.closest("form[data-confirm]") : null;
    if (!f || !dlg || !dlg.showModal) return;   // server refuses without confirm=yes
    e.preventDefault();
    $("#cfTitle").textContent = f.dataset.title || "Are you sure?";
    $("#cfText").textContent = f.dataset.text || "";
    $("#cfOk").textContent = f.dataset.label || "Delete";
    dlg.showModal();
    const done = ok => { $("#cfOk").onclick = $("#cfCancel").onclick = null; dlg.close(); if (ok) { f.elements.confirm.value = "yes"; if (window.__startBusy) window.__startBusy(f); f.submit(); } };
    $("#cfOk").onclick = () => done(true);
    $("#cfCancel").onclick = () => done(false);
  });
})();


// ---- Loading feedback: a progress bar on every navigation, a busy button on every form, and a note when the server is slow
(() => {
  const bar = document.createElement("div");
  bar.id = "nprog"; bar.setAttribute("role", "progressbar"); bar.setAttribute("aria-label", "Loading"); bar.hidden = true;
  const note = document.createElement("div");
  note.id = "slowNote"; note.setAttribute("role", "status"); note.hidden = true;
  note.textContent = "Still working… the server may be waking up. Thanks for waiting, please don't press again.";
  document.body.append(bar, note);
  let tick = 0, slow = 0, busyBtn = null, busyHtml = "";
  const start = () => {
    clearInterval(tick); clearTimeout(slow);
    bar.hidden = false; bar.style.setProperty("--p", "0.08");
    let p = 0.08;
    tick = setInterval(() => { p += (0.9 - p) * 0.08; bar.style.setProperty("--p", p.toFixed(3)); }, 200);   // creeps towards 90%
    slow = setTimeout(() => { note.hidden = false; }, 3500);
  };
  const stop = () => {
    clearInterval(tick); clearTimeout(slow); bar.hidden = true; note.hidden = true;
    if (busyBtn) { busyBtn.classList.remove("is-busy"); busyBtn.removeAttribute("aria-busy"); busyBtn.disabled = false; busyBtn.innerHTML = busyHtml; busyBtn = null; }
  };
  window.__startBusy = form => {
    start();
    const b = form.querySelector('button[type="submit"], button:not([type])');
    if (!b || busyBtn) return;
    busyBtn = b; busyHtml = b.innerHTML;
    const label = form.dataset.busy || "Please wait…";
    setTimeout(() => {   // after the browser has collected the form, so the submit is never lost
      b.classList.add("is-busy"); b.setAttribute("aria-busy", "true"); b.disabled = true;
      b.innerHTML = '<span class="spinner" aria-hidden="true"></span>' + label;
    }, 0);
  };
  document.addEventListener("click", e => {
    const a = e.target.closest && e.target.closest("a[href]");
    if (!a || e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    if (a.target === "_blank" || a.hasAttribute("download") || a.origin !== location.origin) return;
    if (a.pathname === location.pathname && a.search === location.search) return;   // same page / #anchor
    if (/\.(pdf|csv|json)$/.test(a.pathname)) return;   // file downloads never leave the page
    start();
  });
  document.addEventListener("submit", e => {
    const f = e.target;
    if (e.defaultPrevented || f.method === "dialog" || f.target === "_blank" || f.hasAttribute("data-confirm")) return;
    if (f.method === "get" && /\.(pdf|csv)$/.test(new URL(f.action, location.href).pathname)) return;
    window.__startBusy(f);
  });
  addEventListener("pageshow", e => { if (e.persisted) stop(); });   // back button restores the page: clear any stuck spinner
  addEventListener("pagehide", () => { clearInterval(tick); });
  window.__stopBusy = stop;
})();
