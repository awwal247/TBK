(() => {
  const app = document.getElementById("app");
  const $ = id => document.getElementById(id);
  const subject = app.dataset.subject, total = +app.dataset.seconds;
  const TRACK = 10;                       // the progress track shows position inside each set of 10 questions
  let qs = [], i = 0, answers = [], t0, qStart, timer, done = false, said = {};

  // ----- progress track
  const track = $("track");
  for (let k = 0; k < TRACK; k++) track.appendChild(document.createElement("i"));
  function renderTrack() {
    const pos = answers.length % TRACK;
    [...track.children].forEach((d, k) => { d.className = k < pos ? "done" : k === pos ? "now" : ""; });
    $("qno").textContent = `Question ${answers.length + 1}`;
  }

  // ----- screens
  function say(msg) { $("sr").textContent = msg; }
  function enterFocus() {
    document.body.classList.add("focus-mode");
    $("intro").hidden = true; $("game").hidden = false;
    window.scrollTo(0, 0);
    renderTrack();
  }

  async function load() {
    $("qerr").hidden = true; $("qskel").hidden = false; $("qtext").hidden = true; $("opts").innerHTML = "";
    let r;
    try { r = await fetch(`/api/questions/${subject}`); } catch (e) { r = null; }
    if (r && r.status === 401) { location.href = "/login"; return; }
    if (!r || !r.ok) { $("qskel").hidden = true; $("qerr").hidden = false; return; }
    qs = (await r.json()).questions;
    $("qskel").hidden = true; $("qtext").hidden = false;
    t0 = Date.now(); show(); timer = setInterval(tick, 100);
  }
  $("startBtn").onclick = () => { $("startBtn").disabled = true; enterFocus(); load(); };
  $("retryBtn").onclick = load;

  // ----- timer
  function setState(left) {
    const st = left <= 0 ? "ended" : left <= 10 ? "critical" : left <= 20 ? "low" : "normal";
    const el = $("timer");
    if (el.dataset.state === st) return;
    el.dataset.state = st; $("game").dataset.state = st;
    const note = $("tnote");
    note.hidden = st === "normal";
    note.textContent = st === "low" ? "Low time" : st === "critical" ? "Final seconds" : st === "ended" ? "Time" : "";
  }
  function tick() {
    const left = Math.max(0, total - (Date.now() - t0) / 1000);
    const c = Math.ceil(left);
    $("time").textContent = c;
    $("fill").style.width = (100 * left / total) + "%";
    setState(left);
    for (const m of [30, 10]) if (c <= m && !said[m]) { said[m] = 1; say(`${m} seconds left`); }
    if (left <= 0) finish();
  }

  // ----- questions
  function show() {
    if (i >= qs.length) return finish();
    const q = qs[i]; qStart = Date.now();
    const t = $("qtext"); t.textContent = q.text;
    t.classList.toggle("long", q.text.length > 38);
    const box = $("opts"); box.innerHTML = "";
    box.classList.toggle("short", q.options.every(o => String(o).length <= 7));
    q.options.forEach((o, k) => {
      const b = document.createElement("button");
      b.type = "button"; b.className = "opt";
      b.innerHTML = '<span class="key" aria-hidden="true"></span><span class="txt"></span>';
      b.firstChild.textContent = k + 1; b.lastChild.textContent = o;
      b.onclick = () => {
        if (done) return;
        answers.push({ id: q.id, choice: o, ms: Date.now() - qStart });
        $("count").textContent = answers.length; i++; renderTrack(); show();
      };
      box.appendChild(b);
    });
  }

  document.addEventListener("keydown", e => {
    if (done || $("game").hidden || e.metaKey || e.ctrlKey || e.altKey) return;
    const dlg = $("exitDlg");
    if (e.key === "Escape" && !dlg.open) { e.preventDefault(); dlg.showModal(); return; }
    if (dlg.open) return;
    const n = parseInt(e.key, 10);
    if (n >= 1 && n <= 4) { const b = $("opts").children[n - 1]; if (b) { e.preventDefault(); b.click(); } }
  });

  // ----- leave confirmation (the timer keeps running)
  $("exitBtn").onclick = () => $("exitDlg").showModal();
  $("keepBtn").onclick = () => $("exitDlg").close();
  $("leaveBtn").onclick = () => { done = true; clearInterval(timer); location.href = app.dataset.dashboard; };

  // ----- finish + save (same endpoint and payload as before)
  async function save() {
    $("saveActions").hidden = true; $("saveBar").hidden = false;
    $("saveTitle").textContent = "Time."; $("saveText").textContent = "Saving your results…";
    try {
      const r = await fetch("/api/submit", { method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": document.querySelector('meta[name=csrf-token]')?.content || "" }, body: JSON.stringify({ answers }) });
      const d = await r.json();
      if (!d.attempt_id) throw new Error(d.error || "not saved");
      location.href = `/attempt/${d.attempt_id}`;
    } catch (e) {
      $("saveTitle").textContent = "Could not save";
      $("saveText").textContent = "Check your connection, then try again. If it keeps failing, go back to the dashboard.";
      $("saveBar").hidden = true; $("saveActions").hidden = false;
    }
  }
  $("saveRetry").onclick = save;
  function finish() {
    if (done) return; done = true; clearInterval(timer);
    if ($("exitDlg").open) $("exitDlg").close();
    $("game").hidden = true; $("saving").hidden = false;
    say("Time is up. Saving your results.");
    save();
  }
})();
