# 60 Seconds of Fame
Flask + SQLite (SQLAlchemy) + HTML/CSS/JS. Users register/log in, take a 60-second English or Math test,
and every attempt (score, per-question answers, timing) is saved.

## Run
```
python -m venv venv && source venv/bin/activate     # Windows: venv\Scripts\activate
pip install -r requirements.txt
python gen_questions.py      # (optional) regenerate the 500+ question bank
export SECRET_KEY="something-long-and-random"       # Windows: set SECRET_KEY=...
python app.py                # open http://localhost:5000
```
## How it works
- `data/questions.json`: 500+ multiple-choice questions, each with a stored correct answer. Loaded into the DB on first run.
- Each quiz: questions are shuffled, options are shuffled, and ones the user hasn't seen yet come first.
- Correct answers never go to the browser during the test; scoring happens on the server, then the review page shows every correct answer.
- Saved data: users, attempts (score, answered, duration, IP, user agent), per-question answers with response time. Users can export their data at `/export.csv`.
- Add questions by editing `gen_questions.py` (or the JSON) and deleting `sixty.db` to reseed.

## Grades, super users & reports
- Students choose Grade 1-5 at sign-up (cannot be changed). Multiplication test: first number = a table for that grade, second number 1-12
  (change `MAX_SECOND_NUMBER` / `GRADE_TABLES` in app.py).
- Super users (created automatically; password is `grade<N>`; change them after first login in production!):
  miss.islamiyyah/grade1, mrs.yusuf.so/grade2, mrs.yusuf.a/grade3, miss.mercy/grade4, master.nuraen/grade5.
- They log in to `/report`: their own grade's students only, with PDF + CSV downloads and per-student details.

## Redesign notes

- **Design system**: `static/style.css` (tokens at the top: colours, `--silk` easing, type, spacing). Icons are one SVG sprite in `templates/_sprite.html`; shared macros (icon, timeline, empty state) live in `templates/_ui.html`.
- **Fonts**: bundled in `static/fonts` (Outfit 600/700/800, DM Sans 400/500/600, OFL licences included), so no internet is needed.
- **Scripts**: `app.js` (greeting, local times, reveal, toasts), `quiz.js` (focus-mode quiz, same API calls as before), `report.js` (teacher search, student drawer, heatmap toggle).
- **New routes**: `/results` (full history), `/profile` (account + change password), `/api/report/students?q=` and `/api/report/student/<id>` (teacher search and drawer, same-class only). All earlier routes, exports and the leaderboard ordering are unchanged.
- **Data-driven only**: achievements, the 7-day ring, personal bests, rank movement and the heatmap are computed from saved attempts. Achievement thresholds are constants near the top of `app.py` (`STAR_TARGET`, `SPEED_TARGET`, `PERFECT_MIN`).

## Deploying on Vercel + Neon

1. Create a Neon project and copy its **pooled** connection string (host contains `-pooler`).
2. Push this folder (the one containing `app.py`) to GitHub and import it in Vercel. Framework: Other. No build or start command is needed; `vercel.json` handles it.
3. In Vercel → Settings → Environment Variables add:
   - `DATABASE_URL` = the Neon connection string
   - `SECRET_KEY` = a long random value (`python -c "import secrets; print(secrets.token_hex(32))"`)
4. Deploy, then open the site once yourself. The first request creates the tables and loads the questions.
5. Log in with a teacher account and change its password under Profile (defaults are `grade1` … `grade5`).

Without `DATABASE_URL` the app uses a local SQLite file, so `python app.py` still works for development.
