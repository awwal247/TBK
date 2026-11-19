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
})();
