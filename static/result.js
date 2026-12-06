// Results page: the score counts up, and a short confetti burst plays for a personal best,
// a perfect score, a first test or a level-up. Both are skipped when the device asks for reduced motion.
(() => {
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const cv = document.getElementById("confetti");
  if (reduce) { if (cv) cv.remove(); return; }

  // ----- count-up (the real number is in the page for screen readers and for browsers without JS)
  const num = document.querySelector("[data-count]");
  if (num) {
    const to = parseInt(num.dataset.count, 10) || 0;
    if (to > 0) {
      const dur = Math.min(1100, 350 + to * 45), t0 = performance.now();
      num.textContent = "0";
      const step = now => {
        const p = Math.min(1, (now - t0) / dur);
        num.textContent = Math.round(to * (1 - Math.pow(1 - p, 3)));
        if (p < 1) requestAnimationFrame(step);
      };
      requestAnimationFrame(step);
    }
  }

  // ----- confetti
  if (!cv) return;
  const ctx = cv.getContext("2d");
  if (!ctx) { cv.remove(); return; }
  const dpr = Math.min(2, window.devicePixelRatio || 1);
  let W = 0, H = 0;
  const size = () => {
    W = innerWidth; H = innerHeight;
    cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  };
  size();
  addEventListener("resize", size);

  const css = getComputedStyle(document.documentElement);
  const colors = ["--amber", "--amber-l", "--ok", "--info", "--bad"].map(v => css.getPropertyValue(v).trim() || "#F4B942");
  const rnd = (a, b) => a + Math.random() * (b - a);
  const N = Math.max(50, Math.min(150, Math.round(W / 9)));
  const LIFE = 3600;
  const bits = Array.from({ length: N }, () => ({
    x: rnd(0, W), y: rnd(-H * 0.5, -10), vx: rnd(-0.8, 0.8), vy: rnd(2.2, 5.2),
    w: rnd(6, 11), h: rnd(4, 8), r: rnd(0, Math.PI * 2), vr: rnd(-0.18, 0.18),
    sway: rnd(0, Math.PI * 2), c: colors[(Math.random() * colors.length) | 0],
  }));

  const t0 = performance.now();
  function frame(now) {
    const t = now - t0;
    if (t > LIFE) { cv.remove(); removeEventListener("resize", size); return; }
    ctx.clearRect(0, 0, W, H);
    const fade = t > LIFE - 700 ? Math.max(0, (LIFE - t) / 700) : 1;
    for (const b of bits) {
      b.sway += 0.05; b.x += b.vx + Math.sin(b.sway) * 0.7; b.y += b.vy; b.r += b.vr;
      ctx.save();
      ctx.globalAlpha = fade;
      ctx.translate(b.x, b.y); ctx.rotate(b.r);
      ctx.fillStyle = b.c;
      ctx.fillRect(-b.w / 2, -b.h / 2, b.w, b.h);
      ctx.restore();
    }
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
})();
