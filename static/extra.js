// Question of the day (dashboard) and practice rounds. Text-only feedback, no sound.
(() => {
  const $ = (s, r = document) => r.querySelector(s);
  const CHEER = ["Great job!", "Well done!", "That's right, nice work!", "Excellent thinking!", "You got it!"];
  const TRY = ["Not quite. Now you know for next time.", "Good try! Mistakes help us learn.", "Close! Keep going, you're improving."];
  const pick = a => a[Math.floor(Math.random() * a.length)];
  const post = (url, body) => fetch(url, { method: "POST", headers: { "Content-Type": "application/json", "X-CSRF-Token": document.querySelector('meta[name=csrf-token]')?.content || "" }, body: JSON.stringify(body) }).then(r => r.json());

  function options(box, q, onPick) {
    box.className = "opts"; box.innerHTML = "";
    q.options.forEach((o, k) => {
      const b = document.createElement("button");
      b.type = "button"; b.className = "opt";
      b.innerHTML = '<span class="key" aria-hidden="true"></span><span class="txt"></span>';
      b.firstChild.textContent = k + 1; b.lastChild.textContent = o;
      b.onclick = () => onPick(o, b);
      box.appendChild(b);
    });
  }
  function mark(box, chosen, res) {
    [...box.children].forEach(b => {
      b.disabled = true;
      const t = b.lastChild.textContent;
      if (t === res.answer) b.classList.add("is-right");
      else if (t === chosen) b.classList.add("is-wrong");
    });
  }

  // ----- question of the day
  const qd = $("#qotd");
  if (qd) fetch("/api/qotd").then(r => r.json()).then(q => {
    if (!q.id) { qd.textContent = "No question today."; return; }
    qd.innerHTML = '<p class="muted small" id="qdSub"></p><h3 class="pq" id="qdText"></h3><div id="qdOpts"></div><p class="feedback" id="qdFb" role="status"></p>';
    $("#qdSub").textContent = q.subject; $("#qdText").textContent = q.text;
    const box = $("#qdOpts"), fb = $("#qdFb");
    options(box, q, async (o) => {
      const res = await post("/api/qotd", { id: q.id, choice: o });
      mark(box, o, res); fb.textContent = res.correct ? pick(CHEER) : `${pick(TRY)} The answer is ${res.answer}.`;
      fb.dataset.ok = res.correct ? "1" : "0";
    });
    if (q.done) {
      [...box.children].forEach(b => { b.disabled = true; if (b.lastChild.textContent === q.answer) b.classList.add("is-right"); });
      fb.textContent = q.correct ? "You've answered today's question. Well done! Come back tomorrow." : `You've answered today's question. The answer was ${q.answer}. Come back tomorrow.`;
    }
  }).catch(() => { qd.textContent = "Couldn't load today's question."; });

  // ----- practice round
  const pr = $("#practice");
  if (pr) {
    const subject = pr.dataset.subject; let qs = [], i = 0, right = 0, weak = {};
    const render = () => {
      if (i >= qs.length) return summary();
      const q = qs[i];
      pr.innerHTML = '<p class="muted small" id="pNo"></p><h2 class="pq" id="pText"></h2><div id="pOpts"></div><p class="feedback" id="pFb" role="status"></p><div class="btn-row"><button class="btn" id="pNext" type="button" hidden>Next</button></div>';
      $("#pNo").textContent = `Question ${i + 1} of ${qs.length}`; $("#pText").textContent = q.text;
      const box = $("#pOpts");
      options(box, q, async (o) => {
        const res = await post("/api/practice/check", { id: q.id, choice: o });
        mark(box, o, res); right += res.correct ? 1 : 0;
        if (!res.correct) weak[q.category] = (weak[q.category] || 0) + 1;
        $("#pFb").textContent = res.correct ? pick(CHEER) : `${pick(TRY)} The answer is ${res.answer}.`;
        const n = $("#pNext"); n.hidden = false; n.textContent = i + 1 < qs.length ? "Next question" : "See my result"; n.focus();
        n.onclick = () => { i++; render(); };
      });
    };
    const summary = () => {
      const pct = Math.round(100 * right / qs.length);
      const msg = pct >= 80 ? "Fantastic practice! You're getting really strong." : pct >= 50 ? "Good work! Keep practising and it will get easier." : "Well done for trying. Every round makes you better!";
      const topics = Object.keys(weak);
      pr.innerHTML = `<h2 class="pq">${right} of ${qs.length} correct</h2><p class="cheer"></p><p class="muted" id="pTopics"></p><div class="btn-row"><a class="btn" href="/practice/${subject}">Another round</a><a class="btn btn-quiet" href="/quiz/${subject}">Take the timed test</a><a class="btn btn-quiet" href="/dashboard">Dashboard</a></div>`;
      $(".cheer", pr).textContent = msg;
      if (topics.length) $("#pTopics").textContent = "Topics to look at again: " + topics.join(", ") + ".";
    };
    fetch(`/api/questions/${subject}?mode=practice`).then(r => r.status === 401 ? (location.href = "/login") : r.json()).then(d => {
      qs = d.questions || [];
      if (!qs.length) pr.textContent = "No questions available yet."; else render();
    }).catch(() => { pr.textContent = "Couldn't load questions. Check your connection and refresh."; });
  }
})();
